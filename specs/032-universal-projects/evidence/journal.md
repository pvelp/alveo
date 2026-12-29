# T043 · Preserve existing project history

On 2026-12-27 the local reproduction used two synthetic projects in an isolated
home. A duplicated revision in the first project survived until a write to the
second one. The old reader selected the final value and discarded the other
one when writing the whole store. Native Office also confirmed a draft when
the draft list had duplicate keys. The first corrected test selection failed
20 of 22 cases against that behavior.

The reader checks the entire JSON document before returning any workspace.
The transaction checks the original file again before replacing it under the
existing lock. An operator should stop writers and preserve the original file
before inspecting a verified backup. No automatic repair or project migration
is performed. A process ignoring the lock can still race the final filesystem
operation. This check detects observed changes and does not provide external
file versioning.

## Verification

The 29 integration cases passed on macOS ARM64 under CPython 3.13.8.
The independent review reproduced decimal underflow and rounding on the
first fix. Four new negative cases failed before the follow-up correction.
A second review confirmed preservation of the original bytes and successful
recovery. Tests also cover UTF-8 and Unicode escapes, duplicate identifiers
and nested keys, non-finite numbers, excessive nesting, a valid multi-MiB
store, the 16 MiB ceiling and a real private software Office. Six concurrent
creations preserved the original project and all six new ones. Replacement,
same-length edit, removal, appearance and changed permissions during a
write all prevented replacement. Failed flush and rename preserved the prior
file, cleaned up the temporary file and allowed a fresh retry.

The following 309-test selection includes those 29 cases. Ruff and the
package-wide type check passed. The fifth Core journey requires this file.
All projects and clients were temporary. No external actions were exercised.

```sh
python -I -m pytest -q tests/integration/test_workspace_integrity.py \
  tests/integration/test_project_office.py tests/integration/test_company_office.py \
  tests/test_universal_{start,business}.py tests/test_company_{intake,dashboard,replay}.py \
  tests/test_{daily_brief,business_reports}.py tests/contract/test_core_scenarios.py \
  tests/test_live_office.py
```
