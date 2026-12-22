# T027 · Core compatibility baseline

Snapshot for the local readiness work on 2026-12-20. The owner accepted the baseline in [ADR-075](../../../docs/project/adr.md#adr-075--core-compatibility-baseline). The count includes administrative commands, nested groups
and the root. It does not measure actions required to start a project.
The CLI fingerprint covers command paths, option spellings and required
flags. It omits parameter types, defaults, help, output formatting and exit
codes. The schema fingerprints include generated examples and descriptions.
A changed digest calls for review. It does not decide compatibility.

Existing checks exercise [manifest round trips](../../../tests/contract/test_schema.py),
[canonical references](../../../tests/contracts/test_canonical_ports.py),
[MCP authorization](../../../tests/contract/sidecar/test_mcp.py) and
[installed CLI examples](../../../tests/acceptance/test_documentation.py).
The MCP catalogs are separate profiles. The decision tool additionally
requires a specific owner confirmation. The journal adapter is included
because a new CLI must be able to resume work.

For release review, compare with released
fixtures for input defaults, JSON output, exit codes, older journal replay,
HTTP and streaming behavior. No interface was promoted by this inventory.

## Measurements

```text
CLI command tree including groups and root 192 b1519ed80a85a79535973dc8921227c01f5ce47b59218fbceba468cf62fa435a
Top-level commands and groups 38
agent, attach, audit, bootstrap, brief, capabilities, completion, config, connect, detach, diff, doctor, export, hooks, import, init, inspect, install, knowledge, learning, openbot, project, recovery, registry, run, runtime, setup, sidecar, skills, solo, start, status, tasks, team, update, validate, workflow, workspace
Schema agent-instance 548bb7fea4d831351126b06f9a81becd66847e03e1dfa119670a489d4815fc2a
Schema bootstrap 389ece314806ccbfac60dee8f2ed68afa653a22763e6820c36cff1dcbdec53a1
Schema canonical b9b96bca5e14cf8e9a6eeaa661ab45e286399b3f5a397d7d447fbc145819953e
Schema power b569c0dd3830d59b1ff8affcee47e3b3a4bbc5aee91f6daa4116ee33d4745b47
Schema role d39fdd887fb4a6285bc8d42758e395b77dfe5a9ce84594c3c4dc9e87ff90542c
Schema skill 763e0d071beac907af8b873af1cd77ef3b4abe85db0884a636fd74dddc7fc729
Schema team feb3ab76c1edd15407b975903bad611b0a9b5e39a74059f888a6bac613a29849
Schema team-instance c2859c192e3f81640b58be2c2ee57ae604eaa04edbc11856fcce21b97868688d
Schema workspace faa5fc0e806f7ce2ead27dd1c2d82580fba8b78cede453818fbff8924b5e27f7
Chat actions 4c6908428fd724537d666cf9699cd8a4586513bae3d1bee6508129b69fe36c2e
Journal 4c3451aca6b8890d4409526fff000f9d2c5e2e89bf5f4e74cd8f94a5ea332af9
Start f7194dbe5f4ad306cfe3d34173d2f7ddbab4ccad3a2e5a1dba28f5fed07d702b
Cycle 9d0567107ec9018cb4610f08770a8097679c11bd41d8be1ac4c0e6eff74ef40b
HTTP paths 16 b49c267a650735d7bf2a89e66be805b1cac4a411b05f41a3a31c0f9af739abdb
Core MCP ['alveo_profile', 'bootstrap_preview', 'project_context'] 4eb172cc048fb8aadd4d4f2c76d1c74c28b04804b04900aa7355f4ae5a6a022a
Workforce MCP ['project_blockers', 'project_status', 'team_templates'] 36d4f7a726f0a3a4dbba5ecd1bbb9a3dcd5c5eceb7ccd6947d0849e5669186fb
Owner confirmation ['decide_run_plan'] 1086b8c9696d3e6d9877ee7df91fb6bc817ab88ebe33b2888b401713290027b0
```

## Reproduction

Run in the existing development environment with the optional MCP
dependencies. Two local executions with different hash seeds agreed.

```sh
.venv/bin/python - <<'PY'
import hashlib, json
from pathlib import Path
import yaml
from typer.main import get_command
from alveo.cli import app
from alveo.config.schemas import _MODELS, manifest_schema
from alveo.orchestration.chat_protocol import COMMAND, EVENT
from alveo.bootstrap.start import StartRequest
from alveo.orchestration.chat_cycle import Cycle
from alveo.server import mcp

def digest(value):
    raw = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(raw.encode()).hexdigest()

def walk(cmd, path=()):
    if cmd.hidden:
        return
    yield (" ".join(path), [(p.opts, p.secondary_opts, p.required) for p in cmd.params])
    for key, sub in sorted(getattr(cmd, "commands", {}).items()):
        yield from walk(sub, (*path, key))

commands = dict(walk(get_command(app)))
print("CLI command tree including groups and root", len(commands), digest(commands))
top = [key for key in commands if key and " " not in key]
print("Top-level commands and groups", len(top))
print(", ".join(top))
for kind in sorted(_MODELS):
    print("Schema", kind, digest(manifest_schema(kind)))
for label, schema in (("Chat actions",COMMAND.json_schema()), ("Journal",EVENT.json_schema()),
                     ("Start", StartRequest.model_json_schema()), ("Cycle", Cycle.model_json_schema())):
    print(label, digest(schema))
api = yaml.safe_load(Path("schemas/openapi/sidecar-v1.yaml").read_text())
print("HTTP paths",len(api["paths"]),digest(api))
for label,tools in (("Core MCP",mcp._TOOL_MODELS),("Workforce MCP",mcp._WORKFORCE),
                    ("Owner confirmation",{"decide_run_plan": (mcp._DecisionInput, mcp.Approval)})):
    refs = {k:[v[0].model_json_schema(), v[1].model_json_schema()] for k,v in tools.items()}
    print(label, sorted(refs), digest(refs))
PY
```

## Local drift checks

The [review guide](../../../docs/public-interfaces.md) links the executable
baseline, which adds type, default and parameter constraints to the shorter
inventory above. Reproduced the inventory with hash seeds 81 and 221 after
adding the opt-in practice comparison. Only the CLI digest changed.
The baseline flags drift for
owner review. Replaced an initially reconstructed MCP owner schema with
checks on actual SDK advertisements in all three profiles after independent
review. Added the CLI and legacy config tests to the Core distribution CI job.
The optional sidecar suite continues to verify the HTTP and MCP behavior.

The full [review guide](../../../docs/public-interfaces.md) command plus
`tests/acceptance/test_upgrade_probe.py` passed 92 tests on macOS ARM64,
Python 3.13.8, SQLite 3.54.1. The Linux CI contract, CLI drift and manifest
suite passed 78 tests, including a simulated option-default change. These
sets overlap. The seven loopback skips in the development sandbox were
rerun with local socket access.

The owner authorized only missing locked packages from PyPI. A temporary
Python 3.12.13 installation used the same checkout wheel as the
[slot test](upgrade.md). All 74 CLI, manifest and canonical port checks
passed. The wider 92-test run recorded 89 passes, two WAL skips and one
AG-UI failure at the journal request (HTTP 409). The interpreter links
SQLite 3.50.4. Its doctor report marks concurrent WAL unverified.
The existing guard remains mandatory. This runtime does not qualify.
Use a build with [fixed SQLite](https://sqlite.org/wal.html#the_wal_reset_bug)
to repeat the write-dependent run. No dependency or runtime was changed
in the user's installation.

| Input | SHA-256 |
|---|---|
| test_public_surfaces.py | 5fef9bf06523a3acc6f005e46c3b09de41c1fdcc76003ca9ed41b2283372de6f |
| public-surfaces.json | d6150f5c92ad67f2987627b01204bbd029f14c87cd9b51591d90ffb74f8d690f |
| test_mcp.py | 4b0e08ab39fcd8a3f4deb343ed2f78860d96a98f0e4db113dbf4978584ab3725 |

## Python 3.12.13 with a newer SQLite build

On 2026-12-20 the owner approved a temporary uv and CPython installation
for this rerun on macOS ARM64. **92 passed in 15.38 s, zero skips,
failures or errors.** The installed CLI reported SQLite 3.53.1 and
`concurrent_wal_version_check=pass`. The previous 3.12.13 build still
reports SQLite 3.50.4 and fails the gate. The WAL policy is unchanged.

| CPython build | SQLite | Passed | Skipped | Failed |
|---|---|---:|---:|---:|
| 20260414 | 3.50.4 | 89 | 2 | 1 |
| 20260807 | 3.53.1 | 92 | 0 | 0 |

Verified the [uv wheel](https://pypi.org/pypi/uv/0.13.14/json) against PyPI
and the CPython archive against the [Astral release checksums](https://releases.astral.sh/github/python-build-standalone/releases/download/20260807/SHA256SUMS)
before running the new interpreter. The temporary uv 0.13.14 selected
the archive and installed it from a local mirror with `--no-bin`. The
interpreter store, bin directory and virtual environment were temporary.
The host uv remained at 0.11.7. Offline pip resolution initially lacked
index entries. A frozen offline sync directly from uv.lock installed 51
dependencies without new downloads. The [reviewed Core wheel](security-review.md)
was then installed without resolving dependencies.

Both environments had the same 52 distribution names and versions, all
present in uv.lock. The installed package matched all 374 package files
in the wheel and checkout byte for byte. The JUnit report contains 68
schema, 10 MCP, six HTTP, four canonical port, two public surface, one
AG-UI and one upgrade probe case. The real loopback AG-UI reconnect,
interruption and verified resume case passed. This is a focused contract
run on one host. The [integrated Core run](core-after-review.json) used
Python 3.13.8.

| Input | SHA-256 |
|---|---|
| uv-0.13.14-py3-none-macosx_11_0_arm64.whl | `a1d70549ff14511278c6617326c3e19e4e27c4715c0573bdcb2e672f119cbda0` |
| cpython-3.12.13+20260807-aarch64-apple-darwin-install_only_stripped.tar.gz | `25baa97c65b3f0aa90e21131b4f9e80aef8899e8144006db8a9d2c1ab9e807e3` |
| uv.lock | `5d94f252acea27008be07991a4e0868ea0f5d17cc0e168f88a349b6edba9b7c7` |

Run from the checkout with the temporary environment first on PATH and
local loopback available.

```sh
export UV_PYTHON_DOWNLOADS=never UV_OFFLINE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
export PYTHONDONTWRITEBYTECODE=1
export SPECIFY_FEATURE_DIRECTORY=specs/017-core-readiness SPECIFY_FEATURE_NO_PERSIST=1
python -m pytest -q -rs --tb=short -p no:cacheprovider \
  tests/contract/test_public_surfaces.py tests/contract/test_schema.py \
  tests/contract/sidecar/test_mcp.py tests/contract/sidecar/test_http_api.py \
  tests/contract/sidecar/test_ag_ui.py tests/contracts/test_canonical_ports.py \
  tests/acceptance/test_upgrade_probe.py
```
