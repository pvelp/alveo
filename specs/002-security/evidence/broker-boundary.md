# T006 rooted operations

FR-002-006, TM-02, TM-03 and TM-05. On 2026-12-12 the focused run passed 196 checks
without skips in 6.01 seconds on macOS ARM64, Darwin 25.6.0, Python 3.13.8,
SQLite 3.54.1 and pytest 9.2.0. Ruff 0.17.7 passed lint and formatting for seven
files. Mypy 2.4.1 passed for four source files. The working tree was based on
`c701f804eca59e4d58c5ab3df12c2571ac9d81fc`. Independent review covered the broker,
profile admission and process lifecycle. See [runtime evidence](../../006-runtimes/evidence/process-boundary.md)
for the process results and limits of the synthetic worker evidence.

## What was observed

The first broker tests failed on the missing module. Additional failing cases exposed
control filenames, private HOME selection, shared parent permissions, an absent helper
control and binding drift after dispatch. The final tests used an owner-private root,
a separate SQLite journal, a synthetic project in tenant `tenant`, an executor named
`worker`, and separate owner and coordinator identities. The disposable scheduler
used its existing legacy fixture admission mode.

- An approved publication created `result.txt` with exactly the reviewed bytes and
  mode 0600. The durable receipt showed application. A second delivery could not
  overwrite the result. A changed payload, actor or live policy left no file.
- Traversal, rooted and ambiguous names, hidden controls, credential filenames, Git
  metadata, a nested bare repository, changed roots, linked targets, writable shared
  parents and parent substitution were refused. No sibling output appeared. The
  runtime also reads a bounded schema relative to the selected root and compares its
  digest to the approved plan.
- Failed authorization, missing verification, a changed invocation or input and a
  missing native helper control blocked the local program. Reopening the journal
  preserved the successful receipt or unresolved outcome and prevented redispatch.
  The synthetic input marker was absent from the stored events.

The broker publishes new files only. It delegates the final no-replace operation,
approval and lease fence to the existing effect journal. The coordinator must supply
dedicated private roots, stable ancestry, trusted executable and verifier selection,
and live authority independent of worker data. Path filters alone cannot classify
sensitive bytes. The local owner and OS remain trusted. No vendor account, actual
credential, network transfer or qualified external worker was involved.

## Reproduction

From the checkout with the existing development environment, run the following in
Bash or Zsh.

```sh
.venv/bin/pytest -q tests/security/test_broker_boundary.py tests/security/test_worker_profile.py \
  tests/security/test_privacy_flow.py tests/integration/runtimes/test_process_boundary.py \
  tests/contract/runtimes/test_profile_admission.py tests/orchestration/test_effect_crash_windows.py \
  tests/integration/test_runtime_commands.py -rs
.venv/bin/mypy src/alveo/security/{isolation,broker}.py src/alveo/providers/runtimes/{process,profiles}.py
set -- src/alveo/security/{isolation,broker}.py src/alveo/providers/runtimes/{process,profiles}.py \
  tests/security/test_broker_boundary.py tests/contract/runtimes/test_profile_admission.py \
  tests/integration/runtimes/test_process_boundary.py
.venv/bin/ruff check "$@"
.venv/bin/ruff format --check "$@"
```

## Reviewed inputs

| Input | SHA-256 |
| --- | --- |
| `specs/002-security/spec.md` | `020ca79950cf341ad7b01e4cce41d7e9a419618f02400be0425a13704905a775` |
| `specs/002-security/plan.md` | `9be5bcfb26bde6b2f2462e72904c34a648c34303d0c2180a0e57bad6aa1ce408` |
| `specs/006-runtimes/spec.md` | `58180d6f13fd149300d8faa145c5040f7b757a1d7c2db6d51afd330aa5a7848c` |
| `specs/006-runtimes/plan.md` | `77fdfa514aa61c236e3754051f6fc954eaa9bd8cf98e38352bd8982e3d891d46` |
| `src/alveo/security/isolation.py` | `c34164e1c3114c3bec79bf6a14c96281e6d0e3cc7e328dcc905318d81876caff` |
| `src/alveo/security/broker.py` | `21bf075dee1be555a37264632a301ef9fcc590e137cbd97a9d09d3dd3bfcb2cb` |
| `src/alveo/providers/runtimes/process.py` | `8cf6fe727eb31d81fe1a173ab99d63ebdf84f5aac5d2ed0e976cddc157ad8695` |
| `src/alveo/providers/runtimes/profiles.py` | `23d482974e183173d64bcdf9e377c471c51917c1e6a3ecded8ae7f52172cf859` |
| `tests/security/test_broker_boundary.py` | `73ac333c023fd8b58521c3cb768a726e0736e3ab1734d3e0dc22199945ae2da9` |
| `tests/contract/runtimes/test_profile_admission.py` | `852bd6bc54c944712f3f5f2dc226ab51eae59bf5a1b05b4b54184b0c64d99ad5` |
| `tests/integration/runtimes/test_process_boundary.py` | `49e86129569535f765c804d4d368109c7ed20e3a0d4c7286a7ec71b7cca0c696` |
| `src/alveo/orchestration/effects.py` | `df33d5aa9168d73dc776c4b24bf3179c26ee29cbe2891bad7e5211054969cc50` |
| `src/alveo/providers/runtimes/_wire.py` | `946714d6236b0255022d550d7ebf3284e08cad94aeb8667f6b3a42401ba59f8d` |
| `src/alveo/providers/runtimes/codex.py` | `cc64147c1804126a0e61b7c2ff2289d60c035cd40104e4d7d187d6e8f03ee267` |
| `src/alveo/providers/runtimes/claude.py` | `179788523fbdef6bcbd13c9e875830eb473cd36860788ca3de1f85efb2159b06` |
| `src/alveo/providers/runtimes/headless.py` | `f74070e26e6e7f0141fda906f336e3817700922740bd0b1e8738785692419274` |
