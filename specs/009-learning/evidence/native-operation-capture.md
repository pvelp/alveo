# Native Operation completion import

The AI-DLC 2.12.0 state writer can append a completion reason and optional usage
fields to a terminal workflow event. The previous importer accepted only the scope
and details fields. Two synthetic terminal imports with the additional documented
fields returned `invalid-import` before the correction.

The pinned source was inspected in a local Git object database at
`a278ff752ef08068e491adaebd191767e4e203d9`. The state writer emits the phase
verification and completion events, and the usage formatter defines the token
counts and optional costs and breakdowns. [State writer](https://github.com/awslabs/aidlc-workflows/blob/a278ff752ef08068e491adaebd191767e4e203d9/core/tools/aidlc-state.ts#L6777-L6786) · [Usage formatter](https://github.com/awslabs/aidlc-workflows/blob/a278ff752ef08068e491adaebd191767e4e203d9/core/tools/aidlc-usage.ts#L1310-L1338)

The local owner capture now recognizes these metadata fields. Unknown or repeated
fields, incomplete count sets and malformed counts fail validation. The importer
keeps the existing phase, completed-stage, owner, consent, digest and scope checks.
The private receipt retains the upstream file digest. Tests check that model and
agent labels and reason text remain in the original shard. Replaying a reviewed
capture leaves one observation and preserves the source bytes.

On macOS ARM64 with CPython 3.13.8 the following test selection passed 38 cases.
Ruff lint, format and strict mypy passed for the changed code.

```sh
uv run --locked --extra sidecar --extra mcp --extra registry --offline pytest -q \
  tests/integration/test_evolution_capture.py tests/integration/test_experience.py
```

Source SHA-256 `cec880489198e472de1eddb67607a86a6431a5e13bc09118a429d744d9af9135`
(`src/alveo/learning/imports.py`). Test SHA-256
`7d7f8d16ffdd3a05d02505af27e6c9c46c12202563f47c4b229a5c672459bc08`
(`tests/integration/test_evolution_capture.py`).

This verifies ALVEO's scoped import with synthetic records matching the pinned
source. Running the upstream TypeScript emitter directly on this host required
the unavailable Bun runtime. Automatic capture from a qualified lifecycle runtime
remains outstanding under T006.

The later [terminal listener checks](operation-listener.md) exercise automatic
local consumption for one approved, digest-pinned native Operation signal.
Running the upstream emitter or a live agent remains outside this evidence.
