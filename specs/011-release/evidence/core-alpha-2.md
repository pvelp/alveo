# Core v0.1.0-alpha.2 on GitHub

The [feature PR](https://github.com/pvelp/alveo/pull/5) and the independently
reviewed candidate went through [release PR 6](https://github.com/pvelp/alveo/pull/6).
The owner approved revision `8756f3a780e33099c08903dd2975cb6a61244544`.
The released commit is `cc329c4d834ab97499b0abf907fcbf3b325b8ac4`.

- [Verification](https://github.com/pvelp/alveo/actions/runs/49153913089)
  passed with 2,634 tests and a 285-test security run.
- [Core candidate](https://github.com/pvelp/alveo/actions/runs/49153913156)
  passed installation checks on macOS ARM64 and Linux ARM64 and x86-64.
  The five candidate files passed provenance verification.
- [Publication](https://github.com/pvelp/alveo/actions/runs/49157673725)
  verified the signed owner intent and published the
  [GitHub prerelease](https://github.com/pvelp/alveo/releases/tag/v0.1.0-alpha.2)
  after protected environment approval. PyPI was skipped.

The tag resolved to the released commit. All five downloaded files matched
the reviewed candidate byte for byte. The SHA-256 digest of `SHA256SUMS`
was `688efe55d270068b7a6b02fc924e83d1922a57abc389fc91f3545c77f2c20565`.
All four listed checksums passed.

With empty uv tool and binary directories and cached dependencies on macOS
ARM64, the following checks passed from the downloaded asset directory.

```sh
shasum -a 256 -c SHA256SUMS
uv tool install --offline --no-config --python /opt/homebrew/opt/python@3.13/bin/python3.13 \
  --constraints constraints.txt ./alveo_cli-0.1.0a2-py3-none-any.whl
"$UV_TOOL_BIN_DIR/alveo" --version
"$UV_TOOL_BIN_DIR/alveo" brief --help
"$UV_TOOL_BIN_DIR/alveo" run batch --help
"$UV_TOOL_BIN_DIR/alveo" runtime clients --json
```

The CLI reported `0.1.0a2`. All 277 package files under `alveo/` in the
existing user installation also matched the published wheel. Discovery
recognized OpenBot Desktop 0.89.0. No live agent work was dispatched.
