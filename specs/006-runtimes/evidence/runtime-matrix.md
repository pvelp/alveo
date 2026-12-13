# Runtime profile reporting

On 2026-12-12 the contract and CLI suite passed 31 tests on the local macOS checkout.
The new CLI assertions initially failed because qualification and handoff fields were
absent. Reproduce the results with the commands in the [runtime guide](../../../docs/runtime-adapters.md).

The report covers the six provider/mode combinations, capability reasons, the format
versions exercised by native projection tests, historical observations and an empty
authenticated-version list. Three file handoff modes and the account-unavailable outcome
are reported separately. An independent reviewer exercised setup and doctor commands
for both providers. Their exit codes were 0 for the guide and draft, 2 for required execution.

A fresh wheel installed with `uv tool install` in an isolated offline store returned the
six provider profiles and three handoff modes outside the source checkout. The release
evidence for live provider execution and operator-mediated Work delivery remains with
T006, T008 and T014. [Historical source and license observations](../../../docs/project/integrations.md)

## Reviewed inputs

| File | SHA-256 |
| --- | --- |
| `src/alveo/providers/runtimes/profiles.py` | `18aa6532c480dba75e9a941f0333fdec93c9f6c5037caea72172157d2fe61897` |
| `src/alveo/cli/runtimes.py` | `13c1ac99d28f75bb7ab4d95ea13a5b1081663823da9bec6c6980c4181fb8c989` |
| `tests/contract/runtimes/test_evidence_matrix.py` | `39846fe17af554e8a428e81691e7b279f1ba0ab55ee6123d9d304383e249d438` |
| `specs/006-runtimes/spec.md` | `58180d6f13fd149300d8faa145c5040f7b757a1d7c2db6d51afd330aa5a7848c` |
