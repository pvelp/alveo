"""Generate an offline, fictional three-office sample on stdout."""

from alveo.bootstrap.professions import proposal
from alveo.ui.universal_office import render

examples = [
    (
        "marketplace",
        "Trail Supply",
        "Run a marketplace store",
        "designer",
        "Check the 25 L backpack cover",
        "active",
        "Cover",
        "The supplier changed capacity from 20 L to 25 L.",
    ),
    (
        "video",
        "Field Studio",
        "Produce a video",
        "video-editor",
        "Align the opening titles with the revised cut",
        "delayed",
        "Episode",
        "Move the first cue to 00:12 before the next render.",
    ),
    (
        "travel",
        "North Coast Travel",
        "Travel agency with a website",
        "travel-agent",
        "Ask for an updated group fare",
        "waiting",
        "Quote",
        "The supplier offer expired. Check the fare before publication.",
    ),
]


def example():
    offices = []
    for domain, name, idea, role, title, status, result, note in examples:
        state = proposal(
            "demo-" + domain, {"idea": idea, "domain": domain, "name": name + " · Demo"}
        )
        task = state["tasks"][0]
        task.update(title=title, role=role, status=status)
        state["decisions"] = [{"id": "approve-new-brief", "status": "pending"}]
        state["deliverables"] = {
            result: [
                dict(version=1, status="returned", author=role, comment=note, source="brief-v1"),
                dict(
                    version=2,
                    status="stale" if domain == "travel" else "pending",
                    author=role,
                    source="brief-v2",
                ),
            ]
        }
        offices.append(state)
    return render(offices)


if __name__ == "__main__":
    print(example())
