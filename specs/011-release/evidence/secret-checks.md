# Contributor secret checks

On 2026-12-13, the macOS ARM64 host verified the official MongoDB
Kingfisher 2.22.0 Darwin ARM64 archive against SHA-256
`4327402e4a8371ecef1c75436e7826f7f31ba03982c37a11e6f005ead5e7fde3`.
An isolated repository accepted a clean initial commit, rejected an
artificial token staged before a clean working-tree edit, kept the value
out of logs and accepted the corrected index. Installation was idempotent
and refused to replace a different hook. The current Core package passed
the offline distribution secret check.

The historical finding at line 90 in
`tests/contract/runtimes/test_code_contract.py` in commit `7ae7a6f` is a
synthetic localhost URL. The offline history check recognizes only that
reviewed fingerprint. The negative test still supplies the same bytes.
The staged and artifact checks have no exceptions.

Both GitHub repository controls were enabled and confirmed via a separate
read. The open secret scanning alert count was zero at that check. A local
snapshot of 676 tracked and non-ignored untracked files passed the offline
scan without the history exception. No tracked files matched ignore rules.

The [GitHub Actions Kingfisher job](https://github.com/pvelp/alveo/actions/runs/49128855515/job/151126936477)
passed on Ubuntu for `543a74e`. It verified the Linux archive checksum,
scanned history reachable from HEAD and passed the clean and staged-secret
commit tests. This covers the contributor checks in T011. Release
qualification remains separate under T005.

## T012 hosted checks

Local Trivy 0.75.0 identified 55 packages in the product lock and 46
in the tooling lock. The report tests reject missing inventories and
exercise fixable and unfixed findings. The [Verify workflow](https://github.com/pvelp/alveo/actions/workflows/verify.yml)
records CodeQL analysis and both Trivy scans per revision.

The [first hosted security run](https://github.com/pvelp/alveo/actions/runs/49130316226)
on `a887cfa` uploaded Python and Actions results. CodeQL reported four
Python alerts. Trivy counted 101 dependency entries and 1,425 entries in
the example image. Its gate rejected the image on 18 fixable high or
critical records. This is negative evidence for the original image and
positive evidence for the gate. The source changes explicitly set the
TLS floor, recognize both comment endings and use private modes in two
test wrappers. The example now copies only the managed interpreter,
installed environment and demo into the pinned Sidecar runtime base.
The image job checks the resulting inventory and starts the same image
on isolated loopback for the health check and AG-UI smoke test.

On `a4343c7`, both [Python](https://github.com/pvelp/alveo/actions/runs/49130962798/job/151133812881)
and [Actions](https://github.com/pvelp/alveo/actions/runs/49130962798/job/151133812938)
returned zero CodeQL results. The [lock scans](https://github.com/pvelp/alveo/actions/runs/49130962798/job/151133812911)
reported no vulnerabilities. The [image check](https://github.com/pvelp/alveo/actions/runs/49130962798/job/151133813023)
counted 39 packages, with no critical or high findings. Its remaining 41
records covered 20 distinct IDs without a reported fixed version. The
same image passed the authenticated AG-UI check. These observations cover
the security jobs only. The Core suite also needs to account for the new
local Dockerfile contract separately from the two opt-in host checks.
