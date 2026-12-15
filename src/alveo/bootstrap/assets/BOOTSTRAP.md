# ALVEO project bootstrap

Ask for the project goal and the root to inspect. Use read-only discovery when
available. Identify the existing specification provider and preserve its
constitution, specs, plan and backlog. Use the AI-DLC profile for software by
default. A standalone task can use the direct solo profile.

For software in a project chat, use the packaged alveo Skill and
`alveo connect --json` first. Use the registration steps below for custom
manifests, standalone projects or manual handoff.

Prepare a manifest with the current schema. Collect only configuration needed
for this project. The tool-less handoff includes a valid manifest, the commands
below and a list of any selection the owner still needs to make.

```sh
alveo config schema
alveo inspect --root "$project" --json
alveo config validate "$manifest" --json
alveo setup --root "$project" --config "$manifest" --dry-run --json
```

Set `project` to the authorized workspace and `manifest` to its proposed manifest
file. Show the planned effects and request the owner's approval for the returned
digest. When the exact plan is approved, set `digest` to that value.

```sh
alveo setup --root "$project" --config "$manifest" --non-interactive --approve-plan "$digest"
alveo status --root "$project" --json
alveo doctor --json
```

For an explicit runtime, record the owner's automation preference in the corresponding
`runtime.overrides` entry using `mode` set to `external`, `interactive` or `headless`.
Keep authorization separate. Preserve existing restrictions. Ask about
additional limits only when the owner requests them. For explicit controls
use `alveo setup --advanced --dry-run`.

Report the actual observations and any unavailable integration. Keep secret
values out of the manifest, transcripts and previews.
