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
    return {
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
