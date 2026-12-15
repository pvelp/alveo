# Verified delivery and checklist preview

On 2026-12-15 44 tests passed in 62.85 seconds on macOS ARM64,
Python 3.13.8. The focused run used an offline uv cache.

```sh
.venv/bin/python -m pytest -q tests/integration/test_chat_accept.py \
  tests/integration/test_coordinator_waves.py
```

T020 initially failed on the missing option. Independent review identified
two potential stale reads. Tests changed the checklist during and after the
second read and reproduced both failures before correction. The preview
checks the task artifact hash and revalidates the integration across reads.
It preserves the UTF-8 BOM, CRLF and unrelated rows, derives two IDs from a
single reviewed integration and rejects standalone requests. Digests for
ordinary patch application cannot authorize completion or vice versa.

The projected checklist feeds a read-only sequence using outstanding work
from the current journal. The test confirmed the subsequent task appeared
only in the projection. No next-wave grant was created. T021 remains open.

## Capacity regression

The [2026-12-15 focused retest](../../005-orchestration/evidence/coordinator-waves.md#mixed-prerequisites-and-delivery-holds)
reproduced a forecast of six parallel tasks for a three-person roster.
The completion projection now uses the same limit as resume. A separate
read-only check of an existing project produced identical complete previews
from the checkout and the installed wheel. The proposed checklist remained
unchanged and the new files absent. No acceptance or task write was inferred.
