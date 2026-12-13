# T006 · README diagrams

## Current bilingual quick start

On 2026-12-13 the README refresh replaced the Mermaid diagrams below with
a shared SVG cover and localized workflow and team diagrams. Local Chromium
145.0.7632.6 previews used GitHub-style CSS in light and dark modes at 976
and 390 CSS pixels in both languages. All three images loaded per page and
the page width stayed within the viewport. The collapsible 80-column CLI
help sample scrolls within its code block on narrow screens. The hosted
GitHub renderer was not tested.

Relative links and anchors resolved, both languages used the same shell
examples and the sdist contained both README files and all five SVGs.
The documentation, release artifact and uv install suites passed 23 tests.
In a disposable Git repository, the installed wheel previewed the ten-role
team without writing a registration, applied the confirmed plan and
produced a local AI-DLC plan from the Russian percentage example.

## Previous Mermaid design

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
