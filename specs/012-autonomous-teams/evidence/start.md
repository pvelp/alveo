# Chat entry and environment readiness

Local verification of [FR-012-002 and FR-012-003](../spec.md#first-use) on
2026-12-18, macOS 26.6.2 ARM64, Python 3.13.8, uv 0.11.7 and pytest 9.2.0.
The working checkout includes changes over
`c701f804eca59e4d58c5ab3df12c2571ac9d81fc`. This is focused evidence for
the startup files. Other features were under development concurrently.

## Contract

The installed Skill takes the owner's sentence and passes a structured
request on standard input. For example, in a disposable project run
`alveo start --chat` with `{"idea":"Build a technical blog."}`.
Use the original `--store` for a custom journal. Never interpolate a chat
message into a shell script. The operator can review the plan in conversation.

- A new project returns a preview. Approve only the exact reviewed
  request and digest, including all tool downloads, via the same command
  and `--approve-plan DIGEST`. Omit host IDs for local planning.
- A registered project returns `state=resume`, local status and the next
  decision. Pass `--feature` only with an explicitly selected existing
  feature. The new sentence remains in the host conversation. No assignment,
  owner decision or startup write is implied. A missing journal or repeated
  setup approval stops the operation.
- On first use the chat path inspects one supported profile automatically.
  Set `"profile":null` to skip this step. If implicit tool inspection
  fails, show the issue and offer a setup without test tools. Explicit
  tool requests still fail closed. Mixed and incomplete metadata require
  review. Ordinary structured and interactive startup retain their existing
  opt-in behavior.

## Verification

Three new CLI cases initially failed on the missing option. The installed
test failed on missing instructions in the wheel. The following selection
then passed **130 tests** in 31.05 seconds. Ruff 0.17.7 passed lint and
format checks for the five Python files below. Mypy 2.4.1 accepted all
three changed source modules.

```sh
export UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
ALVEO_TEST_CHAT_DOCKER=1 .venv/bin/python -m pytest -p no:cacheprovider -q --tb=short \
  tests/integration/test_start*.py tests/acceptance/test_start*.py \
  tests/contract/test_assignment_defaults.py tests/contract/test_stack_advice.py \
  tests/integration/test_connect.py tests/integration/test_chat_delegation.py
```

The tests cover the installed English guide, a Russian goal and return,
owner document preservation, Spec Kit ready tasks and exact-byte task
preservation, stale and replayed approval, unavailable Docker diagnostics,
explicit profile selection and mixed stacks. The pull test uses a controlled
boundary to exercise a missing image. The installed Balanced case used
local Git and Docker with synthetic host observations.

A separate offline smoke check built a wheel with
`scripts/build_distribution.sh` and installed it via uv into a fresh tool
directory using the build constraints and the same Python interpreter.
Wheel SHA-256 was
`bae6a6e176456c9d2ec0ac029c56505fbafc4c874fb74104ab0125f73be9ce63`.
The only project input was a temporary `pyproject.toml` with
`[project]` and `name="one"`. The goal `Build a filter` produced a
`unittest` preview with `pull=false` for the locally available Docker
image at SHA-256
`46bc0916a30aded96609f43290be9dd00e74ebc6e9a6cb70adc021205b17641a`.
The exact approval returned `ready` and `prepared=true`. With
`Continue`, the installed command returned `resume`, `changed=false`
and `task_sent=false`. No project dependencies, external downloads,
model calls or real project chats were involved. This test does not
establish automatic Skill selection by a specific host.

## Input hashes

```text
fd493fccb16b64a1d31b6e64e80bb7bd7a8095eae45eb9e9ac215a41c159c729  specs/012-autonomous-teams/spec.md
9bf3f35fda7f0dc9e8cca2bd29692c7649d12f0cd8211ed583c68cf89c4c4695  src/alveo/bootstrap/start.py
094a54b675b8ca652463bbcdc581c59cbf1585217b77fd1347c1e038bcaf1ac9  src/alveo/bootstrap/start_environment.py
4f32b0814f0118c83e149922808814bbc4cfe447e202472b57e515b053ef1e85  src/alveo/cli/start.py
440be54a7bdfa0c2112e4eb5c21a85937923f06e766e00764311b9890d0e1685  tests/integration/test_start_stack.py
8dcce54a276d7667ea800bd3c0e17f41762e66155b09b0b24d38199d0f9135a0  tests/acceptance/test_start_interactive_installed.py
1d57361e572a83d368acd504ac29746a3a2617e505366cb279bca690246cce64  src/alveo/catalog/skills/alveo/SKILL.md
```

## Follow-up after review

The preceding hashes and 130-test run describe the first implementation.
A second private directory with no team could produce a roster suggestion
on resume. A new regression initially failed on the missing warning.
With an empty staff record the response now asks the operator to verify
the original journal before connecting. Every resume reports
`startup_applied=false` and explicitly states that no startup choices
were applied. Both directories and the registration remained unchanged.

The focused rerun passed all 11 cases in 1.01 seconds with
`.venv/bin/python -m pytest -p no:cacheprovider -q --tb=short tests/integration/test_start_stack.py`.
Ruff lint and format passed on both changed files. Strict mypy passed
on the startup module. Updated input SHA-256 values follow.

```text
ff8eb7d72181165247e3b204207ddea19b47500b08e44c1187228dac5ff4933e  src/alveo/bootstrap/start.py
506c3579f1663585d4b817385d874c498d1590955237508eeb8a838e7081438a  tests/integration/test_start_stack.py
```
