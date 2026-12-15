# T035 · Explicit patch application

FR-005-026 and ADR-044. Local evidence on 2026-12-15, Darwin 25.6.0 arm64,
CPython 3.13.8, uv 0.11.7, pytest 9.2.0. [Operator guide](../../../docs/accept.md).

```sh
UV_OFFLINE=1 .venv/bin/pytest -q tests/integration/test_chat_accept.py \
  tests/integration/test_chat_delivery.py tests/integration/test_balanced.py
```

42 passed. The 13 patch application cases used disposable checkouts, real private
Git worktrees, registration, journal, proposal and review parsing, combined patch checks
and no-replace filesystem operations. Worker and reviewer observations and test runner
results were synthetic. A clean installed wheel created an approved nested source.
There was no provider invocation or live project application.

The owner preview includes the entire integrated diff, affected tasks and features,
target versions and private backup. A second feature with a repeated T001 was ambiguous
until the exact feature path was supplied. Tests confirmed complete grouped application,
unchanged canonical checkboxes, retained file modes, recovery of original bytes and
unrelated edits. An unreviewed digest, changed task, source, context, worktree or patch,
occupied backup and symlink substitution all prevented application.

The project lock serializes cooperating CLI processes. A separate durable claim precedes
the first filesystem write. An injected editor write after withdrawal of the original
was preserved alongside the original in private backup. A simulated failure recording
completion left the actual postimage intact. Both interruptions yielded `reconcile` after
restart and blocked replay. Multi-file application is recoverable and may stop partway.
It requires a private store on the checkout filesystem and manual reconciliation after
an ambiguous outcome. Application leaves canonical completion and publication separate.

SHA-256 of tested inputs follows.

```
ea0b64d97115bb8bdf0005eac8fd74b062d25f03d3e8dcb33e6c98266a95995a  src/alveo/orchestration/chat_accept.py
f76f5644ab663ace40008610c15e0eb656a66ca46eebf96184cd6c49887b9afd  src/alveo/cli/accept.py
80a10dcde39bcc02e53bfac88ddf5a893fe9a83a44a2c74aaa81e6a543949b99  tests/integration/test_chat_accept.py
37a5eb04c32d7299b6d3ed7e1416d53c5d4e5a2e7c3ed10eb0058a3639bc3f9a  specs/005-orchestration/spec.md
ba43b7edaa82b324e27a2d6bba6ba462e01dedca98838d131d9cc79ef5bedb84  specs/005-orchestration/plan.md
```
