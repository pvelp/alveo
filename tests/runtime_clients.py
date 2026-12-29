"""Disposable local clients for contract and delivery tests. Never use an operator's credentials."""

import json
import plistlib
import sys
import threading
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace

import pytest

from alveo.providers.runtimes import desktop

TOKEN = "Z" * 42 + "A"
AGENT = {"id": "r_1", "name": "Ревью"}
ROUTE = "/v1/agents/r_1"
DELIVERY = {"id": "d-42", "status": "queued", "recipientAgentId": "r_1"}


@pytest.fixture
def app(tmp_path, monkeypatch):
    home = tmp_path.resolve()
    contents = home / "OpenBot.app/Contents"
    cli = contents / "Resources/cli/openbot-cli.mjs"
    cli.parent.mkdir(parents=True)
    cli.write_bytes(b"synthetic client")
    executable = contents / "MacOS/OpenBot"
    executable.parent.mkdir()
    executable.write_bytes(b"fixture")
    executable.chmod(0o700)
    metadata = {
        "CFBundleIdentifier": "app.openbot.desktop",
        "CFBundleShortVersionString": "0.88.0",
        "CFBundleVersion": "0.88.0",
        "CFBundleExecutable": "OpenBot",
    }
    plist = contents / "Info.plist"
    plist.write_bytes(plistlib.dumps(metadata))
    digest = sha256(cli.read_bytes()).hexdigest()
    monkeypatch.setattr(desktop, "_CONTENTS", contents)
    for version in ("0.88.0", "0.89.0"):
        monkeypatch.setitem(desktop._CLI_SHA256, version, digest)
    monkeypatch.setitem(desktop._CLI_SHA256, "0.92.0", sha256(b"synthetic 0.92 client").hexdigest())
    monkeypatch.setitem(desktop._CLI_SHA256, "0.95.0", sha256(b"synthetic 0.95 client").hexdigest())
    monkeypatch.setitem(desktop._CLI_SHA256, "0.96.5", desktop._CLI_SHA256["0.95.0"])
    monkeypatch.setattr(desktop, "_MACOS", True)
    monkeypatch.setattr(desktop, "_home", lambda: home)
    return SimpleNamespace(
        home=home,
        cli=cli,
        digest=digest,
        plist=plist,
        metadata=metadata,
        directory=home / "Library/Application Support/OpenBot/automation",
    )


@pytest.fixture
def listener(app, monkeypatch):
    calls = []
    replies = {
        "/v1/agents": (200, [{**AGENT, "routines": [{"name": "private"}]}]),
        ROUTE + "/messages": (202, {"messageId": "m", "deliveries": [DELIVERY]}),
        ROUTE + "/deliveries/d-42": (200, {"id": "d-42", "status": "running", "answer": None}),
        ROUTE + "/pending": (200, {"prompts": [], "approvals": [], "browserTakeovers": []}),
    }

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            data = self.rfile.read(int(self.headers.get("Content-Length", 0)))
            calls.append((self.command, self.path, json.loads(data) if data else None))
            if self.headers.get("Authorization") != "Bearer " + TOKEN:
                self.send_error(401)
                return
            if data and self.headers.get("Content-Type") != "application/json":
                self.send_error(415)
                return
            code, value = replies[self.path]
            if callable(value):
                value = value()
            if code == 0:
                return
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Location", "/v1/agents")
            self.end_headers()
            self.wfile.write(value if isinstance(value, bytes) else json.dumps(value).encode())

        do_POST = do_GET

        def log_message(self, *args):
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True)
        endpoint = f"http://127.0.0.1:{server.server_port}"
        directory = app.directory
        directory.mkdir(mode=0o700, parents=True)
        for parent in (directory.parent, directory.parents[1], directory.parents[2]):
            parent.chmod(0o755)
        for key, value in (("url", endpoint), ("token", TOKEN)):
            (directory / key).write_text(value)
            (directory / key).chmod(0o600)
        monkeypatch.setenv("OPENBOT_AUTOMATION_DIR", str(app.home / "other"))
        monkeypatch.setenv("HTTP_PROXY", "http://127.0.0.1:1")
        thread.start()
        try:
            yield SimpleNamespace(
                calls=calls,
                replies=replies,
                endpoint=endpoint,
                client=desktop.Desktop(),
                directory=directory,
            )
        finally:
            server.shutdown()
            thread.join()


@pytest.fixture
def worker(tmp_path, monkeypatch):
    from alveo.providers.runtimes import codex_client as client

    root = tmp_path.resolve()
    home = root / "worker"
    home.mkdir(mode=0o700)
    profile = home / ".codex"
    profile.mkdir(mode=0o700)
    auth = profile / "auth.json"
    auth.write_text("synthetic-login")
    auth.chmod(0o600)
    boundary = root / "boundary.sb"
    boundary.write_text("deny marker")
    sandbox = root / "sandbox"
    sandbox.write_text(
        f"#!{sys.executable}\n"
        + """
import os, sys
from pathlib import Path
_, d, marker, f, policy, executable, *args = sys.argv
assert d == '-D' and f == '-f' and marker.startswith('DENIED=')
assert Path(policy).read_text() == 'deny marker'
if (executable == '/bin/cat' and args == [marker[7:]]
        and not (Path(__file__).parent / "readable").exists()):
    print('cat:', args[0], 'Operation not permitted', file=sys.stderr)
    sys.exit(1)
os.execv(executable, [executable, *args])
"""
    )
    sandbox.chmod(0o700)
    binary = root / "codex"
    binary.write_text(
        f"#!{sys.executable}\n"
        + """
import json, os, sys
from pathlib import Path
root = Path(__file__).parent
args = sys.argv[1:]
cwd = Path.cwd()
home = Path(os.environ["HOME"])
assert os.environ["PATH"] == "/usr/bin:/bin"
assert os.environ["CODEX_HOME"] == str(home / ".codex")
assert os.environ["TMPDIR"] == str(cwd)
assert "OPENAI_API_KEY" not in os.environ
assert cwd.stat().st_mode & 0o077 == 0
if args == ["--version"]:
    assert home != root / "worker"
    print("codex-cli 0.175.0")
    sys.exit(0)
assert "exec" in args and "resume" not in args and args[-1] == "-"
assert args[args.index("--sandbox")+1] == "read-only"
assert {"--ignore-user-config", "--ignore-rules", "--ephemeral", "--json",
        'approval_policy="never"', 'web_search="disabled"', "project_doc_max_bytes=0"} <= set(args)
assert {"shell_tool", "unified_exec", "plugins", "shell_snapshot", "apps", "hooks",
        "multi_agent", "code_mode_host"} <= {args[i+1] for i,a in enumerate(args) if a=="--disable"}
schema = Path(args[args.index("--output-schema")+1])
if schema.is_absolute():
    assert home != root / "worker"
    if (root / "changed").exists():
        (root / "boundary.sb").write_text("changed")
    if (root / "unrelated").exists():
        schema = "other"
    if not (root / "no-denial").exists():
        print(f"Failed to read output schema file {schema}: Operation not permitted (os error 1)",
              file=sys.stderr)
    sys.exit(1)
assert home in (root / "worker", root / "draft-worker")
assert json.loads(schema.read_bytes())["required"] == ["status","summary"]
prompt = sys.stdin.read()
assert prompt not in " ".join(args)
(root / "sent").write_text(str(cwd))
print("private diagnostics", file=sys.stderr)
if prompt == "oversized":
    print("x" * 100000, file=sys.stderr)
if prompt == "truncated":
    print("private diagnostics")
    sys.exit(0)
print(json.dumps({"type":"thread.started","thread_id":"ab129901-f873-4344-aa54-93902e69e0a1"}))
proposal = {"summary":"answer", "status":prompt if prompt in {"blocked", "bad"} else "proposed"}
prefix = "draft-" if home.name == "draft-worker" else ""
if (root / (prefix + "response")).exists():
    proposal["summary"] = (root / (prefix + "response")).read_bytes().decode()
    (root / (prefix + "prompt")).write_text(prompt)
print(json.dumps({"type":"item.completed","item":{"type":"agent_message",
      "text":json.dumps(proposal)}}))
print(json.dumps({"type":"turn.completed","usage":{"input_tokens":11,"output_tokens":5,
      "cached_input_tokens":3,"reasoning_output_tokens":2}}))
sys.exit(int(prompt == "failed"))
"""
    )
    binary.chmod(0o700)
    monkeypatch.setenv("OPENAI_API_KEY", "synthetic-ambient")
    monkeypatch.setattr(client.platform, "system", lambda: "Darwin")
    monkeypatch.setattr(client.platform, "machine", lambda: "arm64")
    monkeypatch.setattr(client, "_SHA256", sha256(binary.read_bytes()).hexdigest())
    monkeypatch.setattr(client, "_SANDBOX", str(sandbox))
    monkeypatch.setattr(client, "_TMP", str(root))
    return client.CodexClient(binary, home, boundary)
