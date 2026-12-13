# CopilotKit OpenBot integration

ALVEO recognizes the public CopilotKit OpenBot 1.2.16 package format
at commit `c1c2776f1f919b26354aa0c8d7794d012fb945b0`. The app source uses the MIT
license. The upstream Intelligence service has separate license and deployment
requirements. Nightly Labs OpenBot is a different distribution. Review the
[integration audit](project/integrations.md#runtimes-openbot-and-interoperability)
and [upstream configuration guide](https://github.com/CopilotKit/OpenBot/blob/v1.2.16/docs/configuration.md).

## Offline tenant packages

Provide the pinned source checkout, an offline copy of the tenant package you own
and the expected tenant ID. Use absolute paths without symlinks. Keep the copy
outside any running deployment. The package root and its optional `agents/`
directory must belong to you and exclude group and other write access.

```sh
alveo openbot inspect /absolute/package --release-checkout /absolute/openbot-v1.2.16 \
  --tenant openbot --json
alveo openbot preview /absolute/package --release-checkout /absolute/openbot-v1.2.16 \
  --tenant openbot --role documentation --json
```

Inspection exports file digests and declaration IDs. The `default_agent_ids` and
`default_channel_agents` lists show what remains when no environment values are set.
An empty remote endpoint drops that agent and its channel entries from these lists.
All declarations remain reserved, including conditional agents. ALVEO never loads
host values. Use explicit `${NAME:-fallback}` references for this offline profile.
Required references without defaults, dynamic IDs, external themes and ambiguous
YAML block the operation. Store credentials outside the package.

Review the proposed path and contents. To add exactly this built-in role to the
same copy, replace `REVIEWED_DIGEST` with the digest from the preview.

```sh
alveo openbot apply /absolute/package --release-checkout /absolute/openbot-v1.2.16 \
  --tenant openbot --role documentation --confirm REVIEWED_DIGEST --json
```

The CLI adds one file with no Skills or connector grants. Existing tenant settings,
channels and bots stay untouched. Keep the `created` receipt. After an interruption,
inspect the directory and repeat the same command with the original digest. An
`already-present` result confirms matching bytes without claiming ownership or
issuing another receipt. Preserve any changed staging files for inspection.
If source files changed, review a fresh preview. Resolve conflicts in a separate
copy and keep any user-owned files. Discarding an offline copy has no effect on a
bot already registered by a deployment.

## Run a disposable local sidecar

From the repository root, use a local Docker Engine and Compose v2 with
port 8065 free. Building fetches the digest-pinned uv image, managed Python
3.13.18 and the locked dependencies. The container runs as UID 65532 with
a read-only filesystem and private temporary storage. It uses a dedicated
Compose bridge, publishes only to host loopback and mounts no project,
credential or Docker socket. No vendor account or Intelligence is required.

```sh
docker compose --env-file /dev/null -f examples/openbot/compose.yaml up --build --wait
docker compose --env-file /dev/null -f examples/openbot/compose.yaml exec -T sidecar python demo.py smoke
docker compose --env-file /dev/null -f examples/openbot/compose.yaml down
```

The example registers a disposable project inside the container. Its client
previews and enqueues one inert plan, then checks the authenticated AG-UI
event stream. The local demo key expires after one hour. Stopping destroys
the temporary state. Use [the persistent sidecar](sidecar.md) for your project.

## Register a private permanent observer

Live compatibility remains unverified until the [qualification procedure](#qualify-a-provisioned-deployment)
passes for the selected deployment. Follow the upstream
[external bot instructions](https://github.com/CopilotKit/OpenBot/blob/v1.2.16/docs/coworkers.md#register-an-external-ag-ui-agent)
and [licensing terms](https://github.com/CopilotKit/OpenBot/blob/v1.2.16/README.md#open-source-local-operation-and-licensing).
Obtain owner approval for the specific deployment, private organization, project,
bot, disclosed run references and gateway grants before registration.

1. Verify CopilotKit/OpenBot v1.2.16 and the separately licensed Intelligence
   deployment. Check the release checkout with the offline inspection above.
   Keep the server and its credential store under the approved operator's control.
   An incompatible release, unknown identity or missing license blocks setup.
2. Start the persistent sidecar and configure a short-lived bearer exclusively
   for the bot. Keep its file and the sidecar configuration private, mode 0600,
   under a 0700 directory. Keep a separate OpenBot API key from **Settings →
   API keys** in a private file. The API key acts as its owner in that organization.
   Never store either secret in a tenant package, URL, shell command or receipt.
3. Choose an approved private HTTPS ingress that forwards only `POST /ag-ui`
   to the local listener with the correct loopback Host header. Require a trusted
   certificate for its DNS name, an exact pinned IPv4 destination, no redirects,
   strict ingress access and egress limited to that address. Put the exact host and
   port in the OpenBot server's `AGENT_ENDPOINT_ALLOWED_HOSTS`. Keep upstream
   destination checks enabled. HTTP is allowed only at literal `127.0.0.1` when
   both processes share the loopback namespace. Never use a container's own
   loopback to reach a service on another host.
4. In OpenBot go to **Bots → New Bot → An agent you already run**.
   Choose a private bot that you own. Set the title to **ALVEO observer**,
   the role to **Report this thread's reviewed ALVEO run status. Direct decisions
   to the authenticated ALVEO operator.** and the endpoint to the approved URL.
   In **Setup → Key** enter the dedicated authorization header using the
   `Bearer` scheme. Leave callback tokens off. Keep the default standing-role
   message delivery. Never create an OpenBot entry for a temporary worker.
5. Record the assigned bot and thread IDs. Use one private conversation per
   thread. An authenticated ALVEO operator selects the associated plan digest.
   For a pending review use the same thread ID when creating the request.
   Configure only the specific status disclosures that the owner authorized.
   Keep worker assignments, DAGs, runtime calls and audit records in ALVEO.

Save the following example as an owner-private registration profile with real
values. Each digest is the full 64-character lowercase hex plan ID. The API
origin has no trailing slash. Only a literal loopback or an exact RFC 1918
IPv4 address is supported. A private DNS name must resolve exclusively to
the selected IPv4 address. ALVEO pins the socket and verifies the TLS name.

```json
{
  "kind": "permanent",
  "organization": "default",
  "bot_id": "REPLACE_WITH_BOT_ID",
  "api": "https://openbot.internal",
  "api_ip": "10.1.1.8",
  "api_key_file": "/absolute/private/openbot-api-key",
  "endpoint": "https://observer.internal/ag-ui",
  "endpoint_ip": "10.1.1.9",
  "gateway_actions": [],
  "runs": [{"thread_id": "REPLACE_WITH_THREAD_ID", "run_id": "REPLACE_WITH_DIGEST"}]
}
```

Run the following authenticated check only against the approved deployment.
It reads the [public v2 API](https://github.com/CopilotKit/OpenBot/blob/v1.2.16/api/openapi.yaml)
for the signed-in release, bot and grants. OpenBot may assign default
grants when listing them. Review upstream defaults before checking.

```sh
alveo openbot verify-registration /absolute/private/observer.json --json
```

The supported grant list is one complete page with up to 32 named,
non-destructive read actions using `app/action` references. Missing, added,
destructive, skill or delegation grants block this profile. The observer
never executes tools. It treats tools, context and messages as untrusted
input. Gateway actions remain under OpenBot's authorization.

In the [sidecar configuration](sidecar.md#configure-the-loopback-api), add the
profile object as the dedicated token's `openbot` field. Set its role to
`reader`, pin the token fingerprint, one tenant, one project and a short
expiry. Restart after owner review. The key can only observe its assigned
threads through AG-UI. Each request verifies the registration and grants,
then reads current coordinator state. A changed endpoint, revoked grant or
foreign thread prevents disclosure. To detach, revoke both dedicated keys,
remove this binding, restart and retire the private bot in OpenBot.

## Qualify a provisioned deployment

Only perform this opt-in check in an approved test tenant. Keep credentials,
conversation content and evidence files outside the repository. Obtain an
independent operator's non-secret Intelligence license receipt. Use the
[review procedure](../specs/007-sidecar/evidence/local-reviews.md#operator-procedure)
with separate requester and reviewer tokens. Do not send either operator token
to OpenBot. Chat cannot approve or resume work.

1. Prepare two different plan digests and private conversations. Bind the
   two threads in `runs`, approved case first, rejected case second. Start
   a pending review for each. Ask the bot for status once in each conversation.
   Verify the pending reference. Disconnect and restart the sidecar with the
   same configuration and durable journal.
2. Independently approve the first request and resume it through the API.
   Decline the other request and verify that resumption fails. Ask for status
   once more in each conversation. Expect `planned` and `rejected`. Finish
   before the 15-minute review expiry. The test compares the newest two bot
   replies with the matching journal references.
3. Create a private JSON file with the following fields. Supply the actual
   reviewed SHA-256 values for the exact file bytes. The local listener port
   belongs to the same deployment. The observer key file contains only the
   raw bearer value. Keep the two conversations private to the bot owner.

```json
{
  "source": "/absolute/openbot-v1.2.16",
  "sidecar": "/absolute/private/sidecar.json",
  "sidecar_sha256": "REVIEWED_SHA256",
  "port": 8065,
  "principal": "observer",
  "key_file": "/absolute/private/observer-bearer",
  "intelligence_license_receipt": "/absolute/private/license-receipt.json",
  "intelligence_license_sha256": "REVIEWED_SHA256",
  "approved_conversation": "FIRST_CONVERSATION_ID",
  "rejected_conversation": "SECOND_CONVERSATION_ID",
  "permission": "verify-private-openbot"
}
```

From the locked development environment, set the independent pin and run
the check. The test reads the existing registration and replies, verifies
authenticated AG-UI snapshots and policy refusals, and checks replay leaves
the journal unchanged. It never writes to the vendor API.

```sh
ALVEO_OPENBOT_LIVE_PROFILE=/absolute/private/check.json \
ALVEO_OPENBOT_LIVE_SHA256=REVIEWED_CHECK_FILE_SHA256 \
.venv/bin/pytest -q -rs tests/live/sidecar/test_openbot.py
```

A missing profile skips live proof. A failed check blocks qualification.
Keep the independent license review, restart evidence and deployment receipts
for [release verification](../specs/011-release/plan.md). File hashes attest
to the reviewed bytes. Only the licensed operator and independent reviewer
can establish the license terms and real deployment identity.
