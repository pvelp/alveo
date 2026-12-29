"""Pure local adapters for exercising service decisions. No transport authority."""

from pathlib import Path
from typing import Any

type Record = dict[str, Any]


class Fixture:
    """Record a supplied test outcome, without contacting any provider."""

    def outcome(self, request: Record, reference: str, *, reconcile: bool) -> str:
        value = request.get("outcome")
        if value in ("confirmed", "failed"):
            return str(value)
        if reconcile or not isinstance(value, str) or not value:
            raise ValueError("Provide a definitive reconciliation outcome.")
        return "uncertain"


class Receipt(Fixture):
    """Treat all attempts as interrupted until the matching receipt is imported."""

    def outcome(self, request: Record, reference: str, *, reconcile: bool) -> str:
        if not reconcile:
            return "uncertain"
        row = request.get("receipt")
        if not isinstance(row, dict) or row.get("reference") != reference:
            raise ValueError("Supply the receipt for this exact decision.")
        return super().outcome(row, reference, reconcile=True)


LOCAL_ADAPTERS = {"fixture": Fixture(), "receipt": Receipt()}


def envelope(grant: Record) -> Record:
    """Expose the manifest only after the journal has recorded an uncertain outcome."""
    return {
        "schema": "alveo.exchange.v1",
        **{k: grant[k] for k in ("reference", "action", "recipient", "files", "expires")},
    }


def reconcile_file(root: Path, grant: Record, req: Record) -> Record:
    """The owner selects and attests to a receipt. It is not a provider signature."""
    from alveo.domain.deliverables import _document, _read

    path = req["path"]
    if not isinstance(path, str) or not path.endswith(".json"):
        raise ValueError("Choose a local JSON receipt.")
    pin, text = _read(root, path)
    receipt = _document(text)
    if (
        set(receipt) != {"reference", "bytes", "outcome"}
        or receipt["reference"] != grant["reference"]
        or type(receipt["bytes"]) is not int
        or receipt["bytes"] < 0
        or receipt["outcome"] not in ("confirmed", "failed")
    ):
        raise ValueError("Select a final receipt for this handoff.")
    size = sum(item["size"] for item in grant["files"])
    if receipt["bytes"] > size or (receipt["outcome"] == "confirmed" and receipt["bytes"] != size):
        raise ValueError("Incomplete transfer. Reconcile before retrying.")
    grant.update(status=receipt["outcome"], receipt_sha256=pin["sha256"])
    return dict(grant)
