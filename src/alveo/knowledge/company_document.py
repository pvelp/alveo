"""Read one owner-selected, labelled project document without browsing directories."""

import re
from pathlib import Path
from unicodedata import normalize

from alveo.bootstrap.discovery import _safe_relative
from alveo.bootstrap.professions import line
from alveo.domain import deliverables
from alveo.knowledge.company_intake import _safe, extract

_PRIVATE = re.compile(
    r"(?:^|[ ._-])(?:env|secrets?|credentials?|tokens?|passwd|passwords?|keychain|"
    r"id_rsa|id_ed25519|(?:api|private)[ _-]?keys?)(?:$|[ ._-])"
)


def validate_path(path: str) -> None:
    """Screen a stored project-relative selector without opening files."""
    relative = _safe_relative(path)
    if (
        line(path) != path
        or relative.as_posix() != path
        or relative.suffix.lower() not in (".md", ".txt")
    ):
        raise ValueError("Select one labelled field from a relative Markdown or text file.")
    for part in relative.parts:
        normalized = normalize("NFKC", part).casefold()
        if (
            normalized.startswith(".")
            or normalized.endswith((".", " "))
            or _safe(part) != part
            or len(part.encode()) > 255
            or _PRIVATE.search(normalized)
        ):
            raise ValueError("Select a visible, non-sensitive document name.")


def read_field(root: Path, path: str, field: str) -> tuple[str, str]:
    """Return one screened field and a digest over the original file bytes."""
    validate_path(path)
    if _safe(field) != field:
        raise ValueError("Select one labelled field.")
    pin, text = deliverables._read(root, path)
    return extract(text, field), pin["sha256"]
