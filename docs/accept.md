# Apply a verified project-chat patch

Use `team accept` after the complete integration has passed. A separate owner approval
authorizes one checkout change. The earlier assignment, test or integration approval alone
cannot apply it.

```sh
alveo team accept --root . --store "$STORE" --task T001 --feature specs/001-site
```

For a standalone request, use its exact relative path as the task, such as
`--task change.md`. Include the exact project-relative feature directory when task numbers
repeat. The preview identifies every task in the integration, files to create, all affected
paths, the unified diff, test count, destination, backup directory and approval digest.
Keep that diff private. Selecting any one task previews **the entire integrated change**.

Review all changes and stop editors or other writers that can modify the selected files.
To apply, repeat the same selection and supply the reviewed digest.

```sh
alveo team accept --root . --store "$STORE" --task T001 --feature specs/001-site \
  --approve-plan REVIEWED_DIGEST
```

ALVEO checks the registered project, journal, task, selected inputs, independent review,
test profile, private worktrees and exact patch again. It requires the private journal
and checkout on the same filesystem. Originals of replaced files move into the displayed
private backup tree at the same relative paths. Replacements retain the original permission
bits. New files and missing directories are owner-only. Atomic no-replace operations
protect intervening edits. This default leaves the checklist open. Neither mode stages,
commits or pushes changes.

## Check the result or recover from interruption

Run the preview command again without the approval option. An `applied` receipt records
the earlier operation even if the owner subsequently edited files. Reusing the approval is
rejected. If a preview is stale, review a fresh one. If the task or verified code changed,
repeat the appropriate proposal, testing and review steps first.

A multi-file application can stop partway through. A `reconcile` state records an application
claim without a verified completion receipt. ALVEO blocks automatic replay. Preserve the journal,
checkout and displayed backup. Compare the original files in the backup with the checkout
and the integration patch in the private journal. A staged `.new-*` file may remain.
Restore or merge the desired bytes with the owner, preserving concurrent edits.
Reverify any further changes under a new task. Keep the interrupted claim as audit evidence.

## Apply the code and complete the reviewed tasks together

For a reviewed Spec Kit integration, ask the coordinator “What would this
finish and what could we do next?” or run the development CLI.

```sh
alveo team accept --root . --store "$STORE" --task T001 --feature specs/001-site --complete
```

Check the diff, the `completion` path, all open task IDs and both checklist
hashes. The `after_completion` sequence forecasts the next groups. It does
not authorize a new assignment. All tasks must belong to one feature.

If you approve both the code and the checkbox changes, use the digest
from this combined preview. A code-only digest cannot authorize completion.

```sh
alveo team accept --root . --store "$STORE" --task T001 --feature specs/001-site \
  --complete --approve-plan COMBINED_DIGEST
alveo team resume --root . --store "$STORE" --feature specs/001-site --json
```

ALVEO installs and rereads the code first, checks the feature and selected
inputs again, then saves the old checklist in the private backup and marks
the reviewed rows. A successful combined receipt includes `checklist_sha256`.
This records the checklist at acceptance. Later edits can change its hash.
A lost receipt requires reconciliation even if all files appear correct.
Any outstanding proposal based on the previous checklist must be checked
again. Review a new assignment before retiring a stale proposal.
