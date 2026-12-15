# Same-chat recovery checks

On 2026-12-15 the local CLI exercised FR-005-030 under ADR-046 with
disposable registrations, synthetic host turns and the existing test
runner fixture. Run `.venv/bin/python -m pytest -q tests/integration/test_same_chat.py`.
Eight cases passed. The broader coordinator, project chat, delivery,
Balanced, office, start and connect run passed 105 cases before the final
additional same-chat case. Ruff and targeted mypy checks covered the
coordinator modules.

- A changed Markdown request triggered a warning while reserved and
  after receipt. A separately reviewed fresh assignment reused the same
  employee thread and reached review with the old warning cleared.
- Missing and incorrect first-line markers and an explicitly different
  task triggered warnings only for a matching previously observed turn.
  Foreign, active, unknown and replayed observations were refused.
  The check left chat status unchanged and excluded private identifiers,
  reported task text, prompts and replies from the reminder.
- Two failed tests across one repair retained the exhausted Balanced
  limit. A single failure did not produce that signal. A missing declared
  creation was distinguishable from an unchanged editable file.

- A running worker kept its binding and pending turn across source drift
  and restoration. The foreground observer emitted three snapshots for
  clean, changed and restored inputs. An identical intervening poll emitted
  no duplicate. The checkpoint exposed counts and status without file contents.

These checks establish local behavior only. The host supplies observations.
No live chat, model, message, memory reset or permission change was tested.
An absent warning cannot establish context quality or receipt validity.
