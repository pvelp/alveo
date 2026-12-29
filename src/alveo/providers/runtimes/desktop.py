"""One-shot Nightly Labs OpenBot Desktop Local scripts transport for operator exchange."""

import json
import os
import plistlib
import pwd
import re
import socket
import stat
import sys
import threading
from collections.abc import Callable
from contextlib import ExitStack, suppress
from hashlib import sha256
from http.client import HTTPConnection, HTTPException
from pathlib import Path
from time import monotonic
from xml.parsers.expat import ExpatError

from alveo.bootstrap.discovery import _directory
from alveo.learning.sanitize import credential_shaped_text
from alveo.security.intake import _check_owner, _read_file
from alveo.security.secrets import validate_task_text

from ._proposal import CODE_WIRE_LIMIT, validate_code_answer
from ._wire import _finite_float, _invalid_constant, _unique_keys

_MACOS = sys.platform == "darwin"
_CONTENTS = Path("/Applications/OpenBot.app/Contents")
_LEGACY_CLI = "fec0f6403a367a8fff43825ae52945b2cc657265dbd3313e79f2392d88298bc9"
_CLI_095 = "b7322049a76f0232b42da45eb2575c491be869417e808e2f04db93f32b6332fd"
_CLI_SHA256 = {
    "0.88.0": _LEGACY_CLI,
    "0.89.0": _LEGACY_CLI,
    "0.92.0": "4c8339b3a8d34c50c62901e5cc72678a67caf57ffb2e3664095febeaae5c0abe",
    "0.95.0": _CLI_095,
    "0.96.5": _CLI_095,
}
_TIMEOUT = 5.0
_ACTIVE = ("queued", "running")
_STATUSES = (*_ACTIVE, "completed", "failed", "interrupted", "cancelled")
_INVALID = "Unexpected OpenBot Desktop response."
_CHANGED = "OpenBot Desktop session or recipient changed. Check the original delivery in OpenBot."


def probe() -> dict[str, object]:
    """Inspect installed files only. Do not start a client or inspect a user profile."""
    result: dict[str, object] = {
        "installed": False,
        "supported": False,
        "version": None,
        "cli_sha256": None,
    }
    if not _MACOS:
        return result
    try:
        info = plistlib.loads(_read_file(_CONTENTS / "Info.plist", 262144))
        if not isinstance(info, dict) or info.get("CFBundleIdentifier") != "app.openbot.desktop":
            return result
        result["installed"] = True
        version = info.get("CFBundleShortVersionString")
        if isinstance(version, str) and re.fullmatch(r"[0-9]{1,6}(?:\.[0-9]{1,6}){2}", version):
            result["version"] = version
        cli = _read_file(_CONTENTS / "Resources/cli/openbot-cli.mjs", 65536)
        result["cli_sha256"] = sha256(cli).hexdigest()
        executable = (_CONTENTS / "MacOS/OpenBot").lstat()
        result["supported"] = (
            isinstance(version, str)
            and version == info.get("CFBundleVersion")
            and result["cli_sha256"] == _CLI_SHA256.get(version)
            and info.get("CFBundleExecutable") == "OpenBot"
            and stat.S_ISREG(executable.st_mode)
            and bool(executable.st_mode & 0o111)
        )
    except (OSError, ValueError, plistlib.InvalidFileException, ExpatError, RecursionError):
        pass
    return result


def _home() -> Path:
    # Ignore HOME, OPENBOT_AUTOMATION_DIR and all repository configuration.
    return Path(pwd.getpwuid(os.geteuid()).pw_dir)


def _private_file(directory: int, name: str) -> str:
    fd = os.open(name, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW, dir_fd=directory)
    with os.fdopen(fd, "rb") as stream:
        _check_owner(fd)
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > 128:
            raise ValueError
        data = stream.read(129)
        after = os.stat(name, dir_fd=directory, follow_symlinks=False)
        if (
            len(data) != info.st_size
            or not os.path.samestat(info, after)
            or after.st_ctime_ns != info.st_ctime_ns
        ):
            raise ValueError
        return data.decode("ascii")


def _session() -> tuple[dict[str, str], str]:
    installation = probe()
    if not installation["supported"]:
        raise ValueError(
            "Install OpenBot Desktop 0.88.0, 0.89.0, 0.92.0, 0.95.0 or 0.96.5 on macOS."
        )
    try:
        home = _home()
        with ExitStack() as stack:
            fd = stack.enter_context(_directory(None, home.parts[1:]))
            for name in ("Library", "Application Support", "OpenBot", "automation"):
                _check_owner(fd, write_only=True)
                fd = stack.enter_context(_directory(fd, (name,)))
            _check_owner(fd)
            endpoint = _private_file(fd, "url")
            token = _private_file(fd, "token")
        match = re.fullmatch(r"http://127\.0\.0\.1:([1-9][0-9]{0,4})", endpoint)
        if match and int(match[1]) <= 65535 and re.fullmatch(r"[A-Za-z0-9_-]{43}", token):
            fingerprint = sha256(f"openbot-v1\0{endpoint}\0{token}".encode()).hexdigest()
            return {
                "version": str(installation["version"]),
                "cli_sha256": str(installation["cli_sha256"]),
                "endpoint": endpoint,
                "session_sha256": fingerprint,
            }, token
    except (OSError, ValueError, KeyError):
        pass
    raise ValueError("Check OpenBot Desktop, Local scripts and the private automation directory.")


def _identifier(value: object, *, dispatch_key: bool = False) -> str:
    if (
        isinstance(value, str)
        and re.fullmatch(r"[A-Za-z0-9_-]{1,128}", value)
        and (dispatch_key or not credential_shaped_text(value))
    ):
        return value
    raise ValueError("Expected an exact OpenBot Desktop identifier.")


def _payload(prompt: bytes, key: str) -> bytes:
    if isinstance(prompt, bytes) and len(prompt) <= 32768:
        try:
            text = prompt.decode()
            body = json.dumps(
                {"text": text, "clientMessageId": _identifier(key, dispatch_key=True)},
                ensure_ascii=False,
                separators=(",", ":"),
            ).encode()
            if text.strip() and len(body) <= 32768:
                return body
        except UnicodeError:
            pass
    raise ValueError("OpenBot Desktop requires a UTF-8 message within its 32768-byte JSON limit.")


def validate_prompt(prompt: bytes, key: str) -> None:
    """Check the wire size before the exchange owner claims delivery."""
    _payload(prompt, key)


def _abort(sock: socket.socket) -> None:
    with suppress(OSError):
        sock.shutdown(socket.SHUT_RDWR)


def _request(
    session: dict[str, str], path: str, body: bytes | None = None, *, code_reply: bool = False
) -> object:
    # Literal IP only. No environment proxies, redirects, stale-session fallback or retries.
    port = int(session["endpoint"].rsplit(":", 1)[1])
    connection = HTTPConnection("127.0.0.1", port, timeout=_TIMEOUT)
    try:
        connection.connect()
        if connection.sock is None:
            raise OSError
        # A socket inactivity timeout alone cannot bound a slow trickle of headers or data.
        deadline = monotonic() + _TIMEOUT
        timer = threading.Timer(_TIMEOUT, _abort, args=(connection.sock,))
        timer.start()
        try:
            current, token = _session()
            if current != session:
                raise ValueError(_CHANGED)
            headers = {"Authorization": f"Bearer {token}", "Connection": "close"}
            if body is not None:
                headers["Content-Type"] = "application/json"
            connection.request("GET" if body is None else "POST", path, body, headers)
            with connection.getresponse() as response:
                if (
                    response.status != (200 if body is None else 202)
                    or response.headers.get_content_type() != "application/json"
                    or response.getheader("Content-Encoding") is not None
                ):
                    raise ValueError(_INVALID)
                limit = CODE_WIRE_LIMIT if code_reply else 65536
                data = response.read(limit + 1)
                if len(data) > limit or response.length or monotonic() >= deadline:
                    raise ValueError(_INVALID)
        finally:
            timer.cancel()
        result: object = json.loads(
            data.decode(),
            object_pairs_hook=_unique_keys,
            parse_constant=_invalid_constant,
            parse_float=_finite_float,
        )
        if code_reply and isinstance(result, dict) and result.get("status") == "completed":
            validate_code_answer(result.get("answer"), token=token)
        if token not in json.dumps(result, ensure_ascii=False):
            return result
    except (OSError, HTTPException, ValueError, RecursionError):
        pass
    finally:
        connection.close()
    raise ValueError("OpenBot Desktop request failed or returned an invalid response.")


def _agents(session: dict[str, str]) -> list[dict[str, str]]:
    data = _request(session, "/v1/agents")
    if not isinstance(data, list):
        raise ValueError(_INVALID)
    agents: dict[str, str] = {}
    for item in data:
        if not isinstance(item, dict):
            raise ValueError(_INVALID)
        agent, name = _identifier(item.get("id")), item.get("name")
        if agent in agents or not isinstance(name, str) or not name.isprintable() or len(name) > 80:
            raise ValueError(_INVALID)
        validate_task_text(name)
        agents[agent] = name
    return [{"id": key, "name": name} for key, name in agents.items()]


def _identity(session: dict[str, str], agent: str) -> dict[str, str]:
    _identifier(agent)
    for item in _agents(session):
        if item["id"] == agent:
            return {**session, "agent_id": agent, "agent_name": item["name"]}
    raise ValueError("Select an exact OpenBot Desktop agent ID with Local scripts enabled.")


def _verified(agent: str, expected: dict[str, str]) -> dict[str, str]:
    session = _session()[0]
    if (
        expected.get("agent_id") != agent
        or any(expected.get(k) != v for k, v in session.items())
        or _identity(session, agent) != expected
    ):
        raise ValueError(_CHANGED)
    return session


def _delivery(value: object, agent: str, version: str) -> dict[str, str]:
    if not isinstance(value, dict) or value.get("recipientAgentId", agent) != agent:
        raise ValueError(_INVALID)
    status = value.get("status")
    # Recent clients can report a nonterminal transition before the turn starts running.
    if version in ("0.92.0", "0.95.0", "0.96.5") and status == "starting":
        status = "queued"
    if status not in _STATUSES:
        raise ValueError(_INVALID)
    return {"delivery_id": _identifier(value.get("id")), "status": status}


class RejectedTextReply(ValueError):
    """The exact receipt is complete but the reply failed text screening."""


class Desktop:
    """The exchange owner authorizes disclosure and durably claims each send once."""

    def agents(self) -> list[dict[str, str]]:
        return _agents(_session()[0])

    def identity(self, agent: str) -> dict[str, str]:
        return _identity(_session()[0], agent)

    def send(
        self,
        agent: str,
        prompt: bytes,
        key: str,
        expected: dict[str, str],
        *,
        current: Callable[[], None],
    ) -> dict[str, str]:
        body = _payload(prompt, key)
        session = _verified(agent, expected)
        current()
        receipt = _request(session, f"/v1/agents/{agent}/messages", body)
        if not isinstance(receipt, dict):
            raise ValueError(_INVALID)
        message_id = _identifier(receipt.get("messageId"))
        items = receipt.get("deliveries")
        if (
            not isinstance(items, list)
            or len(items) != 1
            or not isinstance(items[0], dict)
            or items[0].get("recipientAgentId") != agent
            or items[0].get("messageId", message_id) != message_id
        ):
            raise ValueError(_INVALID)
        return _delivery(items[0], agent, session["version"])

    def receipt(self, agent: str, delivery_id: str, expected: dict[str, str]) -> dict[str, str]:
        """Verify only the state of a delivery whose contents must be discarded."""
        _identifier(delivery_id)
        session = _verified(agent, expected)
        data = _request(session, f"/v1/agents/{agent}/deliveries/{delivery_id}")
        result = _delivery(data, agent, session["version"])
        if result["delivery_id"] != delivery_id:
            raise ValueError(_INVALID)
        return result

    def status(self, agent: str, delivery_id: str, expected: dict[str, str]) -> dict[str, str]:
        return self._status(agent, delivery_id, expected, code_reply=False)

    def status_code(self, agent: str, delivery_id: str, expected: dict[str, str]) -> dict[str, str]:
        """Read an untrusted JSON answer for separate code review without another dispatch."""
        return self._status(agent, delivery_id, expected, code_reply=True)

    def _status(
        self, agent: str, delivery_id: str, expected: dict[str, str], *, code_reply: bool
    ) -> dict[str, str]:
        _identifier(delivery_id)
        session = _verified(agent, expected)
        base = f"/v1/agents/{agent}"
        data = _request(session, f"{base}/deliveries/{delivery_id}", code_reply=code_reply)
        result = _delivery(data, agent, session["version"])
        if not isinstance(data, dict) or result["delivery_id"] != delivery_id:
            raise ValueError(_INVALID)
        if result["status"] in _ACTIVE:
            pending = _request(session, f"{base}/pending")
            for key in ("prompts", "approvals", "browserTakeovers"):
                if not isinstance(pending, dict) or not isinstance(pending.get(key), list):
                    raise ValueError(_INVALID)
                if pending[key]:
                    result["status"] = "needs-person"
        elif result["status"] == "completed" and (answer := data.get("answer")) is not None:
            if not isinstance(answer, str):
                raise ValueError(_INVALID)
            if not code_reply:
                try:
                    if len(answer.encode()) > 8192:
                        raise ValueError(_INVALID)
                    validate_task_text(answer)
                except ValueError:
                    raise RejectedTextReply(_INVALID) from None
            result["answer"] = answer
        return result
