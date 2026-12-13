"""A provider proposal is untrusted review material, never an acceptance decision."""

import json
from hashlib import sha256
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from alveo.domain.runtime import StreamError
from alveo.security.secrets import validate_task_text

from ._wire import _finite_float, _invalid_constant, _unique_keys

CODE_LIMIT = 24_000
# Allow JSON escaping in a vendor envelope while bounding the decoded answer separately.
CODE_WIRE_LIMIT = 128 * 1024


class Proposal(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True, hide_input_in_errors=True)
    status: Literal["proposed", "blocked"]
    summary: str = Field(repr=False)

    @property
    def artifact_id(self) -> str:
        return "sha256:" + sha256(self.model_dump_json().encode()).hexdigest()


RESULT_SCHEMA = json.dumps(Proposal.model_json_schema(), sort_keys=True, separators=(",", ":"))


def decode_object(text: str) -> dict[str, object]:
    try:
        value = json.loads(
            text,
            object_pairs_hook=_unique_keys,
            parse_constant=_invalid_constant,
            parse_float=_finite_float,
        )
        if isinstance(value, dict):
            return value
    except (ValueError, RecursionError):
        pass
    raise StreamError("Expected one unambiguous JSON object.")


def validate_code_answer(text: object, *, token: str | None = None) -> None:
    """Only check framing here. The exchange owner screens and validates the contents."""
    try:
        if isinstance(text, str) and len(text.encode()) <= CODE_LIMIT:
            # Inspect decoded strings too, including escaped credentials and lone surrogates.
            decoded = json.dumps(decode_object(text), ensure_ascii=False)
            decoded.encode()
            if token is None or token not in decoded:
                return
    except (ValueError, RecursionError):
        pass
    raise StreamError("No valid code answer was returned.")


def proposal(value: object, *, code_reply: bool = False) -> Proposal:
    try:
        parsed = Proposal.model_validate(value)
        if code_reply:
            if parsed.status == "proposed":
                validate_code_answer(parsed.summary)
            elif len(parsed.summary.encode()) > CODE_LIMIT:
                raise ValueError
            return parsed
        if len(parsed.summary.encode()) <= 8192:
            validate_task_text(parsed.summary)
            return parsed
    except (ValueError, RecursionError):
        pass
    raise StreamError("No valid structured proposal was returned.")
