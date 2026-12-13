# Local profile preflight

On 2026-12-12, six new assertions initially failed. The CLI lacked a local profile
selector and help inspection. An adapter claim could also suppress the reason for an
unverified capability. Independent review covered version discovery, flag checks and
the separation between diagnostic evidence and live admission.

The focused suite passed 70 checks on macOS ARM64, Python 3.13.8. Coverage includes
changed executable, configuration and boundary, unknown or mismatched version,
partial and unsupported capabilities, forged self-reports, an installation replacement
during help inspection, bounded file access and redacted diagnostics. Help captures
were synthetic. The [runtime guide](../../../docs/runtime-adapters.md#check-one-installed-profile)
describes the inputs and expected status codes.

```sh
uv run --locked --extra sidecar --extra mcp --extra registry --offline pytest -q \
  tests/contract/runtimes tests/security/test_worker_profile.py \
  tests/integration/test_doctor.py tests/integration/test_runtime_commands.py
```

A fresh offline uv installation of wheel SHA-256
`7c50cb1b13abb18526f87c6cb04a82b5273d4cc2c0438117e16dd43aef9ea3bd`
ran the following checks outside the source checkout.

```sh
alveo doctor --json
alveo runtime profiles --profile codex-headless --require sandbox --json
alveo runtime profiles --profile claude-code-headless --require sandbox --json
```

The version hints matched doctor for both providers, Codex 0.46.0 and Claude Code
2.1.296. Each required profile exited with status 2 and reported `version-mismatch`,
`flags-unobserved`, `isolation-unverified`, `capability-unverified:sandbox` and
`execution-unqualified`. No provider process was started.

This historical run covered local hints only. The subsequent
[admission contract](process-boundary.md#t002) tests executable-bound flags
and separate control receipts using synthetic verifier observations. Live
qualification of either vendor on a verified worker remains outstanding.

| Reviewed input | SHA-256 |
| --- | --- |
| `src/alveo/providers/runtimes/profiles.py` | `f60943dd0013cd5bfd2b518f22b03f993978a7d442b71ece551d935e95235b59` |
| `src/alveo/cli/diagnostics.py` | `c014b80b6cf92cc106486d9b52856d5fe2b06e46c757e1737527b97745c8f043` |
| `src/alveo/cli/runtimes.py` | `6cfaca593805312e09eb432a957e8bae7bf3cc6c65189619f0bc0978d4c0464b` |
| `tests/contract/runtimes/test_profile_admission.py` | `bb513e47514f23000b513522bb14e0c7ca329102a55d25396ab357a8a206be4a` |
| `specs/006-runtimes/spec.md` | `58180d6f13fd149300d8faa145c5040f7b757a1d7c2db6d51afd330aa5a7848c` |
