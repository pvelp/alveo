# Read-only channel verification

Local follow-up for T015, T018 and T019 on 2026-12-15.
See the [publishing procedure](../../../docs/releases/publishing.md).

The original workflow only confirmed the version after PyPI installation.
Two new checks failed before the additional GitHub verification and
installed-file comparison existed. The following selection then passed
14 cases, with a temporary uv tool store on macOS ARM64 and Python 3.13.8.

```sh
UV_OFFLINE=1 .venv/bin/python -m pytest -q \
  tests/acceptance/test_published_install.py tests/contract/test_core_publication.py
```

The acceptance test exercises the actual installed verification step from
publish.yml against a locally built wheel. It replaces a single office
resource in a disposable installation and verifies that the check rejects
it. The remaining checks validate workflow structure, job dependencies,
Bash syntax, owner binding and version boundaries. The publisher jobs
remain protected and confirmation needs read access only.

These checks do not prove hosted execution, a GitHub download, PyPI
visibility, trusted publisher registration, provenance or owner consent.
The source snapshot retains its development version. A fresh approved
release proposal and target-specific evidence remain required.
