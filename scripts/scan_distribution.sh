#!/bin/sh
# The runner supplies reviewed scanner builds and a current offline database.
set -eu
output=${1:?Supply the reviewed distribution directory.}
test "$(gitleaks version)" = '8.30.0'
trivy --version | grep -Fx 'Version: 0.75.0'
trivy --version
result=0
gitleaks dir --redact --no-banner --max-archive-depth=2 "$output" || result=1
scan_offline() {
    trivy "$@" --offline-scan --skip-db-update --skip-java-db-update \
        --skip-version-check --disable-telemetry --exit-code 1
}
scan_offline sbom "$output/sbom.cdx.json" || result=1
if [ -f "$output/sidecar.oci.tar" ]; then
    # Trivy requires the exported archive as an OCI layout directory.
    layout=$(mktemp -d)
    trap 'rm -rf "$layout"' EXIT
    uv run --offline --no-sync python - "$output/sidecar.oci.tar" "$layout" <<'PY'
import re
import sys
import tarfile

with tarfile.open(sys.argv[1], "r:") as archive:
    for member in archive:
        if member.isdir() and member.name in ("blobs", "blobs/sha256"):
            continue
        if not member.isfile() or not re.fullmatch(
            r"index\.json|oci-layout|blobs/sha256/[0-9a-f]{64}", member.name
        ):
            raise ValueError("Unexpected OCI archive entry.")
        archive.extract(member, sys.argv[2], filter="data")
PY
    scan_offline image --cache-backend memory --scanners vuln --input "$layout" || result=1
fi
exit "$result"
