# Two independent tasks with live author and reviewer turns

[Protocol](protocol.md) · [Raw timings in milliseconds](wave.csv)

Two synthetic changes corrected an inventory floor and rounding for
four-unit crates. Fresh four-role teams used the installed 025 wheel,
Codex CLI 0.175.0, gpt-6.3-astra, medium reasoning and the same grant.
The host scheduled two author turns and then two reviewer turns, either
in sequence within each pair or concurrently within each pair. The approvals,
Docker tests and final integration were the same in both runs. The timer
stopped at the checked patch. The host then verified the owner preview
and the unchanged project. No changes were accepted or published.

| Method | Setup, s | Delivery, s | Total, s | Author overlap, s | Reviewer overlap, s | Combined checks |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Serial | 18.552 | 21.331 | 39.884 | 0.000 | 0.000 | 4 |
| Concurrent | 17.500 | 12.924 | 30.423 | 2.621 | 2.503 | 4 |

After setup, delivery took 8.408 seconds less (39.4%). Including setup
the observed difference was 9.460 seconds (23.7%). Each role completed
one greeting and one working turn per arm. The eight working turns and
eight greetings produced identical patches and four approvals in total.
Each independent task passed two checks before integration.

The host compared normalized prompts, reviewer instructions, fixture
hashes, team and test receipts. Each pair overlapped only in concurrent
mode. The serial author and reviewer spans were 5.595 and 8.099 seconds,
versus 2.769 and 2.636 seconds respectively. Model latency also varied.
These measurements come from one pair with a fixed order. They do not
establish a general speedup or predict performance on dependent tasks.
