"""Offline startup timing and anonymous paired delivery analysis. No hosted calls."""

import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from statistics import median
from time import perf_counter_ns

from alveo.ui.measurements import TIMES, aggregate, decode_campaign, distribution, paired_records


def change(base, current):
    return 100 * (current - base) / base if base and current is not None else None


def compare(pairs):
    arms = {"direct": [], "balanced": []}
    deltas = {key: [] for key in TIMES}
    matched = 0
    for a, b in paired_records(pairs):
        arms["direct"].append(a)
        arms["balanced"].append(b)
        if a.result == b.result == "accepted":
            matched += 1
            for key, items in deltas.items():
                delta = change(getattr(a, key), getattr(b, key))
                if delta is not None:
                    items.append(delta)
    stats = {k: aggregate(rows) for k, rows in arms.items()}
    return {
        **stats,
        "per_accepted_change_pct": {
            name: change(stats["direct"][key], stats["balanced"][key])
            for name, key in (
                ("elapsed_ms", "ms_per_accepted"),
                ("human_ms", "human_ms_per_accepted"),
            )
        },
        "matched_successes": matched,
        "paired_observed": {k: len(v) for k, v in deltas.items()},
        "median_paired_change_pct": {k: median(v) if v else None for k, v in deltas.items()},
    }


def markdown(report):
    arms = report["direct"], report["balanced"]
    total = arms[0]["attempts"]
    lines = [
        "# Delivery comparison",
        "",
        f"Matched acceptances: {report['matched_successes']}/{total}. "
        "All attempts contribute to time per acceptance. Missing values are shown as —.",
        "",
        "| Outcome | Direct | Balanced |",
        "| --- | ---: | ---: |",
    ]

    def row(label, values):
        lines.append("| " + " | ".join([label, *map(str, values)]) + " |")

    def minutes(ms):
        if ms is None:
            return "—"
        return "<0.0001" if 0 < ms < 6 else f"{ms / 60000:.4f}"

    row("Accepted", (f"{a['accepted']}/{total}" for a in arms))
    for label, key in (("Human", "human_ms_per_accepted"), ("Elapsed", "ms_per_accepted")):
        row(f"{label} minutes per acceptance", (minutes(a[key]) for a in arms))
    row("Accepted per hour", (f"{a['accepted_per_hour']:.2f}" for a in arms))
    for label, key, counter in (
        ("Simple start", "simple_start", "passed"),
        ("First-pass acceptance", "first_pass", "accepted"),
    ):
        row(
            label,
            (
                f"{s[counter]}/{s['observed']}" if s["observed"] else "—"
                for s in (a[key] for a in arms)
            ),
        )
    row("Checks passed", (f"{a['passed']}/{a['checks']}" for a in arms))
    for key in (
        "defects",
        "context_errors",
        "failed",
        "timeouts",
        "abandoned",
        "commands",
        "questions",
        "approvals",
        "corrections",
    ):
        row(key.replace("_", " ").capitalize(), (a[key] for a in arms))

    def pct(value):
        return "—" if value is None else f"{value:+.1f}%"

    def timing(d):
        return f"{d['median']:g} / {d['p90']:g} ({d['observed']})" if d["observed"] else "— (0)"

    delta = report["per_accepted_change_pct"]
    lines.extend(
        [
            "",
            "Change per acceptance including unsuccessful effort "
            f"(human {pct(delta['human_ms'])}, elapsed {pct(delta['elapsed_ms'])}).",
            "",
            "Times in ms show median / p90 (observations) across all attempts. "
            "Paired changes use matched successes with a positive baseline. Positive means slower.",
            "",
            "| Interval | Direct | Balanced | Median paired change (pairs) |",
            "| --- | ---: | ---: | ---: |",
        ]
    )
    for key, label in TIMES.items():
        change_text = pct(report["median_paired_change_pct"][key])
        row(
            label,
            [*(timing(a[key]) for a in arms), f"{change_text} ({report['paired_observed'][key]})"],
        )
    return "\n".join(lines)


def local_trial(base, *, existing=False):
    root = base / "site"
    root.mkdir()
    original = (
        {"index.html": b"<h1>Portfolio</h1>", "brief.md": b"A personal site."} if existing else {}
    )
    for path, content in original.items():
        (root / path).write_bytes(content)

    def preserved():
        return all((root / path).read_bytes() == content for path, content in original.items())

    env = {"PATH": os.defpath, "HOME": str(base), "UV_OFFLINE": "1", "GIT_CONFIG_NOSYSTEM": "1"}

    def invoke(idea, *args):
        process = subprocess.run(
            [sys.executable, "-I", "-m", "alveo", "start", "--chat", *args],
            cwd=root,
            env=env,
            input=json.dumps({"idea": idea}),
            text=True,
            capture_output=True,
            timeout=30,
            check=True,
        )
        return json.loads(process.stdout)

    goal = "Build a portfolio with a technical blog."
    start = perf_counter_ns()
    preview = invoke(goal)
    planned = perf_counter_ns()
    if (
        preview["state"] != "preview"
        or preview["mode"] != "balanced"
        or not preview["next_action"]
        or {p.name for p in root.iterdir()} != set(original)
        or not preserved()
    ):
        raise ValueError("Expected an actionable read-only preview.")
    setup = invoke(goal, "--approve-plan", preview["digest"])
    if (
        setup["state"] != "ready"
        or setup["task_sent"]
        or not (root / ".alveo/project.json").is_file()
    ):
        raise ValueError("Expected confirmed local registration.")
    ready = perf_counter_ns()
    resumed = invoke("Continue")
    finish = perf_counter_ns()
    if (
        resumed["state"] != "resume"
        or resumed["changed"]
        or resumed["task_sent"]
        or not resumed["next_action"]
        or not preserved()
    ):
        raise ValueError("Expected unchanged return.")
    return {
        "preview_ms": (planned - start) / 1e6,
        "setup_ms": (ready - start) / 1e6,
        "resume_ms": (finish - ready) / 1e6,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--local", type=int, choices=range(1, 101), metavar="REPETITIONS")
    modes.add_argument("--local-existing", type=int, choices=range(1, 101), metavar="REPETITIONS")
    modes.add_argument("--compare", action="store_true", help="Read anonymous JSON pairs on stdin.")
    modes.add_argument("--report", action="store_true", help="Render the same pairs as Markdown.")
    args = parser.parse_args()
    if args.compare or args.report:
        try:
            payload = sys.stdin.buffer.read(4_194_305)
            report = compare(decode_campaign(payload))
        except (ValueError, RecursionError):
            parser.error("Check the anonymous input, paired checks and time ranges.")
    else:
        samples = []
        for _ in range(args.local or args.local_existing):
            with tempfile.TemporaryDirectory() as base:
                samples.append(
                    local_trial(Path(base).resolve(), existing=bool(args.local_existing))
                )
        report = {
            "scope": "offline-cli-only",
            "project": "existing" if args.local_existing else "empty",
            "journal": "default",
            "samples": samples,
            "summary": {key: distribution(s[key] for s in samples) for key in samples[0]},
        }
    print(markdown(report) if args.report else json.dumps(report, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
