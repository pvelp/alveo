# ALVEO 1.0 Core support matrix

[Scope decision](../project/adr.md#adr-099--one-core-distribution-for-individual-projects-teams-and-companies)
· [Qualification](../../specs/017-core-readiness/tasks.md#core-10-release-path)

This is the target of local qualification. Use the same CLI for one project
and a company. The [public download](../../README.md#quick-start) remains
the beta until a new package is signed and published.

| Start in an empty practice folder | Confirm once to set up | How to check it |
| --- | --- | --- |
| “I am curating an exhibition alone. Give me one role.” | A custom workspace with one employee | Reopen the folder. The same role and assignment must remain. |
| “Build a portfolio site with a developer and a reviewer.” | A software project with independent review | Check the preview and open the project again. No work should be sent during setup. |
| “Organize sales, website and social teams for a travel agency.” | A company with one coordinator and three teams | Open Company in Office. Copy that depends on a travel offer waits for its acceptance. |

Use the installed guide in chat or pass a JSON request to
`alveo start --chat` on standard input. For the individual example use
`{"work":{"domain":"custom","size":1,"idea":"Curate an exhibition"}}`.
For the team example use
`{"idea":"Build a portfolio site","focus":"web","roles":["frontend","quality-reviewer"]}`.
For the agency use
`{"work":{"action":"company","idea":"Travel agency","teams":["sales","website","social"]}}`.
Review the preview. Only to save it, repeat the same request with
`--approve-plan DIGEST` using the returned digest. Changed inputs require a
fresh preview. Check the original folder and active installation before
retrying a failed resume. Keep a damaged journal private and restore a
verified backup. Never paste journal contents into chat.

## Boundaries

- The Core target covers macOS ARM64, Linux ARM64 and Linux x86-64.
  A local emulation run is distinct from native CI. WSL2 requires its own qualification.
- [Office](../office.md) runs locally. Chromium checks use a separate
  provisioned environment. The command line and startup protocol remain
  mandatory in Core. The [Company dashboard](../universal-projects.md#read-the-company-dashboard)
  uses owner reports, current team state and a selected local file through
  [Import JSON](../universal-projects.md#try-an-application-export). Test with
  synthetic events in a disposable company. Missing inputs remain unknown.
  Close older clients first. Rollback requires the matching pre-import backup.
- Multiple business functions share one local operator. There is no shared
  corporate login, concurrent owner service, automatic transfer into a code
  repository, bank feed, connected CRM or posting to social channels.
- The [Codex client](../../integrations/README.md) and
  [OpenBot adapter](../client-delivery.md) have separate live qualification.
  No synthetic observation proves an authenticated delivery.
- No live comparative or independent user study was run for this candidate.
  No speed, usability or defect reduction claim follows.
