# Headless and local inference verification

On 2026-12-12 the final focused suite passed **104 tests** on macOS ARM64,
CPython 3.13.8, SQLite 3.54.1 and pytest 9.2.0. The working tree includes
local changes on `c701f804eca59e4d58c5ab3df12c2571ac9d81fc`.
See [ADR-024](../../../docs/project/adr.md#adr-024--scoped-delivery-employee-activation-and-worker-dispatch),
[the operator contract](../../../docs/runtime-adapters.md#coordinator-integration)
and [process boundary evidence](process-boundary.md). This run used no
entitled accounts. It qualifies no vendor version, API helper, host isolation
profile or model. Authenticated checks remain separate in T006 and T008.

## T005 Codex

FR-006-001, FR-006-005 and FR-006-007. The selected interface is the
[0.175.0 exec CLI](https://github.com/openai/codex/blob/rust-v0.175.0/codex-rs/exec/src/cli.rs).
Pinned JSONL fixtures exercise split UTF-8, structured final messages,
terminal state and usage. Tests check the exact argv, stdin, private account
home, read-only sandbox, schema digest, Git-free working directory and
explicit UUID resume. The CLI has no interactive approval channel here.
The coordinator requires a separate effect grant. Unsupported capability,
session substitution, role and scope mismatch and stale grants are denied.
Tests for both providers share a parametrized reservation check in
`test_claude.py`. No SDK or App Server interface is selected.

## T007 Claude Code

FR-006-001, FR-006-006 and FR-006-007. The selected interface is
[Claude Code print](https://code.claude.com/docs/en/cli-reference) with
2.1.345 wire fixtures. Tests check fixed helper selection, API-only
entitlement, bare mode, empty built-in tools, strict MCP configuration,
permission mode, unexpected initial tools or MCP servers, unsupported
approvals and resume restrictions. Structured output is checked separately
from textual result and terminal status. Provisioning and entitlement
verification remain the qualified host's responsibility.

Both adapters ran through the real broker and SQLite effect journal against
disposable Python children. A child waited for the consumer to acknowledge
its start. The adapter refused early collection, returned a proposal on
exit zero and withheld it after exit seven. The first ten new contract
tests failed before implementation. Independent review then reproduced a
duplicate session and a progress record after a terminal event reaching
the consumer. Both regression tests failed before moving progress delivery
behind lifecycle validation and passed afterwards. The process suite covers
cancellation, descendants and final-result races. Provider-side cancellation
and session persistence have no authenticated evidence.

## T010 Local model

FR-006-003 and FR-006-008. Seventeen checks exercised the
[Chat Completions](https://platform.openai.com/docs/api-reference/chat/create)
contract using a disposable numeric loopback HTTP listener. The original
test import failed on the missing implementation. Requests exposed no
Authorization header. Explicit policy denial, changed input, scope, port,
missing required feature and stale or revoked measurements prevented contact.
An optional text-only model received no schema or tools. A two-request
exchange bound the sole tool to the approved context and summed token usage.
A withdrawn grant during the read stopped disclosure. Redirects, unsolicited
tool calls, malformed proposals, excessive response size and an invalid
context pin were rejected. The last case was added following independent
review. No inference quality, real server compatibility or external service
availability was measured.

## Reproduce

Run from the checkout root with the locked development dependencies and
local loopback tests enabled.

```sh
.venv/bin/pytest -q --tb=short tests/contract/runtimes/test_{codex,claude,local_model}.py \
  tests/security/test_broker_boundary.py tests/integration/runtimes/test_process_boundary.py \
  tests/contract/runtimes/test_profile_admission.py
```

The following SHA-256 values pin the reviewed inputs.

```text
58180d6f13fd149300d8faa145c5040f7b757a1d7c2db6d51afd330aa5a7848c  specs/006-runtimes/spec.md
77fdfa514aa61c236e3754051f6fc954eaa9bd8cf98e38352bd8982e3d891d46  specs/006-runtimes/plan.md
946714d6236b0255022d550d7ebf3284e08cad94aeb8667f6b3a42401ba59f8d  src/alveo/providers/runtimes/_wire.py
7156e1702807a824b034c2234aed8f28471a4317046791292d0200d4f1e5e05f  src/alveo/providers/runtimes/_proposal.py
f74070e26e6e7f0141fda906f336e3817700922740bd0b1e8738785692419274  src/alveo/providers/runtimes/headless.py
cc64147c1804126a0e61b7c2ff2289d60c035cd40104e4d7d187d6e8f03ee267  src/alveo/providers/runtimes/codex.py
179788523fbdef6bcbd13c9e875830eb473cd36860788ca3de1f85efb2159b06  src/alveo/providers/runtimes/claude.py
e57988c072437519e45ae003192c7ea525c445388a602249547f00e3582adb8c  src/alveo/providers/runtimes/local_model.py
8cf6fe727eb31d81fe1a173ab99d63ebdf84f5aac5d2ed0e976cddc157ad8695  src/alveo/providers/runtimes/process.py
23d482974e183173d64bcdf9e377c471c51917c1e6a3ecded8ae7f52172cf859  src/alveo/providers/runtimes/profiles.py
21bf075dee1be555a37264632a301ef9fcc590e137cbd97a9d09d3dd3bfcb2cb  src/alveo/security/broker.py
c34164e1c3114c3bec79bf6a14c96281e6d0e3cc7e328dcc905318d81876caff  src/alveo/security/isolation.py
670f6cb69ca5ed36de2068aa07e8b1dd0b2cffd28d9f721cf3fc8824810964f8  src/alveo/security/secrets.py
f707cc592a961015c94e9e0b926ad2eb08e66d77a3c9b6373e3af84f02fefc65  src/alveo/security/network.py
af3a4660cb48bdb8b98ff8ea639c62428dfc2477fe42ef4c82cfbc21c38b0180  tests/contract/runtimes/test_codex.py
4b9e819b1ed56b537099cee09abad4aaeaf4d882e6f074efe7aff52389e135e8  tests/contract/runtimes/test_claude.py
6d1a4e3a994c819a61f2b252aa03a8e7f52a73d32d2cf502881d3056e07fc7fa  tests/contract/runtimes/test_local_model.py
852bd6bc54c944712f3f5f2dc226ab51eae59bf5a1b05b4b54184b0c64d99ad5  tests/contract/runtimes/test_profile_admission.py
73ac333c023fd8b58521c3cb768a726e0736e3ab1734d3e0dc22199945ae2da9  tests/security/test_broker_boundary.py
49e86129569535f765c804d4d368109c7ed20e3a0d4c7286a7ec71b7cca0c696  tests/integration/runtimes/test_process_boundary.py
04e1d0d76c21f75cdb89ce1ad5bad53cdc4e38c2fffc3232d19a76673c32b269  uv.lock
```

## Integrated distribution check

The final local `sh scripts/check_distribution.sh "$empty_output_directory"`
run passed with uv 0.11.7 offline and a fresh project environment.
All **2,089 tests passed** in 148.28 seconds. Ruff 0.17.7 passed lint and
formatting, mypy 2.4.1 checked 186 source files, and the sidecar schema
matched. The package check installed the wheel and source distribution
separately through uv. Both reported `alveo 0.1.0.dev0` and passed the
SQLite WAL, definition authoring, project reference, scoped command,
standalone ledger and Workspace portability checks. All 256 product
source and resource files matched both distributions byte for byte.
Neither archive included Git metadata, the local brief or a .env file.
The editable team example and extended employee example in the
[CLI guide](../../../docs/cli-guide.md) also passed offline validation.
This local result does not cover the cross-platform or live release matrix.

```text
35ff7ea449967413b8a93231d164542ed4c05a513b7925fa0f1d8f0397174d8d  alveo_cli-0.1.0.dev0-py3-none-any.whl
971bec8ec9fcb2aafcf0ba42238f73d971a936c8796660037f2264027a9b1369  alveo_cli-0.1.0.dev0.tar.gz
a41032d0c66b45b480b2f397107090ceb8abe5257a639dd6b36ed443c4a5d552  sbom.cdx.json
```
