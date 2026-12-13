#!/bin/sh
# Only for disposable owner-provisioned hosts with offline caches.
set -eu
export UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never
: "${VERIFY_PYTHON:=3.13.18}"
case "${1:-}" in
    wsl2)
        if ! grep -qi 'microsoft-standard-WSL2' /proc/sys/kernel/osrelease 2>/dev/null ||
            [ -e /.dockerenv ] || [ -e /run/.containerenv ]; then
            printf '%s\n' 'Run directly in a protected WSL2 distribution.' >&2
            exit 2
        fi
        uv sync --project .specify/tooling --locked --managed-python --python "$VERIFY_PYTHON"
        uv sync --locked --all-extras --managed-python --python "$VERIFY_PYTHON"
        .venv/bin/python scripts/verify_wsl.py
        uname -srm > dist/wsl2.txt
        ;;
    sidecar)
        : "${ALVEO_WHEELHOUSE:?Supply the approved Linux wheel directory}"
        test -d "$ALVEO_WHEELHOUSE"
        uv sync --locked --all-extras --managed-python --python "$VERIFY_PYTHON"
        sh scripts/build_distribution.sh dist
        pipx_store=$(mktemp -d)
        export PIPX_HOME="$pipx_store/home" PIPX_BIN_DIR="$pipx_store/bin"
        export PIP_NO_INDEX=1 PIP_FIND_LINKS="$ALVEO_WHEELHOUSE"
        export PIP_CONSTRAINT="$PWD/dist/constraints.txt"
        pipx install --python "$PWD/.venv/bin/python" dist/*.whl
        "$PIPX_BIN_DIR/alveo" doctor --json > dist/pipx.json
        pipx uninstall alveo-cli
        mkdir sidecar-build
        cp dist/*.whl dist/sidecar-requirements.txt sidecar-build/
        runtime=$(.venv/bin/python -I -c "import sys; print(sys.base_prefix)")
        tar --exclude=__pycache__ -cf sidecar-build/python.tar -C "$runtime" .
        docker buildx build --network=none --pull=false --file scripts/sidecar.Dockerfile \
            --build-context "wheelhouse=$ALVEO_WHEELHOUSE" \
            --output type=oci,dest=dist/sidecar.oci.tar sidecar-build
        test -s dist/sidecar.oci.tar
        uv run --offline --no-sync python scripts/verify_distribution.py checksums dist \
            > dist/SHA256SUMS
        sh scripts/scan_distribution.sh dist
        ;;
    *)
        printf '%s\n' 'Choose wsl2 or sidecar.' >&2
        exit 2
        ;;
esac
