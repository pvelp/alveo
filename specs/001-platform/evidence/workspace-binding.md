# Workspace binding and portable declaration

The local CLI implements the root-map portion of 001/T011 under approved ADR-017.
One project can use a short command with a Vault or ordinary knowledge directory and
zero or more repositories. The same compiler accepts multi-project declarations in
JSON or YAML. The preview covers all proposed roots, their directory identities, the
store, the policy revision identifier and the previous binding. Changes show the
previous map for review. A registered repository contributes its existing project ID,
provider, registration instance and digest to the private binding.

The store requires a dedicated local directory controlled by the owner. Its validated
binding files are atomically published under a cooperating writer lock. Retry revalidates
the roots, registration and store, including when a previous invocation already committed.
The selected source files and existing project configuration remain owner-managed.
Show checks the live binding. Export returns the logical declaration even when the roots
are temporarily unavailable. The destination machine requires a new root selection and
approval.

## Verification on macOS ARM64

The following suite passed 76 tests with CPython 3.13.8. It covers both CLI input modes,
export/import with relocated roots, colliding project IDs, bounded manifests, preservation
of dirty worktrees, private store ownership, concurrent updates, stale previews,
interrupted publication and descriptor-relative handling of symlinks.

```sh
uv run --locked --extra sidecar --extra mcp --extra registry --offline pytest -q \
  tests/contract/test_workspace_manifest.py tests/integration/test_workspace_binding.py \
  tests/integration/test_workspace_cli.py tests/unit/test_workspace_store.py
```

Independent review identified an all-repository declaration and replacement of a
source while apply waited for the store lock. Failing synthetic fixtures reproduced
both. Model validation requires a Vault or knowledge root at Workspace level, and the
publication path now rechecks the approved roots under the lock. Separate regressions
cover changed repo registrations and store replacement during idempotent retry.

A fresh uv tool installation from the wheel ran short-form preview, apply, identical
retry, show and portable export in separate processes. A second private directory on
the same host used the exported manifest to bind different paths with a fresh approval.
Both synthetic Git checkouts retained their untracked files. Wheel SHA-256
`7807924cd370d0725a14ee6e8bc20ae5716105d94089e093b7f4475b997f4f54`.
Ruff checked the product, tests and scripts. Strict mypy checked 133 modules.
The Sidecar schema comparison passed. The full local suite with the Sidecar, MCP
and registry extras and loopback available passed **1,167 tests** in 71.99 seconds
with zero skips.

At base `c701f804eca59e4d58c5ab3df12c2571ac9d81fc`, reproduce the implementation
and test-byte fingerprint with:

```sh
shasum -a 256 src/alveo/bootstrap/{_workspace_store,workspace,project}.py \
  src/alveo/config/workspace.py src/alveo/cli/{__init__,workspace}.py \
  tests/{contract/test_workspace_manifest,integration/test_workspace_binding,integration/test_workspace_cli,unit/test_workspace_store}.py \
  | shasum -a 256
# 8892ded8e1c507f270b7fe7536fdb266eff268bc5ae082fee559105b9fefe757
```

## Business source lookup

The optional source map selects a Markdown path under one of the project's assigned
roots for each business artifact kind. Department membership resolves within the
declared organization. Standard provider directories and hidden components are excluded
from the relative locator. Workspace metadata never changes the engineering provider's
ownership of a specification or technical task.

The owner lookup targets one project and one artifact. It checks the reviewed root and
any repository registration, walks the directories without following links and inspects
the leaf's metadata. A second walk checks the same parent and file identities after
rereading the approved map. The result is a point-in-time locator. This check opens no
document body, grants no worker access and supplies no content digest. An update to the
declared location requires a new binding approval. A project can keep working when a
different project's root is offline.

Two new suites contain 50 checks, including explicit-default compatibility, an old
private binding envelope, project membership, class and path restrictions, non-disclosure,
stale approval and replacement of a root, parent or file during resolution. Independent
review raised the replacement race. All three new regression fixtures failed before
the second walk and passed afterwards. The six Workspace suites passed 126 checks.
The full local suite with Sidecar, MCP, registry and loopback available passed 1,223
tests in 81.63 seconds with zero skips. Product Ruff, format, strict typing and Sidecar
schema checks passed.

```sh
uv run --locked --extra sidecar --extra mcp --extra registry --offline pytest -q \
  tests/contract/test_workspace_source_map.py tests/integration/test_workspace_sources.py
```

On macOS ARM64, the previous wheel created a synthetic v1 binding. A fresh uv install
of the new wheel showed the original digest and accepted the original approval on retry.
After approving the new map, the installed CLI resolved the selected roadmap and
exported the logical declaration. New wheel SHA-256
`80f02a188c9c2d477ba04d2fca3f11bfccad13d306680a01ef953fe2d4a16f3b`.

```sh
shasum -a 256 src/alveo/{bootstrap,config,cli}/workspace.py \
  tests/contract/test_workspace_source_map.py tests/integration/test_workspace_sources.py | shasum -a 256
# 361734953f3b887c45c4e876d5fbb60248ce698a86c69960c2e8564b95f618b5
```

## Offline Workspace validation

The `config schema --kind workspace` output passed JSON Schema Draft 2020-12
validation, including the typed employee example. The example passed `validate --kind
workspace` and bound to a disposable directory using a clean uv-installed wheel.
The installed CLI selected the architect by role. A separate advanced starter setup
retained a 10,000-token ceiling across noninteractive resume, approval and export.
Wheel SHA-256 `b815e88f53a26d0275285e0f179ca879d97695ebcc58da2ea590a10b5ef3463c`.

Independent review identified an incorrect root diagnostic for missing employees and
incompatible runtimes. After correcting those errors, 123 tests passed locally on
2026-12-12. Invalid keys, values and credential fields stay out of error output.

```sh
uv run --locked pytest -q tests/contract/test_schema.py tests/contract/test_workspace_manifest.py \
  tests/contract/test_workspace_source_map.py tests/integration/test_workspace_employees.py
```

## Workspace setup and cold discovery

[FR-001-010 and SC-001-010](../spec.md) · [T011](../tasks.md) ·
[Owner workflow](../../../docs/cli-guide.md#bind-a-workspace)

On 2026-12-12 the wizard and CLI compiled identical private previews for a
repository-free business project and a software project with a starter team.
A hybrid preview used a Vault and two Git checkouts. Declining confirmation
left the store empty. An explicit manifest accepted a machine-local root map
through either CLI or environment. Mixed inputs, a different Workspace ID,
invalid root data, stale approval and accidental replacement failed closed.
Ordinary project setup still handled the original v1 manifest with Workspace
variables present. A registered project with no specification provider accepted
a direct request plan for the starter architect.

The cold list reconstructs logical identities from private bindings, validates
root identities and reports stale maps. It discards unverifiable records,
marks partial enumeration and never picks a default. Tests cover missing,
linked, corrupt, case-renamed and replaced records and bounded enumeration.
The same project and employee names in two Workspaces did not permit approval
replay or cross-selection. Withdrawal from the first kept the second current.

Independent review found that a concurrent rebind or withdrawal could return an
obsolete result, and that two distinct registrations with the same project ID
could be grouped by the starter shortcut. Regression tests reproduced both.
Lookup now rechecks the selected binding and repository. New project inference
uses the same set of registration observations as the owner preview. More than
one registered checkout requires explicit grouping in a manifest. Publication
checks pinned roles and reviewed directories again under the writer lock.

### Reproduce the setup checks

The following selection passed 249 tests with CPython 3.13.8 on macOS ARM64,
SQLite 3.54.1, pytest 9.2.0 and uv 0.11.7. The local working tree was based on
`c701f804eca59e4d58c5ab3df12c2571ac9d81fc`.

```sh
uv run --locked --extra sidecar --extra mcp --extra registry --offline pytest -q -rs \
  tests/contract/test_workspace*.py tests/unit/test_workspace_store.py \
  tests/integration/test_workspace*.py tests/integration/test_installed_workspace.py \
  tests/integration/test_local_request_runs.py tests/integration/test_setup_{parity,manifest}.py
```

The following SHA-256 values identify the scoped implementation and checks.

```text
80f0d5075bd4cb395d7a60cfb90d099d62e9aafce9a35dffd671bc8ff85e631f  specs/001-platform/spec.md
dc4930285c699d8223d335d4cc5560fa544c8edf0706772d57cf561fb04c3b19  src/alveo/bootstrap/_workspace_store.py
f2a173cc95c700469472b14092aa42fef78ae7f14f9f68d9bb180d2c0fb9b4e6  src/alveo/bootstrap/workspace.py
deb9bccf2214b337e5ffc09d83625ba641c15514515b5c6bb6f2c681887f5178  src/alveo/bootstrap/workspace_setup.py
24029692de40f4e662ce8151a32a363e37dc807b6302d0da7dc388347739fe91  src/alveo/bootstrap/workspace_team.py
a7b399b3ea8b1da6c520089f4e40fade0c4043b7ed6f32ebc10df42a49a136c3  src/alveo/bootstrap/workspace_list.py
fb05f1287cd60e5e201b48287bdb66fe616821662d110176dd39dc513a1d0acf  src/alveo/config/workspace.py
ed5296b649e34059259709f59f87d1f84f038a9f566424dd205ec2208c3c4ef9  src/alveo/cli/__init__.py
5c630f9c5a8fa633b5e46b67d64c1a28b20b46577aa123decafdfbaffa75ff02  src/alveo/cli/workspace.py
97ce0b64854195d8e465cf4b802a14d2194bdb3528e99cfa24686c6d27877204  src/alveo/cli/workspace_setup.py
d4c51b391ef20aa4ac36f41caeb7e18aa2b7e225c0b32e6ddbe751dba7f1c070  src/alveo/cli/workspace_list.py
dbc8b1f2de786eb8ef1927ac11d4b9717eca7fae7cf140fd05b351bf5911bb1f  tests/integration/test_workspace_binding.py
2851d8ce886d16247cd9c86e8a42af36f08c4bf946ccdc6415b3973825c44e52  tests/integration/test_workspace_setup.py
2a2dfd583b3b8c67bc38b28b97793772a1b03af0fae9f52773b69e80515e6969  tests/integration/test_workspace_team.py
e803199e1b1695690608c5665c52310312b4b948e86fd50c70db1c65e95d5beb  tests/integration/test_workspace_list.py
1f6aa8d3a773184a6f7b7e33cc3e749851f186ee5b497f8a1ec3d96f437a67e3  tests/integration/test_installed_workspace.py
01753e04be272c03bfa92cdcd19bfa27343c9a45a6776914b638778ee45abccc  scripts/verify_workspace.py
6c29886b629234922e69ec8f0d137dd10ccb82b20621e292396008fba8c92d80  scripts/verify_distribution.py
04e1d0d76c21f75cdb89ce1ad5bad53cdc4e38c2fffc3232d19a76673c32b269  uv.lock
```

### Installed distribution verification

The full locked run of `scripts/check_distribution.sh` passed 1,582 tests with no
skips. Ruff lint and format, strict mypy and the Sidecar schema comparison passed.
Both isolated uv installs reported `workspace_portability` as `pass` and were
uninstalled. [The installed CLI journey](../../../scripts/verify_workspace.py)
uses fresh processes for each call. It binds two Workspaces with the same starter
employee names, rejects cross-approval, reconstructs the list and rebinds an
export under new paths with a new approval. The source binding stays unchanged.

An additional process-level check used a project named `product` in Workspace
`studio` without a starter. The wizard resolved `product` and matched the full
manifest binding byte for byte in the decoded preview. For compatibility, the
original short form without a starter continues to declare `studio` as its
project ID. Use the wizard or explicit manifest to retain `product`.

Observed SHA-256 values for the local development build follow.

```text
f8e068114f87b99641536c2c54bc0a5f36af279f0455311d601ade98d3fe5469  alveo_cli-0.1.0.dev0-py3-none-any.whl
b7075b448bdd3fb9454a81e8d5ae312ffdd9f33fd9d622c512a1b9914d46fba7  alveo_cli-0.1.0.dev0.tar.gz
be9f545ac2d1120388e5d5d72b06b4c970d24711d085e1be2b7a3ca07d6d4e65  sbom.cdx.json
```

### Scope boundaries

The fixtures use separate local stores and checkout identities on the same host.
This is a binding and owner lookup test. It assumes trusted store ancestry and
cooperating writers. User directories can change after a lookup. Existing project
registration and employee authorization still apply at use. The starter declares
roles and runtime preferences only. It issues no grants or runtime calls.
Cross-platform containment, content indexing and employee data access require
their own proofs. See the [security tasks](../../002-security/tasks.md),
[registry tasks](../../004-registry/tasks.md) and [knowledge tasks](../../008-knowledge/tasks.md).
