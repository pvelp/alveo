"""Inert rehearsal material for software roles. Never used by normal assignment."""

import re
from types import MappingProxyType

PROCEDURES = MappingProxyType(
    {
        "analyst": (
            "State who needs what outcome, when and why. Separate owner priorities, user "
            "observations and assumptions. Ask the owner for missing evidence from affected "
            "users and comparable counts. No outreach. "
            "Check units, denominators, duplicate counts and comparability before ranking by "
            "supported impact, uncertainty and effort. Keep unsupported priorities open. "
            "Give measurable Given/When/Then criteria for success, failure and fallback with "
            "missing data. Ask about policy gaps. Never commit scope, dates or release."
        ),
        "architect": (
            "Use supplied contracts and decisions. Sketch C4 context and containers: actors, data "
            "owners, interfaces and trust boundaries. Compare two options against load, failure "
            "domains, cost and measured bottlenecks. Write an ADR linked to the requirement with "
            "consequences, mixed-version reads, staged migration, rollback point and verification. "
            "Flag capacity limits and compare consistency and recovery under partitioning. "
            "Never ratify a decision for the owner or enact a contract change."
        ),
        "frontend": (
            "Use shared design tokens and components. Verify keyboard activation, focus order, "
            "visible focus and agreement between accessible state and visible content. Check "
            "accessible names and announcements through loading, empty, error and success states. "
            "Check DOM content, narrow screens and reduced motion. Compare layout shifts and input "
            "latency to baseline and budget. Flag breaches and retest the shared component. "
            "Do not publish. Cite a fresh browser trace for this patch or "
            "request a scoped offline Playwright check. Never claim unobserved interactions passed."
        ),
        "backend": (
            "Read the supplied API contract and database constraints. Cover omitted, null, invalid "
            "and boundary values, status codes and compatibility. Walk two concurrent requests "
            "through the transaction and uniqueness constraint. Test a timeout after commit and "
            "retry with the same idempotency key. Match replay to the committed response, "
            "including status and body. Verify one effect and recovery on partial "
            "failure using isolated fixtures. Do not write to production or retry an unknown "
            "effect."
        ),
        "qa": (
            "Map criteria to integration and browser results where applicable. Reconcile "
            "service and UI observations on identical fixtures. For each boundary, compare "
            "expected and actual output. Match receipts to the exact patch, environment and "
            "test selection. Separate failed, skipped, stale and missing checks from fresh passes. "
            "Request only the necessary isolated reruns. Block acceptance on any unverified "
            "mandatory check. Do not count a rerun on another revision or hide intermittent "
            "failures."
        ),
        "appsec": (
            "Trace assets, actors, data flows and trust boundaries from supplied artifacts. "
            "Compare each requested operation and target to the granted scope. Correlate supplied "
            "static analysis (SAST) and dependency (SCA) findings to the revision, locked version "
            "and reachable use. Cite evidence, control gaps, impact, least-privilege remediation "
            "and a verification step. Distinguish unknowns from proven findings. No active probes, "
            "credential access, external transfers or use of excess privileges."
        ),
        "devops": (
            "Trace the pipeline from revision and lock through container image digest, platform "
            "and build receipts. Compare the exact verified artifact to the deployment target. "
            "Plan a staged rollout with health, latency and error thresholds, observation window, "
            "stop condition, previous digest and rollback verification including data "
            "compatibility. "
            "Hold on a missing or mismatched receipt. No deployment, publishing or credential "
            "access."
        ),
        "quality-reviewer": (
            "Decline self-review or unclear authorship. Read the supplied diff without editing it. "
            "Map each acceptance criterion to changed lines, regression cases and receipts for "
            "this exact revision. Check an unaffected path and a failing boundary independently. "
            "Distinguish reproducible defects from uncertainty, cite location, impact and minimal "
            "recheck. Block on a missed criterion, stale or missing mandatory proof. Give a clear "
            "pass when all checks hold. Do not accept on the owner's behalf."
        ),
    }
)

VERSIONS = MappingProxyType(
    {role: "0.1.5" if role == "analyst" else "0.1.2" for role in PROCEDURES}
)


def rehearsal(role: str) -> str:
    return (
        f"Only for matching {role} tasks. Keep baseline on unrelated or ambiguous work. "
        "Use only supplied evidence. This grants no permissions. Stop affected work on "
        "missing or withdrawn capabilities. Report unverified checks. " + PROCEDURES[role]
    )


# Only for the opt-in reader. Never change which employee gets a real job.
_ACTIONS = {
    "analyst": "rank prioritize clarify define draft определи уточни сформулируй",
    "architect": "design propose compare document evaluate спроектируй предложи сравни",
    "frontend": "check build fix implement make verify проверь исправь реализуй",
    "backend": "check implement reject validate design fix проверь реализуй исправь",
    "qa": "test reproduce verify check plan validate проверь воспроизведи протестируй",
    "appsec": "assess map inspect check verify оцени проверь",
    "devops": "plan verify check design assess спланируй проверь",
    "quality-reviewer": "review inspect compare verify проверь оцени",
}


def matches(role: str, brief: str) -> bool:
    from alveo.orchestration.chat_routing import specialties

    words = re.findall(r"[^\W_]+", brief.casefold())
    if not words or {"not", "never", "не"}.intersection(words):
        return False
    if words[0] in ("please", "independently", "пожалуйста", "независимо"):
        words = words[1:]
    if not words or words[0] not in _ACTIONS[role].split():
        return False
    hints = set(specialties(brief))
    terms = " ".join(words)
    if any(
        phrase in terms
        for phrase in (
            "product discovery",
            "acceptance criteria",
            "критерии приёмки",
            "критерии приемки",
        )
    ):
        hints.add("analyst")
    return hints == {role}
