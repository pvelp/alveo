# ALVEO Spec Kit toolchain

The project uses GitHub Spec Kit 1.5.0, pinned to commit
`5e688358d1b016b4ea9ff0c06d463e0a526bdecf` in the uv lockfile.
The tooling environment is isolated from other uv tools and ALVEO's future product package.

From the repository root:

```sh
uv sync --project .specify/tooling --locked
uv run --project .specify/tooling --locked specify --version
uv run --project .specify/tooling --locked specify integration status
uv run --project .specify/tooling --locked specify workflow list
```

The Codex integration installs project skills in `.agents/skills`. Invoke them in the agent
runtime. For script-based feature operations, supply a repo-relative `SPECIFY_FEATURE_DIRECTORY`
and `SPECIFY_FEATURE_NO_PERSIST=1` to avoid overwriting the checkout's shared feature pointer.
Start at the [ALVEO project index](../../docs/project/index.md).

Record toolchain upgrades in [the integration audit](../../docs/project/integrations.md).
Confirm the exact tag commit from GitHub, update the version and revision, resolve and sync the
tooling lock, and validate on a copied checkout before applying the integration upgrade.
See the [official release](https://github.com/github/spec-kit/releases/tag/v1.5.0) and
[upstream MIT notice](../LICENSE.upstream).
