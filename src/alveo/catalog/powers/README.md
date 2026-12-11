# Starter Powers

Run `alveo registry catalog --json` to inspect starter profiles, their exact component
references, requested permissions and declared resource ceilings. Every Power requires owner
review. Activation requires separate policy grants and a qualified execution profile.

Python Engineering, TypeScript Engineering, DevSecOps, MCP Security, Architecture, QA,
Documentation, Marketing, Support and Research share a local review dependency. Its only
permission request is reading project artifacts. The two security profiles request offline
inspection of approved local material. Personal Finance uses Local Finance Reports with a
single-agent limit and the existing owner-local reporting, reconciliation and schedule operations.

Each profile declares its permission and resource limits in its JSON manifest. The bundled role
extensions reference exact base-role revisions. Packaged workflow revision `N` is referenced as
Power component version `N.0.0`. The bootstrap Skill uses built-in component version `1.0.0` and
the catalog reports its exact packaged digest. Role extension guidance and resource ceilings are
inputs to a later activation review.
