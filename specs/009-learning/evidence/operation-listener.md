# T006 · Scoped end-of-Operation capture

The [observer](../../../docs/cli-guide.md#observe-operation-completion) uses
the ALVEO local coordinator with an owner-reviewed grant. Capture is automatic
for one matching, preselected native Operation signal during the bounded wait.
The digest of the expected receipt and final evidence must be known up front.
Reviewed gate imports remain available for both AI-DLC 2.12.0 and Collaborative
AI-DLC 2.5.1. Only the native end-of-Operation format is supported for this
listener. [Importer and upstream pins](native-operation-capture.md)

On 2026-12-12 the observer tests initially failed for a missing module and
CLI command. The focused run below passed 51 tests with no skips including
28 capture tests and four operator console checks. It exercised the actual
CLI, Git-free temporary Spec Kit workspaces, scheduler acceptance, separate
review, SQLite and real filesystem changes. The observer waited for the
approved audit file, retained one private receipt after arrival and replayed
the same receipt after restart. A missing or mismatched file remained waiting
without a record. Changed authority, a gate-only trigger and a different
digest could not activate the observer. Malformed pinned evidence produced
an invalid-import observation. Disabled learning did not open source files.
Neither outcome could publish a candidate or change a release verdict.

The upstream events here are synthetic fixtures based on the pinned sources.
No upstream agent, cloud or third-party learning store was run. No background
daemon or unsolicited collection was enabled. Review verified polling outside
the project lock, fresh authorization and idempotent storage. Follow-up tests
covered disabled consent and invalid pinned events directly through the listener.

```sh
.venv/bin/pytest -q --tb=short tests/integration/sidecar/test_operator_ui.py \
  tests/integration/test_operator_activity.py tests/integration/test_evolution_capture.py \
  tests/integration/test_experience.py
```

## Tested inputs

2026-12-12, macOS ARM64, Python 3.13.8, SQLite 3.54.1, uv 0.11.7,
pytest 9.2.0, Ruff 0.17.7 and mypy 2.4.1 on the working tree based on
`c701f804eca59e4d58c5ab3df12c2571ac9d81fc`.

| Path | SHA-256 |
|---|---|
| `src/alveo/orchestration/operation.py` | `5f3e5479498eab23823d9c572e34849969adff2d553408e21c2e3e27124f6202` |
| `src/alveo/learning/evolution.py` | `42c0a6a079ced78fc3fc4ae7739de2d0abc8d1a22fac04849e930a2f512079df` |
| `src/alveo/learning/imports.py` | `cec880489198e472de1eddb67607a86a6431a5e13bc09118a429d744d9af9135` |
| `src/alveo/cli/workflows.py` | `58e973cc2ddf774d3304086f5384308916259f134072fe5874f6845f6b9f943b` |
| `tests/integration/test_evolution_capture.py` | `40348f51367893bcb0a7c7964e75d2c6f89af766b4c1f46da4517841c8047195` |
| `tests/integration/test_experience.py` | `c34c582a07c6bf3cecf15a495f5de6fed6bc2dda63badab903ee7e1c0d7b201b` |
| `specs/009-learning/spec.md` | `62bea78d009c6a821df3d2ffe06579156416c6ac1cc8e96d9fd787d65a20dc5d` |
