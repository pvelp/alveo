# T009 · Guided Evolution setup

For [FR-012-009 and SC-012-009](../spec.md#operator-experience), add
`--guide` to `alveo learning check-transfer`. The unmodified command keeps its
existing JSON fields. Test two distinct registrations with separate private
stores. Choose `--same-owner` explicitly when a single operator owns both.

```sh
alveo learning check-transfer --guide --same-owner \
  --root "$SOURCE" --store "$SOURCE_STORE" \
  --target "$TARGET" --target-store "$TARGET_STORE"
```

Project registration, consent and store separation come first. The next
check identifies absent and untrusted authority documents separately,
names denied rights and stale bindings, and explains the owner requirement.
With complete setup it prints a preview command that requires independently
supplied authority digests and an expiry. It reads no events, grants no
authority, signs nothing and makes no decision about a specific release.

## Local verification

On 2026-12-18, macOS ARM64, Python 3.13.8, SQLite 3.54.1, pytest 9.2.0 and
cryptography 51.0.1, five new tests first failed on the missing option.
Another test then exposed the missing distinction between absent and
untrusted documents. All seven guide cases and eight daily learning cases
passed after the changes. The guide's preview command was exercised with a
disposable signed fixture and returned `adopted: false`. Private paths,
public key material, malformed content and authority pins stayed out of
guide output. A symlink was refused and remained untouched.

The broader selection passed 175 cases in 40.75 seconds, including the
seven new tests. The first sandboxed run passed 174 and could not open
the uv cache for an installed-wheel fixture. The successful run used
the prepopulated local cache offline. Ruff lint and formatting and strict
mypy passed for the changed code.

```sh
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 UV_OFFLINE=1 .venv/bin/python -m pytest -p no:cacheprovider --tb=short -q \
  tests/integration/test_{evolution_setup,daily_learning,chat_learning,operator_review,learning_transfer,learning_promotion,learning_sanitization,learning_delivery,learning_discovery,evolution_capture,evolution_power_reuse}.py \
  tests/contract/test_learning_evals.py
.venv/bin/ruff check src/alveo/cli/transfer_check.py tests/integration/test_evolution_setup.py
.venv/bin/ruff format --check src/alveo/cli/transfer_check.py tests/integration/test_evolution_setup.py
.venv/bin/mypy src/alveo/cli/transfer_check.py
```

| Reviewed input | SHA-256 |
|---|---|
| [Setup check](../../../src/alveo/cli/transfer_check.py) | `f679e58d71b2a052ce57d58a65889c5d1fc21f1cbb2bf5ae7ec055443343306c` |
| [Guide tests](../../../tests/integration/test_evolution_setup.py) | `d48ae72a0b543789ceaba03a905195da92d193b1590181b1eb8602a972195aad` |
| [Feature specification](../spec.md) | `fd493fccb16b64a1d31b6e64e80bb7bd7a8095eae45eb9e9ac215a41c159c729` |

This verification covers guidance only. The separately authorized
real transfer and withdrawal remain tracked in [009 T013](../../009-learning/tasks.md).
