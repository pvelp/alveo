# Update a dedicated CLI from a local wheel

Use this when `alveo update --help` offers `--wheel`. The current CLI
must have its own [dedicated uv installation](cli-guide.md#reversible-package-maintenance).
Keep a second working CLI outside the installation for recovery. A shared
uv store or system Python installation cannot be upgraded this way.

Use absolute physical paths throughout. Select the following before starting.

- `OLD` is the current dedicated private base containing `bin/alveo`
  and `tools/alveo-cli`. `NEW` is an **absent** path in an existing
  owner-controlled directory outside that installation and the cache.
- `WHEEL` is a reviewed `alveo_cli-VERSION-py3-none-any.whl` in a directory
  you control. Set `SHA256` to the lowercase wheel digest from an
  independently verified release inventory. The update runs the new CLI
  for verification, so only approve code you trust.
- `UV` is the full path of a trusted uv executable. `CACHE` is a trusted,
  pre-populated uv cache for this Python and platform. Keep it under your
  control throughout the update. The approval binds the cache directory
  identity. Its dependency contents are trusted separately and uv can
  write cache entries. If omitted, `--cache-dir` defaults to
  `UV_CACHE_DIR` or `$HOME/.cache/uv`.

## Review and apply

Preview without creating a slot or running the installer.

```sh
"$OLD/bin/alveo" update "$NEW" --wheel "$WHEEL" --sha256 "$SHA256" \
  --uv "$UV" --cache-dir "$CACHE"
```

Check the active installation, backup paths, destination, wheel version
and hash, installer, Python and cache. Set `PLAN` to this preview's
`digest` only after review. One approval covers staging and switching.

```sh
"$OLD/bin/alveo" update "$NEW" --wheel "$WHEEL" --sha256 "$SHA256" \
  --uv "$UV" --cache-dir "$CACHE" --approve-plan "$PLAN"
"$OLD/bin/alveo" --version
```

ALVEO copies the verified wheel into a private slot, installs the base
CLI offline using cached dependencies, then checks the installed version
and `doctor --json`. A changed installation or failed check blocks the
switch. Missing dependencies require separate preparation. An incomplete
slot stays in place. Choose another unused path and review a new plan.

## Roll back

Save the successful result's `rollback_preview` argument list and
`switch.digest`. Set `SWITCH` to **that switch digest**. Keep the two
installations intact. Run the returned preview from a working CLI with
update support. Set `UNDO` to the new digest after review.

```sh
alveo update "$NEW" --installation "$OLD" --rollback "$SWITCH"
alveo update "$NEW" --installation "$OLD" --rollback "$SWITCH" --approve-plan "$UNDO"
"$OLD/bin/alveo" --version
```

If activation was interrupted, use the independent CLI. Follow the
reported recovery preview when available. If no output survived, inspect
`alveo update "$NEW" --installation "$OLD"` to recover the package switch
digest. Verify both installations against the reviewed inputs before
requesting rollback. A conflicting or changed installation requires
manual reconciliation. Preserve both slots and the backup files.
