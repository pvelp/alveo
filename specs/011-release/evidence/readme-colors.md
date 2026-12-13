# T006 · README diagrams

On 2026-12-13 both nine-node system diagrams and both six-node team diagrams
rendered successfully in Mermaid's default and dark themes. Verified matching
node fills, strokes and label colors across the English and Russian versions.
Minimum node text contrast was 7.26 to 1. Minimum border contrast was 3.52 to 1
against white and GitHub dark background #0D1117. Graph labels and edges were
preserved. The hosted GitHub renderer was not exercised.

The local check extracted four Mermaid fences and used mermaid.initialize and
mermaid.render under Node 24.10.0, Playwright 1.58.2 and Chromium 145.0.7632.6.
The local Mermaid bundle SHA-256 was
`71dc54e481779b526de5e615c2eb00c99fa5acb75da9c5524d02e333d2fda89a`.
