# Verification of the installed 029 candidate

[Build pins and protocol](protocol.md) · [Requirements](../spec.md) · [Tasks](../tasks.md)

The Core distribution was built offline with the locked dependencies.
Its constraints matched 028. All package files matched the wheel and
temporary installation. The public surface inventory passed unchanged.
Ruff checked 19 Python files and mypy checked the 12 changed product
modules. Kingfisher scanned the temporary distribution. These are
feature-specific checks, not a release qualification run.

Python 3.13.8 on macOS ARM64 passed 340 tests including offline Docker
and Chromium in 301.97 seconds with no skips. Earlier checks in feature
reports overlap this run. Set SITE to the candidate installation's
site-packages directory and NODE_PATH to a local Playwright installation.

```bash
export PYTHONPATH="${SITE:?}" PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
export UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never ALVEO_TEST_CHAT_DOCKER=1
export ALVEO_OFFICE_PLAYWRIGHT=1 NODE_PATH="${NODE_PATH:?}"
.venv/bin/python -B -c 'import alveo, os; assert alveo.__file__.startswith(os.environ["PYTHONPATH"])'
.venv/bin/python -B -m pytest -q -p no:cacheprovider --tb=short \
  tests/integration/test_*02[89].py \
  tests/integration/test_{balanced,group_advance,repair_chains,review_depth,actionable_review,overlap_scope,review_continuity,combined_evidence}.py \
  tests/contract/test_public_surfaces.py \
  tests/acceptance/test_{review_controls_027,product_027,horizon,multifile_026,documentation,room_repair_028,evolving_029,effort_029,delivery_metrics}.py
```

Independent review caught an oversized grouped request that would have
prevented a smaller valid selection. The corrected planner narrows the
group only for the size exception. Another regression test checks target
creation between two previews. No automatic retries of host turns.

## Verified changes relative to 028

```text
91d2528aa1b48a3792f8054a1628465133892e7b6520804b3777b2aef2c4a008  src/alveo/catalog/skills/alveo/SKILL.md
56bf9ff0ce8dcc155fcf94bc342c32bf5a1439eccd5c006dcfea9f99bde004e4  src/alveo/orchestration/chat_cycle.py
5c8ec6078b3202c84a07b051d91d18021b05ef9210fc91df186f9c6373b8db4c  src/alveo/orchestration/chat_session.py
9e726ea742c43dc038b0ad803a9a4d2fdeea1f79746e729e1e67f67a8dbf1383  src/alveo/orchestration/coordinator.py
ae0217f0e3ddb740a931ccbaf5bbab04eea989c3eeae9545fb22addfc5c4ef96  src/alveo/orchestration/coordinator_planning.py
e7b4c59f8d8099403e7954271035fcee8705eb890204e017665f08c2dff7e9d7  src/alveo/orchestration/coordinator_waves.py
b97523099e3697d761e456941873a1cf6ccaed5b0c9b5f5dc88ce88efa9406bf  src/alveo/orchestration/grouped_proposals.py
7aa4338eb3c88cab4c632c66e5e1e132bfd18190786d993a1127d7aa71fa35d2  src/alveo/orchestration/project_chats.py
d6f21c0c493101a304c51d714b52e5276f4622efe3c7d0c1d15a263ce866d36c  src/alveo/orchestration/scoped_planning.py
0ab2539ccebb05130e8d91c7e378f525b423fcbbde1d7f318a56538d49213325  src/alveo/providers/runtimes/testbox.py
75904d2a311e22efb333421dbcd126b374e231cf30df2f8fcee53aacc14de558  src/alveo/providers/runtimes/web_tools.py
09319fd1167ef00cbdddde829a8226ffa5e96eb256cb9d82f17078d421673aba  src/alveo/ui/attention.py
8fcf6995a87f9d2b3211df3edca4c26a7587b96b8f87abcb2ac8fd2c680539b7  src/alveo/ui/dashboard.js
46dad090209e388e7348b08d04f4b51bb7002b8ada027e7ba625c773c2b443c4  src/alveo/ui/measurements.py
39b780b4b3c659842d1caf5053061cdeb3ed85e20e6d0cd92ceb0f80f17b3a56  specs/029-team-efficiency/spec.md
6836cd044cce9a88b8ebd7bc7f574c9ca4fcd2d4da7c99db9a8b99e3e1377422  tests/integration/test_environment_029.py
1cc2fe5d23cf23e28116f3976df97031491008f47a25941857fb1c0da130cd05  tests/integration/test_pipeline_029.py
f4abda5b34d07483360f7bb35d6f72159f37edcba9b21671d940fd497a678e79  tests/integration/test_planning_029.py
c8124b3e49b699ef03d6a0f16941b8341537eaa92a724651c338760e40cc3a9a  tests/acceptance/evolving_029.py
7ac07e3ea53d287a49656a80b91c46d529b0273be3b3607f779897a1af06f96e  tests/acceptance/test_effort_029.py
37af72758e71b3574df32337ed454294d24c765fb548c32bc3f1840ab1691196  tests/acceptance/test_evolving_029.py
f2522f832cfc9bd060b4fef81be1d24fe2f652bcad72acf6e3ab3f40f6c0a2b1  tests/acceptance/test_delivery_metrics.py
f571a1fc88c40ccc6450f4c10fc38ccb95299513907e6e2c9392934b32ab28fe  tests/acceptance/efficiency.cjs
```
