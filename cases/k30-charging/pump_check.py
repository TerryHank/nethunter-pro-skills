"""Observe the actual charge path. Never write a charger property."""

import json
from pathlib import Path

PS = Path("/sys/class/power_supply")


def classify(qc, mode, tcpm, active):
    if mode == "usb_power_delivery":
        protocol = "PPS" if tcpm == 2 else "PD fixed"
    elif qc in ("qc3", "qc3-18", "qc3-27", "qc3p-18", "qc3p-27"):
        protocol = "QC3 family"
    elif qc == "qc2":
        protocol = "QC2"
    else:
        protocol = "unconfirmed"
    adjustable = protocol in ("PPS", "QC3 family")
    if active and not adjustable:
        status = "unexpected pump activity; check hardware state"
    elif active:
        status = "pump reported online; verify total input separately"
    elif adjustable:
        status = "candidate only; no direct-charge authorization"
    else:
        status = "no adjustable source observed"
    return {
        "route": protocol,
        "pump_reported_online": bool(active),
        "adjustable_candidate": adjustable,
        "status": status,
    }


def snapshot():
    def value(base, name):
        return (base / name).read_text().strip()

    def num(base, name):
        return int(value(base, name))

    pump = PS / "bq25970"
    tcpm = next(PS.glob("tcpm-source-psy-*"))
    main = next(PS.glob("mt6360-chg.*"))
    xm = PS / "xmusb350"
    port = Path("/sys/class/typec/port0")
    connected = num(main, "online") == 1
    kind = value(xm, "qc_type") if connected else "none"
    mode = value(port, "power_operation_mode") if connected else "off"
    overview = classify(kind, mode, num(tcpm, "online"), num(pump, "online"))
    overview.update(
        pump_model=value(pump, "model_name"),
        pump_health=value(pump, "health"),
        pump_ibus_ua=num(pump, "current_now"),
        vbus_uv=num(pump, "voltage_now"),
        pump_vbat_uv=num(pump, "battery_voltage"),
        cell_uv=num(PS / "battery", "voltage_now"),
        main_cv_uv=num(main, "constant_charge_voltage"),
        main_icl_ua=num(main, "input_current_limit"),
        main_fcc_ua=num(main, "constant_charge_current"),
    )
    return overview


if __name__ == "__main__":
    print(json.dumps(snapshot(), indent=2))
