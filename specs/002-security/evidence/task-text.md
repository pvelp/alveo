# Private task text screening

On 2026-12-12, 64 synthetic tests passed on macOS ARM64 with Python 3.13.8
and pytest 9.2.0. The first test failed before the validator existed. Further
cases caught missed environment references, email addresses, parent directories
before fragments and tabs encoded inside link schemes. Independent review
identified missed camelCase credential fields and home directory expansions.
Follow-up checks covered API and session tokens, passphrases and secret key assignments. All 186 security checks passed.

```sh
.venv/bin/python -m pytest -q tests/security/test_privacy_flow.py
.venv/bin/python -m pytest -q tests/security
```

The checks cover ordinary English and Russian Markdown, relative links and code
examples, known credential markers and references, absolute paths and traversal,
controls, external links, HTML, images and data URIs. Errors omit the rejected
text. The shared credential check also rejects long hexadecimal strings, so
trusted revision hashes are added separately.

This is partial evidence for FR-002-009 and 006/T012. Pattern checks can reject
benign examples and miss confidential prose or disguised values. The checks
grant no access to referenced files. See [the subsequent T009 checks](access-boundaries.md#t009) for credential resolution,
audience and destination controls, export allowlists, file and telemetry inspection.
These tests contact no client and exercise no transfer.

| Input | SHA-256 |
| --- | --- |
| `src/alveo/security/secrets.py` | `c6ce7f62df3d327fe45949bed8215a17e354d88fa5ff1af9bfd437003467c7d6` |
| `src/alveo/learning/sanitize.py` | `4d45d923cacdd67aa03ad86e593402d6d99c2b56277b80c570895711626cc299` |
| `tests/security/test_privacy_flow.py` | `36db61e1ccbb2e5ce9ae6b5fece4c1ff1faa534ff21e674acea5132548bbda71` |
| `specs/002-security/spec.md` | `020ca79950cf341ad7b01e4cce41d7e9a419618f02400be0425a13704905a775` |
