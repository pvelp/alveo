# Verify a release candidate offline

[Core release PRs, approval and publication](publishing.md)

Use `alveo audit release` to prepare a private record for one reviewed inventory.
The command reads an existing registered checkout, its coordinator journal and
validator results. It never executes a command from a report or publishes files.

## Core releases

The same Python project ships a base CLI. Select a scope before collecting
proof. A successful Core check makes no claims about managed agents or
other platforms.

| Plan profile | Installation targets | Additional requirements |
| --- | --- | --- |
| `core` | macOS ARM64, Linux ARM64 and x86_64 | Local journeys, security checks, artifact attestation |
| `core-codex` | Core targets | Core checks plus signed Codex, Spec Kit, Skill and Work observations |
| `full` | Core targets plus WSL2 | All signed observations, Compose, Sidecar image and image scan |

Build a fresh Core distribution in a prepared verification environment.
Keep all evidence separate from the five files in the distribution.

```sh
sh scripts/check_distribution.sh "$PRIVATE/build" --core
sh scripts/scan_distribution.sh "$PRIVATE/build/core"
```

The first command runs packaging checks and creates `core/` and
`installation.jsonl`. Verify the same wheel and sdist on each target.
The Core packaging job is available through GitHub's `core_only` manual
input and GitLab's `ALVEO_CORE_ONLY=true`. These jobs collect installation
evidence. Run the separate [scenario suite](qualification.md) in a complete
test environment. For local Docker verification add `--core` after the
architecture in `scripts/verify_linux.sh`. With a trusted offline cache,
set `ALVEO_LINUX_CACHE` to an absolute directory containing
`arm64/` and `amd64/`, each with `cache.tar` and `debs/`. A cache contains
executable dependencies. Use only independently verified inputs.

For a named plan, add `profile` and the scenario report's `candidate` as
`candidate_sha256`. Review the registered ALVEO checkout itself. The verifier
recomputes its source fingerprint twice. Store evidence under a separate
non-hidden directory outside fingerprinted inputs, for example `release-proof/`.
Include `constraints` and `checksums` in the artifact list alongside the
standard roles below. Full also requires `sidecar-image` and
`sidecar-requirements`. Retain the build filenames and the exact sorted
checksum inventory. For every validator use
`ReleasePlan.inventory_digest(version, artifacts, profile=profile, candidate_sha256=candidate)`.
Record `campaign_sha256` for the two live profiles and supply the matching
private directory through `--campaign`. The verifier rechecks the signatures,
expiry, candidate and output files against this independent pin.

| Required check IDs | Category | Evidence in the report's output file |
| --- | --- | --- |
| `local-suite` | deterministic | Complete JSON from the scenario runner for this profile |
| `macos-arm64`, `linux-arm64`, `linux-x86-64` | platform | Installation JSON lines per host, with environment equal to check ID |
| `security-suite`, `secret-scan`, `dependency-scan`, `artifact-attestation` | security | Separate reviewed logs for security tests, scans and signature or attestation verification |
| `live-<case>` for each required observation | live | Redacted observation evidence, also verified through the pinned campaign |
| `wsl2` for full | platform | Protected runner's `wsl2.json` with environment `wsl2` |
| `compose`, `oci-scan` for full | protocol, security | Separate deployment and image scan results |

Review all underlying evidence and pin the final plan. The flags below require
a Core result even if the wrong plan is supplied.

```sh
alveo audit release "$PLAN" --profile core --root . --store "$STORE" --policy-sha256 "$PIN"
```

A prepared record remains private. Existing plans without a profile keep
their original inventory digest and `reviewed-inventory` scope. They cannot
satisfy a named request.

## Verify built artifacts

Use the [build instructions](../../CONTRIBUTING.md) in a reviewed checkout.
The output includes one wheel, one source archive, a CycloneDX dependency SBOM
covering every runtime extra, tool constraints, hashed Sidecar dependencies
and `SHA256SUMS`. The smoke checks recompute this inventory before installation.
Their JSON lines include the artifact hash, Python, SQLite, uv and host details.
Keep that evidence tied to the exact reviewed source revision.

For a candidate received from another party, use an independently trusted copy
of the verifier. Set `PIN` to the approved SHA-256 of the entire `SHA256SUMS`
file. Verify the files in an owner-controlled directory before invoking a package.

```sh
uv run --locked --offline python scripts/verify_distribution.py verify dist --manifest-sha256 "$PIN"
```

For a signed build, have the external release signer sign the exact bytes of
`SHA256SUMS` with Ed25519. Record the raw 64-byte signature separately as
`SHA256SUMS.sig`. Obtain the 32-byte public key independently as lowercase hex
in `RELEASE_KEY`. Recheck every artifact and the signature together.

```sh
uv run --locked --offline --extra registry python scripts/verify_distribution.py verify dist \
  --public-key "$RELEASE_KEY" --signature SHA256SUMS.sig
```

The signature covers the optional `sidecar.oci.tar` when included. Sign only
the final inventory. These checks cover file identity. They confer no authority
to publish. A local checksum without a trusted pin cannot establish provenance.

### Platform checks

The hosted matrix exercises clean installations on macOS ARM64 and Linux ARM64
and x86_64. Collect receipts from each architecture. On WSL2 use an isolated
Linux filesystem inside the distribution, outside Windows-mounted folders.
Prepare Git, uv 0.13.14, managed Python 3.13.18, both project caches and the
tool resolver cache before disconnecting. Run `sh scripts/verify_release_host.sh wsl2`
in a fresh checkout. Retain the kernel record, logs and artifact inventory.
Ordinary Linux container results cannot substitute for WSL2.

With approval for pinned dependency downloads, run
`sh scripts/verify_linux.sh arm64` or `sh scripts/verify_linux.sh amd64`
from the checkout for a focused Docker reproduction. The first container
sees only the dependency list and its temporary cache. The test container
runs without networking on a copy of the required inputs. Save the output
and record emulation when the selected platform differs from the native host.

For dependency and secret checks, run `sh scripts/scan_distribution.sh dist`
with [Kingfisher 2.22.0](../../CONTRIBUTING.md#secret-checks) and Trivy 0.75.0. Provision and review the local database
before the run. Retain the database timestamp and all scan results. A third-party
SBOM may omit findings. The optional OCI check scans the image separately.

For the Sidecar image, provision an isolated Linux Buildx runner with the
two digest-pinned images in `scripts/sidecar.Dockerfile`, Git, managed Python,
pipx, the uv cache, both scanners and an approved wheel directory at
`ALVEO_WHEELHOUSE`. Include the pinned Linux dependencies, plus pipx's shared
environment prerequisites. Use an offline builder capable of OCI export.
Run `sh scripts/verify_release_host.sh sidecar`. It tests pipx compatibility
and builds from the managed Linux interpreter, wheel and hash-checked requirements.
The builder removes pip from a disposable copy of the interpreter. The final
Distroless CC stage omits the builder, uv and shell. It verifies the CLI,
imports and SQLite under the final non-root identity. The
process expects a private configuration at `/run/alveo/config.json`. Its
[loopback listener](../sidecar.md) is local to the container network namespace.

Use protected, disposable runners only. The manual GitHub workflow requires
a protected ref and a reviewed `release-verification` environment. In GitLab
choose the manual jobs on a protected web pipeline. Supply the corresponding
`wsl2` and `sidecar` runner labels. Missing jobs or receipts leave the
applicable release checks open. Perform authorized vendor checks separately.

## Review the scope

Choose the release version, revision and project scope. Reconcile each accepted
task with the current canonical sources and independent reviewer through the
[drift workflow](../cli-guide.md). Keep the latest consistent `review_id` for
each task linked to each included requirement at that revision. A stale plan,
changed code, unresolved review or excessive repair generation blocks preparation.

The owner must check coverage and authenticity of the underlying runs before
pinning the plan. Include every applicable platform, protocol and live check.
The verifier enforces required checks for named profiles. The owner still verifies
coverage beyond that list and the origin of supplied logs. For ALVEO itself, use the
[acceptance cross-reference](../../specs/011-release/plan.md#release-acceptance-cross-reference).
A partial inventory never establishes product-wide readiness.

## Prepare the files

Generate the JSON schemas in the environment containing the candidate's ALVEO
package. Use schema version 1 and distinct regular files without links. Artifact,
report and output paths are relative to the registered root and exclude hidden
directories. Each file reference contains `path` and the lowercase `sha256` of
the exact bytes. Keep logs free of credentials and private user data.

```python
import json
from pydantic import TypeAdapter
from alveo.quality.evidence import Approval, CheckReport
from alveo.quality.release import ReleasePlan

print(json.dumps({
    "plan": ReleasePlan.model_json_schema(),
    "report": CheckReport.model_json_schema(),
    "approvals": TypeAdapter(list[Approval]).json_schema(),
}, indent=2))
```

1. Assemble the ordered `artifacts` list with a `kind` for every entry. Include
   `wheel`, `sdist`, `sbom`, `license`, `notices`, `instructions`, `changes`,
   `limits`, `security-policy`, `api-reference`, `catalog`, `ci`, `examples`,
   `recovery` and `checklist`. Pin a reviewable copy of any hidden CI file.
   For unscoped plans use `ReleasePlan.inventory_digest(version, artifacts)` for the
   `inventory_sha256` in every report. Changing the version or inventory
   requires new reports.
2. Run each approved validator separately. Record the check ID, category,
   requirement, review ID, project scope, revision, inventory digest, command
   ID, environment, tool, version, outcome, exit code and output file reference.
   A pass requires exit code zero, a failure requires a nonzero code and
   `skip` or `not-run` requires JSON null. Retain a separate explanation file
   for an omitted check. Each report may occupy up to 64 KiB. Artifacts and
   output files must be nonempty and at most 512 MiB each.
3. Build the plan using the same scope, revision, version and inventory, the
   owner's raw Ed25519 public key as lowercase hex in `owner_key`, and the
   checks with their report references. Include deterministic and security
   checks and at least one mandatory check per included requirement review.
   Only `optional` checks may set `waivable` to true. If reviewing an external
   destination, pin the exact credential-free destination configuration bytes
   with `destination_sha256` before signing. Keep the plan and approval list
   within 1 MiB each.
4. Review the plan, files and public key independently. Supply the trusted
   plan file SHA-256 from that review. Calculating a new pin from untrusted
   incoming files would defeat this check.

## Verify and interpret the result

Run in a private directory with physical paths to the project and its journal.

```sh
umask 077
alveo audit release plan.json --root "$project" --store "$state" \
  --policy-sha256 "$reviewed_plan_sha256" > result.json
```

Exit code 2 blocks preparation. Check stderr for malformed or stale inputs.
When valid reports show an unmet check, the result lists outcomes with
`status` set to `blocked`. Correct the cause and review changed inputs again.
A successful result includes a `prepared` record with requirement traces,
inventory, decisions and `record_sha256`. Only actual passes appear in
`verified_checks`. Retain the record with its exact inputs and recheck before use.

## Detached owner decisions

Install the `registry` extra for signature verification. Pass an array of
decisions with `--approvals approvals.json`. Each object has `purpose`,
`subject`, a short stable `reason` identifier and a lowercase hex Ed25519
`signature`. Sign the exact bytes returned by
`alveo.quality.evidence.signing_bytes(purpose, digest, subject, reason)`
outside ALVEO. Keep the private key under owner control.

- For `waive`, use the reviewed plan SHA-256 and the optional check ID.
  Only a pre-authorized `skip` or `not-run` can be waived. Its original
  outcome and proof remain visible. Missing files and failed checks always block.
- For `publish`, first prepare the record with the exact destination digest
  and all applicable waivers. Sign its `record_sha256` with the destination
  identifier as subject. Repeat verification with the same waivers and this
  separate intent. The command records intent only. Both `published` and
  `publication_authorized` remain false. Any external operation requires a
  separate authorized process and a fresh verification.
