# Measuring time to value

Start a monotonic timer when the host receives the goal. Measure the first visible **useful** response (a relevant clarification, actionable plan or verified result), the first **confirmed action** (an actual project inspection with findings, an applied setup, executed test or edit), the first verified change and final acceptance. A reservation, greeting, spinner or announced intent is insufficient. Report the first visible token separately where observable. A missing event is unknown. A local timer starting at CLI launch covers only the CLI portion.

Record elapsed wall time including startup, approval waits and retries. Record active human time separately from waits, plus typed commands, technical questions, approvals, corrections and abandonment. Avoid adding parallel worker times. Record hidden acceptance checks passed, mandatory checks, regressions, escaped defects over the same follow-up window, context errors and repeat attempts. Count an accepted delivery only after mandatory checks and independent verification. Never trade away an approval or a safety check for a better time.

Pair the same starting revision, model, tools, permissions, acceptance rubric and deadline. Alternate the order AB/BA with fresh independent workspaces. A is direct Codex, B is Codex with ALVEO Balanced. Keep cold installation, first use after installation and warm return distinct. Repeat isolated tasks with the same model settings. Include a small change, new project, multi-file feature, failing test, interruption, a misleading historical decision and a parallel milestone. Use a blinded evaluator and withheld tests. Reuse the six context presets and long-context harness in feature 008 with identical access. Never compare a real run to a mock.

Report medians and p90, denominators, incomplete attempts, and paired deltas on matched successes. Positive elapsed deltas mean slower. Report accepted work per total hour and human minutes per accepted task including time spent on failures. For small samples show individual cases. A faster median with lower acceptance or more defects is a regression. If quality improves at a time cost, present both and let the owner decide. No quality equivalence claim without adequate paired evidence.

Use only anonymous timing and counter records from consenting participants. Keep them local. No prompts, chat IDs, source, paths or background instrumentation. A benchmark is opt-in and adds no steps to project setup.

## Can a new user start without help?

For each observed first-use attempt record `setup` with `ready`, `goals`, `commands`, `questions` and `approvals` up to the first confirmed setup or abandonment. Count commands typed by the user and mandatory technical questions. An observed simple start requires readiness from one goal with zero commands, zero technical questions and at most one setup approval. Include failed starts. Exclude missing observations from this fraction and show coverage against all attempts. Keep later decisions in the overall counters. A simple start can still end in a failed delivery.

Recruit first-time users separately from scripted trials. Ask them to start a portfolio site, leave, then return to add a draft. Give no hints or terminal instructions. Record where they needed help, stopped or had to repeat a goal. Ask whether they can name the next decision and what has already changed. Run 5–10 matched pairs per engineering scenario as a pilot, then size a larger experiment from the observed variation. Do not infer novice experience from operator or CLI timings.

## Reproduce the local measurements

These are maintainer commands for a trusted development installation. They use a
different temporary home per attempt, the default project directory and journal,
an automatic approval and no host. The existing site contains a brief and HTML.
Each run verifies their contents at preview and after resume.

```sh
.venv/bin/python tests/acceptance/benchmark_delivery.py --local 20
.venv/bin/python tests/acceptance/benchmark_delivery.py --local-existing 20
```

## Review a paired campaign

Use one array of pairs per scenario and installation condition. For each pair
record one `direct` and one `balanced` entry. Use integer milliseconds, never
subtract user waits from elapsed time, and use null for unobserved milestones.
Count all planned checks in `checks`, including those a timeout prevented.
Record `revisions` as the number of returns for changes before the final outcome.
Omit it if unknown. A failed attempt with zero revisions still fails the
first-pass measure. Count `corrections` as interventions by the user.

The following is a **fictional single entry** showing the data format.

```json
{
  "result": "accepted",
  "elapsed_ms": 180000, "human_ms": 30000,
  "reply_ms": 1700, "action_ms": 5100, "verified_ms": 125000,
  "commands": 0, "questions": 0, "approvals": 3, "corrections": 0,
  "passed": 6, "checks": 6, "defects": 0, "context_errors": 0, "revisions": 1,
  "setup": {"ready": true, "goals": 1, "commands": 0, "questions": 0, "approvals": 1}
}
```

Other permitted outcomes are `failed`, `timeout` and `abandoned`. Keep records
outside the project. Give the same input to either renderer.

```sh
.venv/bin/python tests/acceptance/benchmark_delivery.py --report < "$PRIVATE/pairs.json"
.venv/bin/python tests/acceptance/benchmark_delivery.py --compare < "$PRIVATE/pairs.json"
```

Inspect acceptance, defects and missing observations before interpreting speed.
The first table includes time spent on all attempts. The second shows observed
intervals with counts and a separate paired delta for matched successes.
A missing or zero baseline has no relative change. Accepted work per hour uses
the sum of complete attempt durations, so run attempts separately.
