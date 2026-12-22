# Changing requirements in an existing parcel service

[Original service](../../../tests/acceptance/multifile_026.py) · [Cumulative changes](../../../tests/acceptance/evolving_029.py) · [Checks](../../../tests/acceptance/test_evolving_029.py)

The offline control starts from the working seven-file reference with
its private suite. Each stage retains the earlier files and tests. The
new requirements go in first, followed by a reference change and then
a separate deliberate regression. Only the working version advances.

| Requirement | Prior version with new suite | Updated | Injected regression caught |
| --- | --- | --- | --- |
| Original service | — | 18/18 | — |
| Partner delimiter with unchanged legacy imports | Failed | 20/20 | Legacy delimiter lost |
| Zone aliases before aggregation and per-zone capacity | Failed | 23/23 | Boolean capacity accepted |
| Carrier withdrawal on imports and existing inventory | Failed | 26/26 | Filter before alias resolution |

Both acceptance tests passed with the real offline Docker runner.
This is a deterministic check of a cumulative synthetic project. It
measures the ability of the verification path to distinguish these
changes and regressions. It cannot measure model quality on a large
production repository. The matched seven-file live trial stays frozen.

```sh
ALVEO_TEST_CHAT_DOCKER=1 python -B -m pytest -q -p no:cacheprovider tests/acceptance/test_evolving_029.py
```
