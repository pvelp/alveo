"""Run one private UI selection through a real foreground CLI process."""

import json
import os
import selectors
import subprocess
import sys
from pathlib import Path

import pytest
from test_office_assignments import COORD, DEV, FEATURE, assign, call, setup


def receive(proc):
    with selectors.DefaultSelector() as selector:
        selector.register(proc.stdout, selectors.EVENT_READ)
        assert selector.select(timeout=15), "No host event"
    line = proc.stdout.readline()
    assert line, proc.stderr.read()
    return json.loads(line)


@pytest.mark.parametrize(
    "event", ["confirm", "expired", "foreign", "tamper", "impersonate", "cancel"]
)
def test_one_request_via_cli(tmp_path, event):
    exercise_request(tmp_path, event, [sys.executable, "-I", "-m", "alveo"])


def test_installed_controls(tmp_path, wheel_cli):
    exercise_request(tmp_path, "confirm", [wheel_cli])


def exercise_request(tmp_path, event, command):
    p = setup(tmp_path)
    before = call(p)
    with subprocess.Popen(
        [
            *command,
            "team",
            "controls",
            "--root",
            str(p[0]),
            "--store",
            str(p[1]),
            "--feature",
            FEATURE,
        ],
        cwd=tmp_path,
        text=True,
        start_new_session=True,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    ) as proc:
        try:

            def send(body):
                proc.stdin.write(json.dumps(body) + "\n")
                proc.stdin.flush()

            info = receive(proc)
            folder = Path(info["office"]).parent
            assert folder.stat().st_mode & 0o077 == 0
            assert "createWritable" in Path(info["office"]).read_text()
            feed = json.loads((folder / "live.office.json").read_text())
            slot = folder / "request.json"
            initial = slot.read_text()
            request = {
                "session": feed["session"],
                "selection": {"action": "assign", **feed["queue"][0]},
            }
            if event == "foreign":
                request["session"] = "x"
            if event == "impersonate":
                request["selection"]["approve"] = "a" * 64
            assert COORD not in initial and DEV not in initial
            if event == "confirm" and os.environ.get("ALVEO_OFFICE_PLAYWRIGHT") == "1":
                subprocess.run(
                    ["node", Path(__file__).parents[1] / "acceptance/office_controls.cjs", folder],
                    check=True,
                    timeout=25,
                )
            elif event == "tamper":
                slot.rename(folder / "old")
                slot.symlink_to(folder / "old")
            else:
                slot.write_text(json.dumps(request))
            if event == "expired":
                os.utime(slot, (0, 0))
            if event in ("confirm", "cancel"):
                selected = receive(proc)
                assert selected["state"] == "selected" and selected["role"] == "backend"
                metadata = {
                    "coordinator": COORD,
                    "threads": [dict(row, archived=False) for row in assign(p)["threads"]],
                }
                send(metadata)
                preview = receive(proc)
                assert preview["state"] == "preview" and call(p) == before
                send({**metadata, "approve": preview["digest"] if event == "confirm" else "0" * 64})
            if event == "confirm":
                receipt = receive(proc)
                assert receipt["state"] == "reserved" and receipt["calls"] == preview["calls"]
                assert proc.wait(timeout=10) == 0
                assert len(call(p)["pending"]) == 1
            else:
                assert proc.wait(timeout=10) == 2
                assert call(p) == before
        finally:
            if proc.poll() is None:
                proc.kill()
