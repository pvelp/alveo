# Runtime extension contract

On 2026-12-12, 20 extension checks and 31 existing runtime contract and CLI checks
passed locally. Run the [example and tests](../../../docs/runtime-adapters.md#add-a-runtime-adapter).
Python 3.13 on macOS also ran a copy of the outline example outside the checkout with
`python -I` from a new offline uv tool installation of the wheel. The Markdown heading
digest matched the expected result. The example uses markdown-it-py 4.3.0.

Checks cover the API version before probe, host-selected claims and profile drift,
cross-scope replies, event termination, usage bounds, collected identity, cleanup
after errors and independent concurrent invocations. Independent review reproduced
two regressions with concurrent checks sharing the same invocation ID and a collected
session differing from the stream. Regression tests failed before the fixes and
passed on independent retest. Worker assessment treats every fixture claim as
unverified. These checks cover an explicitly imported trusted Python adapter in a
development process. Live worker qualification remains separate.

| Reviewed input | SHA-256 |
| --- | --- |
| `src/alveo/providers/runtimes/generic.py` | `d16a65a8f5a4d8dfb7a439b3be8b01fad0ee86adefdbc4b6c4e6cd11a9e40cb1` |
| `src/alveo/providers/runtimes/_wire.py` | `5b344afaaaef9d3b7d73ac122e51bf6d49f87134363f6d72ddc8fa0a163935a0` |
| `src/alveo/domain/runtime.py` | `e6c57676e6b04d5fcc8c3640403307643ede1f35da402579bd039b3dd7d8570f` |
| `tests/contract/runtimes/test_extension.py` | `bc2cf4a6686b226c4df19f04729899d2b892464a98bdf4f877fc96bb62492628` |
| `examples/runtime-plugin/outline.py` | `10b90548debbcd02c241aeb25ae7711d5d7b162fddc52f84a4b8f497c4c330c0` |
| `specs/006-runtimes/spec.md` | `58180d6f13fd149300d8faa145c5040f7b757a1d7c2db6d51afd330aa5a7848c` |
