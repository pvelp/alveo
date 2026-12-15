# ALVEO Core v0.1.0-alpha.3 on GitHub

On 2026-12-15 [PR 7](https://github.com/pvelp/alveo/pull/7) landed as
`1ab4719073fae4e1af27ec15e39e96d23935a608`. The owner approved the
exact head of [release PR 8](https://github.com/pvelp/alveo/pull/8),
`4dd111d54f2356d57747f62f6d3108b0a4e83c3b`. Its Git tree matched the
release merge `7b2398b48b6dcd8fb3538e838aaf987ab1f3d91f`.

## T018 · FR-011-012

- [Verify on main](https://github.com/pvelp/alveo/actions/runs/49541695639)
  succeeded. The macOS 3.12 job required a retry after a hosted capacity
  cancellation. All eleven required checks passed.
- [Core candidate](https://github.com/pvelp/alveo/actions/runs/49541695210)
  qualified one wheel and sdist on macOS ARM64, Linux ARM64 and Linux x86-64.
  The scenario report contained 3,252 passes, 13 successful journeys and 89
  explicit exclusions. A separate local security run passed 285 tests.
  Kingfisher, Trivy and the five GitHub attestations passed. The independent
  review checked 19 artifact references and eight mandatory check outputs.
- [Publication](https://github.com/pvelp/alveo/actions/runs/49546279244)
  verified the signed GitHub decision. The owner approved the protected
  `github` environment. Publication, installed verification and finalization
  succeeded. The PyPI job was skipped.
- The [prerelease tag](https://github.com/pvelp/alveo/releases/tag/v0.1.0-alpha.3)
  resolved to the release merge. All five downloaded files matched the
  candidate byte for byte. The SHA-256 of `SHA256SUMS` was
  `135fdd1d3064ee17b2d2cbd8f1c22d2184fb8bdfc23fe6c73b91d02912898f07`.

In empty uv tool and binary directories on macOS ARM64, Python 3.13.8,
with an offline dependency cache, the installed CLI reported `0.1.0a3`.
All 327 files under `alveo/` matched the released wheel. The startup
guide contained the approval and turn checks. The frontend practice
granted no permissions and the demo produced a local office page.

```sh
shasum -a 256 -c SHA256SUMS
uv tool install --offline --no-config --python 3.13.8 --constraints constraints.txt \
  ./alveo_cli-0.1.0a3-py3-none-any.whl
"$UV_TOOL_BIN_DIR/alveo" --version
"$UV_TOOL_BIN_DIR/alveo" start --guide
"$UV_TOOL_BIN_DIR/alveo" start --practice frontend --focus web
"$UV_TOOL_BIN_DIR/alveo" team office --demo --output studio.html
```

T019, live provider qualification, WSL2 and Sidecar remain separate.
