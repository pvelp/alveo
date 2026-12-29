"""ADR-092 local session checks with synthetic handlers."""

import json
from http.client import HTTPConnection
from threading import Thread
from urllib.parse import urlsplit

import pytest

from alveo.ui import office_server


@pytest.fixture
def session():
    seen = []

    def handle(payload):
        seen.append(payload)
        if payload.get("operation") == "failure":
            raise RuntimeError("private path")
        if payload.get("operation") == "invalid":
            raise ValueError("private path")
        return {"result": payload}

    server = office_server.OfficeServer(handle, minutes=1)
    thread = Thread(target=server.serve, daemon=True)
    thread.start()
    url = urlsplit(server.url)
    assert url.hostname == "127.0.0.1" and url.port and len(url.fragment) >= 40
    assert url.path == "/" and not url.query

    def request(method="POST", path="/api", body=b"{}", **headers):
        defaults = {
            "Content-Type": "application/json",
            "Origin": f"http://{url.netloc}",
            "Authorization": f"Bearer {url.fragment}",
        }
        client = HTTPConnection(url.netloc, timeout=2)
        try:
            fields = {k: v for k, v in (defaults | headers).items() if v is not None}
            client.request(method, path, body, fields)
            response = client.getresponse()
            data = response.read()
            assert response.headers["Cache-Control"] == "no-store"
            assert "frame-ancestors 'none'" in response.headers["Content-Security-Policy"]
            assert "Access-Control-Allow-Origin" not in response.headers
            assert url.fragment.encode() not in data
            return response.status, data
        finally:
            client.close()

    try:
        yield server, request, seen, thread
    finally:
        server.close()
        thread.join(2)
        assert not thread.is_alive()


@pytest.mark.parametrize("domain", ["marketplace", "video", "travel"])
def test_private_session(session, domain):
    server, request, seen, _ = session
    payload = {"operation": "state", "domain": domain}
    status, data = request(body=json.dumps(payload).encode())
    assert status == 200 and json.loads(data) == {"result": payload}
    assert seen == [payload]
    server.close()
    assert not urlsplit(server.url).fragment
    with pytest.raises(OSError):
        request()


def test_bundled_assets_only(session, tmp_path, monkeypatch):
    _, request, seen, _ = session
    monkeypatch.setattr(office_server, "files", lambda package: tmp_path)
    (tmp_path / "office_server.py").write_text("private")
    for path, suffix in (("/", "html"), ("/office.js", "js"), ("/office.css", "css")):
        (tmp_path / f"live_office.{suffix}").write_text(suffix)
        assert request("GET", path, Origin=None) == (200, suffix.encode())
    for path in ("/api", "/office_server.py", "/../office_server.py", "/?token=bogus"):
        assert request("GET", path)[0] >= 400
    assert request("GET", "/", Origin="null")[0] == 403
    assert request("GET", "/", Host="localhost")[0] == 403
    assert request("OPTIONS")[0] >= 400
    assert seen == []


def test_reject_foreign_or_missing_credentials(session, capsys):
    server, request, seen, _ = session
    other = office_server.OfficeServer(dict)
    other_token = urlsplit(other.url).fragment
    assert other_token != urlsplit(server.url).fragment
    other.close()
    for headers in (
        {"Origin": "null"},
        {"Origin": None},
        {"Origin": ""},
        {"Origin": "http://127.0.0.1:1"},
        {"Host": "localhost"},
        {"Authorization": ""},
        {"Authorization": None},
        {"Authorization": f"Bearer {other_token}"},
        {"authorization": "duplicate"},
        {"origin": "duplicate"},
    ):
        assert request(**headers)[0] == 403
    assert request(path="/api?" + urlsplit(server.url).fragment)[0] >= 400
    assert seen == []
    assert capsys.readouterr() == ("", "")


def test_malformed_requests_do_not_dispatch(session):
    _, request, seen, _ = session
    for body in (
        b"",
        b"[]",
        b"{}{}",
        b"{",
        b'{"a":1,"a":2}',
        b'{"a":NaN}',
        b'{"a":1e999}',
        b'{"a":"\xff"}',
        b'{"a":' + b"[" * 1500,
        b"{}" + b" " * 65536,
    ):
        assert request(body=body)[0] >= 400
    for headers in (
        {"Content-Type": "text/plain"},
        {"Transfer-Encoding": "chunked"},
        {"Content-Length": "-1"},
        {"Content-Length": "2", "content-length": "2"},
    ):
        assert request(**headers)[0] >= 400
    assert seen == []


def test_sanitized_errors(session, capsys):
    _, request, _, _ = session
    for operation, expected in (("invalid", 400), ("failure", 500)):
        status, body = request(body=json.dumps({"operation": operation}).encode())
        assert status == expected and json.loads(body)["error"]
        assert b"private path" not in body
    assert capsys.readouterr() == ("", "")


def test_expiry_stops_listener(session, monkeypatch):
    _, request, seen, thread = session
    now = office_server.monotonic()
    monkeypatch.setattr(office_server, "monotonic", lambda: now + 61)
    thread.join(2)
    assert not thread.is_alive()
    with pytest.raises(OSError):
        request()
    assert seen == []


def test_expiry_while_reading_prevents_dispatch(session, monkeypatch):
    _, request, seen, _ = session
    decode = json.loads
    now = office_server.monotonic()

    def delayed_decode(*args, **kwargs):
        data = decode(*args, **kwargs)
        monkeypatch.setattr(office_server, "monotonic", lambda: now + 61)
        return data

    monkeypatch.setattr(office_server.json, "loads", delayed_decode)
    assert request()[0] == 403
    assert seen == []


@pytest.mark.parametrize("minutes", [0, -1, 481, True, 1.5])
def test_bounded_duration(minutes):
    with pytest.raises(ValueError):
        office_server.OfficeServer(dict, minutes=minutes)
