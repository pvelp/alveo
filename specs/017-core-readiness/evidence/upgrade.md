# T028 · Switch from Core alpha.4 and restore the old launcher

On 2026-12-20 the [offline probe](../../../tests/acceptance/benchmark_upgrade.py)
installed the local copy of the alpha.4 release wheel, created a synthetic site
with an existing brief, registered it and recorded the files below the
temporary workspace. It previewed and approved the explicit wheel switch
in a disposable uv installation. The replacement CLI resumed the registered
project through chat without dispatch. A distinct rollback preview and
approval restored the original executable, path and version. File content
digests matched across the switch and rollback. Both slots contained the same
15 dependency versions. The first prototype of the probe tried timing the
archived launcher before rollback. The corrected probe times both launchers
only after restoration.

| Profile | Runtime | Slot switch, resume, rollback | Records |
|---|---|---|---|
| macOS ARM64 | CPython 3.13.8, SQLite 3.54.1, uv 0.11.7 | Pass | [Six pairs per condition](upgrade-matched.json) |
| Linux ARM64 | CPython 3.13.18, SQLite 3.54.1, uv 0.13.14 | Pass | [One pair per condition](upgrade-linux-arm64.json) |
| Linux x86-64 | CPython 3.13.18, SQLite 3.54.1, uv 0.13.14 | Pass under emulation | [One pair per condition](upgrade-linux-amd64.json) |

The checkout carries local version 0.1.0a1, lower than the released
0.1.0a4. Selection was by SHA-256. This exercises package replacement,
state preservation and recovery. No claim about semver upgrade ordering,
migration of every historical project, a native Linux runner or release
readiness follows. A stable rehearsal still needs the actual release
candidate and clean host matrix.

## Reproduction

Use a fresh output directory and the locked checkout. Obtain the reviewed
alpha.4 wheel from your offline release archive. The script pins its digest
and that of the shared constraints file. Inspect the new wheel and pass
its exact digest separately. It checks both the update plan and final bytes.

```sh
sh scripts/build_distribution.sh "$BUILD" --core
.venv/bin/python -I tests/acceptance/benchmark_upgrade.py "$ALPHA4" "$CHECKOUT_WHEEL" "$CHECKOUT_SHA256"
```

The measured checkout wheel was
`cab773a91fd18260557f59f6f51aee2b3db55a6774ac6c58f23de854f484f793`.
The [probe](../../../tests/acceptance/benchmark_upgrade.py) was
`e64975451235ba2adf3f4431cda29f23bdd1d4f7b39612ec53ce43259013e1b2`.
On Linux use `--pairs 1` for functional checks. The matching
[uv image](../../../scripts/verify_linux.sh) digest was
`46bc0916a30aded96609f43290be9dd00e74ebc6e9a6cb70adc021205b17641a`.
Each temporary container ran offline with no pulls, capabilities or writeable
host mounts. Only the cached runtime and dependencies, two wheels, script and
constraints file were mounted read-only. Extraction and work used tmpfs.

## Startup cost

Medians in milliseconds, six pairs per row on the Mac. Each pair used fresh
directories in alternating order and the same JSON goal on the shared
`start` path. Setup includes the preview and an immediate scripted confirmation.
The percent column is the median of paired setup changes.

| Project | Preview alpha.4 | Preview checkout | Setup alpha.4 | Setup checkout | Paired change |
|---|---:|---:|---:|---:|---:|
| Empty | 335 | 352 | 679 | 708 | +4.42% |
| Existing | 340 | 350 | 679 | 705 | +3.56% |

The [earlier pilot](upgrade-pilot.json) used a different checkout wheel
and lacked dependency equality checks. Its measurements are excluded.
The final measurements cover local process startup through registration
only. They exclude installation, model reasoning, human time, tasks, review
and quality. They cannot establish 014/T007 or 017/T026.
