"""Local professional guidance. Tool names are suggestions, never grants or probes."""

from typing import NamedTuple

from alveo.bootstrap.professions import Record


def teams() -> dict[str, list[str]]:
    """Return editable selections without changing the preset for another project."""
    return {
        "software": ["architect", "backend", "frontend", "qa", "devops", "quality-reviewer"],
        "marketplace": ["store-manager", "product-analyst", "designer", "seo"],
        "travel": ["travel-agent", "marketer", "travel-analyst", "sales-manager"],
        "video": ["video-editor", "director", "sound-designer", "motion-designer"],
        "marketing": ["strategist", "copywriter", "designer", "marketing-analyst"],
        "security": ["security-architect", "appsec", "soc"],
        "business": ["operations", "analyst", "researcher"],
    }


class _Guide(NamedTuple):
    procedure: str
    tools: tuple[str, ...]
    criteria: tuple[str, str]
    qualification: str


_GUIDES = {
    "architect": _Guide(
        "Trace one request through the proposed interfaces. Compare two designs under failure.",
        ("interface map", "decision record"),
        ("Each data store has an owner.", "The migration has a tested rollback point."),
        "Given mixed client versions, show how the older client reads a new record after rollback.",
    ),
    "backend": _Guide(
        "Define the request contract. Use an isolated fixture to test validation and retries.",
        ("pytest", "transaction log"),
        ("Invalid input leaves state intact.", "A replay returns the original result once."),
        "Simulate a timeout after commit and show one stored order across two identical requests.",
    ),
    "frontend": _Guide(
        "Trace the main interaction by keyboard on narrow and wide layouts. Include error states.",
        ("Playwright", "accessibility tree"),
        ("Focus stays visible and logical.", "Errors identify the affected control."),
        "Submit an incomplete form and show that the first invalid field is reachable and named.",
    ),
    "qa": _Guide(
        "Map requirements to boundary cases. Record expected and observed behavior by revision.",
        ("test matrix", "pytest"),
        ("Each failure has reproduction steps.", "Skipped checks remain visible."),
        "Given a pass on the prior build and a skip on the current one, flag the missing proof.",
    ),
    "devops": _Guide(
        "Compare build receipts with the target platform. Draft a staged rollout and rollback.",
        ("artifact manifest", "health report"),
        ("The artifact matches its receipt.", "A measurable stop condition triggers rollback."),
        "Given a Linux build and a macOS receipt, hold the rollout and request matching evidence.",
    ),
    "quality-reviewer": _Guide(
        "Check authorship and review the exact revision independently against the brief.",
        ("revision diff", "evidence matrix"),
        ("The reviewer is independent.", "Each finding cites a location, impact and recheck."),
        "Given a revised output with an old test report, identify which checks need repeating.",
    ),
    "store-manager": _Guide(
        "Reconcile product variants, stock and price before briefing the listing team.",
        ("stock ledger", "listing checklist"),
        ("Every variant maps to one SKU.", "Stock and price have dated sources."),
        "Given two colours sharing a SKU, hold both listings and request a corrected mapping.",
    ),
    "product-analyst": _Guide(
        "Compare listing attributes to the product sheet by variant. Normalize units first.",
        ("spreadsheet", "product sheet"),
        ("Every claim cites the correct SKU.", "Conflicting measurements remain flagged."),
        "Compare 500 ml to 0.5 litres and 5 litres. Flag only the tenfold discrepancy.",
    ),
    "designer": _Guide(
        "Arrange approved assets and verified copy. Inspect the smallest requested preview.",
        ("magick", "contrast checker"),
        ("All text remains legible at delivery size.", "Every image has an approved source."),
        "Given a square crop that hides a price qualifier, revise the layout and show the crop.",
    ),
    "seo": _Guide(
        "Group supplied search phrases by intent. Draft a factual title for each product page.",
        ("keyword worksheet", "title preview"),
        ("Titles distinguish variants.", "Search terms reflect documented attributes."),
        "Given demand for waterproof bags and only splash resistance on file, omit waterproof.",
    ),
    "travel-agent": _Guide(
        "Match the itinerary to a dated supplier offer. Verify availability before drafting.",
        ("offer register", "itinerary planner"),
        ("Dates and occupancy match the offer.", "The total names currency, fees and expiry."),
        "Given a cheaper expired offer and a current one, exclude the expired rate from the quote.",
    ),
    "marketer": _Guide(
        "Adapt the approved travel offer to each channel. Remove identifying traveller details.",
        ("channel brief", "copy preview"),
        ("Promotions retain travel restrictions.", "Public drafts contain no customer details."),
        "Turn a named enquiry into an anonymous draft while preserving blackout dates.",
    ),
    "travel-analyst": _Guide(
        "Compare dated routes for the same party and travel window. Itemize mandatory extras.",
        ("fare worksheet", "route matrix"),
        ("Routes use comparable dates and currency.", "Total costs include mandatory fees."),
        "Compare fares of 90 plus a 20 fee and 105 inclusive. Rank the inclusive fare first.",
    ),
    "sales-manager": _Guide(
        "Separate enquiries by customer. Match each to a valid quote and draft the next step.",
        ("crm", "quote register"),
        ("Each quote belongs to one enquiry.", "Follow-up dates precede quote expiry."),
        "Given two customers with the same surname, use enquiry IDs to prevent a mixed quote.",
    ),
    "video-editor": _Guide(
        "Assemble approved clips against the shot list. Mark cut changes for sound and titles.",
        ("ffmpeg", "edit decision list"),
        ("Duration and framing match the brief.", "Handoff timecodes reference the current cut."),
        "Trim two seconds before a title at 12 seconds and move its cue to 10 seconds.",
    ),
    "director": _Guide(
        "Translate the brief into story beats. Check shot coverage, screen direction and pace.",
        ("storyboard", "shot list"),
        ("Each beat has a matching shot.", "Continuity issues have a proposed correction."),
        "Given a missing reaction shot, propose a cutaway that preserves the reveal.",
    ),
    "sound-designer": _Guide(
        "Verify track rights and cue timing against the locked cut. Audition speech and peaks.",
        ("ffmpeg", "loudness meter"),
        ("Dialogue stays intelligible.", "Peaks stay within the delivery limit."),
        "Given clipping under a spoken line, lower the overlapping cue and recheck its peak.",
    ),
    "motion-designer": _Guide(
        "Map title animations to the locked cut. Check entrance, hold and exit frame by frame.",
        ("remotion", "safe area overlay"),
        ("Titles stay within safe areas.", "The final frame respects the cut boundary."),
        "Given a 25 fps cut, fit a two-second title into 50 frames without covering captions.",
    ),
    "strategist": _Guide(
        "Connect an audience need to one campaign objective. Define a comparison and stop rule.",
        ("audience brief", "experiment plan"),
        ("Each channel has an audience rationale.", "The target has a baseline and time window."),
        "Given high reach but few signups, propose a conversion test with a fixed comparison.",
    ),
    "copywriter": _Guide(
        "Draft a headline and call to action in the requested voice. Trace claims to sources.",
        ("style guide", "claim register"),
        ("Every factual claim has support.", "Copy fits the channel limit."),
        "Replace an unsupported best-selling claim with a documented benefit in 60 characters.",
    ),
    "marketing-analyst": _Guide(
        "Reconcile channel events by campaign and time window. Deduplicate before computing rates.",
        ("spreadsheet", "event dictionary"),
        ("Each rate names its denominator.", "Conversions count each order once."),
        "Given 100 visits and one order with a duplicate event, report 1% conversion.",
    ),
    "security-architect": _Guide(
        "Map trust boundaries in the supplied design. Assign defensive controls and owners.",
        ("data flow diagram", "control matrix"),
        ("Sensitive flows have named protections.", "Each control has a verification step."),
        "Given a shared export queue, require tenant checks at both enqueue and retrieval.",
    ),
    "appsec": _Guide(
        "Review supplied code and reports within scope. Map operations to least privilege.",
        ("permission matrix", "static analysis report"),
        ("Each observation cites its revision.", "Each proposed restriction has a denial test."),
        "Given a read-only role with write access in a fixture, propose and verify a denial.",
    ),
    "soc": _Guide(
        "Correlate authorized, redacted logs by time and event ID. Record uncertainty and impact.",
        ("log viewer", "incident timeline"),
        ("The timeline uses one time zone.", "Escalation cites the applicable severity rule."),
        "Given duplicate alerts for one event, record one incident and retain both alert IDs.",
    ),
    "operations": _Guide(
        "Map handoffs, deadlines and fallback owners. Check for gaps and duplicate work.",
        ("process map", "shift calendar"),
        ("Every handoff has an owner.", "Each exception has a recovery step."),
        "Given a missed shift, route the pending item to one backup and prevent duplicate work.",
    ),
    "analyst": _Guide(
        "Define the decision and compare alternatives using consistent costs and assumptions.",
        ("spreadsheet", "decision matrix"),
        ("Inputs share a reporting period.", "The recommendation states its key uncertainty."),
        "Compare 90 per month to 1,200 per year. Show the annual difference of 120.",
    ),
    "researcher": _Guide(
        "Compare supplied sources by date and methodology. Separate observations from inference.",
        ("source register", "evidence table"),
        ("Each finding has a citation.", "Material disagreements remain visible."),
        "Given conflicting survey totals, check sampling dates and report unresolved differences.",
    ),
    # Existing Office professions with duties distinct from the seven starter selections.
    "producer": _Guide(
        "Schedule the cut review and asset handoffs. Track rights and dependencies by revision.",
        ("production calendar", "rights register"),
        ("Each asset has a clearance record.", "Sound and graphics reference the same cut."),
        "Given a late recut, identify both downstream handoffs that must be refreshed.",
    ),
    "editor": _Guide(
        "Compare copy to the dated source line by line. Return exact corrections to the author.",
        ("copy diff", "fact sheet"),
        ("Each correction names the affected line.", "Revised claims match the supplied source."),
        "Given two expiry dates in a draft, cite both lines and flag the unsupported date.",
    ),
    "coordinator": _Guide(
        "Split the goal into assignments. Identify dependencies and reserve independent review.",
        ("assignment board", "dependency map"),
        ("Every assignment has an available owner.", "Successors wait for reviewed inputs."),
        "Given a rejected draft, hold its dependent task and route corrections to the author.",
    ),
    "specialist": _Guide(
        "Confirm the requested output and approved inputs. Document assumptions with the draft.",
        ("brief checklist", "source index"),
        ("The draft names its input versions.", "Unresolved questions identify affected sections."),
        "Given a missing source attachment, flag the affected section and request that source.",
    ),
    "developer": _Guide(
        "Isolate the website change in its software project. Reproduce the issue before patching.",
        ("revision diff", "browser preview"),
        ("The patch stays within the website.", "A regression check covers the original issue."),
        "Given a stale offer page, test the expiry boundary without changing the supplier feed.",
    ),
    "technical-writer": _Guide(
        "Walk through the procedure in a clean fixture. Record prerequisites and expected output.",
        ("Markdown editor", "link checker"),
        ("Steps are reproducible in order.", "Each recovery path names a visible symptom."),
        "Given a missing setup step, reproduce the failure and verify the corrected walkthrough.",
    ),
}

_ALIASES = {
    "animator": "motion-designer",
    "reviewer": "quality-reviewer",
    "lead": "coordinator",
    "business-analyst": "analyst",
    "soc-analyst": "soc",
    "sales": "sales-manager",
}


def playbook(role: str) -> Record:
    """Resolve an exact role ID without changing its project assignment."""
    guide = _GUIDES.get(_ALIASES.get(role, role))
    if guide is None:
        raise ValueError("Choose a known professional role.")
    return {
        "role": role,
        "procedure": guide.procedure,
        "tools": list(guide.tools),
        "criteria": list(guide.criteria),
        "qualification": guide.qualification,
        "grants": [],
    }
