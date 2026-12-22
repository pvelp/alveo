# Installed distributions and guide verification

On 2026-12-12, the following focused selection passed on three environments.
The checkout was dirty over `c701f804eca59e4d58c5ab3df12c2571ac9d81fc`.
The first macOS combined run caught a source edit between wheel creation
and byte comparison. All rows below used the same frozen inputs after that
failure. Concurrent feature changes require fresh integrated verification.

| Environment | Python | SQLite | uv | Tests |
|---|---|---|---|---|
| macOS ARM64 | 3.13.8 | 3.54.1 | 0.11.7 | 27 passed in 44.51 s |
| Linux ARM64, Docker Desktop | 3.13.18 | 3.54.1 | 0.13.14 | 27 passed in 32.91 s |
| Linux x86_64, Docker Desktop emulation | 3.13.18 | 3.54.1 | 0.13.14 | 27 passed in 79.79 s |

```sh
uv run --locked --all-extras --offline pytest -q \
  tests/integration/test_uv_install.py tests/integration/test_registry_distribution.py \
  tests/acceptance/test_release_artifacts.py tests/acceptance/test_documentation.py \
  tests/contract/test_distribution_checksums.py
```

Linux used Docker Engine 28.5.1, LinuxKit 6.10.14, Git 2.47.3 and the
digest-pinned uv image in [the reproduction script](../../../scripts/verify_linux.sh).
Downloads used separate containers without access to the project. Test containers
had networking disabled. Both ran the [full installed smoke journeys](linux-installations.jsonl)
for wheel and sdist, including the SQLite gate, isolated workspace transfer,
authoring, project references, standalone ledger and clean uninstall.
See [entry point results](../../001-platform/evidence/clean-install.md) and
[registry resources](../../004-registry/evidence/wheel.md).

## Documentation and artifacts

The five T006 cases ran the displayed help and setup wizard, the example
project YAML, noninteractive dry run, AI bootstrap guide, local Skill and
generated Workspace schema example against the installed wheel. A separate
wheel with the Sidecar extra regenerated the committed OpenAPI reference
using isolated Python. Initial failures exposed the missing README terminal
panel, absent Skill recipe and an invalid fixture that selected HOME as a
project. The final examples used a separate synthetic project directory.

The T005 checks identified a missing source lock, unavailable manifest
verification and absent hashed Sidecar dependencies. Regression tests cover
changed artifact bytes, a replaced checksum inventory, signatures from the
wrong key, optional dependency inventory, license and source bytes. Signatures
used ephemeral test keys. No release was signed or published.

The three builds produced identical wheel and source archive hashes.
SHA-256 values below identify this snapshot only.

```text
507b43d7e620c44e4295f2fcaaa963aee19f431a133e99e08318e24411682c61  selected source archive
4179101ae01d4c23de2fed398eb0c3cfe6d24e608c60c9e3311976edcf772cd3  alveo_cli-0.1.0.dev0-py3-none-any.whl
47f2a82a426414d9af7904283e35c6be0208d93b27e156f137c4439a8091ea0e  alveo_cli-0.1.0.dev0.tar.gz
ab1faa10410401bd2ee374e6423896197d858486672890e117e0e29a3808a53a  constraints.txt
cdb91828415257fdf29fa8dea86981819a71a962376c2e09668e07b4cdd8fd4c  sidecar-requirements.txt
2725603d09fe7c65e4b4d4decbdc324fe9e239e213871648717e2825b28781d9  macOS SBOM
46a38ea79eae7fdd9441620df4635652d1362f7952aa2e34c33af91338168c44  Linux ARM64 SBOM
d5c8f62b039c7a1612fc9ad0c8bd588d9f51fe01f9ded55a47b271a7908f1507  Linux x86_64 SBOM
80f0d5075bd4cb395d7a60cfb90d099d62e9aafce9a35dffd671bc8ff85e631f  specs/001-platform/spec.md
2bcdbbeb7c6616f88928ff3b3b5f218b29dd0c0d47d68f1403ae09d8c7cfbb92  specs/004-registry/spec.md
ad2946989862270ab2640f85777e119a40346ff0b17a5b5515930b5e986ca461  specs/011-release/spec.md
04e1d0d76c21f75cdb89ce1ad5bad53cdc4e38c2fffc3232d19a76673c32b269  uv.lock
7e770652739324b418b6d2126a7f9f928780c3b497aca52d973352049236d7f6  README.md
73457bedb3e0288fd178ac41d93f6f6a638c778880bc92de13b51fb13654ffd5  docs/cli-guide.md
facd1bee29451fb063870c9ab85c1b6b1dd52a16cda94f6db3e5b95b7e95049f  schemas/openapi/sidecar-v1.yaml
```

## Blocked image and remaining checks

Gitleaks 8.30.0 reported no matches in the macOS distribution without OCI.
Trivy 0.75.0 with the database dated 2026-12-12 13:08:19 UTC reported zero
matches for the CycloneDX Python dependency SBOM and warned that third-party
SBOM detection may be inaccurate.

The pinned base interpreter had SQLite 3.46.1. Rebuilding the ARM64 Sidecar
with managed CPython 3.13.18, twenty-four hash-checked dependency wheels and
the above ALVEO wheel passed the non-root SQLite gate on 3.54.1. The OCI archive
SHA-256 was `6be233a43dc2e040c14acbc70bbb343b83feb476263b0505856ad0e48c7f129a`.
The image **failed** `sh scripts/scan_distribution.sh`. Trivy reported 248
Debian matches, eight Python matches and one match each for uv and uvx.
Gitleaks flagged two generic key patterns. Classification and remediation
remain open. Do not distribute this image.

WSL2, pipx, hosted CI, authenticated runtime checks, production signatures
and owner publication approval were not exercised. T005 remains open.

### Follow-up on the two redacted image matches

On 2026-12-12, a second Gitleaks 8.30.0 run with full redaction and archive
depth two located both matches in the ARM64 image configuration at
`sidecar.oci.tar!blobs/sha256/3d545580c633a54c85b96b562b3f9419025e62cc2ce97acfa9d33d7b6b9cc9a1`.
Line 1, column 162 points to `config.Env`. Line 1, column 1939 points to
`history[4].created_by`. Both byte ranges exactly matched the same public
GPG key fingerprint inherited from the locally cached base image pinned by
`scripts/sidecar.Dockerfile`. The base image history uses that fingerprint
for signature verification. Neither finding contains a project credential.
No key material was recorded or scanner exclusion added. The Trivy results
remain unresolved, and the image remains blocked.

The local executable search found no pipx installation. Running
`uv tool run --offline --no-python-downloads pipx --version` with an isolated
tool store failed because the package was absent from the local uv cache.
The pipx compatibility check remains unverified.

### Linux ARM64 pipx compatibility follow-up

A separate container run on 2026-12-12 resolved the missing local pipx
prerequisite for the Linux ARM64 wheel. The LinuxKit 6.10.14 host ran
the same digest-pinned uv image, uv 0.13.14, managed CPython 3.13.18 and
SQLite 3.54.1. A download-only container had access to an empty temporary
directory and no project data. It fetched wheels for pipx 1.8.0,
argcomplete 3.6.2, platformdirs 4.4.0, userpath 1.9.2, packaging 26.4,
click 8.5.1, pip 25.3, setuptools 80.9.0 and wheel 0.45.1.
The pipx wheel SHA-256 was
`b9535d59108d31675e7e14a837273e7816be2b8f08a96b3cc48daf09c066e696`.

The test ran in a second disposable container with `--network=none` and
`--pull=never`. All mounts were read-only. The ALVEO wheel and constraints
matched the hashes recorded above. The only other inputs were the managed
interpreter archive, pinned tool wheels and the previously hash-checked
Linux dependency wheels. With the managed interpreter selected as
`$interpreter` and the isolated pipx tool directory on PATH, the following
operations passed from an empty directory.

```sh
export PIP_NO_INDEX=1 PIP_FIND_LINKS="/provision /dependencies"
export PIP_CONSTRAINT=/package/constraints.txt
export PIPX_HOME=/tmp/pipx/home PIPX_BIN_DIR=/tmp/pipx/bin PIPX_MAN_DIR=/tmp/pipx/man
export PATH="$PIPX_BIN_DIR:$PATH"
pipx install --python "$interpreter" /package/*.whl
alveo --version
alveo --help
alveo completion bash
alveo completion fish
alveo completion zsh
alveo doctor --json
pipx runpip alveo-cli check
pipx uninstall alveo-cli
```

The launcher resolved to the new bin directory. It reported ALVEO 0.1.0.dev0,
displayed setup help, generated each shell's completion, required no service
and passed the concurrent WAL version check. pip found no broken dependencies.
The working directory stayed empty. Uninstall removed the launcher, including
its symlink, and the `alveo-cli` virtual environment. The container exited 0.
This result covers pipx on Linux ARM64 only. WSL2 and the image scan blockers
remain open.

## Final Linux installation matrix

On 2026-12-12, a fresh snapshot over `c701f804eca59e4d58c5ab3df12c2571ac9d81fc`
superseded the earlier Linux results for the changed wheel and sdist.
The [Linux verification script](../../../scripts/verify_linux.sh) identifies
the selected files and commands. This run reused the pinned Git, uv, managed
Python and package caches above. Both disposable LinuxKit 6.10.14 containers
ran with networking disabled, image pulls disabled and read-only input mounts.
Each reported Git 2.47.3, uv 0.13.14, CPython 3.13.18 and SQLite 3.54.1.
The selected source files matched the workspace after the snapshot.

| Linux environment | Focused selection | Installed wheel | Installed sdist | Post-install checksum comparison |
|---|---|---|---|---|
| ARM64 | 27 passed in 27.82 s | Pass | Pass | All five files matched |
| x86_64 under emulation | 27 passed in 51.75 s | Pass | Pass | All five files matched |

Both installations on each architecture passed the required WAL check,
scoped command checks, definition authoring, Workspace transfer, project
references, standalone ledger and uninstall. The four smoke receipts reported
the exact hashes below. A separate offline pipx 1.8.0 run on ARM64 repeated
the preceding installation, command, dependency and removal checks with this
wheel and exited 0.

```text
6f875c14206c39cadd51bf8ff895c7d375f91b9b1d48e15dcd8096c2204e565f  selected source archive
f0df9909041f360ab6f4e025ddc21f60206e3c895c7bc64449248f90cb1c43b5  alveo_cli-0.1.0.dev0-py3-none-any.whl
814cdda0e0d4c61b1c0374cf03e526bab3dbb9a304987e80279c3c35b7f60bdb  alveo_cli-0.1.0.dev0.tar.gz
ab1faa10410401bd2ee374e6423896197d858486672890e117e0e29a3808a53a  constraints.txt
cdb91828415257fdf29fa8dea86981819a71a962376c2e09668e07b4cdd8fd4c  sidecar-requirements.txt
666bc81abf589e81ad0ba47bb6d1c1b029a88273a40cfaef0812fde56abd2947  Linux ARM64 SBOM
f3d4528d231f2bc640eb89e34d6c213d86e08d9984fa1238d6cc2614d8d761f3  Linux x86_64 SBOM
6ca65feb4e7319ae6475b4c2eeb1c67468fa04ff51d3c1ae7881132f10dda1e0  scripts/sidecar.Dockerfile
dc3e15381230318ce32bea3bde3bc8a88d1bb534184cae94109c29079b8f4a7c  ARM64 sidecar.oci.tar
```

The ARM64 Sidecar build used the same wheel, the managed interpreter and
the reviewed dependency wheels. Buildx ran with network access disabled
for build steps and without cached build steps. The WAL issue is resolved
for this image. The final gate under UID and GID 65532 reported Python
3.13.18 and SQLite 3.54.1, then exited 0. The image remains **blocked**.
Trivy 0.75.0 again reported 248 Debian matches, eight Python matches and
one match each for uv and uvx. The two Gitleaks 8.30.0 findings at line 1,
columns 162 and 1939 in image config
`blobs/sha256/e289e514539a39cef2fa61377ae4f13674d002626aa1e25439a8364c19ea41fa`
both matched the previously verified public fingerprint byte for byte.
No WSL2 or hosted CI result is inferred from these local checks.

### Image findings by severity and available fixes

A second offline Trivy JSON scan of that exact OCI layout reported 258
package matches across 123 distinct advisory IDs. Counts include an advisory
for every binary or package where the scanner reported it. A listed fix
means the scanner provided a nonempty `FixedVersion`. An empty field
does not establish that a fix is impossible. No findings were suppressed.

| Severity | Matches | Fix listed | No version listed |
|---|---:|---:|---:|
| Critical | 0 | 0 | 0 |
| High | 61 | 14 | 47 |
| Medium | 91 | 32 | 59 |
| Low | 90 | 22 | 68 |
| Unknown | 16 | 0 | 16 |
| Total | 258 | 68 | 190 |

Nine Debian high matches have listed fixes. Six cover `libssl3t64`,
`openssl` and `openssl-provider-legacy` at `3.5.10-1~deb13u1`. Two cover
`libc-bin` and `libc6` at `2.41-12+deb13u6`. One covers `libzstd1` at
`1.5.7+dfsg-1+deb13u1`. All 47 high matches lacking a listed fix are
Debian packages, including three for the image's `libsqlite3-0`. The
managed interpreter passing its WAL check leaves these findings open.

| Component reported by Trivy | Installed | High | Medium | Low | Listed fixed versions |
|---|---|---:|---:|---:|---|
| Python msgpack | 1.1.2 | 2 | 0 | 0 | 1.2.1 and 1.2.3 |
| Python setuptools | 70.3.0 | 1 | 1 | 1 | 78.1.1, 83.0.0 and 84.1.0 |
| Python urllib3 | 2.7.0 | 2 | 1 | 0 | 2.8.0 |
| rsa embedded in uv and uvx | 0.9.10 | 0 | 2 | 0 | 0.10.0 |

Reading the image layers showed all three reported Python versions in
the base Python pip vendor inventory under `/usr/local`. The managed Python
pip inventory under `/opt/runtime` listed msgpack 1.2.4, urllib3 2.8.0
and setuptools 70.3.0. ALVEO's `/opt/alveo` package metadata listed
urllib3 2.8.0. The rsa advisory appeared once per binary in
`/usr/local/bin`. Reassess the base image, packaged interpreters and
build tools before the next image qualification.

## Runtime image

On 2026-12-13 (Europe/Moscow), the integrated multi-stage
[Sidecar recipe](../../../scripts/sidecar.Dockerfile) replaced the previous
single-stage candidate. These [installation receipts, hashes and outstanding
advisories](runtime-image.json) supersede earlier Linux and OCI results for
the current snapshot. Its selected files were frozen over
`c701f804eca59e4d58c5ab3df12c2571ac9d81fc`. This was a local verification
run, with no hosted CI, WSL2, external runtime or publication claim.

| Linux environment | Focused tests | uv wheel and sdist | pipx wheel | OCI build and WAL | Scan exit |
|---|---|---|---|---|---|
| ARM64 | 27 passed in 16.27 s | Pass | Pass | Pass | 1 |
| x86_64 under emulation | 27 passed in 44.70 s | Pass | Pass | Pass | 1 |

Both platforms ran the five test files listed above and the full installed
smoke checks. Each compared all five package artifacts with their manifest
again after testing. pipx 1.8.0 installed the exact wheel on each platform.
Version, help, three completion formats, doctor, dependency consistency and
removal of the environment and launcher passed in fresh stores.

The test containers reused local Git and uv caches. Missing pinned public
image layers and hash-checked x86_64 dependency wheels were provisioned separately
without exposing project files. ALVEO installations and image build steps ran
without network access. Each uncached OCI build used the matching Linux
interpreter archive and package wheel with the appropriate platform dependencies.
Only the managed interpreter and ALVEO environment were copied from the build
stage. The base retained Debian package metadata. Both final images ran the
Sidecar and uvicorn imports, SQLite gate, doctor and Sidecar CLI help as UID
and GID 65532. Python 3.13.18 reported SQLite 3.54.1. The checks confirmed
that pip was absent from both environments after uninstall. Python's bundled
ensurepip wheel remained in the standard library.

Gitleaks 8.30.0 and the CycloneDX dependency scan reported zero matches for
each distribution. Trivy 0.75.0 still **blocked both images**. Each retained
the same 41 Debian package matches across 20 advisory IDs. The totals per
image were zero critical, zero high, 26 medium, 12 low and three unknown.
None listed a fixed version in the offline database dated 2026-12-12 13:08:19
UTC. The remaining packages were `libc6`, `gcc-14-base`, `libgcc-s1`,
`libgomp1`, `libstdc++6` and `libssl3t64`. No exclusions or waivers were
applied. Relative to the previous image, the match count fell from 258 to
41 per scan and high severity matches fell from 61 to zero.

The receipt includes the full [Linux test input selection](../../../scripts/verify_linux.sh)
archive digest and a content digest. To reproduce the latter, sort the 287
regular files by repository-relative path, concatenate each lowercase SHA-256,
two spaces, path and LF, then hash the UTF-8 bytes with SHA-256. All selected
files were compared byte for byte with the checkout after the run. The two
architectures produced the same wheel and sdist.

```text
96aedd68f68a4a1ee2067464933cf50b5d07afb33b0688ecdc5f8a2fd221499b  alveo_cli-0.1.0.dev0-py3-none-any.whl
ee81e7b8931a9e8c3fc3c79a828b324b21ee870f577b959bbbe5be82501c48a8  alveo_cli-0.1.0.dev0.tar.gz
ce2bfcb091be931cdd981fbcb14865e6c698066e1ae1252ea5e11d859c4cb5ab  ARM64 sidecar.oci.tar
2d23636be8fff4b3636996c36025fcbbba3acdd203d6e23c5ad5ebbc269eb112  x86_64 sidecar.oci.tar
c361472e488fe0763b7b8ebc159e40cd6d7cb43f9420e0be3ce6d52c317ca642  runtime-image.json
```
