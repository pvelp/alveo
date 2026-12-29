# Start with one sentence

With the development CLI and local plugin installed, open a project and say
**“ALVEO, start a portfolio site with a technical blog.”** Review the proposed
setup. Later, say **“ALVEO, continue this project.”** Delivery has its own approval.

For several dependent tasks, try **“ALVEO, propose the largest stage you can
verify, then take it through review after I approve.”** In the original project
chat, the matching development Skill can [continue the approved group](../docs/coordinator.md#ask-for-a-complete-stage-in-one-message)
after an interruption. Only the authenticated host can send or observe
messages. The plugin alone cannot run agents after the chat closes.

Already have OpenBot employees? Open the same local folder in Codex and say
**“ALVEO, reuse my OpenBot team here. Show me which chats you would add.”**
The [portable team guide](../docs/client-delivery.md#reuse-openbot-employees-in-codex)
covers setup, returning to a project and recovering interrupted work.
This requires the matching development build and a host with project chat tools.

## One-time local installation for Codex

With the [matching development CLI](../docs/cli-guide.md#install-from-a-local-checkout)
on PATH and Codex CLI 0.175.0, run this once from the trusted checkout root
in the profile you want to change.

```sh
python3 -I integrations/codex/setup.py --install
```

If the terminal points to an older Codex on a Mac, you can explicitly
select the reviewed client bundled with ChatGPT. Preview the change first.
The second command installs it in the chosen profile.

```sh
python3 -I integrations/codex/setup.py --chatgpt
python3 -I integrations/codex/setup.py --chatgpt --install
```

This selector checks the signature and exact binary of the tested
macOS ARM64 build (Codex CLI 0.180.0-alpha.5.1). An app update can change
that binary and stop setup. It never switches to a different executable.
Use the same selector with `--remove` to remove the plugin. These checks
cover [local discovery](../specs/014-universal-integration/evidence/clients.md#bundled-client-discovery).
Agent execution still has its own version and permission checks.

Open a new project chat and try the sentence above. This registers the
checkout as `alveo-local` and enables only the ALVEO Skill. Keep the checkout
in place. No additional MCP server or model credential is needed for setup.
The [Codex plugin commands](https://developers.openai.com/codex/cli/reference/)
perform the profile changes. Run without `--install` for a preview. Use
`--codex /absolute/path/to/codex` to select an already trusted binary.

- **Interrupted?** Preview again. The installer reuses a matching registration
  and checks installed files before reporting success. Resolve any conflicting
  source or modified cache in Codex first.
- **Missing or different client?** Use `alveo start --guide` offline with
  the development CLI. The installer does not upgrade Codex.
- **Remove the Skill** with `python3 -I integrations/codex/setup.py --remove`.
  This keeps the marketplace. To also unregister it, verify the source with
  `codex plugin marketplace list` and remove only your own registration with
  `codex plugin marketplace remove alveo-local`.

[Offline verification](../specs/017-core-readiness/evidence/plugin.md) covers
discovery in a fresh macOS profile. Authenticated delivery is tracked separately.

## Optional read-only status for operators

Use only with the matching sidecar installation, a private config and a scoped
token file. Replace all placeholder paths in a private copy. Never put a token
in a manifest. The stdio client must support MCP 2026-07-28. If negotiation fails,
leave the integration disabled. The CLI remains usable.

- [Codex example](codex/mcp.example.json) can be saved as `.mcp.json` in a
  private plugin copy with `"mcpServers": "./.mcp.json"` in its manifest.
- [OpenClaw example](openclaw/mcp.example.json) shows the equivalent server
  entry. Preserve existing client settings.
- [Lobster example](lobster/status.lobster) formats a previously authorized
  `project_status` structured result. Set only `ALVEO_STATUS_JSON` to the two
  counts, e.g. `{"completed":2,"open":1}`, in an isolated environment with
  trusted Python 3. Each field must occur exactly once and hold a nonnegative
  integer. The entire input is limited to 512 bytes. No access to project files
  or credentials is necessary.

The examples are experimental. Offline tests check the configuration and
formatter, not host compatibility or interrupted execution. Checklist counts
do not establish agent activity or acceptance.
