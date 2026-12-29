"""Extract a single labelled statement from explicitly supplied, inert material."""

import re
from pathlib import Path
from unicodedata import normalize

from alveo.bootstrap.professions import Record, digest, line
from alveo.learning.sanitize import _screen, credential_shaped_text


def _safe(value: str) -> str:
    value = line(value)
    if credential_shaped_text(value) or _screen(value, set(), vocabulary=False) - {
        "unrecognized-text"
    }:
        raise ValueError("Select a non-sensitive statement without links or instructions.")
    return value


def extract(text: str, field: str) -> str:
    """Reject ambiguous matches, including visually equivalent label spellings."""
    label = normalize("NFKC", _safe(field)).casefold()
    if not re.fullmatch(r"[\w -]{1,60}", label) or not isinstance(text, str) or len(text) > 8192:
        raise ValueError("Choose a short label and up to 8192 characters of notes.")
    matches = []
    for raw in text.splitlines():
        content = re.sub(r"^[-*+]\s+", "", raw.strip())
        parts = re.split("[:：﹕]", content, maxsplit=1)
        if len(parts) == 2 and normalize("NFKC", parts[0].strip()).casefold() == label:
            value = _safe(parts[1])
            _safe(f"{label}: {value}")
            matches.append(value)
    if len(matches) != 1:
        raise ValueError("Select a label appearing exactly once as Label: value.")
    return matches[0]


def task_source(name: str) -> bool:
    return bool(re.match(r"task\s*:", normalize("NFKC", name).strip().casefold()))


def _check_names(sources: list[str]) -> None:
    names = [" ".join(normalize("NFKC", _safe(s)).casefold().split()) for s in sources]
    if names[0] == names[1] or any(task_source(name) for name in names):
        raise ValueError("Choose two distinct source names.")


def _document_receipt(row: Record) -> str:
    return digest({k: v for k, v in row.items() if k not in ("comparison", "document_receipt")})


def document_info(row: Record) -> list[Record]:
    """Recheck the reviewed snapshot without reopening either document."""
    from alveo.knowledge.company_document import validate_path

    pins = row["documents"]
    if (
        not isinstance(pins, list)
        or len(pins) != (2 if "comparison" in row else 1)
        or row.get("document_receipt") != _document_receipt(row)
    ):
        raise ValueError("Check the original document decision.")
    for pin in pins:
        if (
            not isinstance(pin, dict)
            or set(pin) != {"document", "sha256"}
            or not isinstance(pin["sha256"], str)
            or not re.fullmatch("[0-9a-f]{64}", pin["sha256"])
        ):
            raise ValueError("Check the original document version.")
        validate_path(pin["document"])
    return [dict(document=p["document"], sha256=p["sha256"]) for p in pins]


def _snapshot(row: Record, pins: list[Record]) -> None:
    row["documents"] = pins
    row["document_receipt"] = _document_receipt(row)


def comparison_info(row: Record) -> Record:
    """Check stored decisions before projecting metadata or using dependent work."""
    data = row["comparison"]
    if (
        not isinstance(data, dict)
        or set(data) != {"selected", "sources", "conflict", "revision", "receipt"}
        or data["selected"] not in ("first", "second")
        or type(data["conflict"]) is not bool
        or not isinstance(data["sources"], list)
        or len(data["sources"]) != 2
        or row["source"] != data["sources"][0 if data["selected"] == "first" else 1]
        or not isinstance(data["revision"], str)
        or not re.fullmatch("[a-f0-9]{64}", data["revision"])
        or data["receipt"]
        != digest(
            [
                {k: v for k, v in row.items() if k != "comparison"},
                {k: v for k, v in data.items() if k != "receipt"},
            ]
        )
    ):
        raise ValueError("Recheck this source comparison.")
    _check_names(data["sources"])
    return {k: data[k] for k in ("sources", "selected", "conflict")}


def compare(state: Record, req: Record) -> Record:
    """Record only the selected statement, provenance and decision fingerprint."""
    from alveo.knowledge.project_brain import brain_action

    field = _safe(req["field"])
    sources = [_safe(req[k]) for k in ("source", "second")]
    _check_names(sources)
    values = [extract(req[k], field) for k in ("excerpt", "alternative")]
    if req["choice"] not in ("first", "second"):
        raise ValueError("Explicitly select the source to retain.")
    selected = 0 if req["choice"] == "first" else 1
    conflict = values[0] != values[1]
    proposal = dict(
        command="fact",
        project=req["project"],
        id=req["id"],
        version=req["version"],
        expires=req["expires"],
        source=sources[selected],
        title=f"{field}: {values[selected]}",
    )
    result = brain_action(state, proposal)
    row = state["facts"][proposal["project"]][proposal["id"]][-1]
    if "documents" in req:
        _snapshot(row, req["documents"])
    row["comparison"] = dict(
        conflict=conflict,
        selected=req["choice"],
        sources=sources,
        revision=digest([state["id"], req]),
    )
    data = row["comparison"]
    data["receipt"] = digest([{k: v for k, v in row.items() if k != "comparison"}, data])
    status = "Conflicting values" if conflict else "Matching values"
    result["title"] = (
        f"{status} · keep the {req['choice']} source\n"
        f"First · {sources[0]} · {values[0]}\n"
        f"Second · {sources[1]} · {values[1]}\n\n" + result["title"]
    )
    result["conflict"] = conflict
    return result


def selected_documents(root: Path, state: Record, req: Record) -> Record:
    """Import a reviewed snapshot. No reads on subsequent Office refreshes."""
    from alveo.bootstrap.universal import _find
    from alveo.knowledge.company_document import read_field, validate_path
    from alveo.knowledge.project_brain import brain_action

    required = {
        "command",
        "action",
        "field",
        "project",
        "id",
        "version",
        "expires",
        "document",
        "other",
        "choice",
    }
    if (
        set(req) != required
        or not all(isinstance(v, str) for v in req.values())
        or req["command"] != "fact-documents"
        or req["action"] != "company-work"
        or "progress" in state
        or state["domain"] == "software"
        or _find(state["projects"], req["project"])["status"] != "open"
    ):
        raise ValueError("Check the selected documents and business project.")
    files = [req["document"]]
    if req["other"]:
        files.append(req["other"])
    if (
        len({normalize("NFKC", path).casefold() for path in files}) != len(files)
        or req["choice"] not in ("first", "second")[: len(files)]
    ):
        raise ValueError("Choose distinct project documents and a source.")
    field = _safe(req["field"])
    for path in files:
        validate_path(path)
    pins = []
    values = []
    labels = []
    for index, path in enumerate(files, 1):
        value, revision = read_field(root, path, field)
        values.append(value)
        pins.append(dict(document=path, sha256=revision))
        labels.append(f"Document {index} · {Path(path).name} · {revision[:16]}")
    common = {k: req[k] for k in ("project", "id", "version", "expires")}
    if len(files) == 1:
        result = brain_action(
            state, dict(command="fact", source=labels[0], title=f"{field}: {values[0]}", **common)
        )
        _snapshot(state["facts"][req["project"]][req["id"]][-1], pins)
        result["conflict"] = False
    else:
        result = compare(
            state,
            dict(
                **common,
                field=field,
                choice=req["choice"],
                source=labels[0],
                second=labels[1],
                excerpt=f"{field}: {values[0]}",
                alternative=f"{field}: {values[1]}",
                documents=pins,
            ),
        )
    result["documents"] = pins
    return result
