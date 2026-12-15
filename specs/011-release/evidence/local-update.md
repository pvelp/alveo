# T021 · Offline update from a reviewed wheel

[FR-011-013](../spec.md) · [Local update plan](../plan.md#local-cli-update) ·
[ADR-051](../../../docs/project/adr.md#adr-051--optional-acceptance-and-reversible-local-updates) ·
[Operator instructions](../../../docs/local-update.md)

## Local verification on 2026-12-15

Tested on macOS 26.6.2 ARM64, Python 3.13.8, uv 0.11.7 and pytest 9.2.0
in independent temporary directories with an already populated uv cache.
From the repository root with `UV_CACHE_DIR` set to the prepared cache
and the locked test environment available, reproduce with the following.

```sh
umask 077
export UV_OFFLINE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
.venv/bin/python -m pytest -p no:cacheprovider -q \
  tests/integration/test_local_update.py tests/integration/test_package_recovery.py
```

The first seven new cases failed on the missing `--wheel` option.
Additional tests exposed acceptance of a writable installer directory
and a shared tool store. Both checks now fail closed before staging.

The installed CLI exercised a fresh build of the same version in a
second private slot, including a space in its path. The original launcher
switched to that slot, returned a successful local doctor report and
followed a separately approved rollback to its original target. The test
kept the caller's PATH empty and supplied conflicting uv settings.
Synthetic wheels exercised different versions, a required service,
invalid package bytes and a staged tree that changed during verification.
An empty prepared cache prevented installation. Failed staging preserved
the original launcher. A separate interrupted activation test stopped
after the first durable move and recovered with the reported rollback.

The update verifies the supplied wheel SHA-256 and binds the installer,
Python, active installation, cache directory identity and destination to
the preview. Dependency contents in the selected uv cache remain a trusted
prerequisite. These local checks do not qualify Linux or WSL2, publish a
release, test installation from PyPI, or change any owner's CLI.

All 18 tests passed in 33.58 seconds, including 12 local update and six
prepared installation recovery cases. Ruff lint and formatting passed for
the two update modules and new tests. Strict mypy passed for both modules.

## Tested inputs

The local wheel identifies the built code for this run. The source
and feature digests identify the reviewed scope within the working tree.

| Input | SHA-256 |
| --- | --- |
| `alveo_cli-0.1.0a1-py3-none-any.whl` | `53f55cc034c1f2fb0f21eb194240ab7c550b091ce571bc9efe51fa79ab2efc37` |
| `src/alveo/bootstrap/update.py` | `da62c60a24ec318058d6c6b22aa0f189e16db3573b35eabe36fd4e43c4a7a752` |
| `src/alveo/cli/update.py` | `076a75a13fef9ef6bc9d38d7c10c4e37b682af493779cb38030f3b1100c437ab` |
| `tests/integration/test_local_update.py` | `a3d1ff9ef6631f2965b1f725f71b50c8b277f2c193f467bba388affa17ab7425` |
| `specs/011-release/spec.md` | `acd6c0548325de52de58ada4cc589e575510ce18dbd52e833779f31d23560ff7` |
| `specs/011-release/plan.md` | `dfc598f4043a2c6a23573083047b91e6e8d2022ef214576323401a09e87f2bee` |

## Hosted runner setup for T021 and T022

The offline installation tests now resolve the prepared uv cache before
switching HOME. The update fixture uses a private executable copy because
the installer directory on a hosted runner can be group-writable.
A local reproduction with a group-writable directory and no UV_CACHE_DIR
failed the preview before the change. With the new fixture all 18 tests in
`test_local_update.py` and `test_package_recovery.py` passed on macOS ARM64
in 106.26 seconds, including the explicit refusal of a shared installer.
The product's permission checks are unchanged.
