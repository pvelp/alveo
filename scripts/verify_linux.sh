#!/bin/sh
# Usage: sh scripts/verify_linux.sh arm64|amd64 [--core]
# For a fully offline run set ALVEO_LINUX_CACHE to a trusted directory containing
# <arch>/cache.tar and <arch>/debs/*.deb. Otherwise approve downloads first.
set -eu
case "${1:-}" in
    arm64|amd64) arch="$1" ;;
    *) printf '%s\n' 'Choose arm64 or amd64.' >&2; exit 2 ;;
esac
shift
case "$#:${1:-}" in
    0:) extras=--all-extras ;;
    1:--core) extras= ;;
    *) printf '%s\n' 'The only optional argument is --core.' >&2; exit 2 ;;
esac
scope=${1:-}
image='ghcr.io/astral-sh/uv:0.13.14-python3.13-trixie-slim@sha256:46bc0916a30aded96609f43290be9dd00e74ebc6e9a6cb70adc021205b17641a'
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
mkdir "$work/checkout"
if [ "${ALVEO_LINUX_CACHE+set}" = set ]; then
    deps="${ALVEO_LINUX_CACHE:?Supply an absolute cache path}/$arch"
    case "$deps" in
        /*) ;;
        *) printf '%s\n' 'Supply an absolute cache path.' >&2; exit 2 ;;
    esac
    set -- "$deps"/debs/*.deb
    if [ ! -f "$deps/cache.tar" ] || [ ! -s "$deps/cache.tar" ] || [ ! -f "$1" ]; then
        printf 'Incomplete offline cache for %s.\n' "$arch" >&2
        exit 2
    fi
else
    deps="$work/deps"
    mkdir "$work/inputs" "$deps"
    uv export --locked --offline --no-header --no-annotate --no-emit-project \
        ${extras:+"$extras"} --output-file "$work/inputs/requirements.txt" >/dev/null

    # Give this container only the public dependency list. Keep the Linux cache in a tar
    # archive so that case-sensitive Python files survive a case-insensitive host volume.
    docker run --rm --platform "linux/$arch" \
        -v "$work/inputs:/inputs:ro" -v "$deps:/work" \
        -e UV_CACHE_DIR=/tmp/cache -e UV_PYTHON_INSTALL_DIR=/tmp/python "$image" sh -ec '
    mkdir -p /work/debs/partial
    apt-get update -qq
    apt-get -o Dir::Cache::archives=/work/debs --no-install-recommends --download-only \
        install -qy git=1:2.47.3-0+deb13u1
    uv python install 3.13.18
    uv pip install --target /tmp/warm --managed-python --python 3.13.18 \
        --require-hashes -r /inputs/requirements.txt
    uv pip install --target /tmp/backend --managed-python --python 3.13.18 uv_build==0.11.7
    tar cf /work/cache.tar -C /tmp python cache
'
fi

if [ "$scope" = --core ]; then
    set -- tests/contract/test_core_distribution.py tests/integration/test_installed_workspace.py
else
    set -- tests/integration/test_uv_install.py tests/integration/test_registry_distribution.py \
        tests/acceptance/test_release_artifacts.py tests/acceptance/test_documentation.py \
        docs/cli-guide.md schemas/openapi/sidecar-v1.yaml
fi

COPYFILE_DISABLE=1 tar --exclude='__pycache__' --exclude='*.pyc' \
    -cf "$work/checkout/source.tar" pyproject.toml uv.lock README.md README.ru.md LICENSE \
    src/alveo scripts tests/conftest.py tests/contract/test_distribution_checksums.py "$@"
docker run --rm --platform "linux/$arch" --network=none --pull=never \
    -v "$work/checkout:/source:ro" \
    -v "$deps/cache.tar:/work/cache.tar:ro" -v "$deps/debs:/work/debs:ro" \
    -e UV_CACHE_DIR=/tmp/cache -e UV_PYTHON_INSTALL_DIR=/tmp/python \
    -e UV_OFFLINE=1 -e UV_PYTHON_DOWNLOADS=never -e "EXTRAS=$extras" "$image" sh -ec '
    uname -srm
    uv --version
    dpkg -i /work/debs/*.deb >/dev/null
    git --version
    tar xf /work/cache.tar -C /tmp
    mkdir /tmp/product
    cd /tmp/product
    sha256sum /source/source.tar
    tar xf /source/source.tar
    find . -type f -printf "%P\\0" | LC_ALL=C sort -z | xargs -0 sha256sum >/tmp/inputs
    wc -l /tmp/inputs
    sha256sum /tmp/inputs
    uv sync --locked --managed-python --python 3.13.18 ${EXTRAS:+"$EXTRAS"}
    .venv/bin/pytest -q --tb=short tests
    sh scripts/build_distribution.sh dist "$@"
    cat dist/SHA256SUMS
    manifest=$(sha256sum dist/SHA256SUMS)
    echo "$manifest"
    .venv/bin/python scripts/verify_distribution.py smoke dist "$@" \
        --constraints dist/constraints.txt --require-wal
    .venv/bin/python scripts/verify_distribution.py verify dist "$@" \
        --manifest-sha256 "${manifest%% *}"
    sha256sum --check --quiet /tmp/inputs
' sh ${scope:+"$scope"}
