# T003 · Offline manifest compatibility

[FR-001-003 and SC-001-003](../spec.md) · [Plan](../plan.md)

On 2026-12-12 the schema suite passed **68 tests**, or **75 tests** with the
existing registration migration cases. The initial failures included rejection of
the namespaced source record, acceptance of credential-shaped descriptions and
the missing shared schema loader. Independent review identified four additional
credential keys in Skill metadata. All four failed before screening was extended.

The CLI supports `config schema --kind KIND`, `config validate PATH --kind KIND`
and `validate PATH --kind KIND`. The available kinds are `bootstrap` (default),
`workspace`, `role`, `team`, `agent-instance`, `team-instance`, `skill`, `power`
and `canonical`. Generated properties, required fields and definitions describe
the fields. Each example is constructed from the typed model or packaged catalog.
Validation checks structure and local invariants. It does not resolve source
directories, install packages, verify live authority or negotiate runtimes.

The tests re-encode literal minimal inputs and the current examples through the
same models. The versioned families have only shipped schema v1 in this checkout.
An absent extension map stays absent in serialized older inputs. A namespace
such as `org.example` can carry source, revision, SHA-256 and a UTC timestamp
ending in Z. The loader rejects invalid dates, unknown fields, duplicate keys,
explicit YAML tags, unsupported versions and known credential patterns.
Screening is conservative and cannot identify every free-form secret.

The Agent Skills format uses the existing unversioned frontmatter fields,
including the `allowed-tools` alias. Pass the JSON or YAML mapping for the
`skill` kind. Directory and Markdown checks remain in the Skill reader. The
existing migration compiler reads the legacy registration, preserves the original
source and requires a reviewed target before importing portable settings.
No invented v0 conversion or runtime journal schema is part of this interface.

## Reproduce

CPython 3.13.8 on macOS 26.6.2 ARM64, Pydantic 2.14.4, SQLite 3.54.1,
pytest 9.2.0 and jsonschema 4.26.0. Ruff 0.17.7 lint and format and strict
mypy 2.4.1 passed on the affected modules. The working tree includes local
changes on base `c701f804eca59e4d58c5ab3df12c2571ac9d81fc`.

```sh
.venv/bin/pytest -q tests/contract/test_schema.py tests/integration/test_alveo_migration.py --tb=short
.venv/bin/python - <<'PY'
from typing import get_args
from jsonschema import Draft202012Validator
from alveo.config.schemas import ManifestType, manifest_schema
for kind in get_args(ManifestType):
    schema = manifest_schema(kind)
    Draft202012Validator.check_schema(schema)
    for example in schema["examples"]:
        Draft202012Validator(schema).validate(example)
    print(kind)
PY
shasum -a 256 specs/001-platform/{spec,plan}.md \
  src/alveo/{config/{loader,models,schemas,workspace},domain/{canonical,roles,skills},cli/__init__,bootstrap/lifecycle}.py \
  tests/contract/test_schema.py tests/integration/test_alveo_migration.py uv.lock | shasum -a 256
# c5c8b583757ee147704e0f53053c3e99bf460062682bd7f6a354058060e9b266
```

All nine examples validated against their generated Draft 2020-12 schemas.
The external validator was available in the local test environment. The core
works offline without that optional package.
