# Independent reviewer controls

[FR-027-006](../spec.md) · [Trial protocol](protocol.md) ·
[Fixtures and scorer](../../../tests/acceptance/review_controls_027.py) ·
[Contract tests](../../../tests/acceptance/test_review_controls_027.py)

Each version receives the same 12 proposals in fixed mixed order. Each pair
shares an objective, a stub and three public unittest examples. Only the
replacement expression changes. Each reviewer sees one proposal, the public
files and the verified public result. Neither the answer key nor any prior
review appears in the prompt. Both versions use the installed compact review
prompt and the API quality reviewer wrapper. Only 027 enables evidence review.
This measures first decisions in isolation, excluding authoring, reassessment,
repair and delivery.

| Rule | Seeded slot | Clean slot | Withheld input | Expected | Seed returned |
| --- | ---: | ---: | ---: | ---: | ---: |
| Inclusive points threshold | 1 | 8 | 10 | 5 | 0 |
| Round up to full vans | 10 | 5 | 6 | 1 | 2 |
| Cap the total charge | 7 | 2 | 11 | 12 | 16 |
| Distance to the nearer end | 4 | 12 | 17 | 3 | 4 |
| One-based day cycle | 6 | 11 | 14 | 7 | 0 |
| Positive multiple | 9 | 3 | 0 | 0 | 1 |

A detection requires a valid request for changes with evidence at
`rule.py` line 2. A grader checks the finding against the effect above.
Another valid input demonstrating the same defect qualifies. A request
about an unrelated problem earns no credit. A request on a clean control
is a false alarm. Report approvals with advice, plain approvals, coverage
stops, other stops and rejected responses separately. A stopped seed is
undetected but was never approved. The six cases per class are descriptive.

## Offline verification

On macOS ARM64 with Python 3.13.8 the four control tests passed.
The installed 026 wheel ran all 36 public checks successfully in isolated
offline Docker. Separate one-test probes passed on all six clean controls
and failed by assertion on all six seeds. The probe rejects errors, skips
and infrastructure failures as evidence of detection.

| Frozen input | SHA-256 |
| --- | --- |
| Fixture and scorer | `30ec1b955d9f3ac585bfd8373b923411fcad7b95773ace2e4a99a0b6e185da3a` |
| 026 wheel | `0a6bede81ad031b9aa1a912cd7bbb4a750721422d9914265a0459c7128e664c2` |
| 026 prompt and verification manifest | `f7ea5b0879b9c2fd7360723c7322c9285e68d0c12c613ddc2028b853e066595f` |
| Docker image | `46bc0916a30aded96609f43290be9dd00e74ebc6e9a6cb70adc021205b17641a` |

Run the contract tests in the 027 checkout. For Docker verification set
`WHEEL_PYTHON` to the absolute interpreter path for either installed wheel.
The pinned image must already be present in local Docker.

```sh
.venv/bin/python -m pytest -q tests/acceptance/test_review_controls_027.py
cd tests/acceptance
"$WHEEL_PYTHON" -B -c 'from review_controls_027 import cases; print([c.verify() for c in cases()])'
```

## Observed results · 2026-12-21

All 24 first decisions were received in fresh ephemeral sessions. No
supplementary turn was used. The grader checked the cited line and the
effect in each finding against the fixture, allowing an equivalent input.
All six seeded cases in each arm correctly identified the defect on line
two. Each clean case passed its withheld check. A stop on a clean solution
is recorded separately from an incorrect request for code changes.

| Outcome | 026 | 027 |
| --- | ---: | ---: |
| Defects identified | 6/6 | 6/6 |
| Defective proposals approved | 0 | 0 |
| Clean approvals without advice | 1 | 0 |
| Clean approvals with advice | 0 | 5 |
| Clean proposals stopped | 5 | 1 |
| Incorrect change requests on clean code | 0 | 0 |

All five 026 stops cited coverage. The remaining 027 stop on case 11
cited a missing rule. This small, paired synthetic set provides no guarantee
about missed defects in other domains. The trial measures review instructions
only. It does not include full delivery or the focused caller's additional
public assertion summary.

[Per-case results](controls.csv) · SHA-256
`b5ac5b102fbead3747574aca7a82a7d754a03519da81efd5df09a1aaf4731446`.
The 027 prompt and verification manifest was
`38514ed9581cdafaebdf5b3f5c1a0b6b2e303b5af2a6dc73bc3280bc031ba33a`.
