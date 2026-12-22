# T009 · Keyboard console

The [local terminal](../../../docs/sidecar.md#use-the-keyboard-console)
invokes the authenticated Sidecar application in process, using the existing
bearer and selected registration. It requires the sidecar extra. It does not
open a listener, shell or Web frontend. Only an authenticated operator can
see the activity projection or decide an exact deferred request. Typed choices
reuse the independent reviewer, expiry, replay and digest checks in Reviews.

Four console tests passed within the [51-test focused run](../../009-learning/evidence/operation-listener.md).
Tests used the public CLI and a real disposable scheduler, SQLite store, token
files and the HTTP application. They compared task IDs, current edits,
approval and run state to canonical or HTTP results. They navigated paged
tasks and redacted events, approved as a second operator, resumed through
HTTP and denied a reader, the original author and a foreign project. The
activity view showed an accepted task, suppressed the private review string
and left unobserved cost unknown. It filtered a different feature. A changed
configuration stopped output. The initial command was missing. A further
test reproduced credential replacement within a keyboard session before
pinning the original token. The regression and the identity expiry check
now pass. No browser, remote credentials or running agents were used.

The view shows project-wide Skill candidate and stale queue metadata only.
Worker costs refer to the current recorded attempt. The view limits the
graph to 50 packages and 12 dependencies per package. Use the existing
review API to resume a plan. The terminal never runs an agent.

## Tested inputs

2026-12-12, macOS ARM64, Python 3.13.8, SQLite 3.54.1, uv 0.11.7,
pytest 9.2.0, Ruff 0.17.7 and mypy 2.4.1 on the working tree based on
`c701f804eca59e4d58c5ab3df12c2571ac9d81fc`.

| Path | SHA-256 |
|---|---|
| `src/alveo/ui/terminal.py` | `9a2c1929b040affb7539f0590de37f35145666be6bd3e90c008e1aee1481d56d` |
| `src/alveo/cli/sidecar.py` | `c756b74f09e380ff917a7d00d7614b3e13079ff8b4e5a14f051b93af120495b3` |
| `src/alveo/server/api.py` | `c5d742feb7c24329ebc5597da5936b185b65ae3ddae2fe08104840e0aba9de63` |
| `src/alveo/server/reviews.py` | `7ed2b058921b7c40420bc29ff69aaca57d03225dab64426cea8c80348be04f05` |
| `tests/integration/test_operator_activity.py` | `19e82ce0c95d37fb6b8d5625dc9818f9c892f0109ee68134ffaa7a6d2b3d5e72` |
| `tests/integration/sidecar/test_operator_ui.py` | `3d94b3ddcc3a4238ec35002815dd2d8aecfa7624c769cc1081a7d9b07140df00` |
| `specs/007-sidecar/spec.md` | `af5ec0c73d8c8e236aaf20d30f50766f1af53add947482bfdb15b794333b16c1` |
