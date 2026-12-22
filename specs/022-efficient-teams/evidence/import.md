# T005 · Private Skill import

[FR-022-005 and SC-022-005](../spec.md) · [Decision](../../../docs/project/adr.md#adr-080--grouped-proposals-and-evidence-continuity)

## Operator workflow

Use an independently reviewed lowercase SHA-256 for the exact bytes of
`SKILL.md`. Assign the upstream a stable registry source ID and verify
the license before preview. The importer checks those supplied pins
locally. It cannot authenticate the publisher or determine licensing rights.

The following example assumes a local directory named `peer-check` with
a matching Skill name, an MIT license in its frontmatter and no companions.
Set `SKILL_SHA256` to the reviewed digest and `PRIVATE_STORE` to an existing
owner-private directory such as one created with mode 0700.

```sh
alveo registry import-skill ./peer-check --source example-org --license MIT \
  --sha256 "$SKILL_SHA256" --store "$PRIVATE_STORE"
```

Check the proposed source, name, license, content digest and destination.
Review the original text directly. The preview omits the body and writes
nothing. Set `PLAN_DIGEST` to the returned `digest` after review.

```sh
alveo registry import-skill ./peer-check --source example-org --license MIT \
  --sha256 "$SKILL_SHA256" --store "$PRIVATE_STORE" --approve-plan "$PLAN_DIGEST"
```

The Python entry point is [import_skill](../../../src/alveo/registry/skill_import.py).
Both paths produce a single private `skill-<sha256>.json` record with
the original text, provenance, `active=false` and no permissions.
Repeating a successful import verifies the exact record without replacing
it. A conflicting file blocks the operation. No registry lock, discovery
directory, installed workspace or runtime is updated. Any use of the
guidance requires a separate review and approval.

## Scope

- The source ID uses the registry's lowercase, hyphen-separated ID format.
  The license must match the Skill and the portable registry allowlist
  (MIT, Apache-2.0, BSD-2-Clause, BSD-3-Clause, CC0-1.0 or CC-BY-4.0).
- The importer reads a single regular, non-executable, one-link UTF-8 file
  up to 1 MiB. It refuses companions, tool requests, Markdown code,
  HTML, links, images, script references and known credential patterns.
  The importer checks instructions, descriptions, compatibility and decoded
  metadata keys and values for unsafe paths and unused reference definitions
  before parsing Markdown. It also checks normalized and decoded text.
  Text screening cannot establish that arbitrary prose is safe to follow.
- The approval binds source and store paths, filesystem identities,
  source change times, pins and proposed effect. Publication uses a private
  staging file and atomic rename without replacement. A process with the
  same owner's rights can still change files after verification.

## Verification

On Darwin arm64 with Python 3.13.8 and pytest 9.2.0, 148 tests passed
including 78 dedicated import cases. The CLI test initially failed with
a missing command. Later tests caught replacement of a staged file with
identical bytes, raw credential comments and unparsed unsafe links.
Independent review found that literal traversal paths, unused reference
definitions and scripts in frontmatter could pass validation. Added tests
reproduced those failures and verified rejection after the fix, including
YAML escapes, encoded traversal and Windows paths. A positive case checks
that a prose label containing the word “file” remains valid.
Failure injection exercises a changed store, a concurrent destination,
interruption before rename and replay after interrupted directory sync.
Ruff 0.17.7 and mypy 2.4.1 passed for the files below.

```sh
export SPECIFY_FEATURE_DIRECTORY=specs/022-efficient-teams SPECIFY_FEATURE_NO_PERSIST=1
.venv/bin/python -m pytest -p no:cacheprovider -q \
  tests/integration/test_skill_import.py tests/integration/test_registry_commands.py \
  tests/integration/test_registry_authoring.py tests/integration/test_portable_registry_bundle.py \
  tests/contracts/test_agent_skills_format.py tests/contracts/test_registry_resolution.py \
  tests/contract/test_registry_foundation.py
set -- src/alveo/registry/skill_import.py src/alveo/registry/skills.py src/alveo/cli/registry.py
.venv/bin/mypy "$@"
.venv/bin/ruff check "$@" tests/integration/test_skill_import.py
.venv/bin/ruff format --check "$@" tests/integration/test_skill_import.py
```

Local SHA-256 inputs at verification time

```text
15951a5a0cc715e8f4ff2f7475f767e5857c5977bfe6516e67339729d35e0256  src/alveo/registry/skill_import.py
c62a85128cd125d82a753f20327a74d21ad290a649de4c22a2e7067a8ac62e4c  src/alveo/registry/skills.py
8c9675c9ca1eef62a4d6363a0e32e9e910987464db0fee35544c7343bac5222d  src/alveo/cli/registry.py
39744829ba4f3168e8d4c299bd3bb307f52ecf9e06ba7d99e17af2277bd03d20  tests/integration/test_skill_import.py
1569999e2f99278c643181629e723f8909cc000efdcaf9c10cb70baf9a1c8b17  specs/022-efficient-teams/spec.md
```

These checks use synthetic local inputs. They cover neither release
qualification nor importing or approving any third-party collection.
