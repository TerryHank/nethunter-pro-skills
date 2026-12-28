"""Offline checks for source selection and measurement integrity."""

import unittest

from analyze import route, summarize
from compare_loads import summarize_trial
from pump_check import classify


def sample(t, **extra):
    item = {
        "time": t,
        "xm": "qc2",
        "online": 1,
        "role": "default",
        "pd": 1,
        "requested_mv": 9000,
        "usb_v": 8.76,
        "usb_v2": 8.75,
        "pump": 0,
        "cell_mv": 4250,
        "desktop": 70,
        "temp_c": 23,
        "cell_ma": 1130,
        "net_w": 4.8,
        "counter_uah": 1200000 + 300 * t,
        "health": "Good",
        "screen_off": True,
        "input_w": 5.5,
        "input_limit_ma": 800,
        "charge_limit_ma": 1200,
    }
    return item | extra


class Measurements(unittest.TestCase):
    def test_no_nominal_voltage_credit(self):
        for change in (
            {"usb_v": 5.02},
            {"usb_v2": 5.03},
            {"usb_v2": 9.23},
            {"requested_mv": 5000},
        ):
            self.assertIsNone(summarize([sample(0, **change)])["longest_qc2"])

    def test_usb_type_and_pump(self):
        self.assertEqual(route(sample(0, role="usb_power_delivery", pd=1)), "pd-fixed")
        self.assertEqual(route(sample(0, role="usb_power_delivery", pd=2)), "pd-pps")
        for kind in ("qc3p-27", "qc3", "qc3-18", "qc3p-18", "qc3-27"):
            stats = summarize([sample(0, xm=kind, pump=1)])
            self.assertTrue(stats["direct_protocol_observed"])
            self.assertTrue(stats["pump_observed"])
            self.assertIsNone(stats["longest_qc2"])

    def test_missing_and_unplug(self):
        rows = [
            sample(0),
            sample(1),
            {"time": 2, "missing": True},
            sample(3),
            sample(4, online=0),
            sample(5),
            sample(11),
            sample(12),
            sample(13),
            sample(14, pump=1),
        ]
        out = summarize(rows)
        self.assertEqual(out["qc2_9v_intervals"], 4)
        self.assertEqual(out["longest_qc2"]["duration_s"], 2)
        self.assertAlmostEqual(out["longest_qc2"]["counter_delta_mah"], 0.6)
        self.assertEqual(out["missing"], 1)

    def test_fixed_supply_is_not_pps(self):
        for kind, mode, tcpm in (
            ("qc2", "default", 1),
            ("qc2", "default", 2),
            ("pd", "usb_power_delivery", 1),
            ("qc3", "usb_power_delivery", 1),
        ):
            out = classify(kind, mode, tcpm, 0)
            self.assertFalse(out["adjustable_candidate"])
        out = classify("qc2", "default", 1, 1)
        self.assertTrue(out["pump_reported_online"])
        self.assertIn("unexpected", out["status"])

    def test_adjustable_candidate_only(self):
        for kind, mode, tcpm in (
            ("pd", "usb_power_delivery", 2),
            ("qc3p-27", "default", 1),
        ):
            out = classify(kind, mode, tcpm, 0)
            self.assertTrue(out["adjustable_candidate"])
            self.assertFalse(out["pump_reported_online"])
            self.assertIn("candidate only", out["status"])

    def test_trial_separates_idle_and_recovery(self):
        rows = []
        for workers, seconds in ((0, 16), (1, 14), (2, 16), (4, 20), (0, 22)):
            for i in range(seconds):
                rows.append(
                    sample(
                        len(rows),
                        cp_health="Good",
                        load_workers=workers,
                        phase_second=i,
                    )
                )
        out = summarize_trial(rows)
        self.assertEqual(len(out["stages_after_two_samples"]), 5)
        self.assertEqual(
            out["stages_after_two_samples"][-1]["measurements"]["samples"], 20
        )
        for clipped in (rows[:-2], rows[:33] + rows[34:]):
            with self.assertRaises(ValueError):
                summarize_trial(clipped)
        for key, val in (
            ("cp_health", "Fault"),
            ("pump", 1),
            ("usb_v", 5.1),
            ("time", 2000),
        ):
            broken = rows.copy()
            broken[25] = rows[25] | {key: val}
            with self.assertRaises(ValueError):
                summarize_trial(broken)

    def test_no_private_fields(self):
        rows = [
            sample(0, owner="omit-private"),
            sample(1, serial_number="omit-private"),
        ]
        result = str(summarize(rows))
        for field in ("omit-private", "'time'", "counter_uah", "serial_number"):
            self.assertNotIn(field, result)


if __name__ == "__main__":
    unittest.main()
