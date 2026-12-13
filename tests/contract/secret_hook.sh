#!/bin/sh
# Exercise real commits without putting a credential in this checkout or the logs.
set -eu
umask 077
root=$(mktemp -d)
trap 'rm -rf "$root"' EXIT
repo="$root/repo"
mkdir -p "$repo/scripts"
cp scripts/install_secret_hook.sh scripts/scan_secrets.sh "$repo/scripts/"
(
    cd "$repo"
    git init -q
    git config user.name Example
    git config user.email fixture@example.invalid
    sh scripts/install_secret_hook.sh
    sh scripts/install_secret_hook.sh
    echo clean > sample.txt
    git add sample.txt
    git commit -qm clean
    python3 - <<'PY'
import secrets
import string
from pathlib import Path

alphabet = string.ascii_letters + string.digits
value = "ghp_" + "".join(secrets.choice(alphabet) for _ in range(36))
Path("sample.txt").write_text(f'token = "{value}"\n')
PY
    git add sample.txt
    echo clean-again > sample.txt
    if git commit -qm unsafe > "$root/result" 2>&1; then
        echo 'A sensitive staged blob was accepted.' >&2
        exit 1
    fi
    grep -q 'detected a possible secret' "$root/result"
    if grep -q 'ghp_' "$root/result"; then
        echo 'Hook disclosed a finding.' >&2
        exit 1
    fi
    git add sample.txt
    git commit -qm clean-again
    test "$(git rev-list --count HEAD)" = 2
    printf '#!/bin/sh\nexit 1\n' > .git/hooks/pre-commit
    if sh scripts/install_secret_hook.sh 2>/dev/null; then
        exit 1
    fi
    grep -q 'exit 1' .git/hooks/pre-commit
)
