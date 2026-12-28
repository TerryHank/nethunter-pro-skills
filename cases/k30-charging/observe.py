"""Read-only K30 charger telemetry; positive net current charges the cell."""

import json
import sys
import time
from pathlib import Path

PWR = Path("/sys/class/power_supply")
BAT = PWR / "battery"
XM = PWR / "xmusb350"
CH = next(PWR.glob("mt6360-chg.*"))
PD = next(PWR.glob("tcpm-source*"))
ADC = next(
    n.parent
    for n in Path("/sys/bus/iio/devices").glob("iio:device*/name")
    if "mt6360" in n.read_text()
)
LCD = next(Path("/sys/class/backlight").glob("*/bl_power"))
PORT = Path("/sys/class/typec/port0")
UDC = next(Path("/sys/class/udc").glob("*/state"))


def read(path, default=""):
    try:
        return path.read_text().strip()
    except OSError:
        return default


def val(p):
    return int(read(p))


def measure(channel):
    return (val(ADC / (channel + "_raw")) + val(ADC / (channel + "_offset"))) * val(
        ADC / (channel + "_scale")
    )


def capture():
    b = json.loads(Path("/run/cezanne-battery/latest.json").read_text())
    v = measure("in_voltage2") / 1e6
    a = measure("in_current5") / 1e6
    mv = val(BAT / "voltage_now") / 1000
    ma = val(BAT / "current_now") / 1000
    return {
        "time": time.time(),
        "usb_v": v,
        "usb_v2": val(PWR / "bq25970/voltage_now") / 1e6,
        "requested_mv": val(XM / "qc_voltage"),
        "input_a": a,
        "input_w": round(v * a, 3),
        "cell_mv": mv,
        "cell_ma": ma,
        "net_w": round(mv * ma / 1e6, 4),
        "temp_c": val(BAT / "temp") / 10,
        "counter_uah": val(BAT / "charge_counter"),
        "health": read(BAT / "health"),
        "screen_off": val(LCD) != 0,
        "raw": val(BAT / "capacity"),
        "desktop": b.get("soc"),
        "protocol": b.get("protocol"),
        "xm": read(XM / "qc_type"),
        "mt": read(CH / "usb_type"),
        "online": val(CH / "online"),
        "pd": val(PD / "online"),
        "pd_ma": val(PD / "current_max") // 1000,
        "pd_mv": val(PD / "voltage_now") // 1000,
        "role": read(PORT / "power_operation_mode"),
        "data": read(UDC),
        "input_limit_ma": val(CH / "input_current_limit") // 1000,
        "charge_limit_ma": val(CH / "constant_charge_current") // 1000,
        "cv_mv": val(CH / "constant_charge_voltage") // 1000,
        "pump": val(PWR / "bq25970/online"),
    }


def main():
    start = time.monotonic()
    for i in range(int(sys.argv[1])):
        time.sleep(max(0, start + i - time.monotonic()))
        try:
            print(json.dumps(capture()), flush=True)
        except (OSError, ValueError):
            print(json.dumps({"time": time.time(), "missing": True}), flush=True)


if __name__ == "__main__":
    main()
