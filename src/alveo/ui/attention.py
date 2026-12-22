"""Optional operator observations. All offsets are relative to the same attempt."""

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

COUNTERS = ("commands", "questions", "approvals", "corrections")


class Event(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, hide_input_in_errors=True)
    kind: Literal["command", "question", "approval", "correction", "work", "wait"]
    start_ms: int = Field(ge=0)
    end_ms: int = Field(gt=0)


class Attention(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, hide_input_in_errors=True)
    setup_ms: int = Field(ge=0)
    events: list[Event]

    def counters(self) -> dict[str, int]:
        values = dict.fromkeys(COUNTERS, 0)
        values["human_ms"] = 0
        previous = 0
        for event in self.events:
            if not previous <= event.start_ms < event.end_ms:
                raise ValueError("Check interval order and duration.")
            previous = event.end_ms
            if event.kind == "wait":
                continue
            if event.start_ms < self.setup_ms < event.end_ms:
                raise ValueError("Separate activity during setup and delivery.")
            values["human_ms"] += event.end_ms - event.start_ms
            if event.kind != "work":
                values[event.kind + "s"] += 1
        return values

    def summary(self, elapsed: int) -> dict[str, int]:
        if self.setup_ms > elapsed or (self.events and self.events[-1].end_ms > elapsed):
            raise ValueError("Observation outside attempt.")
        counts = dict(
            setup_ms=self.setup_ms,
            setup_active_ms=0,
            delivery_active_ms=0,
            wait_ms=0,
            setup_interventions=0,
            interventions=0,
        )
        for event in self.events:
            duration = event.end_ms - event.start_ms
            if event.kind == "wait":
                counts["wait_ms"] += duration
            else:
                setup = event.end_ms <= self.setup_ms
                counts["setup_active_ms" if setup else "delivery_active_ms"] += duration
                if event.kind != "work":
                    counts["setup_interventions" if setup else "interventions"] += 1
        return counts


def normalize(data: Any) -> tuple[Any, Attention | None]:
    if not isinstance(data, dict) or "attention" not in data:
        return data, None
    row = data.copy()
    trace = Attention.model_validate(row.pop("attention"))
    for name, value in trace.counters().items():
        if row.setdefault(name, value) != value:
            raise ValueError("Activity and manual counters disagree.")
    return row, trace
