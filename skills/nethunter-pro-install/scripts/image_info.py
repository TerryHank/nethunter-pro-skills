"""Read-only file inspection. Never decompress, mount or invoke a device tool."""
import hashlib
import os
from pathlib import Path
import stat
import struct
import zipfile


def sparse_size(stream, size):
    """Validate v1 chunk framing and return logical bytes. No CRC/signature test."""
    stream.seek(0)
    hdr = stream.read(28)
    if len(hdr) != 28:
        raise ValueError("稀疏映像头被截断")
    _, major, minor, fh, ch, block, total, count, _ = struct.unpack("<I4H4I", hdr)
    if major != 1 or minor or fh < 28 or ch < 12 or not block or block % 4:
        raise ValueError("稀疏映像版本或头结构不支持")
    if not total or not count or fh + count * ch > size:
        raise ValueError("稀疏映像块数或文件长度无效")
    stream.seek(fh)
    blocks = 0
    for _ in range(count):
        start = stream.tell()
        entry = stream.read(12)
        if len(entry) != 12:
            raise ValueError("稀疏映像块头被截断")
        kind, _, units, length = struct.unpack("<2H2I", entry)
        want = {0xCAC1: block * units, 0xCAC2: 4, 0xCAC3: 0, 0xCAC4: 4}.get(kind)
        if want is None or length != ch + want or start + length > size:
            raise ValueError("稀疏映像块类型或长度错误")
        if kind == 0xCAC4 and units:
            raise ValueError("校验块不能占用输出数据块")
        blocks += units
        stream.seek(start + length)
    if blocks != total or stream.tell() != size:
        raise ValueError("稀疏映像逻辑块合计不符或包含未解释的尾部")
    return total * block


def check_boot_header(head, size):
    """Check basic lower bounds from AOSP mkbootimg. Not a complete boot parser."""
    def word(offset):
        return struct.unpack_from("<I", head, offset)[0]

    def extent(page, *segments):
        if not page:
            raise ValueError("页大小为零")
        end = 0
        for length in segments:
            if length:
                end = ((end + page - 1) // page) * page + length
        return end

    if len(head) < 44:
        raise ValueError("启动头被截断")
    if head.startswith(b"VNDRBOOT"):
        minimum = {3: 2112, 4: 2128}.get(word(8))
        if not minimum or size < minimum or word(2096) < minimum:
            raise ValueError("厂商启动头版本未知或长度不足")
        if extent(word(12), word(2096), word(24), word(2100)) > size:
            raise ValueError("厂商启动段长度与文件不符")
    else:
        version = word(40)
        minimum = {0: 1632, 1: 1648, 2: 1660, 3: 1580, 4: 1584}.get(version)
        if not minimum or size < minimum:
            raise ValueError("启动头版本未知或长度不足")
        if version >= 3:
            header, page, segments = word(20), 4096, (word(8), word(12))
        else:
            header = word(1644) if version else minimum
            page, segments = word(36), (word(8), word(16), word(24))
        if not any(segments) or header < minimum or extent(page, header, *segments) > size:
            raise ValueError("启动映像的头部或数据段长度异常")


def inspect_image(file):
    path = Path(file)
    if not stat.S_ISREG(path.stat().st_mode):
        raise ValueError("仅接受普通文件，不能读取设备节点")
    with path.open("rb") as stream:
        st = os.fstat(stream.fileno())
        if not st.st_size:
            raise ValueError("映像为空")
        head = stream.read(4096)
        kind, logical = "unclassified", None
        magics = ((b"\x1f\x8b", "gzip"), (b"\xfd7zXZ\0", "xz"),
                  (b"\x28\xb5\x2f\xfd", "zstd"), (b"BZh", "bzip2"),
                  (b"PK\x03\x04", "zip"), (b"7z\xbc\xaf\x27\x1c", "7z"),
                  (b"\x04\x22\x4d\x18", "lz4"), (b"\x02\x21\x4c\x18", "lz4-legacy"))
        for magic, label in magics:
            if head.startswith(magic):
                kind = label
                break
        if head[:4] == b"\x3a\xff\x26\xed":
            kind = "android-sparse"
            logical = sparse_size(stream, st.st_size)
        elif kind == "unclassified":
            if head.startswith((b"ANDROID!", b"VNDRBOOT")):
                kind = "android-boot-magic" if head.startswith(b"ANDROID!") else "vendor-boot-magic"
                check_boot_header(head, st.st_size)
                logical = st.st_size
            elif head[257:262] == b"ustar":
                kind = "tar"
            elif head.startswith((b"070701", b"070702")):
                kind = "cpio"
            elif head[512:520] == b"EFI PART" or head[510:512] == b"\x55\xaa":
                kind = "possible-whole-disk"
                logical = st.st_size
            elif head[1080:1082] == b"\x53\xef":
                kind = "ext-family-magic"
                logical = st.st_size
            elif zipfile.is_zipfile(stream):
                kind = "zip"
        stream.seek(0)
        digest = hashlib.sha256()
        for data in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(data)
        current = path.stat()
        if (current.st_size, current.st_mtime_ns, current.st_ino) != (st.st_size, st.st_mtime_ns, st.st_ino):
            raise ValueError("校验期间文件发生变化，请重新核对")
    return {"format_hint": kind, "file_bytes": st.st_size, "logical_bytes": logical,
            "sha256": digest.hexdigest()}
