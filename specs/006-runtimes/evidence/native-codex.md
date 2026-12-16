# T006 · Native Codex observation

On 2026-12-12 the owner authorized OpenAI testing. The live test used
synthetic prompts, an isolated working folder and a temporary account
profile referencing native sign-in. No project files or actual customer
data were submitted. The account reference was removed at exit. No vendor
installation in PATH was changed. The 0.46.0 installation and the separate
0.177.3 bundled executable did not supply the tested binary.

The [official 0.175.0 release](https://github.com/openai/codex/releases/tag/rust-v0.175.0)
archive for aarch64-apple-darwin matched GitHub's published SHA-256
`256570f8e2078e860bf28b03edd0f4494f30423a7ac87dfd6c4ea1263b263c3d`.
The extracted executable passed strict code-signature verification and
matched SHA-256 `6cfdeff82cf52e5495ccb87d4a319c212f8e1f547c80eb085fba5845598a28b8`.
The test checked the version again at dispatch.

## Observations

The initial default worker could not start with native profile writes
denied. A disposable private profile isolated CLI state. The outer macOS
profile blocked reading user data and mounted volumes, except for native
authentication and its locks. It specifically denied a sibling synthetic
schema. A control read succeeded. Both the operating system reader and
the real CLI were denied access to the sibling. Codex exited 1 before
starting a turn. The profile did not implement full egress isolation.
Shell, unified execution, apps, hooks, plugins, shell snapshot, subagents,
Code Mode host and web search were disabled for this test.

The [native test](../../../tests/live/runtimes/test_codex.py) passed in
8.89 seconds with CPython 3.13.8 on Darwin ARM64. Both JSONL responses
used the adapter's proposal schema. The separate native last-message
files matched the validated proposals. The resumed CLI reported the same
UUID. Counters below are provider observations and may include prior
turns. They must not be added as an estimate of charges.

| Call | Exit | Input | Output | JSONL SHA-256 |
| --- | --- | --- | --- | --- |
| New | 0 | 11925 | 23 | `57140f06a17f816366d7225ceb18018a575e55af3b96a1a5e2e619b080f83cfa` |
| Resume | 0 | 23900 | 46 | `618a08504c63a021f71e98d381bea78077399b31ebf37d7389817c066c7c59c0` |

The runner terminated a third CLI process group at the observed turn
start and received exit 1. Remote cancellation and remote billing state
remain unknown. No session UUID or credential is retained in this report.
Independent review prompted the direct CLI denial, native file comparison
and active-turn cancellation checks. This test covers FR-006-003,
FR-006-005 and FR-006-009 at the native interface. It does not qualify
general worker confinement or authorize managed dispatch.

## Reproduction

Use an owner-approved disposable macOS ARM64 worker with the exact executable,
a dedicated private HOME containing an already provisioned native Codex profile,
and a reviewed macOS sandbox profile. It must deny reading the file supplied
by the `DENIED` parameter, isolate other user files and allow the synthetic
working folder. The runner compares the profile bytes with a separate
operator-provided SHA-256. No account data belongs in the checkout.
Expect actual provider usage. Run only on an authorized account.

```sh
ALVEO_TEST_CODEX_NATIVE=approved-disposable-worker \
ALVEO_TEST_CODEX_BINARY="$PINNED_EXECUTABLE" ALVEO_TEST_CODEX_HOME="$WORKER_HOME" \
ALVEO_TEST_CODEX_BOUNDARY="$PROFILE" ALVEO_TEST_BOUNDARY_SHA256="$REVIEWED_SHA256" \
.venv/bin/pytest -q -s tests/live/runtimes/test_codex.py::test_pinned_native_cli_on_disposable_worker
```

```text
d19a3e3de0ba55d2e0968181a9511211694bcea9ca1a6101abdd08909a0e7a30  tests/live/runtimes/test_codex.py
cc64147c1804126a0e61b7c2ff2289d60c035cd40104e4d7d187d6e8f03ee267  src/alveo/providers/runtimes/codex.py
f74070e26e6e7f0141fda906f336e3817700922740bd0b1e8738785692419274  src/alveo/providers/runtimes/headless.py
946714d6236b0255022d550d7ebf3284e08cad94aeb8667f6b3a42401ba59f8d  src/alveo/providers/runtimes/_wire.py
7156e1702807a824b034c2234aed8f28471a4317046791292d0200d4f1e5e05f  src/alveo/providers/runtimes/_proposal.py
58180d6f13fd149300d8faa145c5040f7b757a1d7c2db6d51afd330aa5a7848c  specs/006-runtimes/spec.md
3e84c612a55f2eba1e034f3f1f8589ffc54b0759ca64d31256d79f932bd9100b  specs/006-runtimes/plan.md
```

## Core alpha candidate recheck on 2026-12-13

The [PR 1 source](https://github.com/pvelp/alveo/commit/b0c95e1fb746f391fdb76affdc344110c7968ac7)
matched candidate SHA-256 `3698f59100dfcf713c88dc2f46b9c0847aedcb0919e1b68586ce46aae492b915`
before and after the synthetic code checks. These additional observations
used CPython 3.13.18, macOS ARM64 and the signed 0.175.0 executable identified
above. No customer files or project source were included in the tasks.

The native test passed in 9.40 seconds. The CLI refused the sibling schema
with exit 1. Both structured artifacts matched the native response files.
Resume preserved the session. Local termination after turn start returned
exit 1. Remote cancellation remains unknown. The two offline Skill tests
passed separately. Only the selected root saw the approved Skill and
withdrawal removed it. A stale registry generation was rejected.

For FR-006-014 a disposable harness exercised the actual change and review
prompts, Codex wrapping, native adapter, code decoder, response validation
and offline Docker test runner on two separate synthetic tasks. Each
ephemeral turn used a fresh temporary profile referencing native login.
The CLI denial check preceded each request. The runner used the pinned
ARM64 image in Docker 28.5.1.

1. The original `seat.py` rejected seat 12. Two unittest cases exercised
   1, 6, 12, 0 and 13. The baseline failed. Codex changed the upper bound
   from `< 12` to `<= 12` in the sole editable file. Both tests then passed.
   The generated patch SHA-256 was
   `64e3ec31b961ea718d12070fae914cc42ea7231f912f375799a5117293e555ef`.
2. The supplied `age.py` proposal allowed free travel through age 6 for an
   under-six policy. The existing test covering ages 5 and 9 passed.
   Codex requested changes at line 2 and identified age 6. Adding that
   assertion reproduced the failure. Changing the comparison to `< 6`
   made the test pass.

| Turn | Input | Output | JSONL SHA-256 |
| --- | ---: | ---: | --- |
| New | 11922 | 23 | `dcea513c728ad45a50c31041ca4534d1cd6e19bbd75e5c7db1fd02014b7c5296` |
| Resume | 23894 | 46 | `fa5736e64a485fb26dc63a6185db08174c2251909890a9f37f8a19e241e09aa2` |
| Change | 12048 | 58 | `7d3aaf37a50961af4df8728e9be47b2e9922a6243772a9cc4ad6d44da9a66ca3` |
| Review | 12077 | 116 | `bb9e65c7952e22f445c94574d680c8537476af644c076890d5ae00df09b8fc80` |

These are native observations only. The dedicated operator login, managed
dispatch, egress confinement and independent signed campaign remain
unverified. No live OpenBot request was sent. T018 remains open for a real
product cycle through both authorized clients.

## Real project readback on 2026-12-15

Partial T018 exercise with the owner-selected existing Astro site. The
private project journal retained one reviewed integrated patch from the
earlier Codex employee chats. The fresh installed wheel recognized the
existing task, two bound employees and coordinator. Its patch and completion
preview matched the development CLI. No new model requests were made.

The temporary checkout contained the selected existing page, manifest and
lockfile. The previously approved change and four tests were extracted
from the exact reviewed patch after checking its digest. Node 24 in
offline Docker passed all four cases. The offline Astro builder checked
266 local packages and produced one page. The current page did not yet
import the new helper. This is separate from verifying published collections
on the site.

The installed and development office snapshots agreed on activity, work,
queue and employees. Their per-export session markers differed as intended.
Offline Chromium displayed the frontend patch and reviewer approval.
The first attempted startup with explicit chat-only roles required a host
binding. A repeat with the existing host binding preserved a different
project Skill and refused replacement. The supported continuation was
`team resume`, followed by the separate acceptance preview. Applying the
proposed checklist edit in memory made the next dependency eligible and
retained the manual design gate. The original source and checklist were
unchanged.

The read-only client check recognized an explicitly selected Codex
0.175.0 binary and OpenBot Desktop 0.89.0. No authenticated worker
or Desktop recipient was selected. This exercise cannot qualify the
real two-client campaign, project mutation, or publication.
