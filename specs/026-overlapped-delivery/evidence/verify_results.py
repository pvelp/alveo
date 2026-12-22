"""Recompute the live aggregates from the published CSV files using Python 3."""

import csv
import hashlib
from pathlib import Path
from statistics import median

ROOT = Path(__file__).parent


def read(name, count):
    digest = hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
    report = "wave.md" if name == "wave.csv" else "comparison.md"
    assert digest in (ROOT / report).read_text(encoding="utf-8")
    with (ROOT / name).open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    assert len(rows) == count
    return rows


def total(rows, field):
    return sum(int(row[field] or 0) for row in rows)


def delta(current, previous):
    return f"{100 * (current / previous - 1):+.1f}%"


def main():
    if not __debug__:
        raise SystemExit("Run without -O to validate every row.")
    wave = read("wave.csv", 2)
    assert [r["arm"] for r in wave] == ["serial", "concurrent"]
    assert len({r["fixture"] for r in wave}) == 1
    for r in wave:
        assert r["state"] == "patch" and r["unchanged"] == "True"
        assert int(r["combined_tests"]) == 4
        assert all(r[t + "_verdict"] == "approve" for t in ("T001", "T002"))
    print(
        "Concurrent elapsed change",
        delta(float(wave[1]["elapsed_ms"]), float(wave[0]["elapsed_ms"])),
    )
    series = read("delivery.csv", 90)
    arms = ["direct", "025", "026"]
    groups = {a: [r for r in series if r["arm"] == a] for a in arms}
    times = []
    for arm, runs in groups.items():
        assert [int(r["task"]) for r in runs] == list(range(1, 31))
        for r in runs:
            retry = int(r["reassessment"])
            assert int(r["elapsed_ms"]) == total([r], "first_elapsed_ms") + total(
                [r], "recovery_ms"
            )
            assert int(r["elapsed_ms"]) == sum(
                int(r[k]) for k in ("work_wait_ms", "review_wait_ms", "other_ms")
            )
            correct = all(r[k] == "1" for k in ("public", "hidden", "retained"))
            assert int(r["accepted"]) == int(
                correct
                and bool(r["submitted_ms"])
                and (arm == "direct" or r["review"] == "approve")
            )
            assert int(r["first_pass"]) + int(r["recovered"]) == int(r["accepted"])
            assert int(r["recovered"]) == int(r["accepted"]) * retry
            if retry:
                assert (
                    arm == "026"
                    and r["recall"] == "1"
                    and r["first_gap"] == "insufficient-coverage"
                )
                assert int(r["turns"]) == 3 and r["first_review"] == "failed"
        elapsed = total(runs, "elapsed_ms")
        times.append(elapsed)
        print(
            arm,
            "goals",
            total(runs, "accepted"),
            "first pass",
            total(runs, "first_pass"),
            "recovered",
            total(runs, "recovered"),
            "elapsed seconds",
            elapsed / 1000,
            "median seconds",
            median(int(r["elapsed_ms"]) for r in runs) / 1000,
        )
    print(
        "026 elapsed change against direct",
        delta(times[2], times[0]),
        "against 025",
        delta(times[2], times[1]),
    )
    parcels = read("multifile.csv", 3)
    assert [r["arm"] for r in parcels] == arms and len({r["fixture"] for r in parcels}) == 1
    for r in parcels:
        assert r["unchanged"] == "True"
        if r["passes_gate"] == "True":
            assert r["public"] == r["hidden"] == "passed" and (
                r["public_tests"],
                r["hidden_tests"],
            ) == ("12", "6")
            assert r["arm"] == "direct" or r["T001_review"] == r["T002_review"] == "approve"
        print(
            r["arm"],
            "parcel passed",
            r["passes_gate"],
            "elapsed seconds",
            round(float(r["elapsed_ms"]) / 1000, 6),
        )
    calls = (
        total(series, "turns")
        + total(parcels, "author_turns")
        + total(parcels, "review_turns")
        + total(wave, "work_turns")
    )
    # Rail startup uses two greetings per Balanced arm and none for direct.
    rail_setup = [r for r in series if r["setup_ms"] and r["arm"] != "direct"]
    assert len(rail_setup) == 2
    greetings = len(rail_setup) * 2 + total(parcels, "setup_turns") + total(wave, "setup_turns")
    assert calls <= 178 and greetings <= 20
    print("Work turns", calls, "greetings", greetings)


if __name__ == "__main__":
    main()
