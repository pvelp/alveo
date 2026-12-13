# Superpowers profile and Spec Kit binding

On 2026-12-12 the registry adapter used the local checkout of
[obra/superpowers v7.0.2](https://github.com/obra/superpowers/tree/22f0b463e7a5e579904dd6211a520321035526f7).
The tag resolved to `22f0b463e7a5e579904dd6211a520321035526f7`. The built wheel matched
all 27 selected Git blobs byte for byte, including nine original Skill documents,
17 Markdown companions and the [MIT notice](../../../src/alveo/registry/superpowers_assets/LICENSE).
The [SHA-256 inventory](../../../src/alveo/registry/superpowers_assets/pins.json) is
itself pinned in the adapter. Scripts, hooks and host plugins are excluded.

The profile resolves required tools through the runtime admission checks. Unsupported
helpers are explicit. With an existing registered AI-DLC project, the optional task
binding points clarification to the selected specification and planning to its plan
and task list. The read-only preview exposes references and digests. The test verifies
that all project files remain unchanged, including a feature outside the default layout.

`superpowers_bundle(name)` builds deterministic local archive and lock bytes containing
the original notice and upstream coordinates. All nine bundles passed install planning
in a disposable project. A separate local trust fixture and reviewed digest exercised
installation, removal and rollback of `requesting-code-review` through RegistryLifecycle.
The compiler creates no trust policy or permission grant.

`require_practice_checks` consumes trusted coordinator observations for TDD, review
and verification. It checks the current project, task binding, phase, result digest,
actor role and policy layers, and rejects missing mandatory gates. Independent review
requires a reviewer distinct from the worker. These checks do not execute tests, approve
work or qualify a runtime. Live host activation and clean installation remain under T015.

## Reproduce

On macOS ARM64 with Python 3.13.8, SQLite 3.54.1 and pytest 9.2.0, all 41 checks
passed, including 11 profile and binding checks. Ruff 0.17.7 and mypy 2.4.1 passed
for the changed production modules. The wheel used uv 0.11.7.

```sh
.venv/bin/pytest -q tests/contracts/test_superpowers_profile.py \
  tests/integration/test_superpowers_speckit.py tests/integration/test_locked_skill_lifecycle.py \
  tests/integration/test_aidlc_spec_kit_authority.py
.venv/bin/alveo registry superpowers --profile codex-interactive
shasum -a 256 src/alveo/registry/superpowers.py src/alveo/registry/superpowers_assets/pins.json \
  src/alveo/cli/registry.py specs/004-registry/spec.md tests/contracts/test_superpowers_profile.py \
  tests/integration/test_superpowers_speckit.py | shasum -a 256
# 2475bbaf0a59fab9d4e171b58708358d3cb325def798b1a83e0736ec486c04be
```

With `SUPERPOWERS_CHECKOUT` pointing to an existing local upstream Git clone, compare
the wheel resources against the reviewed revision without fetching anything.

```sh
out=$(mktemp -d)
uv build --offline --wheel --out-dir "$out"
.venv/bin/python - "$out" "$SUPERPOWERS_CHECKOUT" <<'PY'
import hashlib, json, subprocess, sys, zipfile
from pathlib import Path

commit = "22f0b463e7a5e579904dd6211a520321035526f7"
prefix = "alveo/registry/superpowers_assets/"
with zipfile.ZipFile(next(Path(sys.argv[1]).glob("*.whl"))) as wheel:
    pins = json.loads(wheel.read(prefix + "pins.json"))
    assert len(pins) == 27
    for path, digest in pins.items():
        raw = subprocess.check_output(["git", "-C", sys.argv[2], "show", f"{commit}:{path}"])
        assert raw == wheel.read(prefix + path)
        assert hashlib.sha256(raw).hexdigest() == digest
PY
```
