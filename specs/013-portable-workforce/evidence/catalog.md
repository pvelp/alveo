# T009 · Portable team catalog

FR-013-009 / SC-013-009. Run `alveo registry catalog --json` to discover
packaged IDs, then `alveo registry catalog --team content-production --json`.
Only the `team` object belongs in the destination setup manifest. The
compiled workflow describes the template. The destination keeps its own
project lifecycle, configuration and approval policy.

On Darwin arm64 with Python 3.13.8 and pytest 9.2.0, three tests first
failed on the missing option. The additional Skill fixture first failed on
the missing grant report. After implementation, 62 tests passed.

```sh
export PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 UV_OFFLINE=1
.venv/bin/python -m pytest -p no:cacheprovider -q \
  tests/integration/test_portable_team_catalog.py tests/integration/test_registry_commands.py \
  tests/integration/test_setup_parity.py tests/contract/test_registry_foundation.py
```

All six catalog IDs resolved to their declared workflows in a CLI smoke
check. Fresh software and standalone dry runs matched the selected team and
role digests, granted nothing and created no project files. Inspection excluded
the source history marker, synthetic credential and temporary path. An unknown
ID failed without returning a selection. Built-in roles currently declare
no Skills. A synthetic role verified preservation of a pinned Skill and a
capability prerequisite. This covers local inspection and setup preview only.
No installation, external runtime or release qualification was exercised.

Ruff 0.17.7 check and format check and mypy 2.4.1 passed on the first three
files below. SHA-256 inputs for this local run follow.

```text
e66b421d362a7162a61b8c59a5f0c0b10565578b7168c0f92f8cba63b795cb56  src/alveo/registry/catalog.py
c1ec9a7cab75d2fe478dcdb555864af328e9234e28e39baf5f80f915de0ae8b9  src/alveo/cli/registry.py
44ad714ba0bcc77a6f90c20e31fc249f0ddf5c9620967e03689650ccfd72026f  tests/integration/test_portable_team_catalog.py
9946db20b2d5b0f70317de09fdd48b625f794d8f91c97d774b5c2bf33e286d5f  specs/013-portable-workforce/spec.md
b0118dd6a2e6e5b9a4adbbbf04f8e84212a51662ca15a893c48714f0b10a8a9f  src/alveo/bootstrap/team.py
b59a45427be9a1f18449c79fed9eace38cd2c86c69f38bd2457a224c97b65511  src/alveo/catalog/agents/core.json
d58efe142538ad965e5f5de33db0a53777ba34ab0e3e01c46e5f7867f82641f1  src/alveo/catalog/teams/core.json
194a4beff76825ccc20cdcafd404fc2aca399f32d94f373e7c1ea531c7c349d2  src/alveo/catalog/workflows/documentation.json
2ee277fd61e25a7f929eca7b698a780dab9593f96b93e0a4ca1d88b657b13a35  src/alveo/catalog/workflows/direct.json
```
