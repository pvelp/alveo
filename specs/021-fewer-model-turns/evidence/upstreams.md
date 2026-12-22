# Reuse assessment · 2026-12-21

[Feature 021](../spec.md) · [Integration audit](../../../docs/project/integrations.md)

Two independent static inspections. No upstream code ran. No content was
installed, copied into the catalog or enabled. These sources inform the
design of optional capabilities. Neither is required to run Balanced.

## NVIDIA Open Computer Agent

Reviewed [v0.0.1](https://github.com/NVIDIA/NOCA/releases/tag/v0.0.1)
at `9f8e5467dd15b950cb00017c225e88d0e4275787` and compared the inspected
agent sources with `ccf20b80fa8633a611d3690a40a612aca763dc09`.

- **First choice for ALVEO** · When an otherwise complete review omits a
  receipt reference, show the reviewer eligible identifiers from this
  revision. [NOCA checks completion](https://github.com/NVIDIA/NOCA/blob/9f8e5467dd15b950cb00017c225e88d0e4275787/agent/src/noca_agent/orchestrator.py#L48-L82)
  and [bounds evidence corrections](https://github.com/NVIDIA/NOCA/blob/9f8e5467dd15b950cb00017c225e88d0e4275787/agent/src/noca_agent/orchestrator.py#L925-L977).
  A correction would preserve completed tests and avoid returning sound
  code to its author. Require an attributable reviewer response under an
  approved grant. Keep absent tests, failed checks, missing analysis,
  changed inputs and unknown effects blocking. ALVEO currently requires
  evidence on findings. A receipt picker would be a separate feature.
- **Long running tasks** · A [compact ledger](https://github.com/NVIDIA/NOCA/blob/9f8e5467dd15b950cb00017c225e88d0e4275787/agent/src/noca_agent/ledger.py#L40-L92)
  with dependency-aware invalidation could be a projection of the current
  ALVEO journal. Reuse existing reservations and the canonical backlog.
  Do not introduce a second scheduler or state database.
- **Desktop automation** · Keep offline Playwright for web checks.
  [NVIDIA's architecture](https://docs.nvidia.com/noca/docs/overview)
  isolates the agent in OpenShell while target controllers act in a
  separate user session. Access to a real desktop would expand authority.
  If a native GUI use case arises, first evaluate the [Lite client](https://github.com/NVIDIA/NOCA/blob/9f8e5467dd15b950cb00017c225e88d0e4275787/agent/docs/guides/lite.md)
  behind an optional broker on a disposable VM. Require observation only,
  synthetic data, private screenshot retention, explicit error handling
  and no retry of uncertain actions. This would require its own decision.

## Community cybersecurity skills

Reviewed [project provenance](https://github.com/mukul975/Anthropic-Cybersecurity-Skills/blob/87435c9b130524649ac81fbc06a886d074600ba5/README.md#L26-L42)
and two defensive examples at `87435c9b130524649ac81fbc06a886d074600ba5`.
The maintainer is independent of Anthropic. No conclusion about the
remaining collection follows from this sample.

| Existing role | Procedure worth evaluating | Synthetic acceptance check |
|---|---|---|
| AppSec | Use the [threat modeling structure](https://github.com/mukul975/Anthropic-Cybersecurity-Skills/blob/87435c9b130524649ac81fbc06a886d074600ba5/skills/performing-threat-modeling-with-owasp-threat-dragon/SKILL.md#L106-L153) to connect declared data flows, trust boundaries, controls and residual risk. | Identify an unintended write grant in a read-only design, cite the schema and suggest a correction without using the tool. |
| DevOps | Use the [inventory review criteria](https://github.com/mukul975/Anthropic-Cybersecurity-Skills/blob/87435c9b130524649ac81fbc06a886d074600ba5/skills/generating-and-analyzing-sboms/SKILL.md#L169-L185) to compare a supplied SBOM with a lockfile and platform build receipts. | Catch a missing component or digest mismatch and withhold qualification. No signing or publication. |

The examples have companion scripts and extra top-level metadata (such
as domain and tags). Check the [local schema](../../../src/alveo/domain/skills.py)
and [portable projection](../../../src/alveo/registry/portable.py) before
any adaptation. The existing [role plan](../../016-team-delivery/agent-plan.md)
and [Power catalog](../../../docs/power-catalog.md) support local inspection.
Use original text-only guidance, no bundled scripts or new tools. Compare
against existing guidance with identical permissions, positive, clean and
refusal cases, withheld fixtures and independent grading. Measure missed
risks, false alarms, evidence quality and additional turns before adoption.

## Redistribution

[NOCA](https://github.com/NVIDIA/NOCA/blob/9f8e5467dd15b950cb00017c225e88d0e4275787/LICENSE)
and the [skills library](https://github.com/mukul975/Anthropic-Cybersecurity-Skills/blob/87435c9b130524649ac81fbc06a886d074600ba5/LICENSE#L89-L119)
use Apache-2.0. For redistribution, include the license, retain applicable
attribution and NOTICE material and mark changed files. Check embedded
material, images and [third-party terms](https://github.com/NVIDIA/NOCA/blob/9f8e5467dd15b950cb00017c225e88d0e4275787/THIRD_PARTY_NOTICES.md)
separately. Pin and review any future import before it reaches users.
