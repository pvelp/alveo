# T041 · Offline static Astro check

FR-006-023 and ADR-044. Local observation on 2026-12-15, Darwin 25.6.0 arm64,
CPython 3.13.8, uv 0.11.7, pytest 9.2.0. [Operator guide](../../../docs/astro.md).

```sh
UV_OFFLINE=1 ALVEO_ASTRO_DOCKER=1 .venv/bin/pytest -q tests/contract/runtimes/test_astro.py
```

21 passed, including a clean wheel installation and actual disposable Linux arm64 containers
using the pinned Node image at
`sha256:115c0283a4266dd3efe6c0cd3841738842d8fd66fb8b4fd2eebbaee2ff7d27b8`.
The synthetic package exercises npm ci, a failing postinstall hook that must stay disabled,
the fixed Node entry, offline confinement, source selection, build failure, linked output denial,
cleanup and no host output. The CLI tests cover stale approvals, tampering, malformed metadata,
platform selection, incomplete dependencies and alias denial. The Docker case uses a protocol
double with version `0.0.0-fixture`. These results do not qualify the upstream compiler.

Read-only inventory of a real npm v3 lock for Astro 7.5.1 found 260 verified local archives
among 266 selected Linux ARM64 rows. The unavailable dependencies were
`@astrojs/compiler-binding-linux-arm64-gnu@0.6.0`, `@bruits/satteri-linux-arm64-gnu@0.11.7`,
`@img/sharp-libvips-linux-arm64@1.3.5`, `@img/sharp-linux-arm64@0.35.6`,
`@rolldown/binding-linux-arm64-gnu@1.4.0` and `lightningcss-linux-arm64-gnu@1.33.0`.
The owner subsequently authorized only those six archive downloads into temporary storage.
Each was fetched directly from the registry URL in the lock, verified against SHA-512,
and combined with copies of the 260 cached archives. No checkout or owner cache was modified.

## Installed upstream compiler

With the same tool versions, rerunning the contract suite and the installed compiler check
together produced **22 passed**. Set `ALVEO_ASTRO_QUALIFICATION` to an approved private
temporary directory with the Linux ARM64 npm inventory under `cache/` and the sanitized
manifest and lock under `site/`. The installed test validates both input hashes before use.

```sh
UV_OFFLINE=1 ALVEO_ASTRO_DOCKER=1 .venv/bin/pytest -q \
  tests/contract/runtimes/test_astro.py tests/acceptance/test_astro_installed.py
```

All 266 packages passed integrity checks. Real Astro 7.5.1 built a fictional one-page
snapshot and rejected a missing component import. A separate source CLI run produced
one page with plan digest `b9a25a38f786a25b01d0335c14991ce4717c660bfff4a635874ca598c87cb300`.
These observations cover the temporary Linux arm64 Docker environment only. No live site,
model, chat, user project build or publication was involved. The owner's npm cache still
lacks the six archives. Reprovision them separately before a future local build.

SHA-256 of the tested inputs follows.

```
e6c5d141ab38901d5f1a28212f57680e76dfe657a544da1eb2d27508f0d52717  src/alveo/providers/runtimes/astro.py
aaedf242e3e31d4499a67752df434812d9fe6a264d1d0243df8dcdf8d1316ef5  src/alveo/providers/runtimes/astro_build.cjs
7113f8d0e50314ec28702581ec1dc0dc17d736d9229d7f7b93e12cfc3d89b408  src/alveo/providers/runtimes/astro_lock.py
21403c6daed9b13dbd0b22ade22b14ea1c9ba4aada632d89a942ed5dcce1449b  src/alveo/cli/astro.py
cbba423523e6bf2b8df0587a511f40ba96ce072febb365f92006acfe9de85f43  tests/contract/runtimes/test_astro.py
9e673d3bbebbd73a825c88a6943b37aff3dbbb1627fb07aa029e662649f2587c  specs/006-runtimes/spec.md
90c8b6a5622260218f4fd3db53c59e92e047cdf1ad01e991750a92b697a72827  specs/006-runtimes/plan.md
d7b7fa77e2d36861bd21c0743fcff23e3d43b53422ddccec0c567e3381ec24a9  tests/acceptance/test_astro_installed.py
```

## Registry userinfo regression

A later Kingfisher scan reported the dummy credential URI in the
negative lock test. The case now inserts fixture userinfo into the
otherwise exact registry tarball URL. A wrong archive path can no
longer account for the denial. The 22-case Docker and real compiler
selection passed again without downloads. The source scan passed
without new scanner exceptions.
2a8ce4dc1071472fb11a9ff71475638ac871790c7714e109a21088b04df085df  tests/contract/runtimes/test_astro.py
