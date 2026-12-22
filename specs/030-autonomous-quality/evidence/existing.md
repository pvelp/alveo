# T005 · Two changes to the visibility rule

[Criterion](../spec.md) · [Operator trial](operator.md)

On 22 December 2026 the operator permitted a reference implementation
on a third copy of an existing TypeScript filter and its four tests.
The two inputs for the operator remained at baseline. Byte comparisons
against the original source and tests passed after all runs and again
while preparing the private archive. No site build, deployment, agent
call or changes to the working site were involved.

Run Node's test runner on all test modules in the disposable copy after
each step. Feed the allowlisted files over stdin to the pinned Node 24
image, without a host mount, network, image pull, elevated user or writable
root. Use a disposable working directory in memory.

Image: `docker.io/library/node:24-bookworm-slim@sha256:115c0283a4266dd3efe6c0cd3841738842d8fd66fb8b4fd2eebbaee2ff7d27b8`.

| Cumulative tests | Passed | Failed |
| --- | ---: | ---: |
| Original tests | 4 | 0 |
| Add scheduled publication tests | 4 | 3 |
| Include the start instant, validate the clock and hide invalid dates | 7 | 0 |
| Add withdrawal tests | 7 | 3 |
| Exclude the end instant and reject invalid or empty windows | 10 | 0 |
| Change the exclusion from end ≤ now to end < now | 8 | 2 |
| Restore the correct comparison | 10 | 0 |

The test oracle catches the deliberate boundary defect and retains the
earlier behavior. Only the private kit contains the project inputs and
two new test modules. The reference solution stays out of both arms.
This measures test sensitivity, with no inference about delivery speed.
