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
  The build uses Astro's static defaults. Project configuration, custom adapters, public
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
The limits include 128 MiB of input, one CPU, 2 GiB of memory and a 150-second execution timeout.

Check the JSON state. Only `passed` reports a page count and requires a nonempty
`dist/index.html`, up to 512 HTML pages and at most 8 MiB of static output. A failed
build or invalid output returns `failed`. An unverified install, changed input, ambiguous
runner result or cleanup error stops the check. Inspect local Docker state after an interrupted
run and preview again. No output tree or build logs are exported. Results are advisory.

See the [verification record](../specs/006-runtimes/evidence/astro.md) for current coverage.
