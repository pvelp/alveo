"""Rehearse the local Core slot switch and measure the shared startup path."""

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from importlib.metadata import distributions
from pathlib import Path
from statistics import median
from time import perf_counter_ns
from uuid import UUID

ALPHA4 = "32893ab6e187f97a627ed7e77465dce1e9c6b2c6a325302a6f9f65ed2f066850"


BETA1 = "c20853199bf4000fc0a2e08ff41745a17cb4ce68824e442264a0d67be295af78"
BASES = {ALPHA4: "0.1.0a4", BETA1: "0.1.0b1"}


def digest(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()


def snapshot(root):
    return {f.relative_to(root): digest(f) for f in root.rglob("*") if f.is_file()}


def invoke(cli, cwd, *args, body=None):
    result = subprocess.run(
        [cli, *args],
        cwd=cwd,
        env={
            "HOME": str(cwd.parent),
            "PATH": os.defpath,
            "UV_OFFLINE": "1",
            "GIT_CONFIG_NOSYSTEM": "1",
            "PYTHONDONTWRITEBYTECODE": "1",
        },
        input=json.dumps(body) if body else "",
        capture_output=True,
        text=True,
        timeout=120,
    )
    if result.returncode:
        raise RuntimeError(f"{args[0]} failed: {result.stderr[:300]}")
    return json.loads(result.stdout)


def startup(cli, directory, existing):
    site = directory / "site"
    site.mkdir(parents=True)
    if existing:
        (site / "index.html").write_text("<h1>Portfolio</h1>")
        (site / "brief.md").write_text("A personal site.")
    before = snapshot(site)
    goal = {"idea": "Build a portfolio with a technical blog."}
    start = perf_counter_ns()
    draft = invoke(cli, site, "start", body=goal)
    preview = perf_counter_ns()
    assert draft["state"] == "preview" and draft["next_action"] and draft["mode"] == "balanced"
    assert not draft["task_sent"] and snapshot(site) == before
    result = invoke(cli, site, "start", "--approve-plan", draft["digest"], body=goal)
    ready = perf_counter_ns()
    assert result["state"] == "ready" and not result["task_sent"]
    assert (site / ".alveo/project.json").is_file()
    assert before.items() <= snapshot(site).items()
    return {"preview_ms": (preview - start) / 1e6, "ready_ms": (ready - start) / 1e6}


def dependencies(slot):
    (folder,) = (slot / "tools/alveo-cli/lib").glob("python*/site-packages")
    return {
        dist.metadata["Name"]: dist.version
        for dist in distributions(path=[str(folder)])
        if dist.metadata["Name"] != "alveo-cli"
    }


def prepare_team(cli, directory):
    """Use deterministic synthetic chat receipts with no connected client."""
    project, coordinator, turn, developer, reviewer = [str(UUID(int=i)) for i in range(1, 6)]
    host = {"projectId": project, "coordinator": coordinator}
    people = {"frontend": developer, "quality-reviewer": reviewer}
    directory.mkdir()
    goal = {
        "focus": "web",
        "roles": list(people),
        "host": host,
        "draft": {
            "goal": "Portfolio",
            "brief": "Show a project.",
            "architecture": "Static site.",
            "first": "Add the project title.",
            "tasks": [],
        },
    }
    plan = invoke(cli, directory, "start", body=goal)
    result = invoke(cli, directory, "start", "--approve-plan", plan["digest"], body=goal)
    assert not result["task_sent"]
    for op in result["roster"]["calls"]:
        thread = dict(
            id=people[op["role"]],
            projectId=project,
            hostId="local",
            cwd=str(directory),
            turn=turn,
            status="idle",
        )
        response = invoke(
            cli,
            directory,
            "team",
            "chat",
            body=dict(
                action="observe",
                coordinator=coordinator,
                thread=thread,
                token=op["token"],
                reply=op["token"] + "\nReady",
                turnStatus="completed",
            ),
        )
        assert response["state"] == "ready"
    status = invoke(cli, directory, "team", "chat", "--status")
    assert status["members"] == people and not status["pending"]
    return status


def check_modes(cli, base):
    modes = {}
    for name, work in (
        ("individual", dict(idea="Curate an exhibition", domain="custom", size=1)),
        (
            "company",
            dict(
                action="company",
                idea="Wedding Hub",
                teams=["product", "marketing", "sales", "social", "video"],
            ),
        ),
    ):
        root = base / name
        root.mkdir()

        def start(*args, root=root, work=work):
            return invoke(cli, root, "start", "--chat", *args, body={"work": work})

        plan = start()
        assert plan["state"] == "preview" and not list(root.iterdir())
        start("--approve-plan", plan["digest"])
        result = start()
        assert result["state"] == "resume" and not result["changed"]
        if name == "individual":
            assert len(result["workspace"]["employees"]) == 1
        else:
            report = invoke(
                cli,
                root,
                "start",
                "--chat",
                body={"work": dict(action="company-view", room="business")},
            )
            assert {t["project"] for t in report["director"]["teams"]} == set(work["teams"])
            assert not report["reports"]["events"]
        modes[name] = "resumed"
    return modes


def exercise(base, released, checkout, expected, repetitions):
    original = digest(released)
    baseline = BASES[original]
    assert digest(checkout) == expected
    constraints = checkout.parent / "constraints.txt"
    assert digest(constraints) == (
        "daa6d7f39cc51b2534a1c50a032360fd10292cc794e942283b20ad2bf1a0505c"
    )
    old, new = base / "old", base / "new"
    old.mkdir(mode=0o700)
    uv = Path(shutil.which("uv")).resolve(strict=True)
    cache = subprocess.check_output([uv, "cache", "dir"], text=True).strip()
    subprocess.run(
        [
            uv,
            "--offline",
            "--no-config",
            "tool",
            "install",
            "--no-python-downloads",
            "--python",
            sys.executable,
            "--no-build",
            "--link-mode",
            "copy",
            "--compile-bytecode",
            "--constraints",
            constraints.resolve().as_uri(),
            released,
        ],
        cwd=base,
        check=True,
        timeout=120,
        env={
            "HOME": str(old),
            "PATH": os.defpath,
            "UV_CACHE_DIR": cache,
            "UV_TOOL_BIN_DIR": str(old / "bin"),
            "UV_TOOL_DIR": str(old / "tools"),
        },
    )
    cli = old / "bin/alveo"
    previous = cli.resolve(strict=True)
    assert invoke(cli, base, "doctor", "--json")["alveo"] == baseline
    workspace = base / "registered"
    startup(cli, workspace, True)
    site = workspace / "site"
    team = workspace / "team"
    status = prepare_team(cli, team) if original == BETA1 else None
    saved = snapshot(workspace)
    args = [
        "update",
        new,
        "--installation",
        old,
        "--wheel",
        checkout,
        "--sha256",
        expected,
        "--uv",
        uv,
        "--cache-dir",
        cache,
    ]
    plan = invoke(cli, base, *args)
    assert plan["wheel"]["sha256"] == expected
    assert not new.exists() and cli.resolve() == previous
    switched = invoke(cli, base, *args, "--approve-plan", plan["digest"])
    assert switched["changed"] and cli.resolve().is_relative_to(new)
    version = invoke(cli, base, "doctor", "--json")["alveo"]
    assert version == plan["wheel"]["version"]
    returned = invoke(cli, site, "start", "--chat", body={"idea": "Continue"})
    assert returned["state"] == "resume" and not returned["changed"] and not returned["task_sent"]
    if status:
        assert invoke(cli, team, "team", "chat", "--status") == status
    assert snapshot(workspace) == saved
    modes = check_modes(cli, base) if status else {}
    undo = switched["rollback_preview"][1:]
    preview = invoke(cli, base, *undo)
    assert preview["operation"] == "rollback"
    assert invoke(cli, base, *undo, "--approve-plan", preview["digest"])["changed"]
    assert cli.resolve() == previous
    assert invoke(cli, base, "doctor", "--json")["alveo"] == baseline
    if status:
        assert invoke(cli, team, "team", "chat", "--status") == status
    assert snapshot(workspace) == saved
    # The switch archives the previous tool. Compare both independent
    # launchers only once rollback has restored it at its original path.
    checkout_cli = new / "bin/alveo"
    assert invoke(checkout_cli, base, "doctor", "--json")["alveo"] == version
    packages = dependencies(old)
    assert packages and packages == dependencies(new)
    observations = []
    for existing in (False, True):
        for i in range(repetitions):
            pair = {}
            order = [("release", cli), ("checkout", checkout_cli)]
            if i % 2:
                order.reverse()
            for name, binary in order:
                directory = base / f"case-{existing}-{i}-{name}"
                pair[name] = startup(binary, directory, existing)
            observations.append({"existing": existing, "pair": i, **pair})
    assert digest(checkout) == expected and digest(released) == original
    return {
        "dependencies": packages,
        "release": original,
        "baseline": baseline,
        "team_preserved": bool(status),
        "modes": modes,
        "checkout": expected,
        "checkout_version": version,
        "restored": True,
        "observations": observations,
        "medians_ms": {
            kind: {
                name: {
                    metric: median(
                        o[name][metric] for o in observations if o["existing"] == existing
                    )
                    for metric in ("preview_ms", "ready_ms")
                }
                for name in ("release", "checkout")
            }
            for existing, kind in [(False, "empty"), (True, "existing")]
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("release", type=Path)
    parser.add_argument("checkout", type=Path)
    parser.add_argument("sha256")
    parser.add_argument("--pairs", type=int, choices=range(1, 21), default=6)
    args = parser.parse_args()
    if not __debug__:
        parser.error("Enable assertions.")
    if digest(args.release) not in BASES or digest(args.checkout) != args.sha256:
        parser.error("wheel digest mismatch")
    with tempfile.TemporaryDirectory() as temp:
        result = exercise(
            Path(temp).resolve(),
            args.release.resolve(),
            args.checkout.resolve(),
            args.sha256,
            args.pairs,
        )
        print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
