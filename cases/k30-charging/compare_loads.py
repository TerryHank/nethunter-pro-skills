"""Aggregate consecutive, complete load trials without identifiers or times."""

import json
import sys
from itertools import groupby, pairwise
from pathlib import Path

from analyze import route, stats


def summarize_trial(rows):
    if not rows or any(
        route(row) != "qc2-verified"
        or row["pump"]
        or row["health"] != "Good"
        or row["cp_health"] != "Good"
        for row in rows
    ):
        raise ValueError("Not a continuous fixed QC2 test on the main charger")
    if any(not 0 < b["time"] - a["time"] < 2.5 for a, b in pairwise(rows)):
        raise ValueError("Sampling gap")
    sections = []
    for workers, samples in groupby(rows, key=lambda row: row["load_workers"]):
        group = list(samples)
        if [x["phase_second"] for x in group] != list(range(len(group))) or len(
            group
        ) <= 2:
            raise ValueError("Invalid phase")
        kept = group[2:]
        sections.append(
            {
                "workers": workers,
                "seconds_requested": len(group),
                "icl_ma": sorted({row["input_limit_ma"] for row in kept}),
                "fcc_ma": sorted({row["charge_limit_ma"] for row in kept}),
                "measurements": stats(kept),
            }
        )
    if [(s["workers"], s["seconds_requested"]) for s in sections] not in (
        [(0, 16), (1, 14), (2, 16), (4, 20), (0, 22)],
        [(0, 15), (4, 12), (6, 18), (8, 20), (0, 24)],
    ):
        raise ValueError("Incomplete or unknown trial sequence")
    return {"all": stats(rows), "stages_after_two_samples": sections}


if __name__ == "__main__":
    reports = {}
    for arg in sys.argv[1:]:
        path = Path(arg)
        if path.stem not in ("baseline", "adaptive", "extended"):
            raise ValueError("Supply baseline.jsonl, adaptive.jsonl or extended.jsonl")
        reports[path.stem] = summarize_trial(
            [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
        )
    if not reports:
        raise SystemExit("Specify at least one load log")
    print(json.dumps(reports, indent=2))
