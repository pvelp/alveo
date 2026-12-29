# Service exchange and Office 3.0 verification

Local run on 2026-12-26, macOS arm64, Python 3.13.8, Node 24.10.0,
Playwright 1.58.2. The owner selected separate-process local exchange for
T026 and authorized a metadata-only navigation check in AgentFactory.
[ADR-090](../../../docs/project/adr.md#local-service-exchange-and-office-navigation)
and [revision manifest](office.sha256). Use the existing offline environment
and set NODE_PATH to the installed Playwright modules directory.

```sh
shasum -a 256 -c specs/032-universal-projects/evidence/office.sha256
export PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 UV_OFFLINE=1 ALVEO_TEST_OFFICE_BROWSER=1
python -m pytest -q tests/test_universal*.py tests/test_{office,service}_exchange.py tests/integration/test_universal_evolution.py tests/integration/test_start*.py tests/contract/test_public_surfaces.py tests/integration/test_plugin_setup.py tests/integration/test_install_skill.py tests/contract/test_learning_evals.py tests/integration/test_*office*.py
```

311 passed in 129.93 seconds, no skips. Ruff and mypy passed on the affected
product modules. The documented exhibition was checked again after editing
the guide. The standalone sample from office_example.py was separately opened
offline in Chromium, checking three offices, active roles and both versions.

| Criterion | Marketplace | Video | Travel |
|---|---|---|---|
| 026 | Listing manifest reconciled once | MP4 inspected by a child process, short receipt blocked | Unconfirmed channel handoff blocks replay even under a different delivery ID |
| 027 | Catalogue team visible | Studio selected | Sales and promotion switch cleanly |
| 028 | Designer and analyst distinguishable | Editor and sound designer distinguishable | Waiting tour specialist displayed |
| 029 | Item selection restored | Episode and cut retained | Campaign restored across department and office changes |
| 030 | Two image versions with separate fingerprints | Review comment at 00:12 | Quote Q-25 and source revision |
| 031 | Correction returned to designer | Pause applied, editor target resolved | Same-name employees distinguished by identity |
| 032 | Pending decision counted once | Delayed work names its role | Stale offer visible without private fields |

T026 uses tests/test_service_exchange.py with separate Python consumers,
a disposable HOME, reviewed version 1 and owner-confirmed receipt import.
Each child checks actual selected file bytes against the manifest and writes
the final reference and byte count. No user files or network calls. Tests
cover broken directory sync, receipt changes between preview and commit,
partial and mismatched receipts, unknown outcomes and same-content retries.
The manifest alone conveys no permission to read an original file.
No marketplace API, media hosting service or social network was exercised.

T027–T032 use tests/test_universal_office.py for offline Chromium with a
360 px viewport, keyboard navigation, reduced motion and downloaded requests.
tests/test_office_exchange.py exercises the actual CLI chat protocol and
compares its summary to the HTML exported from the same private journal.
It rejects stale selections, foreign folders and ambiguous chat identities.
Historical offices retain observed risks and pending reviews with controls
disabled. Synthetic cases and live navigation are separate checks.

Independent review found noncanonical handoff verbs, missing directory sync,
content replay under another name, historical risk loss and loose revision
typing. Each was fixed and regression-tested. The reviewer rechecked the fixes.

## Live client check

A disposable in-memory office with the QA role used one authorized existing
AgentFactory chat. Chromium downloaded the Chat button request. The coordinator
matched the observed project and thread ID against the temporary mapping and
rechecked the current host listing. Codex returned navigated=true for both the
QA destination and return. No real project bindings persisted. No transcript
was opened for analysis and no message was sent. The editor journey above
uses fixture metadata. The host check covers navigation only.

OpenBot Desktop 0.95.0 passed local macOS signature verification outside
the restricted environment. The process was stopped, Local scripts session
files were absent and the installed build is outside the current adapter
allowlist. No OpenBot request or compatibility claim.
