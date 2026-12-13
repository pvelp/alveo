# T015 native AI-DLC qualification

FR-005-015 was exercised on 2026-12-12 with Darwin arm64, CPython 3.13.8,
SQLite 3.54.1 and pytest 9.2.0. All **48 tests passed**, comprising 16 upstream
adapter cases and 32 existing lifecycle and canonical provider cases. Ruff lint,
format and strict mypy checks passed for the changed providers.

## Official CLI check

The owner authorized temporary [AWS Labs AI-DLC 2.12.0 release](https://github.com/awslabs/aidlc-workflows/releases/tag/v2.12.0)
verification against a synthetic plugin. GitHub CLI attestation verification of
`checksums.txt` succeeded using the published bundle, repository
`awslabs/aidlc-workflows`, signer workflow `.github/workflows/release.yml`,
source `refs/tags/v2.12.0` and commit
`a278ff752ef08068e491adaebd191767e4e203d9`. The checked version manifest,
binary and runtime matched their checksums and published sizes. The standalone
binary alone lacked the bundled compose template. The release's offline
`system lifecycle install-apply` populated a temporary private installation
with a temporary HOME. No global installation or project plugin activation occurred.

The opt-in test checked the executable and archive digests and every file listed
in the pinned installed runtime inventory. The real `aidlc version` printed
`aidlc 2.12.0 (runtime 2.12.0)`. The real `plugin validate <root> --json`
returned exit 0 and a valid verdict for a minimal inert manifest, then exit 1
with findings for an invalid manifest. Both responses passed through the
provider's evidence parser. The manifest remained unchanged in each invocation.

Reproduce with a separately approved release installation and its matching archive.
An absent binary is reported as a skipped live check.

```sh
ALVEO_TEST_AIDLC_BINARY="$AIDLC_INSTALL_ROOT/versions/2.12.0/aidlc" \
ALVEO_TEST_AIDLC_RUNTIME="$RELEASE_DIR/aidlc-runtime-2.12.0.tar.gz" \
.venv/bin/pytest -q tests/integration/test_aidlc_upstream_contract.py \
  tests/integration/test_aidlc_spec_kit_authority.py tests/orchestration/test_aidlc_lifecycle.py
```

## Isolated contract checks

The [upstream Sensor protocol](https://github.com/awslabs/aidlc-workflows/blob/v2.12.0/core/tools/aidlc-sensor.ts)
fixtures covered a zero-exit failure, a clean unnoted pass, unavailable tools,
budget overrides, malformed or duplicate fields, mismatched invocation identities
and output drift. Reports preserve the release, upstream verdict, response digest,
input binding and process result. They cannot approve a gate.

The native harness fixture used real registered projects, native version 8 state
files and the SQLite journal. It covered scoped resume after reopening the journal,
exclusive checkpoint ownership, conflicting and newly appeared Spec Kit ownership, changed intent
cursor, mismatched version pin, incomplete stage map, loss of a response and a
terminal completion. The native host remains responsible for authorization,
isolation, fresh measurements and exclusive access to its child intent. Supported
delegation is limited to single-project, explicitly active native records with an
unambiguous UUID and a full known stage map. Unknown outcomes require reconciliation.

The CLI result covers local version and plugin validation only. Sensor execution,
authenticated agent sessions, project hooks and other platforms were not exercised.

| Input | SHA-256 |
| --- | --- |
| spec.md | `bb6c952d1fd9085bc70bfb38cfcb0ef8e4af3044f0ec7bd0814c1b876449ee80` |
| aidlc.py | `70467cebf23e580336f96cbd061a29245059cc4e0c400c85468c44644b44c3a5` |
| aidlc_bridge.py | `8823d05ddc131910389ac4368f4ea4aeb43ab411453d91395913944fd6545bb5` |
| aidlc.json | `f99b3f780b3429c4a005d9fbc5300bdfd3972814ea5c21afff9267dbcbeb075f` |
| test_aidlc_upstream_contract.py | `3eea51557d2d5a91d865afb095df7f0b887b67fc46071668f07161e3df490ded` |
| version.json | `1b6e7a93e65ae7cb1c22fe15c15e2db601df629977bf98cb60fa44c27c22e5e1` |
| aidlc-darwin-arm64 | `5f281d11ca4e008bbecc43de65fd8ec72f28e025d09a55a86a4367e567f8554f` |
| aidlc-runtime-2.12.0.tar.gz | `8d860e5e4bc367d13590442e9a615a2e42016a21eff68d25e5f759c5e34ff2cc` |
| runtime-integrity.json | `3c34ba701812611546ce9a97d2870da3dba6111eeec65626d7a278e001c2c5c6` |

The [later integrated run](../../011-release/evidence/integrated-journeys.md#local-scenarios)
also exercised the real required-sections Sensor with both verdicts.
