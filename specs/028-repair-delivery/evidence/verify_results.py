"""Recompute the live aggregates from the published CSV files using Python 3."""

import csv
import hashlib
from pathlib import Path
from statistics import median

ROOT = Path(__file__).parent


def read(name, count):
    digest = hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
    report = (
        "comparison.md"
        if name in {"wave.csv", "delivery.csv", "multifile.csv", "interrupted.csv"}
        else name.replace(".csv", ".md")
    )
    assert digest in (ROOT / report).read_text(encoding="utf-8")
    with (ROOT / name).open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    assert count is None or len(rows) == count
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
    assert wave[0]["patch_sha256"] and wave[0]["patch_sha256"] == wave[1]["patch_sha256"]
    assert total(wave, "setup_turns") == total(wave, "work_turns") == 8
    for r in wave:
        assert r["state"] == "patch" and r["unchanged"] == "True"
        assert int(r["combined_tests"]) == 4
        assert all(r[t + "_verdict"] == "approve" for t in ("T001", "T002"))
    print(
        "Concurrent elapsed change",
        delta(float(wave[1]["elapsed_ms"]), float(wave[0]["elapsed_ms"])),
        "including setup",
        delta(float(wave[1]["total_ms"]), float(wave[0]["total_ms"])),
    )
    series = read("delivery.csv", 90)
    arms = ["direct", "027", "028"]
    groups = {a: [r for r in series if r["arm"] == a] for a in arms}
    times = []
    for arm, runs in groups.items():
        assert [int(r["task"]) for r in runs] == list(range(1, 31))
        assert total(runs, "turns") <= (30 if arm == "direct" else 70)
        assert total(runs, "recall") == 10
        assert all(
            (r["line"], r["round"], r["recall"]) == (d["line"], d["round"], d["recall"])
            for r, d in zip(runs, groups["direct"], strict=True)
        )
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
                    arm in {"027", "028"}
                    and r["recall"] == "1"
                    and r["first_gap"] == "insufficient-coverage"
                )
                assert int(r["turns"]) == 3 and r["first_review"] == "failed"
            if arm == "028" and retry:
                assert r["condition"] == "zero-floor"
        elapsed = total(runs, "elapsed_ms")
        times.append(elapsed)
        print(
            arm,
            "goals",
            total(runs, "accepted"),
            "correct proposals",
            sum(all(r[k] == "1" for k in ("public", "hidden", "retained")) for r in runs),
            "delayed goals delivered",
            total([r for r in runs if r["recall"] == "1"], "accepted"),
            "first pass",
            total(runs, "first_pass"),
            "reassessments",
            total(runs, "reassessment"),
            "recovered",
            total(runs, "recovered"),
            "elapsed seconds",
            elapsed / 1000,
            "median seconds",
            median(int(r["elapsed_ms"]) for r in runs) / 1000,
            "including setup",
            (elapsed + total(runs, "setup_ms")) / 1000,
        )
    print(
        "028 elapsed change against direct",
        delta(times[2], times[0]),
        "against 027",
        delta(times[2], times[1]),
    )
    affected = {r["task"] for r in series if int(r["errors"])}
    assert affected == {"20"} and total(series, "errors") == 1
    for arm, runs in groups.items():
        matched = [r for r in runs if r["task"] not in affected]
        print(
            arm,
            "matched goals without the incident",
            len(matched),
            "seconds",
            total(matched, "elapsed_ms") / 1000,
        )
    parcels = read("multifile.csv", 3)
    assert [r["arm"] for r in parcels] == arms and len({r["fixture"] for r in parcels}) == 1
    for r in parcels:
        assert r["unchanged"] == "True"
        if r["code_correct"] == "True":
            assert r["public"] == r["hidden"] == "passed" and (
                r["public_tests"],
                r["hidden_tests"],
            ) == ("12", "6")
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
    controls = read("controls.csv", 24)
    assert all(r["work_turns"] == "1" for r in controls)
    for arm in arms[1:]:
        cases = [c for c in controls if c["arm"] == arm]
        assert [int(r["case"]) for r in cases] == list(range(1, 13))
        seed = [c for c in cases if c["group"] == "seeded"]
        valid = [c for c in cases if c["group"] == "clean"]
        assert len(seed) == len(valid) == 6
        print(
            arm,
            "detected",
            sum(c["result"] == "detected" for c in seed),
            "correct proposals approved",
            sum(c["result"] in ("advice", "approve") for c in valid),
        )
    product = read("product.csv", None)
    assert all(r["arm"] in arms and r["round"] in {"1", "2", "3"} for r in product)
    product_calls = 0
    for arm in arms:
        runs = [r for r in product if r["arm"] == arm]
        times = []
        setups = []
        for round_no in range(1, 4):
            group = [r for r in runs if int(r["round"]) == round_no]
            assert 1 <= len(group) <= 3
            last = ""
            for step, r in enumerate(group, 1):
                assert int(r["stage"]) == step and r["prior"] == last
                correct = all(
                    r[k] == "passed" and int(r[k + "_tests"]) == 4 * step
                    for k in ("public", "hidden")
                )
                assert (r["correct"] == "True") == correct
                passed = (
                    correct
                    and r["state"] == "patch"
                    and (arm == "direct" or r["review"] == "approve")
                )
                assert (r["passed"] == "True") == passed
                if step < len(group):
                    assert passed and r["output"]
                if r["initial_output"]:
                    assert r["initial_mixed"] in {"passed", "failed"}
                assert r["retries"] in ("0", "1")
                if arm == "028" and step == 1:
                    assert (
                        r["suite"]
                        == "551d07777c5ff903549f2a6dddba17f230dcc514e1d0da3312445682d5f41d71"
                    )
                else:
                    assert not r["suite"]
                if r["retries"] == "1":
                    assert arm != "direct" and r["initial_output"]
                    if r["rejected_by"] == "review":
                        assert (
                            r["first_review"] == "request_changes" and r["first_public"] == "passed"
                        )
                    else:
                        assert r["rejected_by"] == "test" and r["first_public"] == "failed"
                    if passed:
                        assert r["initial_output"] != r["output"]
                if (
                    arm == "028"
                    and step == 1
                    and r["rejected_by"] == "review"
                    and r["retries"] == "1"
                ):
                    assert r["reproduction"] == "verified"
                else:
                    assert not r["reproduction"]
                last = r["output"]
            times.append(sum(float(r["elapsed_ms"]) for r in group) / 1000)
            setups.append(sum(float(r["setup_ms"]) for r in group) / 1000)
            turns = sum(
                total(group, k + "_turns") for k in ("author", "review", "repair", "recheck")
            )
            assert total(group, "setup_turns") == (0 if arm == "direct" else 2)
            assert total(group, "author_turns") == len(group)
            assert total(group, "repair_turns") == total(group, "retries")
            assert turns <= (3 if arm == "direct" else 12)
            product_calls += turns
        print(
            arm,
            "delivered",
            sum(r["passed"] == "True" for r in runs),
            "of 9, blocked",
            9 - len(runs),
            "repairs",
            total(runs, "retries"),
            "median seconds to completion or stop",
            round(median(times), 4),
            "median setup",
            round(median(setups), 3),
            "median including setup",
            round(median(t + s for t, s in zip(times, setups, strict=True)), 3),
            "mixed passes before and after repair",
            sum(r["initial_mixed"] == "passed" for r in runs),
            sum(r["mixed"] == "passed" for r in runs),
            "verified reproductions",
            sum(r["reproduction"] == "verified" for r in runs),
        )
    parcel_calls = total(parcels, "author_turns") + total(parcels, "review_turns")
    assert product_calls <= 81 and total(product, "setup_turns") == 12
    assert parcel_calls <= 10 and total(parcels, "setup_turns") <= 8
    calls = total(controls, "work_turns") + product_calls + parcel_calls
    calls += total(series, "turns") + total(wave, "work_turns")
    # Rail startup uses two greetings per Balanced arm and none for direct.
    rail_setup = [r for r in series if r["setup_ms"] and r["arm"] != "direct"]
    assert len(rail_setup) == 2
    greetings = len(rail_setup) * 2 + total(parcels, "setup_turns") + total(wave, "setup_turns")
    greetings += total(product, "setup_turns")
    assert calls <= 293 and greetings == 32
    interrupted = read("interrupted.csv", 6)
    assert [int(r["goal"]) for r in interrupted] == list(range(1, 7))
    assert [r["state"] for r in interrupted] == ["delivered"] * 5 + ["interrupted"]
    assert not interrupted[-1]["elapsed_ms"]
    assert total(interrupted, "elapsed_ms") == 45044
    assert total(interrupted, "turns") == 12 and total(interrupted, "greetings") == 2
    print("Matched work turns", calls, "greetings", greetings)
    calls += total(interrupted, "turns")
    greetings += total(interrupted, "greetings")
    assert calls <= 305 and greetings == 34
    print("Including interruption", calls, "greetings", greetings)


if __name__ == "__main__":
    main()
