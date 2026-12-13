#!/bin/sh
# This file also runs as a standalone hook, copied outside the working tree.
set -eu
version=2.22.0
if [ "${0##*/}" = pre-commit ]; then
    set -- staged
fi
binary=$(git rev-parse --git-path "alveo-tools/kingfisher-$version" 2>/dev/null || :)
if [ -z "$binary" ] || [ ! -x "$binary" ]; then
    binary=$(command -v kingfisher || :)
fi
if [ -z "$binary" ] || [ "$("$binary" --version 2>/dev/null)" != "kingfisher $version" ]; then
    echo "Install Kingfisher $version as described in CONTRIBUTING.md." >&2
    exit 1
fi

case "$1" in
    staged)
        set -- . --staged
        ;;
    history)
        test "$(git rev-parse --is-shallow-repository)" = false || {
            echo 'Fetch full Git history before scanning.' >&2
            exit 1
        }
        set -- . --branch HEAD --git-history full --no-dedup \
            --baseline-file .github/kingfisher-history.yml
        ;;
    distribution)
        test -d "$2" || exit 1
        set -- "$(cd "$2" && pwd -P)" --git-history none --extraction-depth 3
        ;;
    *)
        echo 'Usage: scan_secrets.sh staged | history | distribution DIRECTORY' >&2
        exit 1
        ;;
esac
# Keep provider credentials and alert settings out of the scanner environment.
# Preserve an alternate index when Git prepares a partial commit.
if env -i HOME="$HOME" PATH="$PATH" \
    ${GIT_INDEX_FILE+"GIT_INDEX_FILE=$GIT_INDEX_FILE"} \
    "$binary" scan "$@" --quiet --redact --no-ignore --no-validate \
    --no-update-check --commit-metadata=false --format json >/dev/null 2>&1; then
    exit 0
else
    status=$?
fi
case "$status" in
    2??) echo 'Kingfisher detected a possible secret. Inspect the changes privately.' >&2 ;;
    *) echo "Kingfisher could not complete the scan (exit $status)." >&2 ;;
esac
exit "$status"
