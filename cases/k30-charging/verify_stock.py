"""Read-only cross-check for the MIUI 14.0.5.0.SJNCNXM Image and overlay."""

import argparse
import gzip
import hashlib
import json
import struct
from pathlib import Path

import capstone


def check(condition, note):
    if not condition:
        raise ValueError(note)


def verified(path, digest):
    blob = path.read_bytes()
    check(hashlib.sha256(blob).hexdigest() == digest, "Input SHA-256 mismatch")
    return blob


def overlay_fields(b):
    magic, length, off, strings = struct.unpack_from(">4I", b)
    check(magic == 0xD00DFEED and length <= len(b), "Unexpected FDT")
    fields = {}
    pump = {}
    nodes = []
    while off < length:
        tag = struct.unpack_from(">I", b, off)[0]
        off += 4
        if tag == 1:
            end = b.index(b"\0", off)
            nodes.append(b[off:end].decode())
            off = (end + 4) & ~3
        elif tag == 2:
            nodes.pop()
        elif tag == 3:
            n, k = struct.unpack_from(">II", b, off)
            off += 8
            name = b[strings + k : b.index(b"\0", strings + k)].decode()
            if nodes[-2:] == ["fragment@64", "__overlay__"]:
                fields[name] = b[off : off + n]
            elif nodes[-2:] == ["fragment@76", "__overlay__"]:
                pump[name] = b[off : off + n]
            off = (off + n + 3) & ~3
        elif tag == 9:
            break
        else:
            check(tag == 4, "Invalid FDT tag")
    check(
        fields["algorithm_name"].rstrip(b"\0") == b"SwitchCharging2",
        "Unexpected algorithm",
    )
    props = {
        k: int.from_bytes(fields[k], "big")
        for k in (
            "step_a",
            "step_b",
            "step_hy_down_a",
            "step_hy_down_b",
            "current_a",
            "current_b",
            "battery_cv",
            "ffc_cv",
            "ac_charger_input_current",
        )
    }
    props["enable_cv_step"] = "enable_cv_step" in fields
    props["qc2_icl"] = [
        v[0] for v in struct.iter_unpack(">I", fields["qcom,thermal-mitigation-qc2"])
    ]
    check(
        pump["compatible"] == b"xiaomi,cp-qc30\x00" and pump["status"] == b"okay\x00",
        "Unexpected charge pump policy",
    )
    props["cp_qc30"] = {
        k: int.from_bytes(v, "big")
        for k, v in pump.items()
        if k.startswith("mi,qc3") and len(v) == 4
    }
    props["pps"] = {
        k: int.from_bytes(v, "big")
        for k, v in fields.items()
        if k.startswith("xm_pps") and len(v) == 4
    }
    return props


def audit(image, overlay):
    evidence = json.loads(
        Path(__file__).with_name("rea-config.json").read_text(encoding="utf8")
    )
    blob = verified(image, evidence["image_sha256"])
    dt = verified(overlay, evidence["overlay_sha256"])
    config = gzip.decompress(blob[26933472:26968178])
    check(
        hashlib.sha256(config).hexdigest() == evidence["config_sha256"],
        "IKCONFIG does not match ReA",
    )
    for k, val in evidence["options"].items():
        check((k + "=" + val).encode() in config.splitlines(), k)
    arm = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_LITTLE_ENDIAN)

    def insn(offset):
        item = next(arm.disasm(blob[offset : offset + 4], offset))
        return item.mnemonic, item.op_str

    # Image file offsets, not runtime addresses. Pinned to this image only.
    sites = {
        0xF03D20: "cbz",
        0xF03D24: "mov",
        0xF03D54: "mov",
        0xF03D58: "movk",
        0xF03E38: "cmp",
        0xF03E80: "cmp",
        0xF1A04C: "cmp",
        0xF1A310: "cmp",
        0xF1A240: "cmp",
        0xF1A248: "ldrb",
        0xF1A254: "cinc",
        0xF1A278: "bl",
        0xF0F060: "mov",
        0xF0F064: "movk",
        0xF0F068: "movk",
        0xF0F070: "movk",
    }
    for off, mnemonic in sites.items():
        check(insn(off)[0] == mnemonic, hex(off))

    def const(off):
        return int(insn(off)[1].split("#", 1)[1].split(",")[0], 0)

    def pair(lo, hi):
        return const(lo) + (const(hi) << 16)

    values = {
        "switch_qc2_input_ua": pair(0xF0F060, 0xF0F064),
        "switch_qc2_battery_candidate_ua": pair(0xF0F068, 0xF0F070),
        "optional_cv_taper_ua": 2**32 - pair(0xF03D54, 0xF03D58),
        "optional_cv_margin_uv": -const(0xF03D24),
        "direct_charge_soc_cmp": [const(0xF1A04C), const(0xF1A310)],
        "qc2_recheck_cmp": const(0xF1A240),
    }
    check(
        values["switch_qc2_input_ua"] == 1500000
        and values["switch_qc2_battery_candidate_ua"] == 2400000,
        "Unexpected QC2 constants",
    )
    check(
        values["direct_charge_soc_cmp"] == [89, 89], "Direct-charge condition mismatch"
    )
    # Direct, version-pinned references to diagnostic strings. Check both
    # instructions and the resolved data. A reference doesn't imply execution.
    refs = {
        "pps_capability": (0xF26A30, 0xF26A3C, b"pps support"),
        "pps_fallback": (0xF27820, 0xF27828, b"switching charger"),
        "pump_input_high": (0xF2A890, 0xF2A898, b"vbus is too high"),
        "pump_input_low": (0xF2AD40, 0xF2AD48, b"vbus is too low"),
        "pump_input_ok": (0xF2ADB0, 0xF2ADB8, b"vbus is ok"),
        "near_constant_voltage": (0xF2B7C4, 0xF2B7D4, b"sw_near_cv"),
        "pump_taper": (0xF2B8A4, 0xF2B8AC, b"fc2_taper_timer"),
        "qc3_fallback": (0xF2BA1C, 0xF2BA24, b"switching charger"),
        "qc3p_fallback": (0xF2BAB4, 0xF2BABC, b"switching charger"),
        "main_charger": (0xF2BDE8, 0xF2BDF0, b"Move to switch"),
        "qc2_low_voltage": (0xF2CB00, 0xF2CB0C, b"qc20 5V"),
    }
    evidence_sites = {}
    for label, (page, add, token) in refs.items():
        op, operands = insn(page)
        op2, operands2 = insn(add)
        reg = operands.split(",")[0]
        check(
            op == "adrp" and op2 == "add" and operands2.split(", ")[:2] == [reg, reg],
            label,
        )
        addr = const(page) + const(add)
        check(token in blob[addr : addr + 180].split(b"\x00", 1)[0], label)
        evidence_sites[label] = {"code": hex(add), "data": hex(addr)}
    return {
        "direct_charge_references": evidence_sites,
        "kernel": evidence["version"],
        "switch_charging": values,
        "overlay": overlay_fields(dt),
    }


if __name__ == "__main__":
    args = argparse.ArgumentParser()
    args.add_argument("image", type=Path)
    args.add_argument("overlay", type=Path)
    opts = args.parse_args()
    print(json.dumps(audit(opts.image, opts.overlay), indent=2))
