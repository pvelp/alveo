# Owner-local task preparation

On 2026-12-12, 92 focused tests passed on macOS ARM64, Python 3.13.8 and uv 0.11.7.
They used synthetic assignments, real Git checkouts, private SQLite journals, local
filesystem operations and the public CLI. [Owner guide](../../../docs/cli-guide.md#prepare-a-private-task-brief)
and [text screening checks](../../002-security/evidence/task-text.md).

The full suite passed 1,425 tests without skips on the same host. Ruff checks and
formatting, strict mypy and the Sidecar schema comparison also passed.

```sh
uv run --locked --extra sidecar --extra mcp --extra registry --offline pytest -q \
  tests/integration/runtimes tests/security/test_privacy_flow.py
uv run --locked --extra sidecar --extra mcp --extra registry --offline pytest -q -rs
```

A clean isolated `uv tool install` from wheel SHA-256
`cae0d6dae7b839febc97009ff4ba16ca71d8f7039781155a34f18f922edf3833`
used the guide's Workspace YAML to bind a registered provider-free project and
select a frontend employee. The installed command enqueued the plan, previewed
without publication, prepared the file after approval, compared its digest and
human-readable expiry with the receipt, then verified freshness. After cancellation,
the check failed and cleanup removed the file. The request body was absent from the
remaining journal files. No provider or external destination was contacted.

## Review and limitations

The tests exercise one copy of the objective and role instructions, inert Markdown
with embedded fences, role criteria, actual lifecycle gates, separate private roots,
stale input, revocation, tampering and cancellation. Fault injection interrupted
publication and retirement after the corresponding journal commits. Retrying recovered
the exact operation with one event per decision. Edited files survived cleanup.

Independent review found missed credential fields, nested private stores, a validity
window during the final file flush and an incorrect date in the Markdown heading.
Regression tests reproduced each case. The implementation now checks source freshness
and expiry again after flushing staged bytes, immediately before publication.
The two dates in the receipt and file agree. Review assumes cooperating local processes
and an owner-controlled clock and directory. Expiry blocks reuse through ALVEO.
It does not erase existing copies or prevent the owner from reading them.

This private owner brief grants no runtime access. See the subsequent
[assigned exchange and acceptance evidence](file-exchange.md) for T012 and T013.

| Reviewed input | SHA-256 |
| --- | --- |
| `src/alveo/cli/runs.py` | `abbd77ffa1bf86b3ebceed02cf748a61cc0a706f4c54583e5986221e955474c2` |
| `src/alveo/orchestration/task_files.py` | `0bf77dc9f0e2286bd9fd538910fccde275ff4a29304bde3dac73468fbe327263` |
| `src/alveo/providers/runtimes/task_packet.py` | `6b31053cb1be2bbc0e3d6fa3e6c1f28164b02935bf51167057da7491b3ff4681` |
| `src/alveo/providers/runtimes/_packet_store.py` | `1a147c7cca23a2aea7abbfc960c1d2c894d26f4c4f5aca6de68cbfc0a545c2f3` |
| `src/alveo/security/secrets.py` | `c6ce7f62df3d327fe45949bed8215a17e354d88fa5ff1af9bfd437003467c7d6` |
| `tests/integration/runtimes/test_task_packet.py` | `d4a15e1c37d639cfb0450757ee63bb8bcdd46aa3b153163167ac416acfdacd57` |
| `tests/integration/runtimes/test_packet_store.py` | `2d5e2de6723df3a3189ed320fea71eb0f4319fd6093fafb95d245517e09ea363` |
| `tests/security/test_privacy_flow.py` | `36db61e1ccbb2e5ce9ae6b5fece4c1ff1faa534ff21e674acea5132548bbda71` |
| `specs/006-runtimes/spec.md` | `58180d6f13fd149300d8faa145c5040f7b757a1d7c2db6d51afd330aa5a7848c` |
