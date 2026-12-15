"""Offline app-server discovery of a locked Skill on a disposable Darwin host."""

import hashlib
import json
import os
import selectors
import subprocess
import sys
import sysconfig
import time
from pathlib import Path

BINARY = "6cfdeff82cf52e5495ccb87d4a319c212f8e1f547c80eb085fba5845598a28b8"
NAME = "verification-before-completion"


def _request(process, message):
    process.stdin.write(json.dumps(message).encode() + b"\n")
    process.stdin.flush()
    if "id" not in message:
        return
    deadline = time.monotonic() + 15
    with selectors.DefaultSelector() as selector:
        selector.register(process.stdout, selectors.EVENT_READ)
        pending = b""
        while time.monotonic() < deadline and selector.select(max(0, deadline - time.monotonic())):
            block = os.read(process.stdout.fileno(), 65536)
            if not block or len(pending) > 1024 * 1024:
                break
            *lines, pending = (pending + block).split(b"\n")
            for line in lines:
                row = json.loads(line)
                if row.get("id") == message["id"]:
                    assert "result" in row, "The pinned app server rejected a discovery request."
                    return row["result"]
    raise AssertionError("Native Skill discovery did not return a bounded reply.")


def probe(base: Path, binary: Path):
    if not __debug__:
        raise RuntimeError("Probe requires enabled assertions.")
    import alveo
    from alveo.bootstrap.project import apply_plan, compile_plan
    from alveo.config import BootstrapManifest
    from alveo.registry.lifecycle import BundleInputs, RegistryLifecycle, RegistryLifecycleError
    from alveo.registry.superpowers import superpowers_bundle

    assert sys.flags.isolated
    package = Path(sysconfig.get_path("purelib")) / "alveo"
    assert Path(alveo.__file__).resolve().parent == package
    if (
        not binary.is_absolute()
        or binary.resolve(strict=True) != binary
        or not binary.is_file()
        or hashlib.sha256(binary.read_bytes()).hexdigest() != BINARY
    ):
        raise ValueError("Select the reviewed native Codex executable.")
    project, other, store, home = (base / name for name in ("selected", "other", "store", "home"))
    for directory in (project, other, store, home):
        directory.mkdir(mode=0o700)
    (home / ".codex").mkdir(mode=0o700)
    for root in (project, other):
        (root / ".git").mkdir()
    config = BootstrapManifest.model_validate(
        {"schema_version": 1, "project": {"id": "proof", "kind": "standalone", "roots": ["."]}}
    )
    setup = compile_plan(config, project)
    apply_plan(setup, str(setup.to_dict()["digest"]))
    registry = RegistryLifecycle(project, store)
    archive, lock = superpowers_bundle(NAME)
    inputs = BundleInputs(store / "source.tar", store / "lock.json", store / "trust.json")
    inputs.archive.write_bytes(archive)
    inputs.lock.write_bytes(lock)
    digest = hashlib.sha256(lock).hexdigest()
    inputs.trust.write_text(
        json.dumps({"schema_version": 1, "lock_sha256": digest, "allow_unsigned_local": True})
    )
    skill = project / ".agents" / "skills" / NAME / "SKILL.md"
    profile = """
(version 1)
(allow default)
(deny network*)
(deny file-read-data file-write* (subpath "/Users") (subpath "/Volumes")
     (subpath (param "PRIVATE")))
"""
    cmd = ["/usr/bin/sandbox-exec", "-D", f"PRIVATE={store}", "-p", profile, str(binary)]
    env = {
        "HOME": str(home),
        "CODEX_HOME": str(home / ".codex"),
        "PATH": "/usr/bin:/bin",
        "TMPDIR": str(base),
        "LANG": "en_US.UTF-8",
    }
    version = subprocess.check_output([*cmd, "--version"], env=env, cwd=base, timeout=10)
    if version.strip() != b"codex-cli 0.175.0":
        raise ValueError("The pinned version is required.")
    with subprocess.Popen(
        [*cmd, "app-server", "--listen", "stdio://"],
        cwd=base,
        env=env,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    ) as process:
        try:
            init = _request(
                process,
                {
                    "id": 0,
                    "method": "initialize",
                    "params": {"clientInfo": {"name": "alveo_probe", "version": "1.0.0"}},
                },
            )
            assert "0.175.0" in init["userAgent"]
            _request(process, {"method": "initialized"})

            def inventory(number):
                roots = [str(project), str(other)]
                result = _request(
                    process,
                    {
                        "id": number,
                        "method": "skills/list",
                        "params": {"cwds": roots, "forceReload": True},
                    },
                )
                rows = {item["cwd"]: item for item in result["data"]}
                assert len(result["data"]) == 2 and rows.keys() == set(roots)
                found = []
                for root in roots:
                    assert not rows[root]["errors"]
                    matches = [it for it in rows[root]["skills"] if it["name"] == NAME]
                    if matches:
                        assert len(matches) == 1
                        assert matches[0]["enabled"] and matches[0]["scope"] == "repo"
                        assert Path(matches[0]["path"]) == skill
                    found.append(bool(matches))
                return found

            visible = [inventory(1)]
            plan = registry.plan_install(inputs)
            registry.apply(plan, plan.digest, inputs=inputs)
            binding = registry.run_binding()
            (pin,) = binding.skills
            data = registry._skill_bytes(binding.generation, pin.identity, None)
            assert hashlib.sha256(data).hexdigest() == pin.sha256

            def stale_refused():
                try:
                    registry._skill_bytes(binding.generation, pin.identity, None)
                except RegistryLifecycleError:
                    return True
                return False

            skill.parent.mkdir(parents=True)
            with skill.open("xb") as target:
                target.write(data)
            visible.append(inventory(2))
            remove = registry.plan_remove("skill", pin.identity)
            registry.apply(remove, remove.digest)
            assert registry.run_binding().skills == ()
            assert skill.read_bytes() == data
            skill.unlink()
            visible.append(inventory(3))
            stale = stale_refused()

            # The same bytes must require a fresh generation even after a rollback.
            rollback = registry.plan_rollback(binding.generation.revision)
            registry.apply(rollback, rollback.digest)
            restored = registry.run_binding()
            assert restored.skills == binding.skills and restored.generation != binding.generation
            assert registry._skill_bytes(restored.generation, pin.identity, None) == data
            visible.append(inventory(4))
            return {
                "version": version.decode().strip(),
                "skill": pin.sha256,
                "lock": digest,
                "visible": visible,
                "stale_refused": stale,
                "stale_after_rollback": stale_refused(),
                "model_invoked": False,
            }
        finally:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)


if __name__ == "__main__":
    print(json.dumps(probe(Path.cwd(), Path(sys.argv[1]))))
