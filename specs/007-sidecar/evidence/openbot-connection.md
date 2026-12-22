# OpenBot observer and Compose verification

Recorded on 2026-12-12 against the [feature specification](../spec.md) and
[implementation plan](../plan.md). The source base was
`c701f804eca59e4d58c5ab3df12c2571ac9d81fc` with the local input hashes below.
The host ran macOS ARM64, Python 3.13.8, SQLite 3.54.1, pytest 9.2.0,
ag-ui-protocol 1.0.0, FastAPI 0.167.0 and Uvicorn 0.56.0.

## Results

| Scope | Observation |
|---|---|
| T006 · FR-007-004, 007, 008 | Passed 12 connection cases. A temporary loopback HTTP fixture exercised the pinned upstream v2 response shapes and exact request paths. The CLI checked a permanent UI registration. The real application reloaded a reviewed thread mapping and read a deferred request, confirmed decision and planned run from the project journal. Unsafe hosts, mixed or changed DNS results, redirects, stale version, API authentication failure, incomplete or changed grants, destructive tools, unauthorized scope and internal-worker bindings were denied. Untrusted tools and chat text yielded no tool calls or decision. |
| T007 · FR-007-006–009 | Passed 4 Compose cases. Docker Compose v2.40.0 resolved the loopback binding. Docker Engine 28.5.1 built and started a disposable Linux ARM64 sidecar with managed Python 3.13.18, uv 0.13.14 and the locked sidecar extra. The host reached the published health endpoint. The in-container client verified authenticated HTTP plan creation and AG-UI SSE events without OpenBot or Intelligence. The test removed the stack, network and local image. |
| T008 · FR-007-007–009 | **Skipped and unverified.** No approved live campaign profile, credential references, registered compatible tenant or licensed Intelligence evidence was supplied. No vendor registration, conversation, gateway action or decision was made. This does not qualify support for a real deployment. |

The combined invocation below passed **62 tests** and skipped only the live
deployment check. The separate pinned fintech replay verified all 18 original
files. Ruff 0.17.7 passed lint and format checks on 23 Python files, mypy 2.4.1
passed on 11 source files and the generated OpenAPI matched the tracked schema.

The first Compose trial used a network restricted to Docker-internal traffic.
Health passed in the container but the host port refused connections. The
verified example uses a dedicated bridge and a port bound to `127.0.0.1`.
The demo has no host mounts or vendor credentials. This bridge does not
enforce outbound filtering. An intermediate AG-UI change required HTTP path
metadata for the in-process console. Explicit transport selection restored
the three failing keyboard tests before the combined run.

## Reproduce

Use the locked development environment with the optional sidecar and MCP
dependencies. Authorize local Docker image and dependency downloads before
running the Compose test. Use an unoccupied local port 8065. Set
`OPENBOT_SOURCE` to the canonical physical path of the pinned upstream source.

```sh
export PATH="$PWD/.venv/bin:$PATH"
ALVEO_COMPOSE_TEST=1 pytest -q tests/integration/sidecar tests/contract/sidecar tests/live/sidecar -rs --tb=short
python scripts/export_sidecar_schema.py --check
python tests/contract/sidecar/openbot_fintech.py "$OPENBOT_SOURCE"
ruff check src/alveo/{server,cli/openbot.py,providers/runtimes/openbot.py} tests/{integration/sidecar,contract/sidecar,live/sidecar} examples/openbot
ruff format --check src/alveo/{server,cli/openbot.py,providers/runtimes/openbot.py} tests/{integration/sidecar,contract/sidecar,live/sidecar} examples/openbot
mypy src/alveo/server src/alveo/cli/openbot.py src/alveo/providers/runtimes/openbot.py
```

[Provisioning and opt-in live proof](../../../docs/openbot-integration.md#qualify-a-provisioned-deployment)
requires independent human setup and review. The live procedure checks
authenticated registration readback, grant policy, two real conversation
histories against the matching decision chains and read-only event replay.
The licensed operator retains responsibility for setup, approval, restart
evidence and the independent review required by feature 011.

## Input fingerprints

The CopilotKit/OpenBot source was `v1.2.16`, commit
`c1c2776f1f919b26354aa0c8d7794d012fb945b0`. The app uses MIT terms.
Intelligence has its own license.

| Input | SHA-256 |
|---|---|
| Upstream `api/openapi.yaml` | `506dab08c9623a93d6eec939fb3c3fae8933740aaf16f1ee1b9346db10786f3c` |
| Upstream `docs/coworkers.md` | `3c204b9e9ecacdce87c82667df0203258a52aaadfa7a7115c74daef55405bd4f` |
| Upstream `docs/configuration.md` | `31fcf50e6e0567a54dfda7565748d860a1b3cb7e3bd54368778d18020339085d` |
| `uv.lock` | `04e1d0d76c21f75cdb89ce1ad5bad53cdc4e38c2fffc3232d19a76673c32b269` |
| `specs/007-sidecar/spec.md` | `af5ec0c73d8c8e236aaf20d30f50766f1af53add947482bfdb15b794333b16c1` |
| `specs/007-sidecar/plan.md` | `595c35ea1c2fceea503c6807141ad6781ecfee450bfba5acfb3d89948aa5425a` |
| `docs/openbot-integration.md` | `b985fd6f771ae9f519dc5bc63c951e25bdedc6b047c63e368ee6094149598342` |
| `src/alveo/cli/openbot.py` | `9618fbdcbe7516619547d50d2bf1fd94107a4c608a4eb4830aadbf9fa347060f` |
| `src/alveo/providers/runtimes/openbot.py` | `bbb48bf88ec1f17e28a48e87dcfedde7cc04505c25d7ed75447ac6b340bce598` |
| `src/alveo/server/api.py` | `3f8d94aa2643f3f9b902a2bc6675ea2e9c3f2cdc5b7d2b2703cb51ed0b11564b` |
| `src/alveo/server/auth.py` | `601c25148d3ab183c5117949129059ed8b7edf95afc4a1a2aefb9373457b6a47` |
| `src/alveo/server/reviews.py` | `4adb30013c9dffce27ff8cafcc2729ea673e0199efb1e2190804cee4a1259ee6` |
| `src/alveo/server/ag_ui.py` | `8690b30fb1202baddcf725851cc20d8a2822521ecf59877567062aa565f7aba2` |
| `tests/integration/sidecar/test_openbot_connection.py` | `29558e40e6d5d466eae583222ad7a31b4a68a98f06a67899200054747cf93a12` |
| `tests/integration/sidecar/test_compose.py` | `e8b134bd13ec4606d777f3b45c553716a2e5c01b88042b2df434ad59e680969a` |
| `tests/live/sidecar/test_openbot.py` | `ff5a79c9308b973e97a7bf21b1bf7b2a523d06382d71e6215ce07a7cdfdc2cd8` |
| `examples/openbot/compose.yaml` | `b01bf1fed4f3acb61fccafab6d84cdb10da8aab2d8c6e87955e56161e1533ba3` |
| `examples/openbot/Dockerfile` | `2ba03c423251efb436d97394ea4479a000439bda6eb52c291c2b4910998e6d3f` |
| `examples/openbot/Dockerfile.dockerignore` | `490f71e8cabbef643c8b8e9746d11c8cbb657bd06e6ab23ca6b98182d7576f73` |
| `examples/openbot/demo.py` | `0ba3545d8cbd4872ab470bca09ed18785dbac53fb2469d0abac6677d881db7b4` |

## Follow-up verification

Seven deterministic review cases cover reading the approved configuration
bytes once, rejecting ambiguous inputs, and checking the recorded decision
against the queue entry. An earlier enqueue or another actor's enqueue
cannot prove the approved review. A rejected request must remain unqueued.
The signed OpenBot observation and direct licensed deployment readback
remain separate checks. Neither has a live result.
