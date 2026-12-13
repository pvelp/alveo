#!/bin/sh
# Install only in this repository. Leave custom hook managers and hooks intact.
set -eu
cd "$(git rev-parse --show-toplevel)"
if git config --get core.hooksPath >/dev/null; then
    echo 'Custom hooksPath detected. Add sh scripts/scan_secrets.sh staged to your hook.' >&2
    exit 1
fi
source=scripts/scan_secrets.sh
hook=$(git rev-parse --git-path hooks/pre-commit)
if [ -e "$hook" ] || [ -L "$hook" ]; then
    if [ ! -L "$hook" ] && [ -f "$hook" ] && [ -x "$hook" ] && cmp -s "$source" "$hook"; then
        exit 0
    fi
    echo 'Existing pre-commit hook preserved. Integrate the staged check manually.' >&2
    exit 1
fi
mkdir -p "$(dirname "$hook")"
temp=$(mktemp "$hook.XXXXXXXX")
trap 'rm -f "$temp"' EXIT
cp "$source" "$temp"
chmod 755 "$temp"
ln "$temp" "$hook"
echo 'Installed the ALVEO Kingfisher pre-commit check.'
