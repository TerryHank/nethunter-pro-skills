"""No hardware writes. The small instruction examples are synthetic."""

import unittest

from pump_check import classify
from scp_check import INTERFACES, KNOWN_VERSION, XMUSB_MODULE, assess
from verify_xmusb import audit, branch, from_ihex, from_image, records


def record(address, kind, data):
    header = bytes([len(data)]) + address.to_bytes(2, "big") + bytes([kind]) + data
    return header + bytes([(-sum(header)) % 256])


class StockController(unittest.TestCase):
    def test_nested_records(self):
        nested = record(0, 0, b"abc") + record(3, 0, b"de") + record(0, 1, b"")
        outer = record(0, 0, nested[:5]) + record(5, 0, nested[5:]) + record(0, 1, b"")
        self.assertEqual(records(records(outer)), b"abcde")
        self.assertEqual(records(from_ihex(":" + outer.hex())), b"abcde")
        with self.assertRaises(ValueError):
            audit(nested)

    def test_reject_wrong_build(self):
        with self.assertRaisesRegex(ValueError, "kernel build"):
            from_image(bytes(4096))

    def test_reject_malformed_records(self):
        valid = record(0, 0, b"abc")
        end = record(0, 1, b"")
        for blob in (
            b"",
            valid,
            valid[:-1],
            valid + end[:-1],
            valid + end + end,
            valid + record(2, 0, b"z") + end,
            record(0, 3, b"ab") + end,
            bytes([3, 0, 0, 0, 1, 1, 1, 1]) + end,
        ):
            with self.subTest(length=len(blob)), self.assertRaises(ValueError):
                records(blob)
        with self.assertRaises(ValueError):
            from_ihex("no record")

    def test_wrapping_and_zero_branch(self):
        # MOV A,R7; ADD A,#1; JZ +2, else fall through
        code = bytes([0xEF, 0x24, 1, 0x60, 2, 0, 0, 0])
        for k in range(256):
            self.assertEqual(branch(code, 0, k, {5, 7}), 7 if k == 255 else 5)

    def test_carry_and_indirect_table(self):
        # Compare against three; only values below three index the table.
        code = bytes(
            [
                0xEF,
                0xB4,
                3,
                0,
                0x40,
                2,
                0,
                0,
                0x90,
                0,
                14,
                0x25,
                0xE0,
                0x73,
                1,
                24,
                1,
                25,
                1,
                26,
                0,
            ]
        )
        for k in range(256):
            self.assertEqual(
                branch(code, 0, k, {6, 24, 25, 26}), 24 + k if k < 3 else 6
            )

    def test_stop_on_unknown_or_loop(self):
        for code in (bytes(4), bytes([1, 0, 0]), bytes([1, 128, 0])):
            with self.assertRaises(ValueError):
                branch(code, 0, 1, set())


class LiveProfile(unittest.TestCase):
    def test_qc2_never_identifies_scp(self):
        data = classify("qc2", "default", 1, False)
        proof = assess("xmusb350", KNOWN_VERSION, XMUSB_MODULE, INTERFACES, True, data)
        self.assertTrue(proof["reviewed_profile_matches"])
        self.assertTrue(proof["mtk_tinysys_bound"])
        self.assertFalse(proof["charge"]["adjustable_candidate"])
        self.assertEqual(proof["scp_negotiation"], "not demonstrated")

    def test_unverified_profiles(self):
        for ver, sha, attrs in (
            (0, XMUSB_MODULE, INTERFACES),
            (KNOWN_VERSION, None, INTERFACES),
            (KNOWN_VERSION, XMUSB_MODULE, INTERFACES - {"version"}),
        ):
            data = classify("qc2", "default", 1, False)
            out = assess("xmusb350", ver, sha, attrs, False, data)
            self.assertFalse(out["reviewed_profile_matches"])
            self.assertEqual(out["scp_transport"], "unverified build")

    def test_other_protocols_and_conflicting_state(self):
        for args in (
            ("pd", "usb_power_delivery", 2, 0),
            ("qc3", "default", 1, 0),
            ("qc2", "default", 1, 1),
            ("unknown", "default", 1, 0),
        ):
            proof = assess(
                "xmusb350",
                KNOWN_VERSION,
                XMUSB_MODULE,
                INTERFACES,
                True,
                classify(*args),
            )
            self.assertEqual(proof["scp_negotiation"], "not demonstrated")
            if args[-1]:
                self.assertIn("unexpected", proof["assessment"])


if __name__ == "__main__":
    unittest.main()
