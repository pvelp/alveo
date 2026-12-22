# Installation and delivery verification

On 2026-12-18, local development checkout over
`c701f804eca59e4d58c5ab3df12c2571ac9d81fc`, macOS ARM64, Python 3.13.8,
uv 0.11.7, Docker Desktop and pytest 9.2.0. All project data was synthetic.
Use the [feature specification](../spec.md) and [approval boundaries](../plan.md).

## T001 · One installation session

In a temporary terminal with a separate HOME and an empty project,
the [documented command](../../../docs/cli-guide.md#install-the-development-cli-and-project-skill-together)
used a local wheel with SHA-256
`c90e999f507bc92826986e42063277672b7af6e1486f4659f3d1b71642a6c16b`.
An initial unpinned interpreter selection could not resolve the cached
Dulwich wheel. Selecting Python 3.13 allowed the same offline cache to
satisfy all dependencies. The terminal showed the target and digest
before one confirmation. The installed launcher reported 0.1.0a1.
The project Skill matched the checkout byte for byte. The installed
command accepted an English portfolio goal and returned a Balanced
preview. No user CLI or host chat changed. The 0.2 milestone label is
independent of this local package version.

The missing command, piped approval and excessive preview tests failed
before implementation or hardening. The following selection passed 28
tests after the fixes, including preservation, digest mismatch, missing
Skill recovery, cancellation and repeated setup.

```sh
export UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
.venv/bin/python -m pytest -q -p no:cacheprovider --tb=short \
  tests/integration/test_{install_skill,local_update,start_stack}.py \
  tests/acceptance/test_start_interactive_installed.py
```

## T004, T005 and T007 · Coordination

A two-wave plan ran to the first review, the dependency barrier, the
second review and the verified patch. Each return used the original
coordinator and grant without a caller-held cursor. Only known running
turns can be awaited. Unknown reservations and interrupted tests stop for
reconciliation. Replaying a checkpoint did not run another test. A later
target appearing before the next wave initially requested a host refresh.
After revalidation it reported stale. Reassignment before approval made
room for a second specialist. Occupied employees shrink the group and
invalidate prior previews. Dependency, reviewer, capacity and scope limits
remain enforced. Earlier conflicting file claims can conservatively keep
a later task out of the wave even if its predecessor lacks a specialist.
No new employees or privileges were provisioned.

The following selection passed 182 tests. The additional stale-target
case passed after review. The Docker selection below includes the final
version of all three resume tests.

```sh
.venv/bin/python -m pytest -q -p no:cacheprovider --tb=short \
  tests/integration/test_{dynamic_staffing,chat_planning,coordinator_waves,specialist_wave}.py \
  tests/integration/test_{milestone_resume,foreground_coordinator,milestone_delivery,group_advance}.py
```

## T006 · Scoped CI repair

The GitHub transport fixture supplied synthetic GraphQL replies. A real
local Git branch, index, SQLite receipts and isolated Docker tests
exercised the repair path. The preview rejected a different repository,
branch, revision, check set, edited preimage, pending or inconclusive checks
and repeated approval. Review reproduced two defects. An assignment could
include changed bytes before a clean second snapshot, and a regression
test could be selected as the edit target. Both cases now fail closed.
The successful case produced a reviewed and retested patch and preserved
the original checkout. No real network call, host dispatch or publication
was exercised. See [supported limits](../../../docs/github.md#prepare-a-local-repair).

```sh
ALVEO_TEST_CHAT_DOCKER=1 .venv/bin/python -m pytest -q -p no:cacheprovider --tb=short \
  tests/integration/test_ci_repair.py tests/integration/test_github_{transport,ci,draft,link}.py \
  tests/integration/test_{milestone_resume,milestone_delivery,dynamic_staffing}.py
```

110 tests passed in 35.81 seconds. Test selections overlap.

Four supplementary local probes exercised the same fixture outside the
test collection. With a check in progress and no conclusion, repair was
refused. Moving the repair clock 299 seconds forward still allowed a
preview. With offsets of +301 or −60 seconds, both preview and approval
of a previously valid digest failed without any pending dispatch.

## Installed package checks

The same T001 wheel passed offline installation and startup in disposable
Linux ARM64 and x86-64 containers on the ARM64 host, using cached
dependencies, Python 3.13.18 and
`ghcr.io/astral-sh/uv:0.13.14-python3.13-trixie-slim@sha256:46bc0916a30aded96609f43290be9dd00e74ebc6e9a6cb70adc021205b17641a`.
The image used `--pull=never --network=none`. For each architecture the
initial preview left both the project Skill directory and tool store absent.
Repeating the command with `--approve-plan` and that preview's digest installed
the expected Skill. The installed launcher returned a Balanced chat preview.
These are container checks, with no WSL2 coverage.

On macOS the pinned, signature-verified Codex CLI 0.175.0
(`6cfdeff82cf52e5495ccb87d4a319c212f8e1f547c80eb085fba5845598a28b8`)
ran its app server over stdio with a fresh HOME and CODEX_HOME, network
disabled and user directories denied. Using the
[discovery protocol](../../../tests/live/codex_skill_probe.py) with
`skills/list` and `forceReload`, the installed project returned exactly one
enabled, repo-scoped `alveo` Skill at the expected path. The empty sibling
returned none. This verifies discovery only. No model selection, live turn
or authenticated session was exercised.

## Integrated verification

The final packaged Skill includes installation, recovery and CI repair
instructions. Its SHA-256 is
`7900c2960a4c572f60a7a522423ea3631b0462aabee2335490b179dc2b666d57`.
The [startup evidence](start.md) preserves the earlier focused revision.

On the same macOS host, with the offline environment above and a fresh
output path outside the checkout, the integrated run passed:

```sh
.venv/bin/python scripts/verify_scenarios.py "$REPORT" --profile core
.venv/bin/ruff check src tests scripts
.venv/bin/ruff format --check src tests scripts
.venv/bin/mypy
.venv/bin/python scripts/export_sidecar_schema.py --check
```

Core passed 4,058 cases across 255 files in 537.63 seconds, with all
13 local journeys complete and no skips or failures in the selection.
The profile explicitly excluded 92 cases. No authenticated campaign ran.
`verify_suite` accepted the report against the unchanged working tree.
Ruff checked formatting on 595 files and mypy passed on 275 source files.
The sidecar schema matched. Spec Kit prerequisites and the one-to-one
mapping of ten requirements, criteria and tasks passed.

| Input or result | SHA-256 |
|---|---|
| Candidate before and after | `d50e5167dde35ee7462c9a7ec31c78af79b906a1254558715d586a7e5bfa91a1` |
| Collection | `320c08b24a81046508f9d352fb0c5bac89e5ff571e74142099e98bcf5ed008b4` |
| Core report | `4bf398e67d8016f0dd5cc3378fdea5dfcb9fdccd73b7e9a3dc0ded428885d90e` |
