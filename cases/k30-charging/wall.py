#!/usr/bin/python3
"""K30 Ultra: dedicated 5 V and verified fixed QC2 wall charging. All currents are in uA."""

import json
import os
import signal
import sys
import time
from pathlib import Path

PS = Path("/sys/class/power_supply")
RUN = Path("/run")
TC = Path("/sys/class/typec")
UDC = Path("/sys/class/udc/11201000.usb/state")
LOCK = RUN / "cezanne-pd.lock"
SAVED = RUN / "k30-wall-owned.json"
THERMAL = RUN / "cezanne-thermal"
GUARD = RUN / "cezanne-battery-guard/current.json"
BASE = (500000, 500000)
STEPS = ((750000, 800000), (1000000, 1100000), (1250000, 1400000), (1500000, 1700000))
FIELDS = ("input_current_limit", "constant_charge_current")
ERRORS = (ValueError, TypeError, KeyError, OSError, StopIteration, IndexError)


def read(p):
    return p.read_text().strip()


def num(p):
    return int(read(p))


def save(pair):
    tmp = SAVED.with_suffix(".new")
    tmp.write_text(json.dumps(pair) + "\n")
    tmp.replace(SAVED)


def present():
    return next(PS.glob("mt6360-chg.*"))


def actual(ch):
    return tuple(num(ch / f) for f in FIELDS)


def release(ch):
    # Restore only our own increased setpoints. Preserve every foreign/lower vote.
    if not SAVED.exists():
        return
    owned = json.loads(read(SAVED))
    for index in (1, 0):
        p = ch / FIELDS[index]
        if owned[index] > BASE[index] and num(p) == owned[index]:
            p.write_text(str(BASE[index]) + "\n")
            if num(p) != BASE[index]:
                raise OSError("wall limit release failed")
    SAVED.unlink(missing_ok=True)


def ordinary_vbus(pd):
    # TCPM also sets ONLINE=1 after a non-PD Source_Capabilities timeout.
    # Never interpret this flag alone as a power contract.
    online = num(pd / "online")
    if online == 0:
        return True
    return (
        online == 1
        and "[C]" in read(pd / "usb_type")
        and num(pd / "current_max") == 0
        and num(pd / "current_now") == 0
        and num(pd / "voltage_now") == 5000000
    )


def dedicated(ch):
    xm = PS / "xmusb350"
    port = TC / "port0"
    partner = TC / "port0-partner"
    pd = next(PS.glob("tcpm-source-psy-*"))
    return (
        num(ch / "online") == 1
        and num(xm / "online") == 1
        and read(xm / "qc_type") in ("ocp", "dcp", "qc2")
        and "[DCP]" in read(xm / "usb_type")
        and num(xm / "qc_voltage") == 5000
        and ordinary_vbus(pd)
        and read(port / "power_operation_mode") == "default"
        and "[sink]" in read(port / "power_role")
        and "[device]" in read(port / "data_role")
        and partner.exists()
        and read(partner / "supports_usb_power_delivery") == "no"
        and read(partner / "accessory_mode") in ("none", "debug")
        and read(UDC) == "not attached"
        and num(PS / "bq25970/online") == 0
        and not (RUN / "cezanne-pd.previous").exists()
        and not (RUN / "cezanne-dcharge").exists()
    )


def allowed(ch):
    bat = PS / "battery"
    thermal = json.loads(read(THERMAL / "sample.json"))
    guard = json.loads(read(GUARD))
    if (
        not 0 <= time.time() - thermal["time"] <= 8
        or not 0 <= time.time() - GUARD.stat().st_mtime <= 15
        or thermal["board_alert"]
        or guard["band"] != "normal"
        or not 150 <= num(bat / "temp") < 400
        or read(bat / "health") != "Good"
        or read(PS / "bq25970/health") != "Good"
        or num(bat / "present") != 1
        or "[auto]" not in read(ch / "charge_behaviour")
        or num(ch / "constant_charge_voltage") != 4350000
        or num(ch / "input_voltage_limit") < 4500000
        or not 3300000 <= num(bat / "voltage_now") <= 4375000
        or num(bat / "capacity") >= num(bat / "charge_control_end_threshold")
    ):
        return BASE
    fcc, icl = map(int, read(THERMAL / "caps").split())
    icl = min(icl, thermal["dcp_icl_uA"], 1500000)
    fcc = min(
        fcc,
        thermal["pd_fcc_uA"],
        guard["band_fcc_ua"],
        guard["ac_charger_current_ua"],
        1700000,
    )
    budget = THERMAL / "power.json"
    if budget.exists():
        mw = int(json.loads(read(budget))["usb"])
        if mw:
            icl = min(icl, mw * 1000 // 5)
    return next((p for p in reversed(STEPS) if p[0] <= icl and p[1] <= fcc), BASE)


class Wall:
    def __init__(self):
        self.since = None
        self.blocked = False
        self.next_step = 0
        self.cable = STEPS[-1]

    def tick(self, ch, now):
        if not dedicated(ch):
            release(ch)
            self.since = None
            self.blocked = False
            self.cable = STEPS[-1]
            return "other"
        if self.blocked:
            release(ch)
            return "held"
        voltage = num(PS / "bq25970/voltage_now")
        if not 4750000 <= voltage <= 5400000:
            release(ch)
            self.blocked = True
            return "voltage fallback"
        ceiling = allowed(ch)
        if ceiling == BASE:
            self.since = None
            release(ch)
            return "thermal, charge or user limit"
        current = actual(ch)
        owned = tuple(json.loads(read(SAVED))) if SAVED.exists() else BASE
        if current != owned:
            release(ch)
            self.blocked = True
            return "external change"
        if self.since is None:
            self.since = now
        # A QC2 label can also result from retries. Only manage the verified
        # low-voltage path and allow the detector to settle before ramping.
        delay = 12 if read(PS / "xmusb350/qc_type") == "qc2" else 6
        if now - self.since < delay and current == BASE:
            return "detecting"
        # Avoid probing the next step when this cable has little voltage
        # headroom. Retain the lower ceiling until a physical reattach.
        if (current == STEPS[1] and voltage < 4930000) or (
            current > STEPS[1] and voltage < 4890000
        ):
            self.cable = min(self.cable, STEPS[1])
        if STEPS[0] <= current <= STEPS[1] and voltage < 4810000:
            self.cable = min(self.cable, STEPS[0])
        ceiling = min(ceiling, self.cable)
        if current == ceiling or (current < ceiling and now < self.next_step):
            return "active"
        new = ceiling if current > ceiling else next(p for p in STEPS if p > current)
        # Record ownership at each transition, including partial write failures.
        for i in (0, 1) if current < new else (1, 0):
            if not dedicated(ch) or allowed(ch) < new or actual(ch) != current:
                release(ch)
                self.since = None
                return "changed"
            if not 4750000 <= num(PS / "bq25970/voltage_now") <= 5400000:
                release(ch)
                self.blocked = True
                return "voltage fallback"
            target = list(current)
            target[i] = new[i]
            # Persist ownership before the write so ExecStopPost can unwind
            # a partial increase, even if the process stops between writes.
            raising = new[i] > current[i]
            if raising:
                save(target)
            try:
                (ch / FIELDS[i]).write_text(str(new[i]) + "\n")
            except OSError:
                save(current)
                raise
            current = tuple(target)
            if not raising:
                save(current)
            if actual(ch) != current:
                release(ch)
                self.blocked = True
                return "readback mismatch"
        self.next_step = now + 2
        return f"wall input={new[0]} charge={new[1]}"


# Only the tested, fixed QC2 supply on a new wall attachment is eligible.
# The existing 5 V and PD paths retain their own selection rules.
QC_STEPS = (
    (650000, 900000),
    (750000, 1100000),
    (800000, 1200000),
    (850000, 1300000),
    (900000, 1400000),
    (950000, 1500000),
    (1000000, 1600000),
    (1050000, 1700000),
    (1100000, 1800000),
)
# MT6359 gauge readings can remain unchanged for ten seconds. Wait for
# feedback after an increase. The existing 4.32 V trip always wins.
QC_DWELL = 14
QC_STEP_UV = 4250000
QC_BACKOFF_UV = 4280000
QC_TRIP_UV = 4320000


def choose_level(index, elapsed, uv, tapered):
    """index counts applied levels, 0 is the verified 500 mA baseline."""
    if uv >= QC_TRIP_UV:
        return 0, True
    if index == 0:
        return (1, False) if uv < QC_STEP_UV else (0, True)
    if uv >= QC_BACKOFF_UV:
        if tapered and elapsed < QC_DWELL:
            return index, True
        return max(1, index - (2 if uv >= 4300000 else 1)), True
    # Do not hunt between two loads as the cell relaxes after a reduction.
    if elapsed < QC_DWELL or (tapered and uv >= QC_STEP_UV - 50000):
        return index, tapered
    if uv >= QC_STEP_UV:
        return index, tapered
    return min(len(QC_STEPS), index + 1), False


def marker():
    return RUN / "k30-wall-qc2"


def qc_port(ch):
    port = TC / "port0"
    partner = TC / "port0-partner"
    tcpm = next(PS.glob("tcpm-source-psy-*"))
    return (
        num(ch / "online") == 1
        and num(tcpm / "online") == 1
        and "[C]" in read(tcpm / "usb_type")
        and num(tcpm / "voltage_now") == 5000000
        and num(tcpm / "current_max") == num(tcpm / "current_now")
        and num(tcpm / "current_max") in (0, 1500000)
        and read(port / "power_operation_mode") == "default"
        and "[sink]" in read(port / "power_role")
        and "[device]" in read(port / "data_role")
        and read(partner / "accessory_mode") == "none"
        and read(partner / "supports_usb_power_delivery") == "no"
        and read(UDC) == "not attached"
        and num(PS / "bq25970/online") == 0
        and not (RUN / "cezanne-pd.previous").exists()
        and not (RUN / "cezanne-dcharge").exists()
    )


def qc_safe(ch):
    if not qc_port(ch) or allowed(ch) != STEPS[-1]:
        return False
    bat = PS / "battery"
    guard = json.loads(read(GUARD))
    therm = json.loads(read(THERMAL / "sample.json"))
    fcc, icl = map(int, read(THERMAL / "caps").split())
    return (
        0 <= therm["level"] < 6
        and not (THERMAL / "power.json").exists()
        and min(
            guard["band_fcc_ua"],
            guard["ac_charger_current_ua"],
            therm["pd_fcc_uA"],
            fcc,
        )
        >= QC_STEPS[-1][1]
        and icl >= QC_STEPS[-1][0]
        and num(bat / "voltage_now") < QC_TRIP_UV
        and num(bat / "current_now") <= 2000000
    )


def mt6360_channel(k):
    dev = next(
        p.parent
        for p in Path("/sys/bus/iio/devices").glob("iio:device*/name")
        if "mt6360" in read(p)
    )

    return (num(dev / (k + "_raw")) + num(dev / (k + "_offset"))) * num(
        dev / (k + "_scale")
    )


def qc_adc(high):
    a = mt6360_channel("in_voltage2")
    b = num(PS / "bq25970/voltage_now")
    lo, hi = (8300000, 9500000) if high else (4750000, 5400000)
    return (
        lo <= min(a, b) <= max(a, b) <= hi
        and abs(a - b) < 300000
        and 0 <= mt6360_channel("in_current5") < 1500000
    )


def input_allowance(base, current, ibus, rail, advertised):
    """Allow system demand on the main buck without raising battery current.

    Only on a dual-verified QC2 session. The 1.5 A ceiling also has to be
    explicitly available at the connector and from the thermal controller.
    """
    if advertised != 1500000 or rail < 8500000 or not 0 <= ibus < 1500000:
        return base
    if ibus >= current - 130000:
        return min(current + 150000, 1500000)
    if current <= base + 100000 and ibus <= base - 150000:
        return base
    if ibus <= current - 330000:
        return max(base, current - 100000)
    return current


def connector_limit():
    pd = next(PS.glob("tcpm-source-psy-*"))
    return min(num(pd / "current_max"), num(pd / "current_now"))


def qc_source():
    xm = PS / "xmusb350"
    return num(xm / "online") == 1 and "[DCP]" in read(xm / "usb_type")


def cleanup(ch):
    if not marker().exists():
        release(ch)
        return
    xm = PS / "xmusb350"
    try:
        release(ch)
    finally:
        try:
            if (
                read(marker()) == "requested"
                and num(xm / "qc_voltage") == 9000
                and read(xm / "qc_type") == "qc2"
                and qc_source()
                and qc_port(ch)
            ):
                (xm / "qc_mode").write_text("qc2-5v\n")
        finally:
            UDC.with_name("soft_connect").write_text("connect\n")
            marker().unlink(missing_ok=True)


def qc_verified(ch):
    xm = PS / "xmusb350"
    return (
        qc_safe(ch)
        and qc_source()
        and read(xm / "qc_type") == "qc2"
        and num(xm / "qc_voltage") == 9000
        and qc_adc(True)
    )


class Controller:
    """One attempt per observed attachment. No retry loop or USB data takeover."""

    def __init__(self):
        self.wall = Wall()
        self.fresh = False
        self.start = None
        self.phase = ""
        self.due = 0
        self.saw_hv = False
        self.matches = 0
        self.index = 0
        self.tapered = False
        self.next_input_check = 0
        self.owned = BASE
        self.returning = False

    def fallback(self, ch):
        cleanup(ch)
        self.__init__()
        # The requested mode changes before the physical VBUS settles.
        # Keep the released limits during that transient. The normal wall
        # controller still requires a full detection dwell after it settles.
        self.returning = True
        return "QC2 released"

    def tick(self, ch, now):
        xm = PS / "xmusb350"
        if num(ch / "online") == 0:
            if self.phase or marker().exists():
                self.fallback(ch)
            self.fresh = True
            self.start = None
            self.returning = False
            return self.wall.tick(ch, now)
        if self.returning:
            if not dedicated(ch) or not qc_adc(False):
                return "waiting for stable 5 V"
            self.returning = False
        if self.phase:
            if not marker().exists() or actual(ch) != self.owned or not qc_safe(ch):
                return self.fallback(ch)
            if now < self.due:
                return "active"
            return self.qc_tick(ch, now)
        if self.fresh:
            if self.start is None:
                self.start = now
            kind = read(xm / "qc_type")
            if (
                now - self.start > 14
                or kind in ("sdp", "cdp", "pd", "pd-dr")
                or read(UDC) != "not attached"
                or actual(ch) != BASE
            ):
                self.fresh = False
            elif (
                kind in ("dcp", "ocp", "hvdcp")
                and now - self.start >= 1
                and (TC / "port0-partner").exists()
                and qc_source()
                and qc_safe(ch)
                and num(xm / "qc_voltage") == 5000
                and not SAVED.exists()
                and num(PS / "battery/voltage_now") < QC_STEP_UV
                and (kind == "hvdcp" or qc_adc(False))
            ):
                self.fresh = False
                marker().write_text("detect\n")
                self.phase = "detect"
                self.saw_hv = kind == "hvdcp"
                self.start = now
                UDC.with_name("soft_connect").write_text("disconnect\n")
                self.due = now + 0.3
                return "wall DCP, checking QC"
        return self.wall.tick(ch, now)

    def qc_tick(self, ch, now):
        xm = PS / "xmusb350"
        kind = read(xm / "qc_type")
        self.due = now + 0.28
        if self.phase in ("detect", "rerun"):
            age = now - self.start
            if (
                age > 26
                or kind not in ("dcp", "ocp", "hvdcp", "qc2")
                or not qc_source()
            ):
                return self.fallback(ch)
            if kind == "ocp" and age > 3 and self.phase == "detect" and not self.saw_hv:
                if num(xm / "qc_voltage") != 5000 or not qc_adc(False):
                    return self.fallback(ch)
                self.phase = "rerun"
                (xm / "reset").write_text("1\n")
                self.due = now + 1.4
                return "wall detector recheck"
            if kind == "hvdcp":
                self.saw_hv = True
            if (
                self.saw_hv
                and kind == "qc2"
                and num(xm / "qc_voltage") == 5000
                and ordinary_vbus(next(PS.glob("tcpm-source-psy-*")))
                and qc_adc(False)
            ):
                self.matches += 1
            else:
                self.matches = 0
            if self.matches == 7:
                (xm / "qc_mode").write_text("qc2-5v\n")
                self.phase = "low"
                self.matches = 0
                self.due = time.monotonic() + 0.4
            return "active"
        if self.phase == "low":
            if (
                kind != "qc2"
                or not qc_source()
                or num(xm / "qc_voltage") != 5000
                or not ordinary_vbus(next(PS.glob("tcpm-source-psy-*")))
                or not qc_adc(False)
            ):
                return self.fallback(ch)
            marker().write_text("requested\n")
            (xm / "qc_mode").write_text("qc2-9v\n")
            self.phase = "verify"
            self.due = time.monotonic() + 0.55
            return "QC2 requested, awaiting two sensors"
        if not qc_verified(ch):
            return self.fallback(ch)
        if self.phase == "verify":
            self.matches += 1
            if self.matches < 6:
                return "active"
            self.phase = "ramp"
            self.start = now
        self.due = now + 0.65
        uv = num(PS / "battery/voltage_now")
        level, tapered = choose_level(self.index, now - self.start, uv, self.tapered)
        if level == 0:
            return self.fallback(ch)
        # A system load can lower measured VBAT and IBAT at the same time.
        # Don't mistake that dip for room to raise cell current.
        if (
            self.index
            and level > self.index
            and (
                num(PS / "battery/current_now") < self.owned[1] - 175000
                or self.owned[0] > QC_STEPS[self.index - 1][0]
            )
        ):
            level = self.index
        else:
            self.tapered = tapered
        target = QC_STEPS[level - 1]
        source_only = level == self.index
        if source_only:
            if now < self.next_input_check:
                return "active"
            self.next_input_check = now + 2
            icl = input_allowance(
                target[0],
                self.owned[0],
                mt6360_channel("in_current5"),
                num(PS / "bq25970/voltage_now"),
                connector_limit(),
            )
            if icl == self.owned[0]:
                return "active"
            target = (icl, self.owned[1])
        # First reduce any limit that must come down, then apply increases.
        order = (1, 0) if target[1] < self.owned[1] else (0, 1)
        for i in order:
            if target[i] == self.owned[i]:
                continue
            if actual(ch) != self.owned or not qc_verified(ch) or not marker().exists():
                return self.fallback(ch)
            increasing = target[i] > self.owned[i]
            if (
                increasing
                and source_only
                and (
                    connector_limit() < target[i]
                    or num(PS / "bq25970/voltage_now") < 8500000
                )
            ):
                return "active"
            if (
                increasing
                and not source_only
                and num(PS / "battery/voltage_now") >= QC_STEP_UV
            ):
                return self.fallback(ch)
            new = list(self.owned)
            new[i] = target[i]
            if increasing:
                save(new)
            try:
                (ch / FIELDS[i]).write_text(str(target[i]) + "\n")
            except OSError:
                save(self.owned)
                raise
            self.owned = tuple(new)
            if not increasing:
                save(self.owned)
            if actual(ch) != self.owned:
                return self.fallback(ch)
        if source_only:
            return f"QC2 system input={target[0]} charge={target[1]}"
        self.next_input_check = now + 2
        self.start = time.monotonic()
        action = "ramp" if level > self.index else "taper"
        self.index = level
        return f"QC2 {action} VBAT={uv} input={target[0]} charge={target[1]}"


def transition(ch, unplug=False):
    try:
        if marker().exists():
            if unplug or not qc_verified(ch):
                cleanup(ch)
        elif unplug or not dedicated(ch):
            release(ch)
    except ERRORS:
        cleanup(ch)


def main():
    import fcntl

    os.umask(0o077)
    if "--hook" in sys.argv:
        # Invoked with the pre-existing charger lock already held.
        transition(present(), "--restore" in sys.argv)
        return
    with LOCK.open("a") as lock:

        def locked(fn, *args):
            fcntl.flock(lock, fcntl.LOCK_EX)
            try:
                return fn(*args)
            finally:
                fcntl.flock(lock, fcntl.LOCK_UN)

        if "--release" in sys.argv:
            locked(cleanup, present())
            return

        import pyudev

        if b"xiaomi,cezanne" not in Path(
            "/proc/device-tree/compatible"
        ).read_bytes().split(b"\0"):
            raise RuntimeError("Unsupported board")
        monitor = pyudev.Monitor.from_netlink(pyudev.Context(), source="kernel")
        for subsystem in ("typec", "power_supply", "udc"):
            monitor.filter_by(subsystem)
        monitor.start()
        policy = Controller()
        if marker().exists():
            locked(cleanup, present())
        running = True

        def stop(*_):
            nonlocal running
            running = False

        signal.signal(signal.SIGTERM, stop)
        signal.signal(signal.SIGINT, stop)
        prev = None
        try:
            while running:
                try:
                    ch = present()
                    outcome = locked(policy.tick, ch, time.monotonic())
                except ERRORS as exc:
                    if SAVED.exists() or marker().exists():
                        locked(cleanup, present())
                    policy = Controller()
                    outcome = "refresh failed: " + type(exc).__name__
                if outcome != prev and outcome != "active":
                    print(outcome, flush=True)
                prev = outcome
                evt = monitor.poll(
                    timeout=(
                        0.26
                        if policy.phase
                        else 1
                        if SAVED.exists()
                        or policy.returning
                        or policy.wall.since is not None
                        or policy.fresh
                        and policy.start is not None
                        else 4
                    )
                )
                if (
                    evt is not None
                    and evt.action == "remove"
                    and evt.sys_name == "port0-partner"
                ):
                    locked(cleanup, present())
                    policy = Controller()
                    policy.fresh = True
        finally:
            locked(cleanup, present())


if __name__ == "__main__":
    main()
