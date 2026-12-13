"""Verify an owner-registered CopilotKit OpenBot v1.2.16 observer.

The UI owns registration and the write-only Bot Key. Use the pinned public v2
read APIs to verify the running release, private Bot and current gateway grants.
The observer never emits a tool call or transfers authority to chat.
"""

import http.client
import json
import re
import socket
import ssl
from dataclasses import dataclass
from ipaddress import IPv4Address, IPv4Network
from pathlib import Path
from typing import Annotated, Literal, Self

from pydantic import Field, StringConstraints, model_validator

from alveo.config.loader import _json_mapping, _reject_json_constant
from alveo.config.models import ConfigModel

_LABEL = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
_URL = re.compile(rf"(https?)://({_LABEL}(?:\.{_LABEL})*)(?::([1-9][0-9]{{0,4}}))?")
_PRIVATE = tuple(IPv4Network(s) for s in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16"))
_MAX_BYTES = 256 * 1024
type Identifier = Annotated[str, StringConstraints(pattern=r"^[a-zA-Z0-9_-]{1,128}$")]
type GatewayAction = Annotated[
    str, StringConstraints(pattern=r"^[a-zA-Z0-9_-]{1,64}/[a-zA-Z0-9_.-]{1,128}$")
]


class RunRef(ConfigModel):
    thread_id: Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9._:/-]{1,128}$")]
    run_id: Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{64}$")]


class Registration(ConfigModel):
    kind: Literal["permanent"]
    organization: Identifier
    bot_id: Identifier
    api: str
    api_ip: str
    api_key_file: Path
    endpoint: str
    endpoint_ip: str
    gateway_actions: Annotated[tuple[GatewayAction, ...], Field(max_length=32)]
    runs: Annotated[tuple[RunRef, ...], Field(min_length=1, max_length=32)]

    @model_validator(mode="after")
    def check(self) -> Self:
        if (
            len({r.thread_id for r in self.runs}) != len(self.runs)
            or len(set(self.gateway_actions)) != len(self.gateway_actions)
            or not self.endpoint.endswith("/ag-ui")
            or not self.api_key_file.is_absolute()
        ):
            raise ValueError("Invalid OpenBot registration.")
        _peer(self.api, self.api_ip)
        _peer(self.endpoint.removesuffix("/ag-ui"), self.endpoint_ip)
        return self


@dataclass(frozen=True)
class Peer:
    host: str
    address: str
    port: int
    tls: bool


def _peer(origin: str, expected: str) -> Peer:
    match = _URL.fullmatch(origin) if len(origin) <= 270 else None
    if not match:
        raise ValueError("Invalid OpenBot origin.")
    scheme, host, port = match.groups()
    ip = IPv4Address(expected)
    loopback = expected == host == "127.0.0.1"
    number = int(port or ("443" if scheme == "https" else "80"))
    if (
        len(host) > 253
        or number > 65535
        or (not loopback and (scheme != "https" or not any(ip in net for net in _PRIVATE)))
        or (host != expected and not re.search(r"\.[a-z][a-z0-9-]*$", host))
    ):
        raise ValueError("OpenBot needs a pinned private HTTPS origin or exact local loopback.")
    return Peer(host, expected, number, scheme == "https")


def pin(origin: str, expected: str) -> Peer:
    peer = _peer(origin, expected)
    if peer.host != peer.address:
        try:
            records = socket.getaddrinfo(peer.host, peer.port, type=socket.SOCK_STREAM)
        except OSError:
            raise ValueError("Cannot verify the OpenBot host.") from None
        if not 1 <= len(records) <= 16 or any(
            row[0] != socket.AF_INET or row[4][0] != expected for row in records
        ):
            raise ValueError("OpenBot DNS results differ from the approved address.")
    return peer


def _tls_context() -> ssl.SSLContext:
    context = ssl.create_default_context()
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    return context


def _get(registration: Registration, path: str) -> dict[str, object]:
    from alveo.server.auth import _read_private

    peer = pin(registration.api, registration.api_ip)
    connection = http.client.HTTPConnection(peer.host, peer.port, timeout=5)
    try:
        # Attach the pinned socket before sending anything. Keep the original
        # DNS name for SNI, certificate validation and the HTTP Host field.
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as raw:
            raw.settimeout(5)
            raw.connect((peer.address, peer.port))
            connection.sock = (
                _tls_context().wrap_socket(raw, server_hostname=peer.host) if peer.tls else raw
            )
            key = _read_private(registration.api_key_file, 1024).decode("ascii").removesuffix("\n")
            if not re.fullmatch(r"obk_[A-Za-z0-9._-]{16,512}", key):
                raise ValueError
            connection.request(
                "GET",
                f"/api/v2/organizations/{registration.organization}/{path}",
                headers={
                    "Authorization": "Bearer " + key,
                    "Host": registration.api.split("://")[1],
                    "Accept": "application/json",
                    "Connection": "close",
                },
            )
            with connection.getresponse() as response:
                if response.status in (401, 403):
                    raise PermissionError
                if (
                    response.status != 200
                    or response.headers.get_content_type() != "application/json"
                    or response.getheader("Content-Encoding", "identity") != "identity"
                ):
                    raise ValueError
                body = response.read(_MAX_BYTES + 1)
                if len(body) > _MAX_BYTES:
                    raise ValueError
                data = json.loads(
                    body.decode(),
                    object_pairs_hook=_json_mapping,
                    parse_constant=_reject_json_constant,
                )
                if not isinstance(data, dict):
                    raise ValueError
                return data
    except PermissionError:
        raise ValueError("OpenBot authentication was refused.") from None
    except (ValueError, RecursionError, OSError, http.client.HTTPException):
        raise ValueError("Cannot verify a direct, bounded OpenBot API response.") from None
    finally:
        connection.close()


def _grants(page: dict[str, object]) -> set[str]:
    rows = page.get("grants")
    if page.get("nextCursor", False) is not None or not isinstance(rows, list) or len(rows) > 32:
        raise ValueError("OpenBot grants are incomplete.")
    found = set()
    for row in rows:
        action = row.get("action") if isinstance(row, dict) else None
        if (
            not isinstance(row, dict)
            or row.get("kind") != "action"
            or not isinstance(action, dict)
            or action.get("read") is not True
            or action.get("destructive") is not False
            or not isinstance(action.get("appId"), str)
            or not isinstance(action.get("name"), str)
            or row.get("ref") != f"{action['appId']}/{action['name']}"
            or row.get("id") != f"action:{action['appId']}:{action['name']}"
            or row["ref"] in found
        ):
            raise ValueError("OpenBot grant is outside the read-only profile.")
        found.add(row["ref"])
    return found


def verify_registration(registration: Registration) -> dict[str, object]:
    pin(registration.endpoint.removesuffix("/ag-ui"), registration.endpoint_ip)
    person = _get(registration, "people/me")
    if person.get("openbotVersion") != "v1.2.16" or not isinstance(person.get("person"), dict):
        raise ValueError("The server did not identify CopilotKit OpenBot v1.2.16.")
    path = "bots/" + registration.bot_id
    bot = _get(registration, path).get("bot")
    if (
        not isinstance(bot, dict)
        or bot.get("id") != registration.bot_id
        or bot.get("visibility") != "private"
        or bot.get("endpoint") != registration.endpoint
        or bot.get("mine") is not True
        or bot.get("hasAuth") is not True
        or bot.get("hasCallbackToken") is not False
        or bot.get("builtIn") is not False
    ):
        raise ValueError("The OpenBot registration differs from the private owner binding.")
    grants = _grants(_get(registration, path + "/grants"))
    if grants != set(registration.gateway_actions):
        raise ValueError("The OpenBot gateway grants changed.")
    return {
        "bot_id": registration.bot_id,
        "version": "v1.2.16",
        "gateway_actions": sorted(grants),
    }


def status_message(run_id: str, status: str, approval_id: str | None = None) -> str:
    message = f"ALVEO run {run_id} is {status}."
    if status == "pending":
        message += (
            f" Review {approval_id} through the authenticated "
            "ALVEO approval API. Chat cannot authorize this operation."
        )
    return message


def check_transcript(
    registration: Registration,
    conversation: str,
    run_id: str,
    approval_id: str,
    final: Literal["planned", "rejected"],
) -> None:
    """Compare the two most recent bot answers to the local decision, newest first."""
    if not re.fullmatch(r"[a-zA-Z0-9_-]{1,128}", conversation) or not any(
        r.run_id == run_id for r in registration.runs
    ):
        raise ValueError("Check the registered conversation and run.")
    page = _get(registration, f"conversations/{conversation}/messages?botId={registration.bot_id}")
    messages = page.get("messages")
    if not isinstance(messages, list):
        raise ValueError("Missing OpenBot conversation history.")
    replies = [
        row
        for row in messages
        if isinstance(row, dict)
        and row.get("role") == "bot"
        and row.get("botId") == registration.bot_id
    ][:2]
    if (
        len(replies) != 2
        or not all(isinstance(row.get("id"), str) and row["id"] for row in replies)
        or replies[0]["id"] == replies[1]["id"]
        or any(row.get("toolCalls", 0) != 0 or row.get("status") != "completed" for row in replies)
        or replies[0].get("text") != status_message(run_id, final)
        or replies[1].get("text") != status_message(run_id, "pending", approval_id)
    ):
        raise ValueError("OpenBot replies do not match the registered approval history.")
