"""Measure power at idle and with a bounded system load. Does not write charger files."""

import json
import os
import signal
import subprocess
import sys
import time
import zlib
from pathlib import Path

from observe import capture

SUPPLY = Path("/sys/class/power_supply")
THERMAL = Path("/run/cezanne-thermal/sample.json")


def worker(seconds):
    os.nice(10)
    block = b"abcdefgh" * 16384
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        zlib.compress(block, 3)


def trial(stages):
    def stop(*_):
        raise InterruptedError

    for sig in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(sig, stop)
    start = time.monotonic()
    group = []
    try:
        for count, seconds in stages:
            stage_start = time.monotonic()
            for _ in range(count):
                group.append(
                    subprocess.Popen(
                        [sys.executable, "-B", __file__, "--worker", str(seconds)]
                    )
                )
            for i in range(seconds):
                time.sleep(max(0, stage_start + i - time.monotonic()))
                row = capture()
                thermal = json.loads(THERMAL.read_text())
                row.update(
                    load_workers=count,
                    elapsed=round(time.monotonic() - start, 3),
                    phase_second=i,
                    board_mc=thermal["virtual_mC"],
                    cp_health=(SUPPLY / "bq25970/health").read_text().strip(),
                )
                print(json.dumps(row), flush=True)
                if not (
                    row["health"] == row["cp_health"] == "Good"
                    and row["online"] == 1
                    and row["pump"] == 0
                    and row["xm"] == "qc2"
                    and row["requested_mv"] == 9000
                    and 8.30 <= row["usb_v"] <= 9.5
                    and abs(row["usb_v"] - row["usb_v2"]) < 0.3
                    and 0 <= row["input_a"] < 1.5
                    and 15 <= row["temp_c"] < 38
                    and row["cell_mv"] < 4320
                    and -1500 < row["cell_ma"] <= 2000
                    and not thermal["board_alert"]
                    and thermal["level"] < 6
                    and time.time() - thermal["time"] < 8
                    and thermal["virtual_mC"] < 40000
                ):
                    raise SystemExit("Condition changed. End load.")
            for child in group:
                if child.wait(timeout=3) != 0:
                    raise RuntimeError("worker failed")
            group.clear()
    finally:
        for child in group:
            if child.poll() is None:
                child.terminate()
            child.wait(timeout=3)


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--worker":
        worker(min(20, max(0, int(sys.argv[2]))))
    elif sys.argv[1:] == ["--extended"]:
        trial([(0, 15), (4, 12), (6, 18), (8, 20), (0, 24)])
    elif not sys.argv[1:]:
        trial([(0, 16), (1, 14), (2, 16), (4, 20), (0, 22)])
    else:
        raise SystemExit("usage: load_test.py [--extended]")
