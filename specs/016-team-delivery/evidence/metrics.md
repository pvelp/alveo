# T009 · Delivery efficiency in Office

[FR-016-009 / SC-016-009](../spec.md) · [Plan](../plan.md) · [Paired measurement protocol](../../014-universal-integration/measurements.md)

On 2026-12-19 UTC the local comparison used synthetic pairs. No hosted campaign, model, real project, participant data or background measurement was involved. These checks establish accounting and display behavior only. They provide no estimate of real-world savings.

## Operator workflow

Use [the existing Office export](../../../docs/office.md#compare-delivery-measurements) with one opt-in campaign at a time. From the project root, choose a new private HTML filename and supply the 014 input array on stdin.

```sh
alveo team office --store "$STORE" --output "$PRIVATE/measured.html" \
  --measurements < "$PRIVATE/pairs.json"
```

Open **Efficiency**. Read the matched count, each acceptance fraction and the defect comparison before comparing times. Each milestone shows the median and 90th percentile among observed values, with coverage against all attempts. Unknown revision counts stay outside the first-pass denominator. Time per acceptance includes failed effort and is unknown without acceptances. The input is optional. Only the original HTML contains campaign summaries. Imported snapshots cannot inherit them.

The [Markdown and JSON reports](../../014-universal-integration/measurements.md#review-a-paired-campaign) use the same validated inputs and aggregation. Neither accepts duplicate keys or campaign totals outside browser integer precision. The Office summary omits raw pairs. The last eight context error counts retain their original order.

## Verification

The new tests first reproduced missing Office detail, unsafe aggregate precision and an absent milestone on the mobile panel. The separate comparison test then caught missing warnings when one arm accepted fewer tasks and the other had more defects. Independent review pointed out that very small positive times rounded to zero in Markdown. A failing one-millisecond example now passes with a lower-than-display-unit marker. The reviewer rechecked the final changes and independently passed the 24 delivery tests.

On macOS ARM64, Python 3.13.8, pytest 9.2.0, Node 24.10.0 and Playwright 1.58.2, 33 tests passed in 55.66 seconds. The browser test used local Chromium with networking disabled for the new 360-pixel case. The sandbox blocked Chromium startup, so the browser run used the approved local environment. Ruff 0.17.7, mypy 2.4.1 and both Node syntax checks passed.

```sh
# Set NODE_PATH to the installed Playwright module directory.
ALVEO_OFFICE_PLAYWRIGHT=1 UV_OFFLINE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 \
  .venv/bin/python -m pytest -p no:cacheprovider -q --tb=short \
  tests/acceptance/test_delivery_metrics.py tests/integration/test_office_dashboard.py \
  tests/acceptance/test_office_browser.py
files=(src/alveo/ui/measurements.py tests/acceptance/{test_delivery_metrics,benchmark_delivery}.py)
.venv/bin/ruff check "${files[@]}"
.venv/bin/ruff format --check "${files[@]}"
.venv/bin/mypy src/alveo/ui/measurements.py
node --check src/alveo/ui/dashboard.js
node --check tests/acceptance/efficiency.cjs
shasum -a 256 "${files[@]}" src/alveo/ui/dashboard.js tests/acceptance/efficiency.cjs
```

SHA-256 of the reviewed files in command order follows.

```text
d5c7c9941cc4875fe8a2f48bbe376bb26c0b84b0226e581faf7afb7a58173bf2  src/alveo/ui/measurements.py
28b2b432c0461d9c2697ff4d2d0a9f40546b0c82671ea555319a5e0d06de47cb  tests/acceptance/test_delivery_metrics.py
ea6ef256866b33ed34b6b0ef6f0d825965a998520b3524fee26bd946d1d6d28b  tests/acceptance/benchmark_delivery.py
e963b181cfec3c1d6cf33b247f59834779722a88216dc85699d484b468fd9975  src/alveo/ui/dashboard.js
f6ca0e1e86f38fc8ff77de8d8a772d115aa9cbd7e704c3b5df664b8cab2d6943  tests/acceptance/efficiency.cjs
```
