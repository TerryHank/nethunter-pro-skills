"""Read K30 JSONL locally. Export measurements without timestamps or hardware IDs."""

import json
import statistics
import sys
from pathlib import Path


def route(row):
    if row.get("missing"):
        return "missing"
    if not row["online"]:
        return "offline"
    if row["role"] == "usb_power_delivery" and row["pd"] == 2:
        return "pd-pps"
    if row["role"] == "usb_power_delivery":
        return "pd-fixed"
    if row["xm"] in ("qc3", "qc3-18", "qc3-27", "qc3p-18", "qc3p-27"):
        return "qc3-family"
    if row["xm"] == "qc2" and row["requested_mv"] == 9000:
        voltages = row["usb_v"], row["usb_v2"]
        if (
            min(voltages) >= 8.3
            and max(voltages) <= 9.5
            and abs(voltages[0] - voltages[1]) < 0.3
        ):
            return "qc2-verified"
        return "qc2-unconfirmed"
    return "other"


def stats(rows):
    if not rows:
        return None
    start, end = rows[0], rows[-1]

    def avg(key):
        return round(statistics.mean(row[key] for row in rows), 3)

    out = {
        "samples": len(rows),
        "duration_s": round(end["time"] - start["time"], 2),
        "desktop_pct": [start["desktop"], end["desktop"]],
        "vbatt_mv": [
            min(row["cell_mv"] for row in rows),
            max(row["cell_mv"] for row in rows),
        ],
        "max_c": max(row["temp_c"] for row in rows),
        "vbus_v": [
            min(row["usb_v"] for row in rows),
            max(row["usb_v"] for row in rows),
        ],
        "max_adc_gap_v": round(
            max(abs(row["usb_v"] - row["usb_v2"]) for row in rows), 4
        ),
        "avg_cell_ma": avg("cell_ma"),
        "avg_net_w": avg("net_w"),
        "counter_delta_mah": round(
            (end["counter_uah"] - start["counter_uah"]) / 1000, 3
        ),
        "all_good": all(row["health"] == "Good" for row in rows),
        "screen_off_fraction": avg("screen_off"),
    }
    # MT6360 IBUS alone does not measure the parallel direct-charge path.
    if not any(row["pump"] for row in rows):
        out.update(
            avg_input_w=avg("input_w"), peak_w=max(row["input_w"] for row in rows)
        )
    return out


def summarize(rows):
    runs = []
    current = []
    labels = set()
    for row in rows:
        kind = route(row)
        labels.add(kind)
        if (
            kind != "qc2-verified"
            or row.get("pump")
            or (current and not 0 < row["time"] - current[-1]["time"] < 2.5)
        ):
            if current:
                runs.append(current)
            current = []
        if kind == "qc2-verified" and not row["pump"]:
            current.append(row)
    if current:
        runs.append(current)
    high = max(runs, key=lambda part: part[-1]["time"] - part[0]["time"], default=[])
    levels = []
    for row in high:
        pair = row["input_limit_ma"], row["charge_limit_ma"]
        if not levels or pair != tuple(levels[-1][1:3]):
            levels.append(
                [round(row["time"] - high[0]["time"], 1), *pair, row["cell_mv"]]
            )
    return {
        "routes": sorted(labels),
        "qc2_9v_intervals": len(runs),
        "longest_qc2": stats(high),
        "levels_s_input_ma_charge_ma_cell_mv": levels,
        "pump_observed": any(row.get("pump") for row in rows),
        "direct_protocol_observed": bool({"pd-pps", "qc3-family"} & labels),
        "missing": sum(bool(row.get("missing")) for row in rows),
    }


if __name__ == "__main__":
    print(
        json.dumps(
            summarize(
                [
                    json.loads(line)
                    for line in Path(sys.argv[1])
                    .read_text(encoding="utf8")
                    .splitlines()
                ]
            ),
            indent=2,
        )
    )
