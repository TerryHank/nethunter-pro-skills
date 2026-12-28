"""Read-only K30 charge-path evidence. Does not probe or write I2C registers."""

import hashlib
import json
import platform
from pathlib import Path

from pump_check import snapshot

XMUSB_MODULE = "90219f7410e80a095d818d9473c2a0de180218b7797dd8a4856e88ecd33057f5"
KNOWN_VERSION = 0x0A14
XM = Path("/sys/class/power_supply/xmusb350")
BUS = Path("/sys/bus/platform/drivers/cezanne-scp")
INTERFACES = {"qc_mode", "pulses", "qc_type", "qc_voltage", "reset", "version"}


def assess(driver, version, sha, attrs, tinysys, reading):
    known = (
        driver == "xmusb350"
        and version == KNOWN_VERSION
        and sha == XMUSB_MODULE
        and INTERFACES <= attrs
    )
    result = {
        "driver": driver,
        "revision": f"0x{version:04x}",
        "installed_module_sha256": sha,
        "reviewed_profile_matches": known,
        "phone_control_files": sorted(attrs & INTERFACES),
        "mtk_tinysys_bound": tinysys,
        "charge": reading,
        "scp_transport": "not exposed in reviewed profile"
        if known
        else "unverified build",
        "scp_negotiation": "not demonstrated",
    }
    if reading["route"] == "QC2" and reading["pump_reported_online"]:
        result["assessment"] = "unexpected pump on fixed supply; review charger state"
    elif reading["route"] == "QC2":
        result["assessment"] = "fixed QC2 observed; do not infer adjustable output"
    elif reading["adjustable_candidate"]:
        result["assessment"] = "separate adjustable candidate; no SCP identification"
    else:
        result["assessment"] = "no verified SCP session"
    return result


def read_profile():
    firmware = int((XM / "version").read_text().strip(), 0)
    module = Path("/lib/modules") / platform.release() / "extra/xmusb350.ko"
    checksum = (
        hashlib.sha256(module.read_bytes()).hexdigest() if module.is_file() else None
    )
    tinysys = any(
        b"mediatek,mt6885-scp-tinysys" in p.read_bytes().split(b"\0")
        for p in BUS.glob("*/of_node/compatible")
    )
    return assess(
        (XM / "device/driver").resolve(strict=True).name,
        firmware,
        checksum,
        {p.name for p in XM.iterdir()},
        tinysys,
        snapshot(),
    )


if __name__ == "__main__":
    print(json.dumps(read_profile(), indent=2))
