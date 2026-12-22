# T005 local OpenBot tenant package verification

On 2026-12-12, [FR-007-006 and SC-007-002](../spec.md) were exercised on macOS
ARM64 with Python 3.13.8, uv 0.11.7, pytest 9.2.0, Ruff 0.17.7 and mypy 2.4.1.
This record covers the offline owner workflow in the [plan](../plan.md).
The source base was `c701f804eca59e4d58c5ab3df12c2571ac9d81fc` with these local inputs.

| File | SHA-256 |
|---|---|
| `specs/007-sidecar/spec.md` | `af5ec0c73d8c8e236aaf20d30f50766f1af53add947482bfdb15b794333b16c1` |
| `uv.lock` | `04e1d0d76c21f75cdb89ce1ad5bad53cdc4e38c2fffc3232d19a76673c32b269` |
| `src/alveo/providers/runtimes/openbot_package.py` | `56fb7fab00d7838012786880cea8e59eee0d27d39c0b2459ca0314f5b281931f` |
| `src/alveo/cli/openbot.py` | `e55da8898824371c2dc745b6a5a815eba3b8fb853e62747f0098cec9193afd2f` |
| `tests/contract/sidecar/test_openbot_package.py` | `5677122a2656fd7e5e89fe2c403b0ad99985d028ade201527f92e6f30db87f91` |
| `tests/contract/sidecar/openbot_fintech.py` | `61289835a4fd175e10dcba503833ccde33923f05b043f97bfdaef3ce62a743b1` |

## Reproduce from the locked development environment

Set `OPENBOT_SOURCE` to an absolute, physical checkout of CopilotKit/OpenBot
`v1.2.16`, commit `c1c2776f1f919b26354aa0c8d7794d012fb945b0`.
Use the [pinned upstream format](../../../docs/project/integrations.md#runtimes-openbot-and-interoperability).

```sh
export PATH="$PWD/.venv/bin:$PATH"
pytest -q tests/contract/sidecar/test_openbot_package.py
python tests/contract/sidecar/openbot_fintech.py "$OPENBOT_SOURCE"
mypy src/alveo/cli/openbot.py src/alveo/providers/runtimes/openbot_package.py
ruff check src/alveo/{cli/openbot,providers/runtimes/openbot_package}.py tests/contract/sidecar/{test_openbot_package,openbot_fintech}.py
ruff format --check src/alveo/{cli/openbot,providers/runtimes/openbot_package}.py tests/contract/sidecar/{test_openbot_package,openbot_fintech}.py
```

- **Deterministic contracts** passed 25 tests. Synthetic release fingerprints exercise
  mismatched distributions, cross-tenant inputs, duplicate declarations, unsafe YAML,
  unresolved references, linked files, ungranted Skills and stale approvals.
  A replaced directory, changed preimage or racing destination prevents replacement.
  Tests interrupted publication before and after the atomic rename, with and without
  the optional directory. Cleanup preserves an in-place owner edit to the staged file.
  A retry verifies an exact result without issuing an ownership receipt. Inverse
  planning checks both file bytes and a trusted creator receipt.
- **Pinned fixture** passed with real release fingerprints and the installed CLI.
  A disposable copy of `examples/fintech` went from six loaded files to seven.
  All 18 original files remained byte-identical. With no environment values,
  `picked-harness` and `risk-analyst` remained conditional. The default risk
  channel contained only `knowledge`. Reapplying retained the created inode.
- **Engineering checks** passed for the two implementation files and two test files.
  Strict typing covered the implementation.

These checks assume a cooperating local owner, a filesystem supporting atomic
no-replace rename and an offline package. Arbitrary external editors do not honor
the advisory lock. If the postimage changes, preserve it for owner reconciliation.
No deployment, remote registration, runtime grants, endpoint connectivity or
Intelligence license was verified. [T006–T008](../tasks.md) track those gates.
