"""Owner-local, per-assignment input estimates and separately attributed observations."""

import hashlib
import json
from pathlib import Path
from typing import Annotated

from pydantic import Field

from alveo.config.loader import _read_manifest, decode_document
from alveo.config.models import ConfigModel, RuntimeId
from alveo.context.resolver import ContextBundle, ContextRequest, ContextResolver, Digest, _select
from alveo.domain.roles import SchemaV1
from alveo.knowledge.journal import _digest

type Count = Annotated[int, Field(ge=0, le=2**53 - 1)]


class SupplierReport(ConfigModel):
    schema_version: SchemaV1
    context_sha256: Digest
    adapter: RuntimeId
    input_tokens: Count | None = None
    output_tokens: Count | None = None
    cached_input_tokens: Count | None = None
    cache_write_input_tokens: Count | None = None
    reasoning_output_tokens: Count | None = None
    cost_usd_micros: Count | None = None
    credits_micros: Count | None = None


def metrics(bundle: ContextBundle, report: SupplierReport | None = None) -> dict[str, object]:
    """Summarize only the freshly authorized context. Never infer usage from an estimate."""
    if bundle.status != "ready":
        raise ValueError("A held context has no usable measurements.")
    if report is not None and (
        report.context_sha256 != bundle.digest or report.adapter != bundle.scope.runtime
    ):
        raise ValueError("The usage report belongs to another assignment or context.")
    observed = report or SupplierReport(
        schema_version=1, context_sha256=bundle.digest, adapter=bundle.scope.runtime
    )
    selected = sorted({key for part in bundle.selected for key in part.source_ids})
    return {
        "schema_version": 1,
        "scope": bundle.scope.model_dump(mode="json"),
        "preset": bundle.preset,
        "context_sha256": bundle.digest,
        "estimate": {
            "method": bundle.estimator,
            "initial_tokens": bundle.estimated_tokens,
            "budget": bundle.budget,
        },
        "observed": {
            **observed.model_dump(mode="json", exclude={"schema_version", "context_sha256"}),
            "attribution": "owner-supplied" if report else "unknown",
        },
        "selected": selected,
        "skipped": bundle.omitted,
        "facts": bundle.facts,
        "fragments": [p.model_dump(mode="json", exclude={"text"}) for p in bundle.selected],
        "duplicates": bundle.duplicates,
        "assembly_ns": bundle.assembly_ns,
        "cache_hits": bundle.cache_hits,
        "search": bundle.search,
    }


def owner_context(
    request_file: Path,
    store: Path,
    *,
    reviewed: str | None = None,
    report: Path | None = None,
    include_text: bool = False,
    source: str | None = None,
) -> dict[str, object]:
    document = decode_document(_read_manifest(request_file), as_json=True)
    request = ContextRequest.model_validate_json(json.dumps(document))
    selection = _select(store, request)
    scope = selection.scope
    if any(s.classification != "internal" for s in request.sources):
        raise ValueError("This local view only accepts internal sources.")
    if source is not None and (include_text or report):
        raise ValueError("Select either a source or a context report.")
    approval = _digest(
        ["context-owner-v1", scope.model_dump(mode="json"), request.model_dump(mode="json")]
    )
    if reviewed is None:
        return {
            "status": "preview",
            "digest": approval,
            "scope": scope.model_dump(mode="json"),
            "request": request.model_dump(mode="json"),
        }
    if reviewed != approval:
        raise ValueError("The request or workspace changed. Review the current selection.")
    resolver = ContextResolver(
        store, authorize=lambda current, item: current == scope and item in request.sources
    )
    bundle = resolver.resolve(request)
    if bundle.scope != scope or bundle.status != "ready":
        raise ValueError(f"Context unavailable ({bundle.reason or 'scope-changed'}).")
    result: dict[str, object]
    if source is not None:
        raw = resolver.fetch(request, source)
        if not any(
            s.id == source and s.sha256 == hashlib.sha256(raw).hexdigest() for s in bundle.sources
        ):
            raise ValueError("The selected source is unavailable.")
        result = {
            "source": source,
            "context_sha256": bundle.digest,
            "text": raw.decode("utf-8-sig"),
        }
    else:
        usage = None
        if report:
            raw = _read_manifest(report)
            usage = SupplierReport.model_validate(decode_document(raw, as_json=True))
        result = metrics(bundle, usage)
        if report:
            result["report_sha256"] = hashlib.sha256(raw).hexdigest()
        if include_text:
            result["context"] = bundle.model_dump(mode="json")
    if _select(store, request) != selection:
        raise ValueError("The assignment changed during inspection.")
    return result
