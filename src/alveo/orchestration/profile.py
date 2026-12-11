"""Inspect pinned AI-DLC methodology and ALVEO extensions."""

import json
from importlib.resources import files

PHASE_ORDER = (
    "initialization",
    "ideation",
    "inception",
    "construction",
    "operation",
    "evolution",
)


def read_upstream_catalog() -> str:
    return files("alveo").joinpath("catalog", "aidlc.json").read_text(encoding="utf-8")


def software_lifecycle() -> dict[str, object]:
    return {
        "id": "ai-dlc",
        "revision": 1,
        "default_for": "software",
        "phase_order": PHASE_ORDER,
        "upstream": json.loads(read_upstream_catalog()),
        "extensions": {
            "evolution": {
                "source": "alveo",
                "description": "Review experience and evaluate Skills and Powers.",
            },
        },
        "execution": {
            "available": False,
            "reason": "The profile is available for inspection. No executor is qualified.",
        },
    }
