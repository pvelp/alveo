# T001 · Startup recovery

Local working tree based on `c701f80`, 2026-12-20. FR-017-001 and SC-017-001
cover the startup portion of US1. This check used macOS ARM64, Python 3.13.8,
uv 0.11.7, pytest 9.2.0, Ruff 0.17.7 and mypy 2.4.1.

Seven new cases first failed on missing recovery information, unusable Git,
private error text or an ambiguous cache diagnosis. Startup now distinguishes
local verification from a pinned download. Offline setup uses the existing
explicit null profile and requires its own current preview. An unavailable
recommended runner allows journal setup. An explicitly requested runner
still blocks. A changed image inventory invalidates approval, corrupt archives
remain untouched, and interrupted preparation allows a new offline preview
using the same journal. No project tests run during setup.

The shared uv cache was read-only. Both installed-package tests passed after
pointing UV_CACHE_DIR at a disposable copy of the prepopulated cache. Run
from the repository root with this cache and the existing virtual environment.

```sh
export SPECIFY_FEATURE_DIRECTORY=specs/017-core-readiness SPECIFY_FEATURE_NO_PERSIST=1
export UV_OFFLINE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
.specify/scripts/bash/check-prerequisites.sh --json --require-tasks --include-tasks
.venv/bin/pytest -q --tb=short tests/unit/test_start_environment.py tests/integration/test_start*.py
.venv/bin/ruff check src/alveo/bootstrap/start_environment.py tests/integration/test_start_recovery.py
.venv/bin/ruff format --check src/alveo/bootstrap/start_environment.py tests/integration/test_start_recovery.py
.venv/bin/mypy src/alveo/bootstrap/start_environment.py
```

88 tests passed. Formatting, lint and strict typing passed. The recovery
fixtures simulated Docker, image availability and transfer failures. No live
provider or host installation was exercised. T004 and 014/T004 retain their
separate end-to-end checks.

| Working tree input | SHA-256 |
|---|---|
| spec.md | `8e779eb16afbc7c0c3508c08eabd0f54b1c82f6a276a9c4ae9ed63d30403a30b` |
| src/alveo/bootstrap/start_environment.py | `ae232c84fedbe657c02c14e5ae1fd7a9095dc2c609f8712f8bcf12a57b7e2d76` |
| tests/integration/test_start_recovery.py | `90a9fbcb00b2e8db18f0369490352fbb992960dbea97b55b6279841f204bc894` |
