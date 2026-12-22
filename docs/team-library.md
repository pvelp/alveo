# Install a packaged team

Search the installed ALVEO package by team, role or mission. The library
reads package metadata only. Each configuration digest covers the exact
team, member roles, workflow, prerequisites and shared setup Skill. The six
current presets require no additional role Skills. Qualification covers
local setup and rollback. It says nothing about a particular runtime,
employee performance or live delivery.

```sh
alveo registry library
alveo registry library --query content-author
alveo registry install-team content-production demo --root .
```

The last command previews a new registration for project ID `demo`.
Review the selected team, workflow, independent review requirements,
provider, existing project evidence and proposed file contents. The
finance solo preset uses a standalone registration with human review.
The other five use software registrations with independent review. Use
[custom setup](cli-guide.md) for different requirements.

After approval, supply the preview's `digest` as `PLAN`.

```sh
alveo registry install-team content-production demo --root . --approve-plan "$PLAN"
```

Keep the returned `registration_sha256` as `REGISTRATION`. The operation
creates only the managed project registration. Repeating an unchanged
installation returns `changed: false`. A conflicting registration stops
the operation. Team selection grants no permissions, starts no agents
and copies no runtime, credentials, history or Skill instructions.

## Roll back an installation

Preview the archive path for the exact registration. Check the project,
team and digest. After review, set `UNDO` to this new preview's `digest`.

```sh
alveo registry install-team content-production demo --root . --rollback "$REGISTRATION"
alveo registry install-team content-production demo --root . --rollback "$REGISTRATION" --approve-plan "$UNDO"
```

Rollback archives the unchanged registration under `.alveo/` and returns
the project to its unregistered state. It preserves local documents and
other managed files. A modified registration requires separate review.

## Compare a specialist's guidance

In a development checkout you can ask the coordinator to compare the
current guidance with a proposed procedure for one assignment. For example,
“Show how the frontend specialist would check keyboard navigation. Leave
the team unchanged.” The coordinator can run this read-only comparison.

```sh
printf '%s\n' 'Check keyboard navigation in the UI.' |
  alveo start --practice frontend --focus web --compare-practice
```

Supply one line of up to 4096 UTF-8 bytes. The local matcher checks an English or Russian action verb and role keywords.
Unrecognized, negated or mixed briefs keep the baseline. The result
shows the shared Skill pins, required capabilities and mandatory checks.
The candidate digest covers the role, focus, procedure version, guidance,
pins and requirements. A candidate is a proposal for evaluation. This
command cannot install it, grant tools, contact a model or change the
instructions sent to a worker.

The [offline assessments](../specs/017-core-readiness/evidence/specialists.md)
cover analyst, architect, frontend, backend, qa, appsec, devops and
quality-reviewer.
