# Starter Power catalog

`alveo registry catalog --json` lists each packaged Power, the transitive
`requested_permissions` calculated by the Power compiler, and exact component paths and hashes.
The manifest's `permissions` field contains its direct requests. Every profile requires owner
review. Activation requires separate policy grants and a qualified execution profile.

Each starter declares a memory ceiling in MiB, a wall-time ceiling in seconds, and a parallel agent
limit. Requests below target the local project. All profiles through Research compose Local Review,
which requests `artifact.read`. Personal Finance composes Local Finance Reports, which requests
`finance.reconcile`, `finance.report` and `finance.schedule` for the owner-local ledger.

| Profile | Full permission requests | Memory (MiB) | Wall time (s) | Parallel agents |
| --- | --- | ---: | ---: | ---: |
| Python Engineering | `artifact.read`, `dependency.inspect` | 512 | 1200 | 2 |
| TypeScript Engineering | `artifact.read`, `contract.inspect`, `dependency.inspect` | 768 | 1200 | 2 |
| DevSecOps | `artifact.read`, `configuration.inspect`, `dependency.inspect` | 256 | 900 | 1 |
| MCP Security | `artifact.read`, `configuration.inspect`, `contract.inspect` | 256 | 600 | 1 |
| Architecture | `artifact.read`, `contract.read` | 384 | 1200 | 2 |
| QA | `artifact.read`, `contract.read` | 512 | 1200 | 2 |
| Documentation | `artifact.read`, `project-docs.read` | 256 | 900 | 1 |
| Marketing | `approved-content.read`, `artifact.read` | 256 | 900 | 1 |
| Support | `approved-content.read`, `artifact.read` | 256 | 600 | 1 |
| Research | `artifact.read`, `research-input.read` | 384 | 1200 | 2 |
| Personal Finance | `finance.reconcile`, `finance.report`, `finance.schedule` | 256 | 600 | 1 |

The security profiles inspect approved local material and return defensive review evidence.
Personal Finance reports, reconciles and schedules local ledger summaries. Its ceiling describes
the proposed Power execution profile. The foreground report scheduler has its own explicit bounds.
