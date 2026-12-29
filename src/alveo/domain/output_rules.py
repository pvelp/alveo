"""Owner-defined, data-only acceptance criteria for arbitrary professions."""

from pathlib import Path
from typing import Any

from alveo.bootstrap.professions import key, line

type Record = dict[str, Any]
_FORMATS = {
    "document": [".md", ".txt"],
    "table": [".csv"],
    "facts": [".json"],
    "image": [".png", ".jpg", ".jpeg"],
    "video": [".mp4"],
    "audio": [".wav"],
    "captions": [".vtt"],
}


def criteria(raw: Any) -> Record:
    if not isinstance(raw, dict) or not 1 <= len(raw) <= 32:
        raise ValueError("Choose one to 32 named outputs.")
    result: Record = {}
    for name, rule in raw.items():
        key(name)
        if not isinstance(rule, dict) or set(rule) - {"format", "contains", "fields"}:
            raise ValueError("Use format, contains and fields.")
        kind = rule.get("format")
        if kind not in _FORMATS:
            raise ValueError("Choose a supported output format.")
        match = rule.get("contains", [])
        fields = rule.get("fields", [])
        if (
            not isinstance(match, list)
            or not isinstance(fields, list)
            or len(match) + len(fields) > 32
        ):
            raise ValueError("Choose up to 32 checks.")
        if match and kind not in ("document", "captions", "table"):
            raise ValueError("Text checks need a text-based format.")
        if fields and kind != "facts":
            raise ValueError("Match named source fields in JSON outputs.")
        result[name] = {
            "format": kind,
            "contains": [line(x) for x in match],
            "fields": [key(x) for x in fields],
        }
    return result


def verify(rule: Record, path: str, text: str, source: Record, actual: Record) -> None:
    if Path(path).suffix.lower() not in _FORMATS[rule["format"]]:
        raise ValueError("Wrong output type.")
    if any(fragment not in text for fragment in rule["contains"]):
        raise ValueError("Required text missing.")
    for field in rule["fields"]:
        if (
            field not in actual
            or field not in source
            or type(actual[field]) is not type(source[field])
            or actual[field] != source[field]
        ):
            raise ValueError(f"Mismatch against source field {field}.")
