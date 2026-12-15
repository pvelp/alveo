"""Validate owner-selected Playwright steps before assignment and again before execution."""

import json
import re
from collections.abc import Iterable

from ._wire import _unique_keys

_PATH = re.compile(
    r"/(?:[A-Za-z0-9_.~-]+/)*[A-Za-z0-9_.~-]*(?:\?[A-Za-z0-9_~.&=+-]+)?(?:#[A-Za-z0-9_.~-]+)?"
)
_NAME = r"[A-Za-z_][A-Za-z0-9_-]*"
_ATTRIBUTE = rf"""\[{_NAME}(?:=(?:{_NAME}|"[A-Za-z0-9_ .-]+"|'[A-Za-z0-9_ .-]+'))?\]"""
_MODIFIER = rf"(?:[.#]{_NAME}|{_ATTRIBUTE})"
_COMPOUND = rf"(?:{_NAME}|{_MODIFIER}){_MODIFIER}*"
_SELECTOR = re.compile(rf"{_COMPOUND}(?:(?: +| *> *){_COMPOUND})*")
_KEY = re.compile(
    r"[A-Za-z0-9]|Enter|Tab|Escape|Space|Backspace|Delete|Arrow(?:Up|Down|Left|Right)|"
    r"Home|End|PageUp|PageDown"
)
_ACTIONS = {"goto", "url", "visible", "click", "scroll", "text", "fill", "press"}


def paths(names: Iterable[str]) -> list[str]:
    selected = [name for name in names if name.endswith(".pw.json")]
    if not 1 <= len(selected) <= 4:
        raise ValueError("Select one to four read-only .pw.json browser scenarios as context.")
    return selected


def _action(step: object) -> str:
    if not isinstance(step, dict) or len(step.keys() & _ACTIONS) != 1:
        raise ValueError
    action: str = (step.keys() & _ACTIONS).pop()
    expected = {action, "value"} if action in {"text", "fill", "press"} else {action}
    if step.keys() != expected or any(
        not isinstance(value, str)
        or not value.isprintable()
        or not value.strip()
        or len(value) > 512
        for value in step.values()
    ):
        raise ValueError
    target = step[action]
    if action in {"goto", "url"}:
        if (
            len(target) > 256
            or not _PATH.fullmatch(target)
            or set(target.split("?")[0].split("#")[0].split("/")) & {".", ".."}
        ):
            raise ValueError
    elif len(target) > 200 or not _SELECTOR.fullmatch(target):
        raise ValueError
    if action == "press" and not _KEY.fullmatch(step["value"]):
        raise ValueError
    return action


def parse(files: dict[str, str]) -> dict[str, list[dict[str, str]]]:
    """Keep the original file identities and step order. Never accept executable checks."""
    result = {}
    for name in paths(files):
        try:
            raw = files[name]
            if not isinstance(raw, str) or len(raw.encode()) > 24_000:
                raise ValueError
            steps = json.loads(raw, object_pairs_hook=_unique_keys)
            if not isinstance(steps, list) or not 2 <= len(steps) <= 20:
                raise ValueError
            actions = [_action(step) for step in steps]
            if actions[0] != "goto" or not {"visible", "text", "url"}.intersection(actions):
                raise ValueError
            result[name] = steps
        except (ValueError, RecursionError):
            raise ValueError(
                "Check browser scenario steps, local navigation and assertions."
            ) from None
    return result
