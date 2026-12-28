"""Exercise only files in a private fake sysfs."""

import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import wall


def put(path, value):
    path.parent.mkdir(exist_ok=True, parents=True)
    path.write_text(str(value) + "\n")


class TestWall(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        if os.name == "nt":
            original = Path.replace

            def replace_when_released(path, dest):
                for attempt in range(12):
                    try:
                        return original(path, dest)
                    except PermissionError:
                        if attempt == 11:
                            raise
                        time.sleep(0.04)

            handle = patch.object(Path, "replace", replace_when_released)
            handle.start()
            self.addCleanup(handle.stop)
        root = Path(tmp.name)
        wall.PS = root / "power"
        wall.TC = root / "typec"
        wall.RUN = root / "run"
        wall.SAVED = wall.RUN / "k30-wall-owned.json"
        wall.THERMAL = wall.RUN / "cezanne-thermal"
        wall.GUARD = wall.RUN / "guard/current.json"
        wall.UDC = root / "udc/state"
        self.ch = wall.PS / "mt6360-chg.5.auto"
        self.pd = wall.PS / "tcpm-source-psy-mt6360-tcpc.8.auto"
        self.pump = wall.PS / "bq25970"
        self.xm = wall.PS / "xmusb350"
        self.bat = wall.PS / "battery"
        self.port = wall.TC / "port0"
        self.partner = wall.TC / "port0-partner"
        self.temp = {
            "time": int(time.time()),
            "board_alert": False,
            "dcp_icl_uA": 1600000,
            "pd_fcc_uA": 2000000,
        }
        self.setup_values()
        self.policy = wall.Wall()

    def setup_values(self):
        self.temp["time"] = int(time.time())
        for folder, settings in [
            (
                self.ch,
                {
                    "online": 1,
                    "constant_charge_current": 500000,
                    "input_current_limit": 500000,
                    "charge_behaviour": "[auto] inhibit-charge",
                    "constant_charge_voltage": 4350000,
                    "input_voltage_limit": 4500000,
                    "usb_type": "Unknown [SDP] DCP CDP",
                },
            ),
            (
                self.xm,
                {
                    "online": 1,
                    "qc_type": "ocp",
                    "qc_voltage": 5000,
                    "usb_type": "Unknown SDP [DCP] CDP",
                },
            ),
            (self.pump, {"online": 0, "voltage_now": 5196000, "health": "Good"}),
            (
                self.port,
                {
                    "power_operation_mode": "default",
                    "power_role": "source [sink]",
                    "data_role": "host [device]",
                },
            ),
            (
                self.bat,
                {
                    "temp": 210,
                    "health": "Good",
                    "voltage_now": 3870000,
                    "present": 1,
                    "capacity": 40,
                    "charge_control_end_threshold": 100,
                },
            ),
        ]:
            for fname, val in settings.items():
                put(folder / fname, val)
        put(self.pd / "online", 0)
        put(self.pd / "usb_type", "[C] PD PD_PPS")
        put(self.pd / "current_max", 0)
        put(self.pd / "current_now", 0)
        put(self.pd / "voltage_now", 5000000)
        put(self.partner / "accessory_mode", "debug")
        put(self.partner / "supports_usb_power_delivery", "no")
        put(wall.UDC, "not attached")
        put(wall.THERMAL / "sample.json", json.dumps(self.temp))
        put(wall.THERMAL / "caps", "2000000 1600000")
        put(
            wall.GUARD,
            json.dumps(
                {
                    "band": "normal",
                    "band_fcc_ua": 2000000,
                    "ac_charger_current_ua": 2000000,
                }
            ),
        )

    def ramp(self):
        for t in [0, 5, 6, 7, 8, 10, 12]:
            self.policy.tick(self.ch, t)
        return wall.actual(self.ch)

    def test_steps(self):
        for t, current in [
            (0, 500000),
            (4, 500000),
            (6, 750000),
            (7, 750000),
            (8, 1000000),
            (10, 1250000),
            (12, 1500000),
        ]:
            self.policy.tick(self.ch, t)
            self.assertEqual(wall.actual(self.ch)[0], current)
        self.assertEqual(wall.actual(self.ch)[1], 1700000)
        wall.release(self.ch)
        self.assertEqual(wall.actual(self.ch), wall.BASE)
        self.assertFalse(wall.SAVED.exists())

    def test_cable_drop(self):
        for t in (0, 6, 8):
            self.policy.tick(self.ch, t)
        self.assertEqual(wall.actual(self.ch), wall.STEPS[1])
        put(self.pump / "voltage_now", 4850000)
        self.policy.tick(self.ch, 10)
        self.assertEqual(wall.actual(self.ch), wall.STEPS[1])
        put(self.pump / "voltage_now", 4990000)
        self.policy.tick(self.ch, 15)
        self.assertEqual(wall.actual(self.ch), wall.STEPS[1])
        put(self.ch / "online", 0)
        self.policy.tick(self.ch, 18)
        self.assertEqual(wall.actual(self.ch), wall.BASE)
        self.setup_values()
        for now in (19, 25, 27, 29, 31):
            self.policy.tick(self.ch, now)
        self.assertEqual(wall.actual(self.ch), wall.STEPS[-1])

    def test_cable_ordinary(self):
        put(self.partner / "accessory_mode", "none")
        put(self.pd / "online", 1)
        for now in (0, 6, 8):
            self.policy.tick(self.ch, now)
        # This cable measured 4.88-4.91 V at 1 A. Do not probe 1.25 A.
        put(self.pump / "voltage_now", 4910000)
        for now in (10, 12):
            self.policy.tick(self.ch, now)
            self.assertEqual(wall.actual(self.ch), wall.STEPS[1])
        put(self.pump / "voltage_now", 4790000)
        self.policy.tick(self.ch, 13)
        self.assertEqual(wall.actual(self.ch), wall.STEPS[0])
        put(self.pump / "voltage_now", 4749000)
        self.policy.tick(self.ch, 14)
        self.assertEqual(wall.actual(self.ch), wall.BASE)

    def test_medium_drop(self):
        for now in (0, 6, 8, 10):
            self.policy.tick(self.ch, now)
        self.assertEqual(wall.actual(self.ch), wall.STEPS[2])
        put(self.pump / "voltage_now", 4770000)
        self.policy.tick(self.ch, 12)
        self.assertEqual(wall.actual(self.ch), wall.STEPS[1])
        put(self.pump / "voltage_now", 4890000)
        self.policy.tick(self.ch, 13)
        self.assertEqual(wall.actual(self.ch), wall.STEPS[1])
        put(self.pump / "voltage_now", 4760000)
        self.policy.tick(self.ch, 14)
        self.assertEqual(wall.actual(self.ch), wall.STEPS[0])

    def test_standard_cable(self):
        put(self.partner / "accessory_mode", "none")
        put(self.pd / "online", 1)
        self.assertEqual(self.ramp(), wall.STEPS[-1])
        put(self.pd / "current_max", 1500000)
        wall.transition(self.ch)
        self.assertEqual(wall.actual(self.ch), wall.BASE)

    def test_qc2_5v(self):
        put(self.pd / "online", 1)
        put(self.xm / "qc_type", "qc2")
        for t in range(12):
            self.policy.tick(self.ch, t)
            self.assertEqual(wall.actual(self.ch), wall.BASE)
        for t in range(12, 21):
            self.policy.tick(self.ch, t)
        self.assertEqual(wall.actual(self.ch), wall.STEPS[-1])
        put(self.xm / "qc_voltage", 9000)
        wall.transition(self.ch)
        self.assertEqual(wall.actual(self.ch), wall.BASE)

    def test_pc_and_pd_exclusion(self):
        for p, v in [
            (self.pd / "current_now", 500000),
            (self.pd / "usb_type", "C [PD] PD_PPS"),
            (self.pd / "voltage_now", 9000000),
            (self.partner / "accessory_mode", "audio"),
            (self.xm / "qc_type", "sdp"),
            (self.port / "power_operation_mode", "usb_power_delivery"),
            (wall.UDC, "configured"),
        ]:
            with self.subTest(key=p.name, v=v):
                self.setup_values()
                self.policy = wall.Wall()
                put(self.pd / "online", 1)
                put(p, v)
                self.assertEqual(self.ramp(), wall.BASE)

    def test_dcp(self):
        put(self.xm / "qc_type", "dcp")
        self.assertEqual(self.ramp(), wall.STEPS[-1])

    def test_inputs(self):
        for label in [
            "none",
            "unknown",
            "pd",
            "pd-dr",
            "float",
            "sdp",
            "cdp",
            "hvdcp",
            "qc3",
        ]:
            with self.subTest(label=label):
                put(self.xm / "qc_type", label)
                self.assertEqual(self.ramp(), wall.BASE)

    def test_device_disconnect(self):
        self.assertEqual(self.ramp(), wall.STEPS[-1])
        put(wall.UDC, "configured")
        wall.transition(self.ch)
        self.assertEqual(wall.actual(self.ch), wall.BASE)

    def test_pd(self):
        self.ramp()
        put(self.pd / "online", 1)
        put(self.port / "power_operation_mode", "usb_power_delivery")
        wall.transition(self.ch)
        self.assertEqual(wall.actual(self.ch), wall.BASE)
        put(self.ch / "input_current_limit", 2000000)
        self.assertEqual(self.ramp()[0], 2000000)

    def test_trip_conditions(self):
        for path, val in [
            (self.ch / "online", 0),
            (self.xm / "online", 0),
            (self.pd / "online", 2),
            (self.xm / "usb_type", "[SDP] DCP"),
            (self.xm / "qc_voltage", 9000),
            (self.pump / "online", 1),
            (self.port / "power_role", "[source] sink"),
            (self.port / "data_role", "[host] device"),
            (self.partner / "supports_usb_power_delivery", "yes"),
            (self.ch / "charge_behaviour", "auto [inhibit-charge]"),
            (self.bat / "health", "Overheat"),
            (self.bat / "charge_control_end_threshold", 40),
            (self.bat / "temp", 420),
            (self.bat / "temp", 100),
            (self.ch / "constant_charge_voltage", 4100000),
            (self.bat / "present", 0),
            (self.pump / "voltage_now", 4670000),
            (self.pump / "voltage_now", 5750000),
        ]:
            with self.subTest(path=path.name, value=val):
                self.setup_values()
                self.policy = wall.Wall()
                self.assertEqual(self.ramp(), wall.STEPS[-1])
                put(path, val)
                self.policy.tick(self.ch, 14)
                self.assertEqual(wall.actual(self.ch), wall.BASE)

    def test_budget_and_thermal(self):
        self.ramp()
        put(wall.THERMAL / "power.json", json.dumps({"usb": 5000}))
        self.policy.tick(self.ch, 13)
        self.assertEqual(wall.actual(self.ch), wall.STEPS[1])
        put(wall.THERMAL / "caps", "700000 1200000")
        self.policy.tick(self.ch, 14)
        self.assertEqual(wall.actual(self.ch), wall.BASE)

    def test_stale(self):
        put(wall.THERMAL / "sample.json", json.dumps(self.temp | {"time": 0}))
        self.assertEqual(self.ramp(), wall.BASE)

    def test_conflict(self):
        self.ramp()
        put(self.ch / "input_current_limit", 350000)
        self.policy.tick(self.ch, 13)
        self.assertEqual(wall.actual(self.ch), (350000, 500000))

    def test_removal(self):
        self.ramp()
        wall.transition(self.ch, True)
        self.assertEqual(wall.actual(self.ch), wall.BASE)

    def test_observation(self):
        self.ramp()
        put(self.ch / "constant_charge_current", 400000)
        wall.transition(self.ch, True)
        self.assertEqual(wall.actual(self.ch), (500000, 400000))

    def qc_setup(self):
        self.setup_values()
        put(self.partner / "accessory_mode", "none")
        put(self.pd / "online", 1)
        put(self.bat / "current_now", 420000)
        put(wall.THERMAL / "sample.json", json.dumps(self.temp | {"level": 0}))
        put(self.ch / "online", 0)
        self.controller = wall.Controller()
        self.controller.tick(self.ch, 0)
        put(self.ch / "online", 1)
        put(self.xm / "qc_type", "dcp")
        self.controller.tick(self.ch, 1)
        self.controller.tick(self.ch, 2.5)

    def qc_start(self):
        self.qc_setup()
        self.assertTrue(wall.marker().exists())
        put(self.xm / "qc_type", "hvdcp")
        self.controller.tick(self.ch, 3)
        put(self.xm / "qc_type", "qc2")
        for t in range(4, 11):
            self.controller.tick(self.ch, t)
        self.assertEqual(self.controller.phase, "low")
        self.controller.tick(self.ch, 11)
        self.assertEqual(wall.read(self.xm / "qc_mode"), "qc2-9v")
        put(self.xm / "qc_voltage", 9000)
        put(self.pd / "current_max", 1500000)
        put(self.pd / "current_now", 1500000)

    def qc_load(self):
        self.qc_start()
        for t in range(12, 17):
            self.controller.tick(self.ch, t)
            self.assertEqual(wall.actual(self.ch), wall.BASE)
        for t, pair in enumerate(wall.QC_STEPS, start=25):
            put(self.bat / "current_now", self.controller.owned[1] - 50000)
            self.controller.tick(self.ch, t)
            self.assertEqual(wall.actual(self.ch), pair)
        wall.transition(self.ch)
        self.assertEqual(wall.actual(self.ch), wall.QC_STEPS[-1])

    @patch("wall.qc_adc", return_value=True)
    @patch("wall.time.monotonic", return_value=10)
    def test_measured_qc2_and_unplug(self, clock, adc):
        self.qc_load()
        put(self.ch / "online", 0)
        self.controller.tick(self.ch, 40)
        self.assertEqual(wall.actual(self.ch), wall.BASE)
        self.assertFalse(wall.marker().exists())
        self.assertEqual(wall.read(wall.UDC.with_name("soft_connect")), "connect")
        self.assertEqual(
            wall.read(self.xm / "qc_mode"), "qc2-9v"
        )  # no mode write on detached port

    @patch("wall.qc_adc", return_value=True)
    @patch("wall.time.monotonic", return_value=10)
    def test_unconfirmed_voltage(self, clock, adc):
        self.qc_start()
        adc.return_value = False
        self.controller.tick(self.ch, 12)
        self.assertEqual(wall.read(self.xm / "qc_mode"), "qc2-5v")
        self.assertFalse(wall.marker().exists())
        self.assertEqual(wall.actual(self.ch), wall.BASE)
        self.assertFalse(self.controller.fresh)

    @patch("wall.qc_adc", return_value=True)
    @patch("wall.time.monotonic", return_value=10)
    def test_qc_disarm(self, clock, adc):
        for p, v in (
            (self.bat / "temp", 405),
            (self.bat / "voltage_now", 4320000),
            (self.bat / "current_now", 2000001),
            (self.bat / "charge_control_end_threshold", 40),
            (self.xm / "qc_type", "sdp"),
            (self.port / "power_operation_mode", "usb_power_delivery"),
            (self.pump / "online", 1),
            (self.pump / "health", "Failure"),
            (wall.THERMAL / "caps", "900000 1600000"),
            (wall.THERMAL / "sample.json", json.dumps(self.temp | {"level": 6})),
            (wall.UDC, "configured"),
        ):
            with self.subTest(path=p, value=v):
                self.qc_load()
                put(p, v)
                self.controller.tick(self.ch, 40)
                self.assertEqual(wall.actual(self.ch), wall.BASE)
                self.assertFalse(wall.marker().exists())
                if p in (
                    self.port / "power_operation_mode",
                    self.pump / "online",
                    wall.UDC,
                ):
                    self.assertEqual(wall.read(self.xm / "qc_mode"), "qc2-9v")
                elif p == self.bat / "temp":
                    self.assertEqual(wall.read(self.xm / "qc_mode"), "qc2-5v")

    @patch("wall.qc_adc", return_value=True)
    @patch("wall.time.monotonic", return_value=10)
    def test_qc_external_and_crash(self, clock, adc):
        self.qc_load()
        put(self.ch / "input_current_limit", 350000)
        self.controller.tick(self.ch, 41)
        self.assertEqual(wall.actual(self.ch), (350000, 500000))
        self.qc_load()
        wall.cleanup(self.ch)
        self.assertFalse(wall.SAVED.exists())
        self.assertFalse(wall.marker().exists())
        self.assertEqual(wall.actual(self.ch), wall.BASE)
        self.assertEqual(wall.read(self.xm / "qc_mode"), "qc2-5v")

    @patch("wall.qc_adc", return_value=True)
    def test_no_hvdcp(self, adc):
        self.qc_setup()
        put(self.xm / "qc_type", "ocp")
        for t in (6, 8, 10):
            self.controller.tick(self.ch, t)
        self.assertEqual(wall.read(self.xm / "reset"), "1")
        put(self.xm / "qc_type", "qc2")
        for t in range(11, 31):
            self.controller.tick(self.ch, t)
        self.assertFalse(wall.marker().exists())
        self.assertFalse((self.xm / "qc_mode").exists())
        self.assertEqual(wall.actual(self.ch), wall.BASE)

    def test_no_data_takeover(self):
        for p, v in (
            (self.xm / "qc_type", "sdp"),
            (wall.UDC, "configured"),
            (self.partner / "supports_usb_power_delivery", "yes"),
            (self.partner / "accessory_mode", "debug"),
            (self.pd / "usb_type", "C [PD] PD_PPS"),
            (self.pd / "online", 2),
        ):
            with self.subTest(path=p, value=v):
                self.setup_values()
                put(self.pd / "online", 1)
                put(self.partner / "accessory_mode", "none")
                put(p, v)
                c = wall.Controller()
                c.fresh = True
                for t in range(6):
                    c.tick(self.ch, t)
                self.assertFalse(wall.marker().exists())
                self.assertFalse(wall.UDC.with_name("soft_connect").exists())

    @patch("wall.qc_adc", return_value=True)
    @patch("wall.time.monotonic", return_value=10)
    def test_high_to_low_settling(self, clock, adc):
        self.qc_load()
        put(self.bat / "voltage_now", 4322000)
        self.assertEqual(self.controller.tick(self.ch, 40), "QC2 released")
        put(self.xm / "qc_voltage", 5000)
        put(self.pd / "current_max", 0)
        put(self.pd / "current_now", 0)
        # Reproduce the old failure with the actual rail still high.
        put(self.pump / "voltage_now", 8623000)
        adc.return_value = False
        for t in (40.2, 41, 42):
            self.assertEqual(self.controller.tick(self.ch, t), "waiting for stable 5 V")
            self.assertEqual(wall.actual(self.ch), wall.BASE)
            self.assertFalse(self.controller.wall.blocked)
        put(self.pump / "voltage_now", 5077000)
        adc.return_value = True
        self.assertEqual(self.controller.tick(self.ch, 43), "detecting")
        self.assertEqual(self.controller.tick(self.ch, 54), "detecting")
        self.controller.tick(self.ch, 55)
        self.controller.tick(self.ch, 57)
        self.assertEqual(wall.actual(self.ch), wall.STEPS[1])
        put(self.pump / "voltage_now", 5600000)
        self.assertEqual(self.controller.tick(self.ch, 58), "voltage fallback")
        self.assertEqual(wall.actual(self.ch), wall.BASE)
        self.assertTrue(self.controller.wall.blocked)

    def test_gauge_dwell_hysteresis_and_old_limits(self):
        self.assertEqual(wall.choose_level(2, 13, 4200000, False), (2, False))
        self.assertEqual(wall.choose_level(2, 14, 4200000, False), (3, False))
        self.assertEqual(wall.choose_level(6, 40, 4265000, False), (6, False))
        self.assertEqual(wall.choose_level(6, 40, 4284000, False), (5, True))
        self.assertEqual(wall.choose_level(5, 4, 4290000, True), (5, True))
        self.assertEqual(wall.choose_level(5, 20, 4230000, True), (5, True))
        self.assertEqual(wall.choose_level(5, 20, 4189000, True), (6, False))
        self.assertEqual(wall.choose_level(5, 2, 4320000, True), (0, True))
        self.assertEqual(wall.choose_level(0, 20, 4250000, False), (0, True))
        for level in range(len(wall.QC_STEPS) + 1):
            for uv in range(4100000, 4380000, 1000):
                for tapered in [True, False]:
                    nxt, _ = wall.choose_level(level, 20, uv, tapered)
                    self.assertLessEqual(nxt, min(level + 1, len(wall.QC_STEPS)))
                    if uv >= 4250000:
                        self.assertLessEqual(nxt, level)
                    if uv >= 4320000:
                        self.assertEqual(nxt, 0)

    @patch("wall.qc_adc", return_value=True)
    @patch("wall.time.monotonic", return_value=10)
    def test_live_voltage_sequence(self, clock, adc):
        self.qc_load()
        put(self.bat / "voltage_now", 4284000)
        result = self.controller.tick(self.ch, 40)
        self.assertIn("taper", result)
        self.assertEqual(wall.actual(self.ch), wall.QC_STEPS[-2])
        self.assertEqual(wall.read(self.xm / "qc_mode"), "qc2-9v")
        self.assertEqual(tuple(json.loads(wall.read(wall.SAVED))), wall.QC_STEPS[-2])
        put(self.bat / "voltage_now", 4319000)
        self.controller.tick(self.ch, 55)
        self.assertEqual(wall.actual(self.ch), wall.QC_STEPS[-4])
        put(self.bat / "voltage_now", 4322000)
        self.controller.tick(self.ch, 56)
        self.assertEqual(wall.actual(self.ch), wall.BASE)
        self.assertEqual(wall.read(self.xm / "qc_mode"), "qc2-5v")

    @patch("wall.qc_adc", return_value=True)
    @patch("wall.time.monotonic", return_value=10)
    def test_qc3_and_pd_are_not_qc2(self, clock, adc):
        for kind in ("qc3", "qc3p-27", "qc3-18", "qc3-27", "pd", "pd-dr"):
            with self.subTest(kind=kind):
                self.qc_setup()
                put(self.xm / "qc_type", kind)
                self.controller.tick(self.ch, 4)
                self.assertFalse(wall.marker().exists())
                self.assertEqual(wall.actual(self.ch), wall.BASE)
                self.assertFalse((self.xm / "qc_mode").exists())

    def test_system_headroom_only_with_budget(self):
        for advertised in (0, 500000, 1000000):
            self.assertEqual(
                wall.input_allowance(650000, 950000, 850000, 8700000, advertised),
                650000,
            )
        for rail, ibus in ((8499000, 700000), (8650000, -1), (8760000, 1500000)):
            self.assertEqual(
                wall.input_allowance(650000, 950000, ibus, rail, 1500000), 650000
            )
        self.assertEqual(
            wall.input_allowance(650000, 650000, 540000, 8700000, 1500000), 800000
        )
        self.assertEqual(
            wall.input_allowance(650000, 800000, 560000, 8700000, 1500000), 800000
        )
        self.assertEqual(
            wall.input_allowance(650000, 950000, 480000, 8700000, 1500000), 850000
        )
        self.assertEqual(
            wall.input_allowance(650000, 1400000, 1320000, 8700000, 1500000), 1500000
        )

    @patch("wall.mt6360_channel", return_value=545000)
    @patch("wall.qc_adc", return_value=True)
    @patch("wall.time.monotonic", return_value=10)
    def test_busy_handset_does_not_raise_cell_current(self, clock, adc, channel):
        self.qc_start()
        put(self.pump / "voltage_now", 8777000)
        for t in range(12, 18):
            self.controller.tick(self.ch, t)
        put(self.bat / "current_now", 447000)
        put(self.bat / "voltage_now", 4130000)
        self.controller.tapered = True
        self.controller.tick(self.ch, 30)
        self.assertEqual(wall.actual(self.ch), (800000, 900000))
        self.assertTrue(self.controller.tapered)
        channel.return_value = 681000
        self.controller.tick(self.ch, 33)
        self.assertEqual(wall.actual(self.ch), (950000, 900000))
        self.assertEqual(tuple(json.loads(wall.read(wall.SAVED))), wall.actual(self.ch))
        put(self.bat / "current_now", 856000)
        put(self.bat / "voltage_now", 4245000)
        channel.return_value = 474000
        for t in (36, 39, 42, 45):
            self.controller.tick(self.ch, t)
        self.assertEqual(wall.actual(self.ch), wall.QC_STEPS[0])
        self.assertTrue(self.controller.tapered)
        put(self.bat / "voltage_now", 4320000)
        self.controller.tick(self.ch, 48)
        self.assertEqual(wall.actual(self.ch), wall.BASE)
        self.assertEqual(wall.read(self.xm / "qc_mode"), "qc2-5v")

    @patch("wall.mt6360_channel", return_value=545000)
    @patch("wall.qc_adc", return_value=True)
    @patch("wall.time.monotonic", return_value=10)
    def test_system_budget_yields_to_other_services(self, clock, adc, channel):
        self.qc_start()
        put(self.pump / "voltage_now", 8777000)
        for t in range(12, 18):
            self.controller.tick(self.ch, t)
        self.controller.tick(self.ch, 30)
        self.assertEqual(wall.actual(self.ch), (800000, 900000))
        put(self.ch / "input_current_limit", 450000)
        self.controller.tick(self.ch, 33)
        self.assertEqual(wall.actual(self.ch), (450000, 500000))
        self.assertFalse(wall.marker().exists())

    def test_sensor_bounds(self):
        d = wall.RUN / "mt6360"
        put(d / "name", "mt6360-adc")
        for c in ("in_voltage2", "in_current5"):
            put(d / (c + "_offset"), 0)
            put(d / (c + "_scale"), 2500)
        put(d / "in_current5_raw", 364)
        with patch.object(Path, "glob", return_value=[d / "name"]):
            for v, b, valid in [
                (3450, 8627000, True),
                (2020, 5069000, False),
                (3450, 9070000, False),
                (3990, 9900000, False),
            ]:
                put(d / "in_voltage2_raw", v)
                put(self.pump / "voltage_now", b)
                self.assertEqual(wall.qc_adc(True), valid)
            put(d / "in_voltage2_raw", 3450)
            put(self.pump / "voltage_now", 8626000)
            put(d / "in_current5_raw", 600)
            self.assertFalse(wall.qc_adc(True))


if __name__ == "__main__":
    unittest.main()
