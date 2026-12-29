# Direct CLI startup on macOS ARM64

On 2026-12-27 the local Core rehearsal took longer than public beta.1
in every existing-folder pair. Median time to readiness was 762 ms,
compared with 749 ms. Profiling showed Typer constructing 167 commands
before a direct start. [ADR-108](../../../docs/project/adr.md#adr-108--build-only-the-requested-startup-command-on-direct-invocations)
retains the public Typer command and delays unrelated registrations.

## Installed results

Each row shows medians over 12 pairs from one Mac. See the
[observations and exact wheel hashes](direct-start.json) and the
[startup parity tests](../../../tests/integration/test_start_dispatch.py).
The local builds carry the same rehearsal version. Their wheel hashes differ.

| Invocation | Before | After | Change |
| --- | ---: | ---: | ---: |
| Empty folder, first plan | 361 ms | 258 ms | −28.7% |
| Empty folder, ready | 724 ms | 521 ms | −28.0% |
| Existing site, first plan | 361 ms | 259 ms | −28.1% |
| Existing site, ready | 723 ms | 520 ms | −28.1% |
| Read the packaged guide | 351 ms | 97 ms | −72.3% |
| Preview an individual project via chat input | 351 ms | 156 ms | −55.5% |

In a separate repeat against **public beta.1**, readiness took 524 ms
versus 716 ms for an empty folder and 523 ms versus 717 ms for an
existing folder. Both sets improved in 12 of 12 pairs. Machine load can
change absolute times. Compare within each pair of installations. These
results measure CLI operations only, with immediate scripted acceptance.
The [operator and delivery campaign](../measurements.md) remains open.

## Reproduction

Use the reviewed wheel hashes and the same 15 locked dependencies in
disposable environments with compiled bytecode. Use Python 3.13.8,
SQLite 3.54.1 and uv 0.11.7 offline. Run the existing
[upgrade benchmark](../../../tests/acceptance/benchmark_upgrade.py)
with 12 pairs against public beta.1 for each rehearsal. Verify the
previous team, restore the previous slot and check dependency equality
before timing. For the direct before/after comparison repeat its
`startup` function with the two rehearsal executables. Use a fresh home
and project for each observation and reverse the order on odd pairs.
Readiness includes the initial preview, a digest confirmation and setup.
Require unchanged pre-existing files and no task dispatch.

For the guide, measure one `alveo start --guide` process until it exits
successfully with the packaged instructions. For an individual workspace
use `alveo start --chat` and the input below. Require a preview and an
empty project folder. Use a monotonic timer and capture both streams.

```json
{"work":{"domain":"custom","size":1,"idea":"Collect art"}}
```

## Regression controls

Eight cold-process cases reproduced the unnecessary imports. Three additional
checks exposed eager project and chat preparation. Independent review identified
two compatibility issues. An embedded callback must still run when the full
application is already loaded. Static checking must continue to reject unknown
CLI attributes. Both corrections passed the reproductions. Preserve a distinct
greeting check during host reservation. A changed greeting or wave must never
reserve a chat. Shell completion and non-start paths use the full application.

The 186-case focused run passed with no skips, including public surface checks,
isolated installations, chat, approval and preservation of existing files.
Independent old/new process comparisons covered both output streams and
exit status across 27 cases. No user project, model or external endpoint
participated.
