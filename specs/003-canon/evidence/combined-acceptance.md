# Combined acceptance of code and Spec Kit tasks

2026-12-15 · [T021](../tasks.md) · [FR-003-020 and SC-003-007](../spec.md#combined-patch-and-task-acceptance) · [ADR-051](../../../docs/project/adr.md#adr-051--optional-acceptance-and-reversible-local-updates)

## Verification

macOS ARM64, Python 3.13.8, uv 0.11.7 and pytest 9.2.0. Use the
locked environment and a populated offline uv cache. The second command
also needs the approved local Docker image. Run from the repository root.

```bash
umask 077
export UV_OFFLINE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
.venv/bin/python -m pytest -p no:cacheprovider -q \
  tests/integration/{test_chat_accept,test_local_update,test_package_recovery,test_chat_delivery,test_coordinator,test_coordinator_waves,test_balanced,test_team_chat,test_chat_team,test_start,test_start_idea,test_same_chat}.py \
  tests/acceptance/test_start_installed.py -k 'not test_installed_balanced_delivery'
ALVEO_TEST_CHAT_DOCKER=1 .venv/bin/python -m pytest -p no:cacheprovider -q \
  tests/integration/{test_local_update,test_chat_accept,test_chat_delegation,test_team_office,test_package_recovery}.py \
  tests/acceptance/test_start_installed.py::test_installed_balanced_delivery
```

The first run passed 232 tests in 115.82 seconds. The Docker case ran
in the second group, which passed 73 tests in 76.21 seconds. The second
build added a shared-installation refusal to the updater. The combined
coverage includes 256 distinct tests, with overlaps counted once.
The two wheels differed only in the update module and wheel record.

Seven new checks first failed against the preview-only implementation.
The initial write path tried to lock the same store twice. Reusing the
locked directory descriptor resolved the hang. Independent review then
identified late changes to feature documents and absent create targets,
and reassignment of stale peer patches. The regression tests reproduced
each issue before correction.

- The installed CLI checks a new source file that sorts after the task
  document and a checklist larger than the code file limit. A second
  process recovers the receipt. An integrated pair preserves unrelated
  rows, BOM, CRLF and prose. The earlier checklist survives in backup.
- Code, test context, feature and checklist changes and interrupted writes
  preserve owner edits and block replay. A late conflict while the old
  checklist is in backup restores it when the destination remains free.
  Inspect partial code writes under [recovery instructions](../../../docs/accept.md).
- Completing one of two separate patches invalidates the other task pin.
  Only a new approved assignment can retire a stale, unclaimed proposal
  for that task. An interrupted application remains visible.

The acceptance fixtures use synthetic host observations and controlled
test outcomes. The installed Balanced journey runs real Git and Docker
with synthetic employee turns. A separate owner-authorized project check
used an existing independently reviewed integration, without new employee
messages. The installed CLI and source produced the same approved plan.
Only two new files and one checkbox changed. The backup matched the
preimage. The receipt survived reopening and resume exposed the expected
next task. All four Node tests passed on the applied files. An offline
Astro check built one existing page, without testing rendering of the
new filter. Project contents, paths and receipts remain private.

## Checked inputs

```text
c178d7eba5c9faf480c9744ee37f7d38b0054f7d9ed923dc1b2a3f2864f568c5  first wheel
53f55cc034c1f2fb0f21eb194240ab7c550b091ce571bc9efe51fa79ab2efc37  second wheel
490f197ab7d5da505c50e83e9a1723a03181cfaebe433f6c9e3f711e58230bab  specs/003-canon/spec.md
522d43e37deb657ad3fd5ac23202625d5cde98e3882c120d2424f9cf035d9039  specs/003-canon/plan.md
ef463166077896d519f67e541c19af0e14bd565d2bcf3b771021ddde507c69c9  src/alveo/orchestration/chat_accept.py
529bdfb5ebf84d8b94d87e6a49a615ce99d68611d1ed4a50eb4ef2693136c744  src/alveo/orchestration/chat_delivery.py
51f6b999e42ad48aeb203d76ee51c399fba24ba6d1c670bce0dfaf78f64ebd14  src/alveo/orchestration/chat_team.py
a1f0ff445da5c355e958cd09a4c50eb5ba8892c15cd197c8d11af62a75015c49  src/alveo/orchestration/project_chats.py
9a3d4412b6b0a3acdca5c5698dde75976b80496819253ab0eea0d8a2f4b35093  src/alveo/cli/accept.py
```

## Installed guide follow-up

After clarifying that integration alone cannot authorize checkout changes,
the rebuilt wheel passed three installed regressions in 18.45 seconds.
They covered the packaged guide, large checklist completion, startup
and local wheel activation with rollback. Ruff lint and formatting and
strict mypy passed. These checks cover local development builds only.

```bash
.venv/bin/python -m pytest -p no:cacheprovider -q \
  tests/integration/test_chat_accept.py::test_installed_completion_preserves_large_checklist \
  tests/integration/test_local_update.py::test_installed_wheel_update_and_separately_approved_rollback \
  tests/acceptance/test_start_installed.py::test_installed_start_from_chat
```

```text
887a9f9846c442a372c9ab12836bd2b71ec5991ffd29ebe707d743cee8540641  guide wheel
4f08f0dd7c7c7791efb45cab337af49991998440368c38651c3a3072f1ed00cc  src/alveo/catalog/skills/alveo/SKILL.md
f43a1e63ec5816d069cf302f85f99b7b91e0f5611bd5d1c59e507d3b5c885792  tests/integration/test_chat_accept.py
```
