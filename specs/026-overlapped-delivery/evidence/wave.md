# Two independent changes · live scheduling trial

[Protocol](protocol.md) · [Data](wave.csv) · [Earlier run](../../025-behavioral-evidence/evidence/wave.md)

Each arm used a fresh synthetic project with the same two independent
tasks. Both used the installed 026 wheel, Codex CLI 0.175.0, gpt-6.3-astra
at medium reasoning and the pinned offline unittest profile. The host
checked role assignments, normalized prompts, test counts and the unchanged
working files. Both received two approvals, passed all four combined tests
and produced the same patch. Neither applied it. Each used four greetings,
two author turns and two reviews.

| Schedule | Setup, s | Author span, s | Review span, s | Delivery, s | Including setup, s |
|---|---:|---:|---:|---:|---:|
| Serial | 23.470 | 6.881 | 6.781 | 21.660 | 45.130 |
| Concurrent | 17.067 | 3.268 | 3.679 | 14.927 | 31.994 |

Concurrent delivery took 6.733 seconds less, a 31.1% decrease after
setup. Author turns overlapped for 2.609 seconds and reviewer turns
for 3.057 seconds. Setup includes four serial greetings in each arm.
The setup difference cannot be attributed to concurrent scheduling.

The host waited for both proposals before sending reviews to match
the prior trial. The [cross-stage option](overlap.md) was exercised
separately in coordinator tests. This pair does not measure its effect.
The fixed order, variable provider latency and one sample per arm limit
generalization.

CSV SHA-256 `0fd5812d4ec74c0dc2ed3f79667414d7b4f77831187320a78b3ab370e07798a4`.
