# Scoped client code delivery on macOS ARM64

On 2026-12-13, FR-006-014 and SC-006-006 were exercised under
[ADR-029](../../../docs/project/adr.md#adr-029--scoped-code-proposals-and-independent-client-review).
See the [operator guide](../../../docs/client-delivery.md#review-a-python-change)
for the scope, prerequisites and commands.

## T019 and T020

The contract suites in `tests/contract/runtimes/` passed. The 70 cases in
`test_code_contract.py` include a real Git patch round trip. The 25 cases
in `test_code_transport.py` exercise structured replies through disposable
CLI processes and a loopback server. They cover malformed responses and
the separation from ordinary text delivery. The actual Codex 0.175.0
macOS binary completed offline schema access and denial checks under
a network-denying profile using an empty login placeholder. The authorization
callback intentionally stopped it before a model request. The earlier
[manual Codex observation](manual-codex.md) concerns a different transport.

## T021

21 runner contracts passed. Running
`python tests/contract/runtimes/test_testbox.py` separately used the
pinned Linux ARM64 image, Python 3.13.18 and local Docker Desktop.
The positive case checked the non-root UID, absent network route,
absent host variable and socket, read-only root and writable temporary
space. A failing assertion and a skip both produced failed receipts,
despite output claiming success. Image preflight succeeded. These checks
do not establish independent test attestation.

## T022

Nine integration tests in `tests/integration/runtimes/test_code_delivery.py`
passed. Both orders use disposable provider fixtures. Negative cases cover
stale sources, unauthorized edits, modified evidence, review size, unavailable
Docker, duplicate dispatch and distinct advisory authority. Independent
review led to binding code claims to their full payload and parent, reserving
review capacity before tests and separating reviewer identity.

A separate synthetic CLI run used a locally supplied proposal through
the Codex process fixture, real offline Docker and one authorized request
to a dedicated OpenBot Desktop 0.88.0 agent. Local scripts discovery, a
single POST, status polling and read-only receipt replay succeeded. The
1,298-byte review prompt had SHA-256
`eac2d03d08e44386be135afe4fdb1f4d3838386000905edaaeba0d9c9403ff32`.
The supplied clamp function passed one test covering -3, 50 and 150.
Desktop requested changes, identifying incorrect behavior at zero and
missing boundary tests. With assertions for 0 and 100 the original failed
and the corrected return passed in two separate real containers. The
checkout was unchanged and acceptance remained false. This observation
predates the final receipt and preflight refinements. No second request
was made. T018 still requires a real project with authenticated clients
and independent review.

## Installation checks

`sh scripts/check_distribution.sh <empty-directory> --core` passed 62
packaging checks, built the wheel and source distribution, and smoke-tested
both with isolated uv tool installations. All four inventory checksums
verified. In a separate fresh environment, installing the wheel with
the registry extra and pytest 9.2.0 then running the nine CLI integration
tests against the installed package passed. The local wheel SHA-256 was
`33716504f38d680d99b70fff9cd95e2999c57506e9b8793984b9d4eba1d9db2d`.

## Core regression

The final offline Core profile passed 2,484 tests with Python 3.13.8
and SQLite 3.54.1. The candidate remained unchanged before and after the
run at SHA-256 `43d194bdcf218b2a755aec1be9715035e0f7d700d6e41a392203550938f95353`.
Ruff, formatting, mypy, sidecar schema generation checks and Git diff
whitespace checks passed. This profile excludes live qualification.
