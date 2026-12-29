# From ALVEO Core beta.1 to 1.0.0

This guide is for a **local rehearsal**. Use disposable projects and synthetic data.
The candidate is unsigned. Keep your everyday CLI in place. A future release must
supply its own independently verified inventory and approval.

## Choose a path

| Current installation | What to do |
| --- | --- |
| Standard `uv tool install`, a shared store, or unsure | Use the separate installation below. Only the explicit path runs the new build. |
| A dedicated ALVEO installation with its own `bin/alveo` and `tools/alveo-cli` | You can use the reversible switch below after reviewing both paths. |
| Only want to see Office | Run the private practice launcher supplied with the review copy. It creates a new temporary company each time. |

### Before you change anything

1. Finish or pause deliveries and settle any unknown outcome with its original
   recipient. Record the current version and pending decisions. Close Office and
   all other CLI and coordinator processes using this state. For a registered
   team, run `alveo team chat --status` from the project directory and keep the
   roster and pending calls private. Save the task state from
   `alveo team resume --json` as well. If the team has a custom journal, pass `--store` with its
   absolute path to each command. Stop the clients before taking a snapshot.
2. Keep the existing installation and a verified private snapshot of the
   workspace, including `.alveo/`, your selected private stores, any external
   project journal and its associated files. Preserve the original project path.
   Include `~/.alveo-chat-*` directories used by the project and, if present,
   `~/.alveo-workspaces-v1.json` and `~/.alveo-office-v1.json`. These two files
   may contain **other projects**. Do not copy them into a project or share them.
   Check that the snapshot can be restored in isolation.
3. On macOS ARM64 or Linux ARM64/x86-64, select a trusted uv executable,
   a supported Python with a passing SQLite check and a populated local uv
   cache. Use an account you control. No package downloads are needed with a
   prepared cache. Confirm that the current beta reports `alveo 0.1.0b1`.

## Verify the files first

In a Bash session, use absolute physical paths throughout, without symlink
aliases. Set `CORE` to the path of the reviewed directory
containing the five files. Set `EXPECTED` to the full 64-character SHA-256
of `SHA256SUMS` from the independent review record. The example uses Python 3.13.
Stop on any error. Keep these paths under your control throughout.

```bash
WHEEL="$CORE/alveo_cli-1.0.0-py3-none-any.whl"
SHA256=$(python3 -I - "$CORE" "$EXPECTED" <<'PY'
from pathlib import Path
import hashlib, re, sys
root, pin = Path(sys.argv[1]), sys.argv[2]
wheel = "alveo_cli-1.0.0-py3-none-any.whl"
required = {wheel, "alveo_cli-1.0.0.tar.gz", "constraints.txt", "sbom.cdx.json"}
def read(name):
    file = root / name
    if file.is_symlink() or not file.is_file():
        raise SystemExit("Expected a regular release file")
    return file.read_bytes()
if not root.is_absolute() or root.is_symlink() or {p.name for p in root.iterdir()} != required | {"SHA256SUMS"}:
    raise SystemExit("Check the Core folder")
raw = read("SHA256SUMS")
if hashlib.sha256(raw).hexdigest() != pin:
    raise SystemExit("Unexpected manifest")
for line in raw.decode("ascii").splitlines():
    digest, name = line.split("  ")
    if name not in required or not re.fullmatch("[0-9a-f]{64}", digest):
        raise SystemExit("Unexpected manifest entry")
    if hashlib.sha256(read(name)).hexdigest() != digest:
        raise SystemExit("Changed file")
    required.remove(name)
    if name == wheel:
        wheel_hash = digest
if required:
    raise SystemExit("Incomplete manifest")
print(wheel_hash)
PY
) && printf 'Verified wheel SHA-256 %s\n' "$SHA256"
```

Check the printed digest against the reviewed wheel. Do not continue if
the command failed or the digest is missing.

## Standard uv installation

Use a fresh private directory without adding it to your shell configuration.
The commands below leave the default tool store and shell search path alone.
The subshell keeps the constraints filename relative even when the folder
name contains spaces.

```bash
SLOT=$(mktemp -d "$HOME/alveo-review.XXXXXXXX") &&
  (cd "$CORE" && UV_TOOL_DIR="$SLOT/tools" UV_TOOL_BIN_DIR="$SLOT/bin" \
    uv --offline --no-config tool install --no-python-downloads --no-build \
      --python 3.13 --compile-bytecode --constraints ./constraints.txt "$WHEEL") &&
  "$SLOT/bin/alveo" --version &&
  "$SLOT/bin/alveo" doctor --json
```

Expect `alveo 1.0.0` and `sqlite.concurrent_wal_version_check` set to
`pass`. Keep the value of `SLOT` private. If setup
fails, leave the original installation alone. Review the error and use a
new empty directory for a fresh attempt. A separate executable still uses
the current account's journals. Run only on a disposable account or project
for this rehearsal.

## Dedicated installation only

Skip this section for a standard uv store. Set `OLD` to the existing private
dedicated base, `NEW` to a **nonexistent** sibling, `UV` to the trusted
executable and `CACHE` to an operator-controlled cache outside both slots.
Use a cache prepared with the reviewed versions. The switch verifies the
wheel digest and resolves dependencies offline from this cache. It does
not pass your constraints file to uv. Keep another working CLI outside the
two installations for recovery. First ask for the switch plan.

```bash
"$OLD/bin/alveo" update "$NEW" --installation "$OLD" --wheel "$WHEEL" \
  --sha256 "$SHA256" --uv "$UV" --cache-dir "$CACHE"
```

Review the destination, original installation, cache, interpreter and
wheel digest. Only after accepting this exact preview, set `PLAN` to its
`digest` and repeat with approval.

```bash
"$OLD/bin/alveo" update "$NEW" --installation "$OLD" --wheel "$WHEEL" \
  --sha256 "$SHA256" --uv "$UV" --cache-dir "$CACHE" --approve-plan "$PLAN"
```

Keep the returned `rollback_preview` argument list and `switch.digest`.
Before opening any project, compare the installed packages against the reviewed
Core 1.0.0 inventory on macOS or Linux. This check recognizes the one Windows-only
pin in that inventory. Expect version 1.0.0 and a passing SQLite check.

```bash
"$NEW/tools/alveo-cli/bin/python" -I - "$CORE" "$EXPECTED" <<'PY' &&
from pathlib import Path
from importlib.metadata import distributions
import hashlib, re, sys
root, pin = Path(sys.argv[1]), sys.argv[2]
manifest = (root / "SHA256SUMS").read_bytes()
data = (root / "constraints.txt").read_bytes()
record = hashlib.sha256(data).hexdigest() + "  constraints.txt"
if hashlib.sha256(manifest).hexdigest() != pin or record not in manifest.decode().splitlines():
    raise SystemExit("Recheck the approved inventory")
def name(s):
    return re.sub(r"[-_.]+", "-", s).lower()
expected = {"alveo-cli": "1.0.0"}
for row in data.decode().splitlines():
    row = row.strip()
    if not row or row.startswith("#") or row == "colorama==0.4.6 ; sys_platform == 'win32'":
        continue
    package, version = row.split("==")
    expected[name(package)] = version
installed = sorted((name(d.metadata["Name"]), d.version) for d in distributions())
if installed != sorted(expected.items()):
    raise SystemExit("Unexpected dependencies. Keep clients closed and review rollback.")
PY
  "$OLD/bin/alveo" --version && "$OLD/bin/alveo" doctor --json
```

If any check fails, keep clients closed. Preserve the two slots and use the
independent CLI to review rollback. If the switch was interrupted and no output
survived, inspect `alveo update "$NEW" --installation "$OLD"` with that CLI to
recover the switch digest. Reconcile any conflicting files before continuing.

## Check the result

- Use the selected full launcher path. In the original practice folder,
  compare `team chat --status` with the private record of members and pending
  calls. Use `team resume --json` for tasks and outstanding decisions. Use the
  same `--store` path if applicable. If people are missing, check the project
  and journal paths before making any changes.
- Run the selected CLI with `office .`. Keep the terminal open. Use the
  browser window it opens, or run `office . --no-open` and open the private
  link on this computer. Opening the source HTML directly leaves it at
  **Connecting**. For a company, choose **Company**. Its presence depends
  on the workspace type. The session ends on expiry or Ctrl+C.
- If an old client is still running, close it before any new writes. A
  sample JSON import belongs only in a disposable company. Real accounts,
  external CRM feeds and real-project data are outside this rehearsal.

## Roll back without mixing versions

Stop all clients. Preserve any newer records separately. Reverting the
executable does **not** undo journal writes or external actions.

For a separate installation, stop using the temporary path and return to
the saved original launcher. For a dedicated switch, check the exact
`rollback_preview` and set `SWITCH` to the saved **switch** digest. Use
the following only if the paths match the returned preview.

```bash
"$OLD/bin/alveo" update "$NEW" --installation "$OLD" --rollback "$SWITCH"
```

After reviewing this new rollback preview, set `UNDO` to its digest.

```bash
"$OLD/bin/alveo" update "$NEW" --installation "$OLD" --rollback "$SWITCH" \
  --approve-plan "$UNDO"
```

Verify the original CLI reports `alveo 0.1.0b1`. Restore the matching
pre-upgrade snapshot before opening a project with an older client. Check
for changes in every project covered by a shared journal first. If another
project has changed, preserve both copies and reconcile them before replacing
any shared file. Do not overwrite a newer journal or assume a downgrade
can read it. Compare the restored roster, files and pending receipts. Do not
retry an uncertain delivery.
