# T001 and T002 · Required examples and project history

[Decision](../../../docs/project/adr.md#adr-088--required-project-regressions) · [Controls](../../../docs/cli-guide.md) · [Integration tests](../../../tests/integration/test_required_030.py)

On 22 December 2026 the installed development wheel passed 63 focused
tests on macOS ARM64, Python 3.13.8, pytest 9.2.0 in 54.27 seconds.
SHA-256 `c0a0fd5420b38b64b125a2329bbeba781a528c6046ca6a1eb6a8af02ea502cd8`.
This is the same local build used for [grouping](grouping.md) and
[the endurance test](autonomy.md). Its metadata is not a release tag.

The ordinary test accepted homogeneous tuples. The required example
mixed tuples and lists. The real offline Docker run refused the first
proposal before review, routed one repair to the original author and
passed the corrected version and combined patch. The generated test
stayed out of the patch. The host responses were scripted.

Protocol tests used controlled test receipts to cover inconclusive runs,
changed approvals, exhausted retries, missing receipts, failed integration,
equivalent zero arguments, conflicting or duplicate examples, and reuse
of only the failing case after a verified repair. Both the older conditional
repair and a new required check became eligible only after application.
Other modules and an empty project had no eligible example.

The generated command and event schemas matched installed 029 after
removing only the optional Assign fields required_checks and use_known_checks,
Grant fields required_checks and required_digest, and Execution field
required_results. The public contract test checks the updated snapshot.

Run from the root with SITE set to the candidate installation.

```bash
export PYTHONPATH="${SITE:?}" ALVEO_TEST_CHAT_DOCKER=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
.venv/bin/python -B -c 'import alveo, os; assert alveo.__file__.startswith(os.environ["PYTHONPATH"])'
.venv/bin/python -B -m pytest -q -p no:cacheprovider --tb=short \
  tests/integration/test_*030.py \
  tests/integration/test_{checked_repair_028,repair_guards_028,planning_029}.py \
  tests/contract/test_public_surfaces.py \
  tests/acceptance/test_{grouping_030,room_repair_028,documentation}.py
```

Recorded file hashes follow.

```text
03ea1a75caafe61e0266a7f2d8dbbf7c36f017757f06413a356c6eeebae53737  src/alveo/catalog/skills/alveo/SKILL.md
26e07ccfbe6253094031f9c747f147e4549c8ab48b9786b97ba7b5e441410d7c  src/alveo/orchestration/chat_delivery.py
10ff4635f64808d566f49f094703c0254feaf63beec613546604bcc2e6c32f80  src/alveo/orchestration/chat_protocol.py
bfc364e88dddd435050cbfce147ce0767709ba472055765323edb98ce8af8feb  src/alveo/orchestration/checked_repair.py
781b380b485838387cac7e3a39ada7f83bec7298624ad6e35589d4e61ccdbb8a  src/alveo/orchestration/project_chats.py
ce4f50ec446241a7b8d3e078ea353efe64c388f71758420eb1fd94a0bdd25b61  src/alveo/orchestration/required_checks.py
e58ff3e437d06b6d9a5d67f69bc6deaa2dbcbaeaf75c292035c5b6ebe562268b  src/alveo/registry/catalog.py
d0fee549d4fa60992f414c04cfa40d38ebe7354cb25c6a5b43c483ab4a62ea6a  specs/030-autonomous-quality/spec.md
7be4ae532f136d683b2446c6c9e148b36ca171f6312744b99b98eff59e529375  tests/integration/test_required_030.py
52216bca3a2bb7c8df14b3fb0544540ffcdbe5e64298746f2a788082c6c577eb  tests/contract/public-surfaces.json
```
