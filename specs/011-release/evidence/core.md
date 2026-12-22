# Independent Core qualification

T010 verifies the release mechanism under ADR-027. The scoped release,
packaging, Linux runner, WSL evidence, scenario and legacy record tests
passed 105 checks. The independent macOS packaging job passed 62 checks and
both [installation checks](core-macos.jsonl). These local results confer
no publication authority.

## Candidate and scope

On 2026-12-13 the working checkout based on
`c701f804eca59e4d58c5ab3df12c2571ac9d81fc` included uncommitted changes.
The source fingerprint for the integrated runs was
`1aa710ae4bc033d659fda63e1fd254998f9f7f0863ad3f687f409e70f30518f1`.
The [Linux record](core-linux.json) includes the exact specification, plan,
script, cache and container inputs. See [ADR-027](../../../docs/project/adr.md#adr-027--independently-qualified-core-releases)
and the [review procedure](../../../docs/releases/README.md#core-releases).

Run the focused checks from the checkout with the locked test dependencies
and a populated offline uv cache.

```sh
python -m pytest -q tests/integration/test_release_gates.py \
    tests/contract/test_core_distribution.py tests/contract/test_core_scenarios.py \
    tests/contract/test_linux_core.py tests/contract/test_wsl_evidence.py \
    tests/acceptance/test_release_record.py
sh scripts/check_distribution.sh "$PRIVATE/dist" --core
sh scripts/scan_distribution.sh "$PRIVATE/dist/core"
sh scripts/verify_linux.sh arm64 --core
sh scripts/verify_linux.sh amd64 --core
```

The focused checks and packaging job overlap. Signed synthetic fixtures
exercise the review protocol only. The independent review found partial
collection, unmapped file failures and excluded mandatory cases could
contradict a passing summary. Regression checks now reject these cases,
source drift, changed live files, mismatched hosts and missing gates.
The release schema accepts the current Python development version. The
full profile also validates the protected WSL2 host report. The tests for
that report use synthetic data.

## Installation evidence

| Host | Environment | Base wheel and source archive |
| --- | --- | --- |
| [macOS ARM64](core-macos.jsonl) | Python 3.13.8, uv 0.11.7 | Both passed |
| [Linux ARM64](core-linux.arm64.jsonl) | Python 3.13.18, uv 0.13.14, local Docker | 11 tests and both installs passed |
| [Linux x86_64](core-linux.x86_64.jsonl) | Python 3.13.18, uv 0.13.14, local Docker under emulation | 11 tests and both installs passed |

All six installs verified SQLite 3.54.1 WAL support, scoped commands,
workspace portability, definition authoring, ledger, project references
and uninstall. A separate base-only wheel environment passed `uv pip check`
for all 16 installed packages, imported the schemas and read back all three
hosts' installation receipts. The wheel, sdist and constraints matched on
all three hosts. SBOM metadata varies by build, so each manifest has its
own digest.

The macOS build of version `0.1.0.dev0` had the following SHA-256 values.

```text
b2378c2a7e35660be5cdb0db1901e4e8db344b64ec0f214e0d293e8b7dd3f0e5  alveo_cli-0.1.0.dev0-py3-none-any.whl
6fba8dd7ca92d084eb3fb6cbe2156532e2ae067b5ee0dd539c125d184409ebf1  alveo_cli-0.1.0.dev0.tar.gz
daa6d7f39cc51b2534a1c50a032360fd10292cc794e942283b20ad2bf1a0505c  constraints.txt
c1d5190a1d9396f73ff59b20a0638b47ca8ea0a7a4d81af7cf0dde3cd8d8f4e7  sbom.cdx.json
09c66660a9c6a35be71342cb67ed7053129d211fb79b8672f0988faaa5081318  SHA256SUMS
```

The copied bundle passed verification against the recorded manifest pin.
Gitleaks 8.30.0 found no secrets in the bundle. Trivy 0.75.0 reported zero
Python vulnerabilities from its offline database updated 2026-12-12 at
13:08 UTC. Its warning about third-party SBOM coverage applies. These scans
exclude the optional Sidecar image and the repository history.

## Concurrent journal check

A separate security run on the earlier build failed the concurrent grant
reservation test once. Running that test in 500 fresh private directories
reproduced two false refusals. The failing file lookup observed a private
regular SQLite auxiliary inode with zero links during concurrent close.
ALVEO now checks the auxiliary pathname again once when the first link count
is zero. A missing auxiliary file follows the ordinary SQLite creation path.
The current entry still has to be owner-private, regular and singly linked.
The main database check is unchanged. No effect or transaction is retried.

All 12 new WAL and SHM rotation cases failed before the change. The storage
and grant suites then passed 84 checks. Independently exercised the same six
replacement cases for rollback journals. Two further runs of 500 concurrent
reservations each completed without a failure. The separate security suite
passed all 285 checks. Independent review confirmed the original hardlink,
owner and permission requirements remain enforced.

```sh
python -m pytest -q tests/contract/test_local_storage.py tests/security/test_grant_lifecycle.py
python -m pytest -q -rs tests/security
```

## Integrated runs

Run from the root with a separate offline environment per profile. For
the full local regression select the approved AI-DLC 2.12.0 executable,
runtime archive, upstream tree, Compose and offline Codex Skill probe as
described in the [qualification guide](../../../docs/releases/qualification.md).
Leave all live campaign variables unset.

```sh
uv sync --offline --locked --all-extras
uv run --offline --no-sync python scripts/verify_scenarios.py "$PRIVATE/core.json" --profile core
uv run --offline --no-sync python scripts/verify_scenarios.py "$PRIVATE/managed.json" --profile core-codex
uv run --offline --no-sync python scripts/verify_scenarios.py "$PRIVATE/full.json" --profile full --upstream "$REVIEWED_AIDLC_TREE"
```

| Scope | Result on the same candidate |
| --- | --- |
| [Core](core-suite.json) | Exit 0. All 13 local journeys passed. 2,262 passed, zero skipped. The report lists 15 excluded host, deployment and native cases. |
| [Core with Codex](core-codex-unavailable.json) | Expected exit 1 before pytest. The four required signed observations were absent. |
| [Full local regression](core-full-regression.json) | Exit 0. All 13 local journeys passed. 2,267 passed, 10 live tests skipped. Verified 33 upstream stages. No live campaign. |

The installed base wheel recomputed the candidate digest, validated the
Core report with `verify_suite` and matched all installation results with
`verify_installations`. Ruff checks and formatting, mypy on 193 source files,
the Sidecar schema comparison and Git whitespace checks passed.

No hosted CI, release signing or publication was performed. A named release
still requires the independent review, trusted artifact signature or
attestation, pinned release plan and separate owner decision. The remaining
[full qualification gaps](integrated-journeys.md#outstanding-gates) and
[image scan](installed-distributions.md#runtime-image) remain open.
