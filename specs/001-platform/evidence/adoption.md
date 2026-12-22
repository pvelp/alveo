# Scoped adoption and managed instructions

2026-12-12 · [FR-001-007 and SC-001-007](../spec.md) · [T007](../tasks.md) ·
[Ownership contract](../../../docs/project/adr.md#adr-003--artifact-ownership-and-feature-scoped-sdd).

The shared compiler and CLI report the selected provider, root-owned instructions,
dependency lock paths, components and review proposals. A nested Git checkout keeps
its own instructions. Missing, empty, unverified or recognizable template Spec Kit
documents prompt review. The check is structural and cannot determine whether a
written constitution covers every business requirement. The reader limits each
document to 1 MiB and the combined Spec Kit constitution and specifications to 16 MiB.

A new registration includes an adoption lock for its manifest, successfully read
canonical document bytes and the packaged team preview when selected. The lock
records initial observations. Live provider and registry checks remain authoritative.
A same-path canonical edit after review invalidates approval. Existing v1 registrations
without an adoption lock keep their original bytes. Reapply, backup, detach and
restore preserve the registration format.

## Owner workflow

The following example assumes a registered checkout with an existing root
`AGENTS.md`. The same commands accept `CLAUDE.md`. The owner reviews the proposed
block, offset, input and output SHA-256 values and destination, then substitutes
the returned digest in the second command.

```sh
alveo bootstrap instructions --root . --target AGENTS.md --action add --dry-run
alveo bootstrap instructions --root . --target AGENTS.md --action add --approve-plan "$digest"
```

Approval publishes a private `.alveo/instructions-<sha256>.json` handoff with
status `awaiting-owner-application`. The user-owned file remains untouched.
An editor can reconstruct the exact proposed bytes before saving with its own
conditional write or merge controls. The following example accepts a reviewed
handoff path and checks the active registration and current file. It computes
the candidate in memory.

```python
from pathlib import Path
from alveo.bootstrap.ownership import InstructionEdit
from alveo.bootstrap.project import registration_status

def proposed_bytes(root: Path, handoff: Path) -> bytes:
    edit = InstructionEdit.model_validate_json(handoff.read_bytes())
    if registration_status(root).get("registration_instance") != edit.registration_instance:
        raise ValueError("Review the current project registration.")
    return edit.apply_to((root / edit.path).read_bytes())
```

To remove the block, repeat the review and approval with `--action remove`
before detaching. Removal requires one intact block and retains text added
around it. An edited or duplicated block requires manual review. Setup and detach
never apply staged edits implicitly.

## Reproduction

The initial tests failed because setup lacked scoped instruction evidence and the
instruction command was absent. A second failing check caught repeated additions.
The final local run passed 86 tests including 11 in the ownership suite.
Ruff lint and formatting and strict mypy passed on the changed product modules.
The fixtures exercise a dirty Git repository with customized Spec Kit paths,
templates, hooks, CRLF and BOM bytes, stale review, instruction ambiguity,
unsafe links, concurrent replay and exact detach archives.

```sh
uv run --locked --offline --no-sync pytest -q \
  tests/integration/test_{attach_ownership,canonical_adoption,bootstrap_preimage,setup_manifest,setup_parity,project_lifecycle,project_manifest_refs,alveo_migration}.py \
  tests/contract/test_ai_bootstrap.py
```

Local macOS ARM64, Python 3.13.8, uv 0.11.7, pytest 9.2.0, Ruff 0.17.7 and mypy 2.4.1.
The working tree was based on `c701f804eca59e4d58c5ab3df12c2571ac9d81fc`.
The following SHA-256 values identify the local inputs before integration.
Release qualification and the integrated revision belong to feature 011.

| Input | SHA-256 |
|---|---|
| `src/alveo/bootstrap/apply.py` | `450c4d7fc3beab69db36d538f49a5132daceb305e72d63f52da8ca4924e67419` |
| `src/alveo/bootstrap/project.py` | `8ef6c1ea0f804f868ce112bf18f417ce3756ad672f5f546fbf983f0166df9c30` |
| `src/alveo/bootstrap/ownership.py` | `525b73741799db0c5398b3f719c9d2279de9ab942edf5b4e36200ed6b3ad48f5` |
| `src/alveo/bootstrap/lifecycle.py` | `503a6c4b9c58276766aba3c88c9d08dbb1ecda0c510f5c84b18e692a8cde8b44` |
| `src/alveo/cli/bootstrap.py` | `04fbcd1650b06b756c160a2a3ee1c6d81cea350502a5814c460951a1ab52654c` |
| `tests/integration/test_attach_ownership.py` | `7da47f1458991f1642bdfffb1d6245a0b8292c0b53b37faee0af268369ba9a22` |
| `specs/001-platform/spec.md` | `80f0d5075bd4cb395d7a60cfb90d099d62e9aafce9a35dffd671bc8ff85e631f` |
| `uv.lock` | `04e1d0d76c21f75cdb89ce1ad5bad53cdc4e38c2fffc3232d19a76673c32b269` |
