"""Verify the WT6670F image and replay its MCS-51 host command selectors offline.

This is deliberately scoped to the pinned stock build. It does not access
the controller, write files, emulate the analog front end or update firmware.
"""

import argparse
import hashlib
import json
import struct
from pathlib import Path

KERNEL_SHA = "9e1dd27da862934cc8844a4c787568e394f624e91613171e016fbe9de837586b"
PACKED_SHA = "f142c91a59e96f7bee3b0952ebc59b0ee858fcaf4a1922078cf22920647ccdb7"
CODE_SHA = "b71ffbe1b4173a4df12021976e1ac25f4fe13fa02c4a6d098eaef6e545e62449"


def require(condition, note):
    if not condition:
        raise ValueError(note)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def from_image(data):
    require(digest(data) == KERNEL_SHA, "Unexpected kernel build")
    # Two adjacent R_AARCH64_RELATIVE entries populate the name and data
    # pointers of one builtin_fw entry. Size is in the object, not the RELA table.
    offset = 0x24007D8
    addr, kind, name, addr2, kind2, blob = struct.unpack_from("<6Q", data, offset)
    require((kind, kind2, addr2 - addr) == (1027, 1027, 8), "Unexpected relocations")
    base = 0xFFFFFF8008080000
    name -= base
    require(
        data[name : name + 17] == b"WT6670F_QC3p.bin\x00", "Unexpected firmware name"
    )
    size = struct.unpack_from("<Q", data, addr - base + 16)[0]
    require(
        size == 5381 and 0 <= blob - base <= len(data) - size, "Invalid firmware range"
    )
    return data[blob - base : blob - base + size]


def records(raw):
    out = bytearray()
    pos = 0
    while pos < len(raw):
        size = raw[pos]
        item = raw[pos : pos + size + 5]
        require(
            len(item) == size + 5 and sum(item) % 256 == 0,
            "Bad record checksum or length",
        )
        pos += len(item)
        address = int.from_bytes(item[1:3], "big")
        if item[3] == 1:
            require(
                pos == len(raw) and size == 0 and address == 0, "Invalid end record"
            )
            return bytes(out)
        require(
            item[3] == 0 and size > 0 and address == len(out),
            "Unexpected record type or address",
        )
        out.extend(item[4:-1])
    raise ValueError("End record missing")


def from_ihex(text):
    lines = text.splitlines()
    require(
        0 < len(lines) < 1024 and all(line.startswith(":") for line in lines),
        "Invalid HEX envelope",
    )
    return records(b"".join(bytes.fromhex(line[1:]) for line in lines))


def branch(code, pc, selector, stops):
    """Step only the selector instructions checked in ReA/Rizin. No I/O."""
    a = carry = dptr = 0
    for _ in range(32):
        if pc in stops:
            return pc
        require(0 <= pc < len(code) - 2, "Out of bounds")
        op, b, c = code[pc : pc + 3]
        signed = b - 256 if b > 127 else b
        if op == 0xEF:  # MOV A,R7
            a = selector
            pc += 1
        elif op == 0xE5 and b == 0x24:  # host selector latch
            a = selector
            pc += 2
        elif op == 0x24 or (op == 0x25 and b == 0xE0):  # ADD immediate or accumulator
            total = a + (b if op == 0x24 else a)
            a, carry = total & 255, total > 255
            pc += 2
        elif op == 0x14:
            a = (a - 1) & 255
            pc += 1
        elif op == 0xB4:  # CJNE A,#immediate,rel
            carry = a < b
            disp = c - 256 if c > 127 else c
            pc += 3 + (disp if a != b else 0)
        elif op in (0x40, 0x50, 0x60, 0x70):
            take = {0x40: carry, 0x50: not carry, 0x60: a == 0, 0x70: a != 0}[op]
            pc += 2 + (signed if take else 0)
        elif op & 31 == 1:  # AJMP
            pc = ((pc + 2) & 0xF800) | ((op & 0xE0) << 3) | b
        elif op == 0x90:
            dptr = (b << 8) | c
            pc += 3
        elif op == 0x05 and b == 0x83:
            dptr = (dptr + 256) & 65535
            pc += 2
        elif op == 0x73:
            pc = (dptr + a) & 65535
        else:
            raise ValueError(f"Unsupported instruction at {pc:#x}")
    raise ValueError("Selector did not terminate")


def dispatch(code):
    def sweep(entry, stops, default):
        table = {}
        for selector in range(256):
            dest = branch(code, entry, selector, stops | {default})
            if dest != default:
                table[f"0x{selector:02x}"] = f"0x{dest:04x}"
        return table

    writes = sweep(
        0x91, {0xBF, 0xD4, 0xDB, 0xE7, 0x100, 0x10D, 0x130, 0x13F, 0x14C}, 0x160
    )
    modes = sweep(0xB67, {0xB76, 0xB7A, 0xB81, 0xB88}, 0xB8E)
    reads = sweep(0x692, {0x6AA, 0x6B5, 0x6C0, 0x6CB, 0x6D6, 0x6E1}, 0x6EC)
    return {
        "selectors_per_sweep": 256,
        "write_handlers": writes,
        "mode_handlers": modes,
        "special_reads": reads,
        "scope": "dispatch branches only; generic latch, peripherals and undocumented transports not modeled",
    }


def audit(packed):
    code = records(packed)
    require(
        digest(packed) == PACKED_SHA and len(code) == 4096 and digest(code) == CODE_SHA,
        "Unexpected controller build",
    )
    version = ((packed[81] & 15) << 8) | packed[82]
    require(
        int.from_bytes(code[62:64], "big") == version, "Controller version mismatch"
    )
    return {
        "controller": "WT6670F",
        "revision": f"0x{version:04x}",
        "packed_bytes": len(packed),
        "code_bytes": len(code),
        "packed_sha256": digest(packed),
        "code_sha256": digest(code),
        "dispatch": dispatch(code),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--image", type=Path)
    parser.add_argument("--ihex", type=Path)
    args = parser.parse_args()
    if not (args.image or args.ihex):
        parser.error("Supply --image or --ihex")
    builds = []
    if args.image:
        builds.append(from_image(args.image.read_bytes()))
    if args.ihex:
        builds.append(from_ihex(args.ihex.read_text(encoding="ascii")))
    require(builds[0] == builds[-1], "Firmware sources differ")
    print(json.dumps(audit(builds[0]), indent=2))
