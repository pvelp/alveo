# Worker admission, disclosure and private export

On 2026-12-12 the focused run passed 298 tests with no skips in 13.32 seconds on
macOS ARM64, Darwin 25.6.0, Python 3.13.8 and pytest 9.2.0. Ruff 0.17.7 passed
lint and formatting for nine files. Mypy 2.4.1 passed for the five source files.
The working tree was based on `c701f804eca59e4d58c5ab3df12c2571ac9d81fc`.
The input hashes below identify the tested changes. The first restricted run
skipped seven socket tests. The final run permitted local loopback binding.

```sh
.venv/bin/pytest -q tests/security tests/integration/sidecar \
  tests/integration/test_sidecar_catalog.py tests/contract/runtimes/test_profile_admission.py \
  tests/contract/sidecar/test_http_api.py tests/contract/sidecar/test_ag_ui.py \
  tests/integration/test_project_lifecycle.py -rs
.venv/bin/mypy src/alveo/security/{isolation,network,secrets}.py src/alveo/server/{api,app}.py
.venv/bin/ruff check src/alveo/security/{isolation,network,secrets}.py \
  tests/security/{conftest,test_network_and_audience,test_privacy_flow,test_worker_profile}.py \
  src/alveo/server/{api,app}.py
.venv/bin/ruff format --check src/alveo/security/{isolation,network,secrets}.py \
  tests/security/{conftest,test_network_and_audience,test_privacy_flow,test_worker_profile}.py \
  src/alveo/server/{api,app}.py
```

## T005

FR-002-005 and TM-02. Three new cases initially failed because the admission
port had no input for independent observations. A trusted verifier can now
supply current, evidence-linked controls for the exact executable, profile,
host, boundary, configuration, workload and version. Partial proof leaves
missing controls visible. Substitution during verification, platform drift,
expiry, outage and self-reported controls cannot qualify a worker. Tests
stat real disposable files, replace one with a symlink during verification
and exercise the actual restricted CLI inventory.

The verifier owns provenance, revocation and evidence integrity. Its receipts
here are synthetic. Runtime qualification is separately required even with
all controls present. No packaged runtime is eligible, no worker was launched,
and no OS sandbox or vendor execution claim follows from these checks.
Live profile qualification remains in [feature 006](../../006-runtimes/tasks.md).

## T008

FR-002-008 and TM-04. The first 37 policy cases failed before implementation.
HTTP requests now use the shared loopback authority and origin check. A regression
test reproduced HTTP 200 when a token expired between authentication and output.
The response now returns 401 without project contents. Real loopback checks
exercise scoped bearer tokens, foreign projects, stale cursors, event streams
and AG-UI. In-process checks cover the final response and private terminal.

Controlled resolution fixtures check all returned addresses, DNS changes,
malformed answers, non-public destinations, TLS hostname, pinned numeric peer
and same-origin redirects. The current policy must independently match actor,
tenant, project, object version, audience, Workspace, task and class at read
and disclosure. Both Work modes require explicit approval for provider exposure.
Review identified an omitted gate check. Its failing regression now blocks
unclassified or gated effects at this local port. Revocation and denied employer
classes block disclosure even for unmarked text.

Outbound checks use injected DNS answers and never open an external socket.
A future approved transport must connect to the pinned address, verify TLS,
avoid implicit redirects and recheck policy before sending. This evidence
covers policy and local transports only.

## T009

FR-002-009 and TM-06. Eighteen new tests first failed on missing broker and
export paths. Further failing cases covered diagnostic leakage, revocation
at publication and the serialized form of all three native reference types.
A reviewed private file contained exactly the selected Markdown and had
owner-only permissions. Archives, unrelated notes, credential references,
changed bytes, switched outboxes and disallowed classes were denied. Late
revocation removed the staged file. Telemetry was empty by default and
contained only a publication count after opt-in. Tests also inspected captured
output and logs and exercised portable bundle omission and rejection.

An owner-private synthetic binding was rotated and made unreadable by policy.
The broker refused stale, foreign, reused or expired handles. A test store
consumed a synthetic value without exposing the value or its diagnostics.
The coordinator must supply trusted object selection, a bounded reader, a
fresh authenticated policy and a locally rebound store operation. The private
outbox must remain unshared during preparation. Screening can miss disguised
data, so classification and recipient checks remain mandatory. No vendor
credential, native keychain, Work client, upload or telemetry service was used.

## Input hashes

| Input | SHA-256 |
| --- | --- |
| `specs/002-security/spec.md` | `020ca79950cf341ad7b01e4cce41d7e9a419618f02400be0425a13704905a775` |
| `specs/002-security/plan.md` | `5fd8060f4d01c64b3126eacb4333c5b14410fa6a0ea9d9858674acfcada98630` |
| `src/alveo/security/isolation.py` | `309d871b19580c038c339d78b1caa27af5f4e1a1ed7b61fd24693268242ffdeb` |
| `src/alveo/security/network.py` | `f707cc592a961015c94e9e0b926ad2eb08e66d77a3c9b6373e3af84f02fefc65` |
| `src/alveo/security/secrets.py` | `670f6cb69ca5ed36de2068aa07e8b1dd0b2cffd28d9f721cf3fc8824810964f8` |
| `src/alveo/security/policy.py` | `604e29f0f8b1e5e0fc2dd428437568a88b8f1dbe7014f26ebcd1174d47f22d5d` |
| `src/alveo/server/auth.py` | `9afdb789369b998e5ab0bb1b9803e2a7173a79c5e9814a87f970ee4be3e2be78` |
| `src/alveo/server/api.py` | `c5d742feb7c24329ebc5597da5936b185b65ae3ddae2fe08104840e0aba9de63` |
| `src/alveo/server/app.py` | `368ee182ace2cf206b2eb86c0b927bdc10ef64eb4fe72d783df989615060ae9a` |
| `src/alveo/providers/runtimes/profiles.py` | `f60943dd0013cd5bfd2b518f22b03f993978a7d442b71ece551d935e95235b59` |
| `src/alveo/providers/runtimes/_packet_store.py` | `6214c58e8cd09e5e48376aa80bd9e428900e077d860f800e55872a567f3f7ec6` |
| `src/alveo/learning/sanitize.py` | `d9f3cb20fe30fcba20ecf534584f18ad925de0760897be6b0c42e4a58bb6d868` |
| `tests/security/conftest.py` | `d0b1926f9183fdc7bfb2e1c5bc5ebcabb1fb2d2fc896368f5b94ae5fcf55ba41` |
| `tests/security/test_worker_profile.py` | `8b090a3e1c9f08fa847ebb151e740e05f3936c804ddf5079bd0c17ad5352fec2` |
| `tests/security/test_network_and_audience.py` | `26522938d6bdea9ea1e44e149ca30670410a7b26ab3b4a19047c1575b6e2648f` |
| `tests/security/test_privacy_flow.py` | `a6da109716c0f3ac30ea4acaa62cc4f395819f403549c8f8a214dccfec72d164` |
| `tests/contract/sidecar/test_http_api.py` | `26fffdaddd6863e9279d630e189e6490ea170a6a99eb1f5e60bf5622215ebfc7` |
| `tests/contract/sidecar/test_ag_ui.py` | `4a59fc04a4989b94e7663a36a6f2afae3bfc88c630b8d61c78b64a03bdfc9016` |
