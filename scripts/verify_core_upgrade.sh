#!/usr/bin/env bash
# Run from a prepared checkout. Never read or replace the operator's installation.
set -euo pipefail
umask 077
beta=${1:?Supply the downloaded public beta.1 wheel}
dist=${2:?Supply the checked Core directory}
expected=c20853199bf4000fc0a2e08ff41745a17cb4ce68824e442264a0d67be295af78
if [[ ! -f "$beta" || -L "$beta" || $(shasum -a 256 < "$beta" | awk '{print $1}') != "$expected" ]]; then
    echo "Invalid public beta checksum." >&2
    exit 1
fi
export UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never
python=.venv/bin/python
"$python" -I scripts/verify_distribution.py verify "$dist" --core \
    --manifest-sha256 "${3:?Supply the independent build manifest digest}" >&2
wheel=alveo_cli-1.0.0-py3-none-any.whl
pin=$(awk -v wheel="$wheel" '$2 == wheel {print $1}' "$dist/SHA256SUMS")
[[ $pin =~ ^[0-9a-f]{64}$ ]]
# Runner tool directories may be shared. Isolate a copy of the runner's pinned uv.
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cp "$(command -v uv)" "$work/uv"
chmod 700 "$work/uv"
PATH="$work:$PATH" "$python" -I tests/acceptance/benchmark_upgrade.py \
    "$beta" "$dist/$wheel" "$pin" --pairs 1
