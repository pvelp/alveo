"""Local, versioned review of explicitly selected files. Never execute media or render markup."""

import hashlib
import os
import re
import stat
from copy import deepcopy
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from alveo.bootstrap.discovery import _directory, _discovery_root, _root_path
from alveo.config.loader import decode_document
from alveo.domain.media_checks import inspect as inspect_media
from alveo.security.secrets import validate_task_text

type Record = dict[str, Any]
_TEXT = {".txt", ".md", ".csv", ".json", ".vtt"}
_IMAGES = {".png", ".jpg", ".jpeg"}
_DOC = {".txt", ".md"}
_REQUIRED = {
    "marketplace": {
        "copy": _DOC,
        "attributes": {".json"},
        "cover": _IMAGES,
        "image2": _IMAGES,
        "image3": _IMAGES,
    },
    "video": {"preview": {".mp4"}, "captions": {".vtt"}, "soundtrack": {".wav"}, "title": {".mp4"}},
    "travel": {"quote": _DOC, "post": _DOC, "page": _DOC},
}
_FACT = {"marketplace": "capacity_l", "video": "cut_seconds", "travel": "price"}


def _key(value: Any) -> str:
    if not isinstance(value, str) or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,95}", value):
        raise ValueError("Provide a short project identifier.")
    return value


def _read(root: Path, path: str) -> tuple[Record, str]:
    if (
        not isinstance(path, str)
        or not path.isprintable()
        or "\\" in path
        or ":" in path
        or any(not part or part.startswith(".") for part in path.split("/"))
    ):
        raise ValueError("Select a regular project file.")
    file = Path(path)
    ext = file.suffix.lower()
    if ext not in _TEXT | _IMAGES | {".mp4", ".wav"}:
        raise ValueError("Unsupported file type.")
    limit = (1 if ext in _TEXT else 512) * 1024 * 1024
    digest = hashlib.sha256()
    data = bytearray()
    try:
        with _discovery_root(_root_path(root)) as base, _directory(base, file.parts[:-1]) as parent:
            fd = os.open(file.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)
            with os.fdopen(fd, "rb") as stream:
                info = os.fstat(fd)
                if (
                    not stat.S_ISREG(info.st_mode)
                    or info.st_nlink != 1
                    or not 0 < info.st_size <= limit
                ):
                    raise ValueError("Select a bounded, nonempty regular file.")
                while chunk := stream.read(1024 * 1024):
                    if stream.tell() > info.st_size:
                        raise ValueError("File changed during inspection.")
                    digest.update(chunk)
                    if ext in _TEXT:
                        data.extend(chunk)
                    elif not data:
                        data.extend(chunk[:16])
                if stream.tell() != info.st_size or os.fstat(fd).st_ctime_ns != info.st_ctime_ns:
                    raise ValueError("File changed during inspection.")
                metadata = inspect_media(stream, info.st_size, ext)
                if os.fstat(fd).st_ctime_ns != info.st_ctime_ns:
                    raise ValueError("File changed during inspection.")
    except OSError:
        raise ValueError("Missing or unsafe project file.") from None
    if ext in _TEXT:
        text = data.decode("utf-8-sig")
        if not text.strip() or "\x00" in text:
            raise ValueError("Supply nonempty UTF-8 text.")
    else:
        text = ""
        if not {
            ".png": data.startswith(b"\x89PNG\r\n\x1a\n"),
            ".jpg": data.startswith(b"\xff\xd8\xff"),
            ".jpeg": data.startswith(b"\xff\xd8\xff"),
            ".mp4": data[4:8] == b"ftyp",
            ".wav": data.startswith(b"RIFF") and data[8:12] == b"WAVE",
        }[ext]:
            raise ValueError("Media signature does not match the file type.")
    return {"path": path, "size": info.st_size, "sha256": digest.hexdigest(), **metadata}, text


def _document(text: str) -> Record:
    try:
        value = decode_document(text.encode(), as_json=True)
    except (ValueError, RecursionError):
        raise ValueError("Supply an unambiguous JSON document.") from None
    if not isinstance(value, dict) or not value:
        raise ValueError("Supply a JSON object with source facts.")
    return value


def _source(root: Path, domain: str, path: str) -> Record:
    pin, text = _read(root, path)
    if Path(path).suffix.lower() != ".json":
        raise ValueError("Select a JSON source.")
    facts = _document(text)
    result: Record = {"path": path, "revision": pin["sha256"]}
    if field := _FACT.get(domain):
        value = facts.get(field)
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 < value < 1e15:
            raise ValueError(f"Supply a positive {field} in the authoritative source.")
        if domain == "video":
            duration = facts.get("duration_seconds", 30)
            if type(duration) is not int or not value < duration <= 86400:
                raise ValueError("Choose a cut inside the target duration.")
            result["duration_seconds"] = duration
        result[field] = value
    if domain == "travel":
        result["valid_until"] = date.fromisoformat(str(facts.get("valid_until"))).isoformat()
    return result


def _check(domain: str, name: str, part: Record, text: str, source: Record) -> None:
    if domain == "marketplace":
        capacity = source["capacity_l"]
        if name == "attributes" and _document(text).get("capacity_l") != capacity:
            raise ValueError(f"Set capacity_l to {capacity}.")
        if name == "cover" and part.get("capacity_l") != capacity:
            raise ValueError(f"Confirm cover capacity of {capacity} L.")
        if name == "copy" and not re.search(
            rf"(?<![\d.]){re.escape(str(capacity))}\s*l(?:itres?|iters?)?\b", text, re.I
        ):
            raise ValueError(f"Use {capacity} L in copy.")
    if domain == "video":
        cut = source["cut_seconds"]
        duration = source["duration_seconds"]
        if name == "preview" and (
            abs(part["measured_seconds"] - duration) > 0.05
            or part.get("duration_seconds", duration) != duration
        ):
            raise ValueError(f"Confirm a {duration}-second preview.")
        if name == "title" and part.get("cut_seconds") != cut:
            raise ValueError(f"Align title at {cut}s.")
        if name == "captions":

            def seconds(stamp: str) -> float:
                hours, minutes, sec = ("00:" + stamp if stamp.count(":") == 1 else stamp).split(":")
                return int(hours) * 3600 + int(minutes) * 60 + float(sec)

            stamp = r"((?:[0-9]{2}:)?[0-5][0-9]:[0-5][0-9]\.[0-9]{3})"
            cues = re.findall("^" + stamp + " --> " + stamp + r"(?=\s|$)", text, re.M)
            if (
                not text.startswith("WEBVTT")
                or not cues
                or len(cues) != text.count("-->")
                or any(not seconds(start) < seconds(end) <= duration for start, end in cues)
            ):
                raise ValueError("Supply WebVTT cues within the target duration.")
            if not any(seconds(start) == cut for start, _ in cues):
                raise ValueError(f"Caption at {seconds(cues[0][0])}s needs a cue at {cut}s.")
    if domain == "travel" and name in _REQUIRED["travel"]:
        if source["valid_until"] < datetime.now(UTC).date().isoformat():
            raise ValueError("Offer expired. Select a current supplier offer.")
        if not re.search(rf"(?<![\d.]){re.escape(str(source['price']))}(?!\d|\.\d)", text):
            raise ValueError("Match the approved supplier price.")


def _role(state: Record, value: Any) -> str:
    if not isinstance(value, str) or value not in state["roles"]:
        raise ValueError("Choose an assigned role.")
    return value


def _employee(state: Record, role: str) -> str:
    _role(state, role)
    if "employees" not in state:
        return role
    matches = [row["id"] for row in state["employees"] if row["role"] == role]
    if len(matches) != 1:
        raise ValueError("Confirm one employee for this role.")
    return _key(matches[0])


def _submit(root: Path, state: Record, request: Record, versions: list[Record]) -> Record:
    domain = "custom" if state.get("outputs") else state["domain"]
    key = _key(request.get("source"))
    source = state["sources"].get(key)
    if not source or _source(root, domain, source["path"]) != source:
        raise ValueError("Confirm the authoritative source revision first.")
    author = _role(state, request.get("author"))
    parts = request.get("components")
    if not isinstance(parts, dict) or not 1 <= len(parts) <= 32:
        raise ValueError("Select one to 32 components.")
    rules = state.get("outputs", {})
    required = _REQUIRED.get(domain, {})
    if rules and set(parts) - set(rules):
        raise ValueError("Select outputs defined by this project.")
    source_facts = _document(_read(root, source["path"])[1]) if rules else {}
    records: Record = {}
    defects = []
    for name in dict.fromkeys([*required, *rules, *parts]):
        part = parts.get(_key(name), {})
        if not isinstance(part, dict):
            raise ValueError("Select a component file and author.")
        worker = _role(state, part.get("author", author))
        try:
            pin, text = _read(root, part.get("path", ""))
            if name in required and Path(pin["path"]).suffix.lower() not in required[name]:
                raise ValueError("Select the required component format.")
            if any(other["path"] == pin["path"] for other in records.values()):
                raise ValueError("Select a distinct file for this component.")
            records[name] = {**pin, "author": worker}
            for field in ("duration_seconds", "cut_seconds", "capacity_l"):
                if field in part and type(part[field]) in (float, int) and 0 < part[field] < 1e15:
                    records[name][field] = part[field]
            if rules:
                from alveo.domain.output_rules import verify

                actual = _document(text) if rules[name]["format"] == "facts" else {}
                verify(rules[name], pin["path"], text, source_facts, actual)
            _check(domain, name, records[name], text, source)
        except ValueError as exc:
            defects.append({"component": name, "author": worker, "reason": str(exc)})
    return {
        "version": len(versions) + 1,
        "assignments": {
            role: _employee(state, role)
            for role in [author, *(part["author"] for part in records.values())]
        },
        "author": author,
        "source": key,
        "revision": source["revision"],
        "components": records,
        "defects": defects,
        "status": "returned" if defects else "pending",
    }


def _recheck(domain: str, item: Record) -> list[str]:
    dependencies = {
        "marketplace": {"copy", "attributes", "cover"},
        "video": {"preview", "captions", "title", "soundtrack"},
        "travel": {"quote", "page", "post", "prices"},
    }
    components = item["components"]
    return sorted(components.keys() & dependencies.get(domain, components.keys()))


def _inspect(root: Path, state: Record, item: Record) -> Record:
    result = deepcopy(item)
    source = state["sources"][item["source"]]
    try:
        if any(_employee(state, role) != person for role, person in item["assignments"].items()):
            raise ValueError("Assignment changed.")
        if (
            source["revision"] != item["revision"]
            or _source(root, "custom" if state.get("outputs") else state["domain"], source["path"])
            != source
        ):
            raise ValueError("Source changed.")
    except ValueError:
        result["status"] = "stale"
        result["recheck"] = _recheck("custom" if state.get("outputs") else state["domain"], item)
        return result
    for name, part in result["components"].items():
        try:
            pin, text = _read(root, part["path"])
            if pin["sha256"] != part["sha256"]:
                raise ValueError("Component changed.")
            if item["status"] != "returned" and not state.get("outputs"):
                _check(state["domain"], name, part, text, source)
            if text:
                try:
                    validate_task_text(text[:512])
                except ValueError:
                    part["preview_withheld"] = True
                else:
                    part["preview"] = text[:512]
        except ValueError:
            result["status"] = "stale"
            result.setdefault("recheck", []).append(name)
    return result


def operate(root: Path, state: Record, request: Record) -> Record:
    """Apply one local operation after caller authorization. Inspection is read-only."""
    action = request.get("action")
    key = _key(request.get("id"))
    work = state["deliverables"]
    if action == "source":
        source = _source(
            root, "custom" if state.get("outputs") else state["domain"], request.get("path", "")
        )
        old = state["sources"].get(key)
        if old and source != old:
            if request.get("previous") != old["revision"]:
                raise ValueError("Resolve the conflicting source against its previous revision.")
            for history in work.values():
                current = history[-1]
                if current["source"] == key and current["status"] != "returned":
                    current["status"] = "stale"
                    current["recheck"] = _recheck(
                        "custom" if state.get("outputs") else state["domain"], current
                    )
        state["sources"][key] = source
        return deepcopy(source)
    versions = work.get(key, [])
    if action == "submit":
        item = _submit(root, state, request, versions)
        work.setdefault(key, []).append(item)
        return deepcopy(item)
    version = request.get("version", len(versions) if action == "inspect" else None)
    if type(version) is not int or not 1 <= version <= len(versions):
        raise ValueError("Select an existing deliverable version.")
    item = versions[version - 1]
    if action == "inspect":
        return _inspect(root, state, item)
    if action != "review" or version != len(versions) or item["status"] != "pending":
        raise ValueError("Review the current pending version.")
    reviewer = _role(state, request.get("reviewer"))
    employee = _employee(state, reviewer)
    if reviewer in item["assignments"] or employee in item["assignments"].values():
        raise ValueError("Choose an independent reviewer.")
    decision = request.get("decision")
    comment = request.get("comment", "")
    if decision not in ("return", "accept") or not isinstance(comment, str) or len(comment) > 2048:
        raise ValueError("Provide a review decision and a short comment.")
    if comment:
        validate_task_text(comment)
    inspected = _inspect(root, state, item)
    if inspected["status"] == "stale":
        item["recheck"] = inspected["recheck"]
        item["status"] = "stale"
        return deepcopy(item)
    if decision == "return":
        name = _key(request.get("component"))
        if name not in item["components"] or not comment.strip():
            raise ValueError("Identify the component and the needed correction.")
        item["defects"].append(
            {"component": name, "author": item["components"][name]["author"], "reason": comment}
        )
    item["assignments"][reviewer] = employee
    item.update(
        status="accepted" if decision == "accept" else "returned",
        reviewer=reviewer,
        comment=comment,
    )
    return deepcopy(item)
