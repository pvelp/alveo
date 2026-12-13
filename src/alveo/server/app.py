"""Compose the authenticated, optional loopback ASGI service."""

import asyncio
import json
import re
from collections.abc import Awaitable, Callable
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import Headers
from starlette.responses import JSONResponse, Response
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from alveo.config.loader import _json_mapping, _reject_json_constant
from alveo.security.network import loopback_status
from alveo.server.ag_ui import register_ag_ui
from alveo.server.api import SidecarAPI
from alveo.server.auth import ServiceError, SidecarConfig

_BODY_LIMIT = 64 * 1024


def _error(status: int, message: str) -> JSONResponse:
    headers = {"Cache-Control": "no-store"}
    if status == 401:
        headers["WWW-Authenticate"] = "Bearer"
    return JSONResponse({"error": message}, status_code=status, headers=headers)


class LoopbackBoundary:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        try:
            request_receive = await self._validate(scope, receive)
        except ServiceError as exc:
            await _error(exc.status, str(exc))(scope, receive, send)
            return
        if request_receive is not None:
            await self.app(scope, request_receive, send)

    async def _validate(self, scope: Scope, receive: Receive) -> Receive | None:
        headers = Headers(scope=scope)
        status = loopback_status(headers.getlist("host"), headers.getlist("origin"))
        if status == 400:
            raise ServiceError(400, "A loopback host is required.")
        if status == 403:
            raise ServiceError(403, "The request origin is not allowed.")
        lengths = headers.getlist("content-length")
        if lengths:
            if len(lengths) != 1 or re.fullmatch(r"[0-9]{1,12}", lengths[0]) is None:
                raise ServiceError(400, "Invalid request length.")
            if int(lengths[0]) > _BODY_LIMIT:
                raise ServiceError(413, "Request body exceeds the size limit.")
        if scope["method"] != "POST":
            return receive
        content_types = headers.getlist("content-type")
        if (
            len(content_types) != 1
            or content_types[0].partition(";")[0].strip().lower() != "application/json"
            or headers.getlist("content-encoding") not in ([], ["identity"])
        ):
            raise ServiceError(415, "A JSON request body is required.")
        body = bytearray()
        try:
            async with asyncio.timeout(10):
                while True:
                    message = await receive()
                    if message["type"] == "http.disconnect":
                        return None
                    body.extend(message.get("body", b""))
                    if len(body) > _BODY_LIMIT:
                        raise ServiceError(413, "Request body exceeds the size limit.")
                    if not message.get("more_body", False):
                        break
        except TimeoutError:
            raise ServiceError(408, "Request body timed out.") from None
        try:
            json.loads(
                body.decode("utf-8"),
                object_pairs_hook=_json_mapping,
                parse_constant=_reject_json_constant,
            )
        except (ValueError, RecursionError):
            raise ServiceError(400, "Malformed JSON request body.") from None
        first = True

        async def replay_body() -> Message:
            nonlocal first
            if first:
                first = False
                return {"type": "http.request", "body": bytes(body), "more_body": False}
            return await receive()

        return replay_body


def create_app(config: SidecarConfig, *, config_path: Path | None = None) -> FastAPI:
    api = FastAPI(title="ALVEO local sidecar", version="1", docs_url=None, redoc_url=None)
    api.router.redirect_slashes = False
    api.add_middleware(LoopbackBoundary)

    @api.middleware("http")
    async def no_store(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        response = await call_next(request)
        if response.status_code < 400 and hasattr(request.state, "token"):
            check = (
                coordinator.recheck_response
                if hasattr(request.state, "authorization")
                else coordinator.recheck_identity
            )
            try:
                await run_in_threadpool(check, request)
            except ServiceError as exc:
                return _error(exc.status, str(exc))
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    @api.exception_handler(ServiceError)
    async def service_error(_request: Request, exc: ServiceError) -> JSONResponse:
        return _error(exc.status, str(exc))

    @api.exception_handler(RequestValidationError)
    async def invalid_input(_request: Request, _exc: RequestValidationError) -> JSONResponse:
        return _error(422, "Request values do not match the API schema.")

    @api.get("/healthz")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    coordinator = SidecarAPI(config, config_path=config_path)
    api.include_router(coordinator.router)
    register_ag_ui(api, coordinator)
    return api
