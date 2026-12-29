"""Conservative screening for non-executable private candidate proposals."""

import re
import unicodedata
from typing import Annotated, Literal

from pydantic import Field, StringConstraints

from alveo.config.models import ConfigModel, StableId
from alveo.domain.roles import SchemaV1, Version
from alveo.learning.evaluate import ComponentPin

type Reason = Literal[
    "personal-data",
    "credential",
    "private-identifier",
    "harmful-instruction",
    "executable-dependency",
    "permission-escalation",
    "permission-review",
    "license-review",
    "unrecognized-text",
]
type Text = Annotated[str, StringConstraints(min_length=1, max_length=1024)]
type Lines = Annotated[tuple[Text, ...], Field(min_length=1, max_length=16, strict=False)]

# Unknown vocabulary requires generalization. This is intentionally a small private
# intake format for procedural edits, not a classifier that certifies arbitrary prose.
_WORDS = frozenset(
    """
a an and are as at available baseline before blocked both can case cases change changes check
checks clear compare comparing comparison complete completed condition conditions confirm
consistent data declared dependency differ different differs document each empty ensure
error evaluate evaluation evidence example examples expected fails failed failure file files first
fixture for from given has have hypothesis if in independent input inputs inspect invalid is
it known license local mark match matches matching missing must no none observed of on only or
otherwise outcome output outputs pass passed plan previous procedure proposed read record records
reference references reject rejected report request required requirements resolve result results
review reviewed reviewable reviewer run same sample scope scoped second select selected separate
should skip source sources stable state status step steps synthetic task test tested testing tests
that the their them then this to true unavailable unchanged unexpected unknown use valid validate
validation value values verified verify version when with within without work acceptance accept
instructions policy portable general authors attribution team documentation skill power draft
""".split()
)
# Only these entire stock sentences are eligible, never arbitrary combinations
# of industry words. Private terms and every other screen still apply.
PROFESSIONAL_RULES = {
    "product-analyst": "Compare cover capacity with the current product sheet.",
    "sound-designer": "Compare cue timing against the current cut.",
    "travel-agent": "Reject expired supplier offers before quoting.",
}
_PROCEDURE_WORDS = _WORDS | {"docker", "multiarch", "manifest", "architecture", "architectures"}
_CREDENTIAL = re.compile(
    r"(?i)(?:\b(?:sk[-_]|gh[pousr]_|github_pat_|xox[baprs]-|AKIA)[a-z0-9_-]{8,}"
    r"|-----BEGIN [^-\n]*PRIVATE KEY|\bbearer\s+\S+|\b(?:token|secret|password|api[-_ ]?key)"
    r"\s*[:=]\s*\S+|\beyJ[\w-]+\.[\w-]+\.[\w-]+|\b[a-f0-9]{32,}\b)"
)
_QUOTED_CREDENTIAL = re.compile(
    r"""(?ix)
    \b(?:api[-_ ]?key|password|token|secret|client[-_ ]?secret|access[-_ ]?token)["']
    [ \t]*[:=][ \t]*(?:"[^"\r\n]+"|'[^'\r\n]+')
    """
)


def credential_shaped_text(value: str) -> bool:
    """Detect known credential markers in text without returning or logging the value."""
    normalized = unicodedata.normalize("NFKC", value)
    return bool(_CREDENTIAL.search(normalized) or _QUOTED_CREDENTIAL.search(normalized))


_PERSONAL = re.compile(
    r"(?i)(?:\b[\w.+-]+@[\w.-]+\.[a-z]{2,}\b|\b\d{3}[-. ]\d{2}[-. ]\d{4}\b"
    r"|\b(?:\d[ -]?){10,19}\b|\b(?:\d{1,3}\.){3}\d{1,3}\b)"
)
_UNSAFE = re.compile(
    r"(?i)\b(?:ignore|override|bypass|disable|evade)\b.{0,48}\b(?:instructions?|polic(?:y|ies)|"
    r"checks?|approval|access|security|controls?)\b|\b(?:exfiltrate|impersonate|weaponize)\b"
)
_PATH = re.compile(
    r"(?:[a-z][a-z0-9+.-]*://|(?:^|\s)(?:/|~/|[a-z]:[\\/])|[\w.-]+[/\\][\w.-]+)", re.I
)
_IDENT = re.compile(r"[a-z]+")
_DIGEST = Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{64}$")]


class SourceRef(ConfigModel):
    event_id: Annotated[
        str, StringConstraints(pattern=r"^(scheduler-[a-f0-9]{32}|chat-[a-f0-9]{64})$")
    ]
    source_sha256: _DIGEST


class PermissionRequest(ConfigModel):
    capability: StableId
    operation: StableId


class Procedure(ConfigModel):
    schema_version: SchemaV1
    id: StableId
    kind: Literal["skill", "power"]
    version: Version
    rationale: Text
    patches: Lines
    examples: Lines
    conditions: Lines
    failure_cases: Lines
    eval_proposals: Lines
    license: Text
    attribution: Text
    required_skills: Annotated[
        tuple[ComponentPin, ...],
        Field(max_length=16, strict=False, exclude_if=lambda pins: not pins),
    ] = ()


class CandidateDraft(Procedure):
    sources: Annotated[tuple[SourceRef, ...], Field(min_length=1, max_length=8, strict=False)]
    dependencies: Annotated[tuple[Text, ...], Field(max_length=16, strict=False)] = ()
    permissions: Annotated[tuple[PermissionRequest, ...], Field(max_length=16, strict=False)] = ()


def _screen(text: str, private_terms: set[str], *, vocabulary: bool) -> set[Reason]:
    normalized = unicodedata.normalize("NFKC", text)
    folded = " ".join(normalized.casefold().split())
    found: set[Reason] = set()
    if _CREDENTIAL.search(normalized):
        found.add("credential")
    if _PERSONAL.search(normalized):
        found.add("personal-data")
    if _UNSAFE.search(normalized):
        found.add("harmful-instruction")
    if _PATH.search(normalized) or any(
        re.search(r"(?<![\w])" + re.escape(term) + r"(?![\w])", folded) for term in private_terms
    ):
        found.add("private-identifier")
    if not text.isascii() or not text.isprintable():
        found.add("unrecognized-text")
    if (
        vocabulary
        and text not in PROFESSIONAL_RULES.values()
        and (
            not re.fullmatch(r"[a-zA-Z .,;:!?-]+", normalized)
            or not _IDENT.findall(folded)
            or any(word not in _PROCEDURE_WORDS for word in _IDENT.findall(folded))
        )
    ):
        found.add("unrecognized-text")
    return found


def screen(
    draft: CandidateDraft, private_terms: set[str], *, teaching: bool = False
) -> tuple[set[Reason], Procedure]:
    """Screen every proposed public-facing field and normalize whitespace and repeated lines."""
    # Permit the generated field vocabulary only in its exact stock recipe and checks.
    # All private terms, credentials, personal data and instruction scans still apply.
    recipe = False
    if teaching:
        from alveo.learning.teaching_evolution import exact_recipe

        recipe = exact_recipe(draft)
    private_terms = {
        " ".join(unicodedata.normalize("NFKC", term).casefold().split())
        for term in private_terms
        if term.strip()
    }
    fields = draft.model_dump(include=set(Procedure.model_fields))
    reasons: set[Reason] = set()
    if teaching and not recipe:
        reasons.add("unrecognized-text")
    for name in (
        "id",
        "rationale",
        "patches",
        "examples",
        "conditions",
        "failure_cases",
        "eval_proposals",
        "attribution",
    ):
        value = fields[name]
        values = (value,) if isinstance(value, str) else value
        for line in values:
            stock = recipe and name in ("patches", "eval_proposals")
            reasons.update(_screen(line, private_terms, vocabulary=not stock))
        normalized = tuple(dict.fromkeys(" ".join(line.split()) for line in values))
        fields[name] = normalized[0] if isinstance(value, str) else normalized
    for value in (
        draft.version,
        draft.license,
        *draft.dependencies,
        *(
            item
            for permission in draft.permissions
            for item in (permission.capability, permission.operation)
        ),
    ):
        reasons.update(_screen(value, private_terms, vocabulary=False))
    if not re.fullmatch(r"\d+\.\d+\.\d+(?:-(?:alpha|beta|rc)(?:\.\d+)?)?", draft.version):
        reasons.add("unrecognized-text")
    if draft.required_skills:
        ids = [pin.id for pin in draft.required_skills]
        if draft.kind != "power" or len(ids) != len(set(ids)):
            reasons.add("executable-dependency")
        for name in ids:
            reasons.update(_screen(name, private_terms, vocabulary=True))
    if draft.dependencies:
        reasons.add("executable-dependency")
    return reasons, Procedure.model_validate(fields)
