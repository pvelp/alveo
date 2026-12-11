"""Live scope, digest and disclosure checks for the local knowledge index."""

import re
import unicodedata
from pathlib import Path, PurePosixPath

from .journal import registered_owner_scope
from .provenance import ArtifactReader, ProvenanceError, ScopedRef
from .queries import CanonicalSnapshot, View, open_owner_context

_KINDS = frozenset(
    {
        "architecture",
        "adr",
        "backlog",
        "brief",
        "constitution",
        "contract",
        "delta-spec",
        "design",
        "evidence",
        "overview",
        "plan",
        "proposal",
        "requirements",
        "research",
        "spec",
        "steering",
        "tasks",
    }
)
_SUFFIXES = {".md", ".rst", ".txt", ".json", ".yaml", ".yml"}
_SENSITIVE_PATH = re.compile(
    r"(?i)(?:^|[/._-])(?:env|secret[s]?|credential[s]?|token[s]?|passwd|keychain|id_rsa)(?=$|[/._-])"
)
_SENSITIVE_TEXT = re.compile(
    r"""(?ix)
    (?: \b(?:password|passwd|client[-_ ]?secret|access[-_ ]?token|secret|token
             |api[-_ ]?key|private[-_ ]?key)
        ["'`]?[ \t]*[:=][ \t]*[^ \t\r\n]
      | \b(?:authorization\s*:\s*)?bearer\s+\S+
      | -----BEGIN[^\r\n]*PRIVATE\sKEY
      | \b(?:sk[-_]|gh[pousr]_|github_pat_|xox[baprs]-|AKIA)[a-z0-9_-]{8,}
      | \beyJ[\w-]+\.[\w-]+\.[\w-]+
      | [a-z][a-z0-9+.-]*://[^/\s]+:[^/\s]+@
      | \b[\w.+-]+@[\w.-]+\.[a-z]{2,}\b
      | \b[a-f0-9]{32,}\b
    )"""
)
_WORD = re.compile(r"[^\W_]+", re.UNICODE)
_QUERY = re.compile(r"[^\W_]+(?:[ -]+[^\W_]+)*", re.UNICODE)
_FTS_OPERATORS = {"and", "or", "not", "near"}
_MAX_WORDS = 4096
_MAX_TEXT_BYTES = 256 * 1024


def _normalize(text: str) -> str:
    return unicodedata.normalize("NFKC", text).casefold()


def query_terms(term: str) -> tuple[str, ...]:
    if not isinstance(term, str) or not 1 <= len(term) <= 160 or not term.isprintable():
        raise ProvenanceError("Use a literal search of up to 160 printable characters.")
    normalized = _normalize(term).strip()
    terms = tuple(dict.fromkeys(_WORD.findall(normalized)))
    if (
        not _QUERY.fullmatch(normalized)
        or not 1 <= len(terms) <= 12
        or any(len(word) > 64 or word in _FTS_OPERATORS for word in terms)
    ):
        raise ProvenanceError("Use literal search words without FTS operators.")
    return terms


def index_terms(data: bytes) -> frozenset[str] | None:
    """Screen the whole document before projecting bounded terms without raw text."""
    if len(data) > _MAX_TEXT_BYTES:
        return None
    try:
        text = _normalize(data.decode("utf-8-sig"))
    except UnicodeError:
        return None
    if "\x00" in text or _SENSITIVE_TEXT.search(text):
        return None
    terms = set()
    for match in _WORD.finditer(text):
        word = match.group()
        if len(word) <= 64 and word not in _FTS_OPERATORS:
            terms.add(word)
        if len(terms) > _MAX_WORDS:
            return None
    return frozenset(terms)


class KnowledgeAccess:
    """Start at the current registration, and apply the caller's live source authorization."""

    def __init__(self, root: Path, reader: ArtifactReader | None = None):
        self.root, self.scope, registration = registered_owner_scope(root)
        self.instance = str(registration["registration_instance"])
        self.registration_sha256 = str(registration["registration_sha256"])
        self.reader = reader or ArtifactReader(
            self.root, self.scope, "internal", authorize=lambda _: True
        )
        if self.reader.scope != self.scope or self.reader._root != self.root:
            raise ProvenanceError("The knowledge reader belongs to a different project scope.")

    @property
    def internal(self) -> bool:
        return self.reader.audience == "internal"

    def assert_current(self) -> None:
        root, scope, registration = registered_owner_scope(self.root)
        if (
            root != self.root
            or scope != self.scope
            or registration["registration_instance"] != self.instance
            or registration["registration_sha256"] != self.registration_sha256
        ):
            raise ProvenanceError("The knowledge project registration changed.")

    def snapshot(self, feature: str | None) -> CanonicalSnapshot:
        if not self.internal:
            raise ProvenanceError("An internal knowledge audience is required.")
        self.assert_current()
        snapshot = open_owner_context(self.root, feature, view=View.PROVENANCE).snapshot
        self.assert_current()
        if snapshot is None or snapshot.scope != self.scope:
            raise ProvenanceError("The canonical knowledge project is unavailable.")
        return snapshot

    def refs(self, snapshot: CanonicalSnapshot) -> tuple[ScopedRef, ...]:
        return tuple(
            ScopedRef(self.scope, "internal", artifact)
            for artifact in (*snapshot.artifacts, *snapshot.supplemental)
            if artifact.kind in _KINDS
            and PurePosixPath(artifact.path).suffix.lower() in _SUFFIXES
            and _SENSITIVE_PATH.search(artifact.path) is None
            and _SENSITIVE_TEXT.search(_normalize(artifact.path)) is None
        )

    def terms(self, ref: ScopedRef) -> frozenset[str] | None:
        if not self.internal or not self.reader.allows(ref):
            return None
        data = self.reader.read_current(ref)
        if data is None:
            return None
        result = index_terms(data)
        return result if self.reader.allows(ref) else None
