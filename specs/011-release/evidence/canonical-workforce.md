# Canonical project references and workforce evidence

## Integrated verification

On 2026-12-11, local macOS ARM64 verification of the pre-publication source ran **632 tests with no skips** using
CPython 3.13.8, SQLite 3.54.1 and uv 0.11.7. The suite exercised loopback HTTP and AG-UI
and real MCP stdio. Ruff lint and format, strict typing and the generated Sidecar API schema
check passed. A dirty-checkout, retired-team and resource-loading review found regressions
that were corrected and retested before integration.

The wheel and source distribution for `0.1.0.dev0` each passed isolated `uv tool install`
and verified the CLI, project reference lookup and standalone ledger. The run exported
the CycloneDX dependency SBOM and checksums.

| Local artifact | SHA-256 |
|---|---|
| `agentfactory_cli-0.1.0.dev0-py3-none-any.whl` | `ec89918584708f98c2398f6255e94bb5a8d468c3292b0a96fcdc9daf7bca617d` |
| `agentfactory_cli-0.1.0.dev0.tar.gz` | `049edb172ba146fa61d6efe39f1be59af8fb64fa52c4cab6171e025bbb49ce7f` |
| `sbom.cdx.json` | `15863ed21c683935a8f6486e87529fb4d02fb142de83eb481b76e0fa4f76f4d9` |

Reproduce with `sh scripts/check_distribution.sh` and an empty output directory.

## Completed task evidence

| Task | Verified behavior | Reproduction suite |
|---|---|---|
| 001/T004 | Discovery bounds its scope to the explicit roots, groups nested repository evidence by workspace, reports conflicts with observed or inferred provenance, and preserves dirty contents and Git hooks. Roots without Git are supported. Tracker evidence in this path consists of local hints. | `tests/integration/test_discovery.py` |
| 003/T002 | A dirty custom Spec Kit checkout preserves constitution, template, extension, hook and application bytes across preview, attach and replay. Setup treats nested providers as separate owners, preserves a confirmed owner when new evidence appears, and refuses stale approval after provider metadata changes. The accepted version and capability snapshot is historical. | `tests/integration/test_canonical_adoption.py`, `tests/integration/test_bootstrap_preimage.py`, `tests/integration/test_setup_manifest.py` |
| 003/T003 | The registered manifest resolves one path per project document role through explicit links or `docs/project/` defaults. Restart reads fresh digests. The view links the existing Spec Kit constitution and custom feature, lists numbered feature directories without selecting one, and handles missing provider installations and unsafe links. | `tests/integration/test_project_manifest_refs.py` |
| 003/T004 | Versioned Spec Kit 1.1.3 and 1.5.0 fixtures cover their recorded integration metadata, Codex and Claude stage paths, override safety, missing stages and changed host instructions. The capability report marks execution unverified. | `tests/contracts/test_speckit_provider.py`, `tests/contract/test_speckit_context.py` |
| 004/T001 | Role and team instances bind exact template versions and scoped member identities. Overrides narrow authority, reviewers and implementers retain separate bindings, and retired teams resolve historical members. | `tests/contracts/test_role_team_schema.py` |
| 004/T005 | Metadata discovery reads frontmatter. Instruction loading validates Markdown and literal package references through bounded no-follow opens, and resources are read on demand. Experimental declarations are descriptive. | `tests/contracts/test_agent_skills_format.py` |
| 004/T008 | The Power compiler negotiates the plugin API version and refuses dependency cycles or absent required components. Optional omissions and permission ceilings are verified separately from grants. | `tests/contracts/test_power_manifest.py`, `tests/contract/test_registry_foundation.py` |
| 005/T003 | Calendar tests exercise timezone, quiet hours, pause, edit, missed occurrences and daylight-saving transitions. The durable scheduler reserves budget when admitting a running attempt, settles after cleanup, and retains measured, estimated or unknown usage across retry and restart. Parallel starts cannot overspend the final reservation. | `tests/orchestration/test_schedule_budget.py`, `tests/orchestration/test_budget_accounting.py`, `tests/orchestration/test_schedule_journal.py` |
| 008/T001 | Registered Spec Kit, OpenSpec, cc-sdd, native and standalone projects expose the same scoped source identities in knowledge views. Explicit project links govern architecture and backlog queries. Alternate provider task files retain reference-only status, and absent or unauthorized references remain unknown. | `tests/contract/test_knowledge_queries.py` |
| 008/T004 | Public claim validation requires the exact statement, reviewed output digest and current distribution and evidence bytes linked to a trusted published receipt. Prepared releases, planned features, and evidence with the wrong project, revision, requirement or outcome are excluded. | `tests/integration/test_release_claims.py` |

The provider fixtures match the tagged upstream installer layouts from [Spec Kit 1.1.3](https://github.com/github/spec-kit/releases/tag/v1.1.3) and [Spec Kit 1.5.0](https://github.com/github/spec-kit/releases/tag/v1.5.0). Both pinned CLI binaries reported their expected versions. The AgentFactory checkout exposed nine matching Codex stage files for Spec Kit 1.5.0. The installed host instructions were inspected without launching a provider runtime.

Agent Skills validation uses the installed MIT-licensed `markdown-it-py` parser in CommonMark mode for link and reference syntax. The lock retains its existing `4.3.0` version and records it as a direct runtime dependency. Resource references are inert metadata until an explicit read.

## Open integration gates

Knowledge reconciliation persists dependent-only stale work and pending proposals in the private event store. The read-only check can be invoked from hooks and CI. Workflow-managed regeneration and reviewed transfer to the canonical backlog remain open. Provider execution, qualified worker isolation and external release gates require separate receipts.

Public claim checks consume an already trusted receipt. Resolving authoritative receipts from a released distribution and authorizing publication remain feature 011 work.
