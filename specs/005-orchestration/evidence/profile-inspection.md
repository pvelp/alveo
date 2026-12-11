# AI-DLC profile and canonical context verification

Date 2026-12-11. The installed AgentFactory wheel lists the 33 stage definitions of AI-DLC
2.12.0 by ID, phase, mode, source path and exact input SHA-256. The generator was rerun from
the audited release commit and produced identical bytes. The external source release is
`a278ff752ef08068e491adaebd191767e4e203d9`. The catalog digest is
`852504e366700a9f7de4ad96a6674e6ca6e125c502884fe68099c122356f728d`.

`agentfactory workflow profile --json` reports the five upstream phases and AgentFactory's
Evolution extension. `agentfactory project context --feature specs/001-platform --json`
reads actual Spec Kit 1.5.0 project metadata and returns refs and SHA-256 for constitution,
spec, plan and tasks. A project with incomplete or ambiguous provider discovery needs an
explicit registered owner. Partial features return the present artifacts and list unwritten
plan or tasks files for the caller. Reads leave the upstream feature pointer and project
workspace unchanged. Unsafe paths and unreadable required artifacts fail with an explicit error.

The focused commands below verify the inspection and provider ownership paths. Native execution,
live qualification and promotion remain open in the respective feature tasks.

```sh
uv run --locked pytest -q tests/integration/test_workflow_profile.py tests/contract/test_speckit_context.py
uv run --locked agentfactory workflow profile --json
uv run --locked agentfactory project context --feature specs/001-platform --json
uv run --locked python scripts/refresh_aidlc_catalog.py /path/to/aidlc-workflows
git diff --exit-code -- src/agentfactory/catalog/aidlc.json
```

[Canon tasks](../../003-canon/tasks.md) · [Orchestration tasks](../tasks.md)
