# T007 · Model selection

FR-013-007 / SC-013-007 · Local fixture verification, 2026-12-19, macOS arm64,
CPython 3.13.8, pytest 9.2.0, Ruff 0.17.7 and mypy 2.4.1.

The compiled agent role identifies the task type. The advisor selects the first
model in the coordinator's verified preference order that has demonstrated that
role and all requested skills at their exact versions. An explicit complexity
preference takes priority. If that model is unavailable the advisor leaves the
choice unset. The work digest includes the selected model and evidence digest.

The coordinator supplies a current, independently verified model inventory
through the Python API. It owns provenance, expiry and revocation checks.
The advisor checks the receipt interval, host, pinned runtime profile, version,
binding and model-selection capability. An unsupported capability vetoes a
recommendation. Generic receipts, adapter claims and advisor input files cannot
supply model qualification. The packaged profiles have no live model receipt.
Advice grants no execution authority and keeps approval required.

The initial role and skill fixture returned two unset choices. A generic
receipt initially raised an attribute error. Both regression tests passed
after implementation, alongside expired evidence, changed settings, runtime
and profile mismatch, unavailable models, explicit preferences, evidence
replacement and a guarded check for process launches and fixture edits.

```sh
export PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 UV_OFFLINE=1
.venv/bin/python -m pytest -p no:cacheprovider -q tests/orchestration/test_advisor*.py
.venv/bin/ruff check src/alveo/orchestration/advisor.py tests/orchestration/test_advisor_models.py
.venv/bin/ruff format --check src/alveo/orchestration/advisor.py tests/orchestration/test_advisor_models.py
.venv/bin/mypy src/alveo/orchestration/advisor.py
```

All 59 advisor tests passed. Lint, formatting and type checks passed.
No provider call, configuration update, authenticated qualification or
release verification was performed.

| Input | SHA-256 |
| --- | --- |
| `specs/013-portable-workforce/spec.md` | `9946db20b2d5b0f70317de09fdd48b625f794d8f91c97d774b5c2bf33e286d5f` |
| `specs/013-portable-workforce/plan.md` | `8d6fcaef548d874e9d20db75360c35dcc7d470b25a68df22edc31a6bb21c04c2` |
| `src/alveo/orchestration/advisor.py` | `f04d33a7b18525cd155a10a7af77cf40ead5a85161a0146dc0bcba7a6dc126cf` |
| `src/alveo/security/isolation.py` | `c34164e1c3114c3bec79bf6a14c96281e6d0e3cc7e328dcc905318d81876caff` |
| `src/alveo/providers/runtimes/profiles.py` | `23d482974e183173d64bcdf9e377c471c51917c1e6a3ecded8ae7f52172cf859` |
| `tests/orchestration/test_advisor_models.py` | `13d07d19b12a90a82e0bde8ca61daf7d9cee723eca58051d2444ab0cbe2598f2` |
| `tests/orchestration/test_advisor_inputs.py` | `13f7e8e452a219c3d0b0e35c4f6f39854178a266e779775be738e9de54be0cd8` |
| `tests/orchestration/test_advisor_cli.py` | `82ab47426b0acd2382fdf8956a35fc7f847055d8b8e83be8a5641ea40707c5f8` |
