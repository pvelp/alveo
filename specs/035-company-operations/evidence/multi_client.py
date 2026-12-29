"""Rehearse local meeting conflicts using a disposable installation and a fresh home."""

import json
import os
import select
import signal
import subprocess
import sys
import tempfile
from contextlib import contextmanager
from importlib.metadata import version
from pathlib import Path
from time import monotonic
from urllib.parse import urlsplit


@contextmanager
def browser_endpoint(cli, project, env):
    proc = subprocess.Popen(
        [cli, "office", ".", "--no-open", "--minutes", "5"],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        env=env,
        cwd=project,
    )
    try:
        until = monotonic() + 40
        data = b""
        while proc.poll() is None and len(data) < 4096:
            left = until - monotonic()
            if left <= 0 or not select.select([proc.stdout], [], [], left)[0]:
                break
            block = os.read(proc.stdout.fileno(), 4096)
            if not block:
                break
            data += block
            for line in data.split(b"\n")[:-1]:
                if line.startswith(b"http://127.0.0.1:"):
                    address = line.strip().decode("ascii")
                    parsed = urlsplit(address)
                    if parsed.hostname != "127.0.0.1" or not parsed.fragment:
                        raise ValueError("Unexpected Office address")
                    yield address
                    return
        raise RuntimeError("The temporary Office did not start")
    finally:
        if proc.poll() is None:
            proc.send_signal(signal.SIGINT)
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
        proc.stdout.close()


def run():
    cli = Path(sys.executable).with_name("alveo")
    if not cli.is_file() or sys.flags.optimize:
        raise SystemExit("Use the disposable wheel interpreter without optimization.")
    with tempfile.TemporaryDirectory() as home:
        project = Path(home) / "agency"
        project.mkdir()
        env = dict(
            PATH=os.environ["PATH"],
            HOME=home,
            TMPDIR=home,
            NO_COLOR="1",
            PYTHONUNBUFFERED="1",
            UV_OFFLINE="1",
            LANG="en_US.UTF-8",
        )

        def chat(work, digest=None):
            args = [cli, "start", "--chat"]
            if digest:
                args.extend(["--approve-plan", digest])
            return json.loads(
                subprocess.check_output(
                    args,
                    input=json.dumps({"work": work}),
                    cwd=project,
                    env=env,
                    text=True,
                    timeout=30,
                )
            )

        def meetings():
            return chat(dict(action="company-view", room="meeting"))

        start = dict(action="company", idea="Start a travel agency with sales and marketing")
        plan = chat(start)
        assert plan["state"] == "preview" and not list(project.iterdir())
        assert chat(start, plan["digest"])["state"] == "saved"
        before = meetings()
        assert not before["assignments"]

        def exercise(*endpoints):
            config = dict(endpoints=list(endpoints), cli=str(cli))
            node_env = {
                **env,
                **{k: os.environ[k] for k in ("NODE_PATH", "PLAYWRIGHT_BROWSERS_PATH")},
            }
            subprocess.run(
                ["node", Path(__file__).with_suffix(".cjs").resolve()],
                cwd=project,
                env=node_env,
                input=json.dumps(config),
                text=True,
                timeout=160,
                check=True,
            )

        with browser_endpoint(cli, project, env) as one, browser_endpoint(cli, project, env) as two:
            assert urlsplit(one).port != urlsplit(two).port
            exercise(one, two)
        after = meetings()
        assert after["count"] == 2 and after["revision"] == before["revision"] + 2
        expected = {
            ("retro", "marketer"),
            ("retro", "sales-manager"),
            ("follow", "travel-agent"),
            ("follow", "editor"),
        }
        assert {(r["meeting"], r["role"]) for r in after["assignments"]} == expected
        assert len(after["assignments"]) == 4
        assert all(r["status"] == "open" for r in after["assignments"])
        assert chat(start)["state"] == "resume" and meetings() == after
        with browser_endpoint(cli, project, env) as restarted:
            exercise(restarted)
        assert meetings() == after
        journal = json.loads((Path(home) / ".alveo-workspaces-v1.json").read_bytes())
        assert len(journal) == 1 and not next(iter(journal.values())).get("drafts")
        assert not list(project.iterdir())
        print(
            json.dumps(
                dict(
                    package=version("alveo-cli"),
                    clients=2,
                    meetings=after["count"],
                    open=len(after["assignments"]),
                    stale_previews_blocked=2,
                    revision_increase=after["revision"] - before["revision"],
                    delivery_records=len(next(iter(journal.values())).get("drafts", {})),
                )
            )
        )


if __name__ == "__main__":
    run()
