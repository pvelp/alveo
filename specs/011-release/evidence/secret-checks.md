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
read. The open secret scanning alert count was zero at that check. The
[hosted Verify runs](https://github.com/pvelp/alveo/actions/workflows/verify.yml)
record remote checks per revision. Local and hosted verification are
separate from release qualification.
