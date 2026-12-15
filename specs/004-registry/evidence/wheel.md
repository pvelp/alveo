# Installed registry resources

On 2026-12-12, both tests in `tests/integration/test_registry_distribution.py`
passed on the [three recorded environments](../../011-release/evidence/installed-distributions.md).
The clean wheel resolved six teams, fourteen roles, thirteen Powers and their
component references. The tests compared each declared component digest with
the installed file. The external Codex profile preserved the upstream license,
nine pinned Superpowers Skill definitions and their resource digests.
The profile reported blocked execution without a qualified runtime.

This covers the packaged resources for T015. Live activation, permissions
and independent runtime receipts require separate evidence.

## Codex app-server discovery on 2026-12-13

The [native discovery check](../../../tests/live/codex_skill_probe.py)
used a fresh local Codex home, no account, an OS network denial and the
[pinned Darwin ARM64 binary](../../006-runtimes/evidence/native-codex.md).
A separate invocation under isolated Python used ALVEO from a new uv tool
installation of the same wheel as the [manual file check](../../006-runtimes/evidence/manual-codex.md).
Both runs verified the real Codex handshake, host version, lock content,
enabled Skill path and repository scope. The Codex warning about disabling
temporary PATH aliases did not affect the stdio protocol.

The test installed the bundled Superpowers 7.0.2 verification-before-completion
Skill through RegistryLifecycle. It projected just the checked instructions into
a disposable project's Skill directory. The native
[skills/list method](https://developers.openai.com/codex/app-server/)
refreshed both roots in a single session at each transition.

| State | Selected repository | Other repository |
|---|---|---|
| Before projection | Absent | Absent |
| Approved bytes projected | Enabled | Absent |
| Lock removed and projection withdrawn | Absent | Absent |

The prior registry generation then refused instruction access. This exercises
host discovery and withdrawal. No agent turn executed the Skill. Authenticated
invocation, independent signed host observations and Claude remain unverified.

```sh
ALVEO_TEST_CODEX_SKILL_BINARY="$REVIEWED_CODEX" .venv/bin/python -m pytest -q -s \
  tests/live/test_scoped_skill_activation.py -k offline
```

```text
8a808e2bca29d13defb895658d38078e511457df9fa2109cb5e941213eea2d88  bundle lock
2befe7fc55bcadaa3d97dd9e8efeb633d2561c0ebe74c5a8b17c4d9e7e4520b3  SKILL.md
```

## Rollback from the installed wheel on 2026-12-15

The isolated Python interpreter next to the installed wheel launcher ran
the offline probe on Darwin ARM64. It checked the package path against
that interpreter's purelib before starting the pinned Codex 0.175.0
app server. The lock and Skill hashes matched the inventory above.
The three visibility pairs above were followed by a fourth pair after
restoring the exact same lock bytes without projecting instructions.
Both repositories remained absent from the Skill inventory for this Skill.
The old registry generation failed closed after withdrawal and again after
rollback. Only the current generation could read the restored instructions.

The optimized Python check also passed without loading site packages.
The [shared wheel and test record](../../011-release/evidence/readiness.md)
identifies the package. This observation covers discovery, withdrawal and
rollback only. T015 still needs signed evidence from both supported hosts.
