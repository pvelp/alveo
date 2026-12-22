# One-sentence chat startup

On 2026-12-15, the [ADR-050](../../../docs/project/adr.md#adr-050--daily-project-delivery-in-three-parallel-tracks)
checks covered T026–T028 on macOS ARM64, Python 3.13.8, uv 0.11.7 and
pytest 9.2.0. The development checkout contained local changes over
`c701f804eca59e4d58c5ab3df12c2571ac9d81fc`. This was a targeted check.

## Interaction

The project Skill tells the current coordinator how to pass one JSON object
on stdin to `alveo start`. This example is the Russian input used in the test.

```json
{"idea":"Создай технический блог с портфолио, анимациями и плавной прокруткой."}
```

ALVEO suggested a web team and verified practices, a brief with keyboard,
mobile and reduced-motion checks and a first reading journey. The coordinator
can refine the same request using `answers.audience`, `answers.outcome` and
`answers.constraints` and present a fresh preview. A fully authored
`draft` is the alternative for custom goals, more complex architecture and
other languages. Local matching uses English and Russian keywords. It is
advisory. Explicit focus, size and roles remain available. No additional
model, tool installation, communication or dispatch is inferred from prose.

The registered or discovered provider retains architecture and backlog
ownership. The installed command created only the eligible brief alongside
registration, the project Skill and the private journal in the Spec Kit case.
The standalone case also created architecture and request Markdown. Existing
documents were preserved. Reapplying a fresh unchanged preview made no
additional changes. Calling again with different answers invalidated the
prior approval. Host reservations used synthetic identifiers only.

## Checks

```sh
export UV_OFFLINE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
.venv/bin/python -m pytest -p no:cacheprovider -q -rs \
  tests/integration/test_start_idea.py tests/integration/test_start.py \
  tests/acceptance/test_start_installed.py tests/unit/test_start*.py \
  tests/contract/test_brief.py tests/acceptance/test_documentation.py
ALVEO_TEST_CHAT_DOCKER=1 .venv/bin/python -m pytest -p no:cacheprovider -q \
  tests/acceptance/test_start_installed.py::test_installed_balanced_delivery
.venv/bin/python -m pytest -p no:cacheprovider -q tests/integration/test_brief_authoring.py
```

Use a fresh private pytest temporary root, warmed uv cache and local
pinned Docker image. The first selection passed 161 tests in 84.14 seconds.
The single opt-in Balanced case skipped there passed separately in 23.58
seconds with real Git and isolated Docker and synthetic role responses.
The original brief authoring suite passed 25 tests in 12.76 seconds using
synthetic local transports. The new suite failed before implementation.
Independent review exposed an API-versus-blog ambiguity and a missing
space in English copy. Both fixes have passing regressions. The prior
CLI help line was preserved after the README preview comparison failed.
Ruff 0.17.7 and mypy 2.4.1 checked the implementation.

Both startup runs used a wheel with SHA-256
`d37086caf619983718b39c552a735cb9a57f0f67a0ce42f5c259328dd81d9cba`.
The separate brief run used
`86b6ed8cdbdf54b9fe87dbf9dd3612a99da300e8ccbe3b3a0cbb0f96873f3516`.
Other features were changing in parallel. In all three distributions the
five packaged files below matched the working tree byte for byte.

```text
d312a5930a12904f3b299f4c07e78bc27ee88b82cd1ea37680e326efb8249924  src/alveo/bootstrap/start_idea.py
08ceca5aa1fdf454b9defc343e24ca6c6a86c05b6d00cdf37b3684441fa85c16  src/alveo/bootstrap/start.py
07e843507bd5ffed6b000fd71b61d64d89cb5ed607d810b65c343f2ab019c369  src/alveo/catalog/skills/alveo/SKILL.md
98349f202ac07b16186ee467459ad83cf36fd715b9c4fd11fef59a555dc83772  src/alveo/cli/start.py
139411b5c2ad324ae7a45a206c68544b02214b45c842c5f4f6aa7d3b4b4a3562  src/alveo/context/brief.py
176818571668ae7cc3c5b0eb5129916e0e0f5a98ca049ae4b52bcb3fc4e942fa  specs/001-platform/spec.md
be4d943e5303b7ed6abcc9d944ba27caa36ae65e4a7e8bce54091c8c73275bc1  tests/integration/test_start_idea.py
```

## Returning with a different project Skill

On 2026-12-15, the legacy OpenBot and Spec Kit regression first reproduced
a hard stop with no recovery instructions. The CLI now points to the
packaged guide and the original journal's read-only resume command. Both
preview and stale approval preserved the owner file and registration,
left the journal empty and omitted the file's contents from the error.
The startup integration tests and three installed startup journeys passed
together (17 passed in 27.12 seconds). The fourth installed journey
ran separately with the pinned Docker image and synthetic host observations.
It passed alongside 11 offline loopback batch checks in 30.72 seconds.

```text
27c15d9a28ab6812f7776f2eee2cd4a18aa2f59a82c71990686853c649c36fc8  src/alveo/bootstrap/chat_skill.py
ce13c6ac91cef509995558cf70d88ece799123d2a0937d40fe4bcda41bcc7636  tests/integration/test_start.py
```
