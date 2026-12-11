---
name: alveo-bootstrap
description: Preview local ALVEO adoption with the owner and preserve existing canonical sources.
---
Start with the owner's project goal and the authorized project root. Use read-only discovery
to identify the current specification provider, project instructions, backlog and project ownership.
Ask the owner about material ambiguities, runtime, budget and permissions. Keep credentials
in their approved local store. Preserve the existing constitution and feature artifacts.

Prepare a manifest using the installed CLI schema. Run `alveo config validate` on the
manifest. Use `alveo setup --config <manifest> --root <project> --dry-run --json`
and show the owner the changes and digest. Apply only through the authorized coordinator after
the owner approves that exact preview. Check status and doctor after application.
If a required tool is unavailable, return the manifest and commands for manual review.
