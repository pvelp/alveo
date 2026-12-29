"""Print a synthetic v1 export. Run with --dataset data-… --channel website.

The application assigns opaque IDs once and reuses them on retries. This
one-shot fixture uses a fixed seed. Repeat with the same --end YYYY-MM-DD
for an exact replay. A live cumulative feed must keep its original start.
"""

import argparse
import hashlib
import json
import re
from datetime import UTC, date, datetime, timedelta

CHANNELS = (
    "direct",
    "website",
    "email",
    "social",
    "search",
    "ads",
    "referral",
    "marketplace",
    "other",
)

# Times are relative to the selected cutoff. A draft is not a confirmed sale.
ENQUIRIES = (
    ("42fb8d8100a7fe46", 6, "10:00"),
    ("f7c0dec4d4a0f1ee", 5, "08:30"),
    ("b5dbb71ce224e6dd", 4, "11:00"),
)
BOOKINGS = (
    ("8b6b232a6858154f", 6, "12:00", "42fb8d8100a7fe46", "confirmed"),
    ("8b6b232a6858154f", 6, "12:00", "42fb8d8100a7fe46", "confirmed"),
    ("7d9036bc35699a49", 4, "09:00", "f7c0dec4d4a0f1ee", "confirmed"),
    ("538b576b25bb8222", 3, "13:00", "b5dbb71ce224e6dd", "draft"),
)
SETTLED_EUR_CENTS = (
    ("391d4d1063cabbbb", 5, "08:00", 10_000),
    ("661b1284d722a2e3", 4, "10:00", -2_000),
)


def snapshot(dataset: str, channel: str, end: date) -> dict[str, object]:
    def at(days: int, clock: str) -> str:
        return f"{end - timedelta(days=days)}T{clock}:00Z"

    # A real producer persists its own random source ID per destination.
    seed = f"b6184777fa0f593d:{dataset}:{channel}"
    source = "src-" + hashlib.sha256(seed.encode()).hexdigest()[:16]
    events: list[dict[str, object]] = []
    for key, days, clock in ENQUIRIES:
        events.append(dict(id="ev-" + key, time=at(days, clock), channel=channel, kind="lead"))
    for key, days, clock, enquiry, status in BOOKINGS:
        if status == "confirmed":
            events.append(
                dict(
                    id="ev-" + key,
                    time=at(days, clock),
                    channel=channel,
                    kind="sale",
                    lead="ev-" + enquiry,
                )
            )
    for key, days, clock, cents in SETTLED_EUR_CENTS:
        events.append(
            dict(
                id="ev-" + key,
                time=at(days, clock),
                channel=channel,
                kind="receipt" if cents > 0 else "refund",
                minor=abs(cents),
                currency="EUR",
            )
        )
    return dict(
        version=1,
        source=source,
        dataset=dataset,
        start=(end - timedelta(days=30)).isoformat(),
        end=end.isoformat(),
        as_of=at(0, "00:00"),
        completeness={"funnel": "complete", "cash": {"EUR": "complete"}},
        events=events,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", required=True)
    parser.add_argument("--channel", choices=CHANNELS, required=True)
    today = datetime.now(UTC).date()
    parser.add_argument("--end", type=date.fromisoformat, default=today, help="Exclusive UTC date")
    args = parser.parse_args()
    if not re.fullmatch("data-[0-9a-f]{24}", args.dataset):
        parser.error("Use the dataset identifier from Company.")
    if not date.min + timedelta(days=30) <= args.end <= today:
        parser.error("Choose a cutoff through today with 30 preceding days.")
    print(json.dumps(snapshot(args.dataset, args.channel, args.end), indent=2))
