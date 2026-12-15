# Check a static Astro snapshot offline

`alveo team astro` is a separate operator check. It does not expand a chat assignment or
authorize a checkout write. Review the project lock and selected sources before approving them.
A matching hash proves that bytes match the lock. It does not establish publisher identity
or trust in arbitrary package code.

From the project directory, select each source to include.

```sh
alveo team astro --root . --npm-cache "$HOME/.npm" \
  --file src/pages/index.astro --file src/components/Header.astro
```

The preview reads the project manifest, npm lock v3 and selected regular files. It checks
the Linux glibc dependency tree for the current arm64 or x64 architecture, including nested
dependencies and matching optional packages. It reads SHA-512 blobs directly from the
specified npm cache outside the project. It needs no Docker access or network.

- Use a direct, exact Astro version in dependencies or devDependencies. Use public npm
  registry tarballs with canonical URLs and SHA-512 integrity. Workspaces, links, aliases,
  Git sources and local dependencies are unsupported. npm checks version ranges at install.
- Include `src/pages/index.astro`. Select at most 64 files totaling 256 KiB from `src/`
  with extensions `.astro`, `.css`, `.js`, `.mjs` or `.ts`. Include imported local modules.
  Collection checks add the two source types described below.
  The build uses Astro's static defaults. Global project configuration, custom adapters, public
  assets, environment files, package scripts and host dependencies stay outside the snapshot.
- If the state is `unavailable`, match the missing paths to the preview's package URLs and
  integrity values. Provision those exact archives separately through an approved cache
  process. A macOS cache can lack Linux compiler binaries. Use a standard npm cache with
  `_cacache/content-v2/sha512` and the exact local Node image listed in the preview.
  ALVEO never fills this cache, pulls images or replaces damaged archives during this check.

After reviewing every input and the command digest, repeat the selection with the exact digest.

```sh
alveo team astro --root . --npm-cache "$HOME/.npm" \
  --file src/pages/index.astro --file src/components/Header.astro \
  --approve-plan REVIEWED_DIGEST
```

The command installs only in a disposable, non-root Docker container with no network or
checkout mounts. It passes verified bytes on stdin, runs npm ci offline with lifecycle scripts,
binary links, funding and audit disabled, checks installed package identities, then directly
invokes the Astro CLI's build entry. Project code and dependencies may execute in this sandbox.
Each build has 128 MiB of input, one CPU, 2 GiB of memory and a 150-second execution timeout.

Check the JSON state. Only `passed` reports a page count and requires a nonempty
`dist/index.html`, up to 512 HTML pages and at most 8 MiB of static output. A failed
build or invalid output returns `failed`. An unverified install, changed input, ambiguous
runner result or cleanup error stops the check. Inspect local Docker state after an interrupted
run and preview again. No output tree or build logs are exported. Results are advisory.

## Check published articles and an empty collection

Select `src/content.config.ts`, at least two Markdown files under `src/content/`
and all required source files. Use an existing private web store outside the
project containing the pinned parse5 and entities archives. Neither the preview
nor the builds fetch missing packages. The selected loader executes only in Docker.

Choose unique text that identifies a published article, a draft and the empty
state. Give the page to inspect and between one and sixteen routes that must
be absent. Use directory routes with a trailing slash and ASCII letters,
digits, hyphens or underscores. Keep the preview private. It includes these
strings and routes alongside the source hashes.

```sh
check_articles() {
  alveo team astro --root . --npm-cache "$HOME/.npm" \
    --collections --store "$STORE" --file src/pages/index.astro \
    --file src/content.config.ts --file src/content/posts/orbit.md \
    --file src/content/posts/early-draft.md "$@" <<'JSON'
{
  "route": "/",
  "published": "Orbit Diagram",
  "draft": "Midnight Notebook",
  "empty": "No articles",
  "absent_routes": ["/posts/early-draft/"]
}
JSON
}
check_articles
```

Review the two planned builds. After approval, repeat with
`check_articles --approve-plan REVIEWED_DIGEST`. Changed inputs require a new preview.

1. The populated build requires the published marker in the selected page body
   and rejects the empty marker on that page.
2. A fresh container receives the same snapshot with the selected Markdown
   files omitted and their directories preserved. The selected page must show
   the empty marker. The published marker must be absent across generated HTML.

Both builds reject the draft marker in generated HTML, including comments
and attributes, and reject output at the forbidden routes. Use case-sensitive
markers. Static body checks skip scripts, templates, hidden elements and common
inline hiding styles. Stylesheets, client rendering, feeds and other assets need
separate checks. Only the chosen markers and routes are tested.

A passing receipt reports `pages` and `empty_pages`. A failed content check
names the failing `variant`. No source files are removed from the project.
See the [static build](../specs/006-runtimes/evidence/astro.md) and
[collection](../specs/006-runtimes/evidence/astro-collections.md) results.

## Work on an Astro task in Balanced

In the development build, ask the coordinator in your original project chat.

> Give the frontend developer the article listing. Keep drafts off the site.
> Test the listing with posts and with no posts, then ask for independent
> review. Show me the files and recipients before sending anything.

Choose **one task**, one author and a separate quality reviewer. The task
can come from Spec Kit or a Markdown request. The coordinator needs explicit
paths for this profile. Ordinary web checks and automatic task selection
cannot substitute for these builds.

### Prepare the local checks

Use the same verified npm cache and pinned Node image as above. The private
journal directory must also contain the two verified parser archives from
the web tool store. Keep `astro.json` in that directory outside the project.
Use a regular file owned by you with permissions `0600`. Set `npm_cache` to
the absolute cache directory. An example file follows.

```json
{
  "npm_cache": "/absolute/path/to/npm-cache",
  "checks": {
    "route": "/",
    "published": "Orbit Diagram",
    "draft": "Midnight Notebook",
    "empty": "No articles",
    "absent_routes": ["/posts/early-draft/"]
  }
}
```

The owner reviews the assertions privately. Use synthetic Markdown fixtures.
Their full text goes to the author and reviewer. Any assertion text already
in a selected file will be visible in that file. Keep customer content and
credentials out of the selection.

### Review the assignment once

For a Spec Kit task named T001 the `code` field of the Balanced assignment
could look like this. Move missing source files from `editable` to `create`.
Use the original request path as the key for a Markdown task.

```json
{
  "T001": {
    "profile": "astro",
    "editable": ["src/content.config.ts", "src/pages/index.astro"],
    "context": ["src/content/posts/orbit.md", "src/content/posts/early-draft.md"]
  }
}
```

Check the full outgoing message, selected files and roles in the group
preview. The private `astro` field shows the lock, package inventory,
parser pins and checks. Only the outer assignment digest authorizes the
group. A missing package or changed input stops the operation.

On a failed check the original author can receive one repair request if the
project allows it. That request names the failing collection variant. After
the two checks pass, a separate reviewer examines the change. ALVEO repeats
both builds on the integrated patch. The coordinator reports the artifact
for your decision. Applying it and checking off work require separate approval.

This profile tests static output with the default Astro build. It does not
run `astro check`, `astro sync`, custom configuration or a browser.
See the [local rehearsal](../specs/006-runtimes/evidence/astro-balanced.md).
