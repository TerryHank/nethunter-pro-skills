"""Offline contract tests. Uses synthetic byte strings and disposable host files only."""
from pathlib import Path
import unittest
import tempfile
import subprocess
import gzip
import json
import hashlib
import struct
import sys
import re
import csv
import os

SKILL = Path(os.environ.get("PORT_SKILL_TEST_PATH", str(Path(__file__).resolve().parents[1] /
                                                            "skills/nethunter-pro-install")))
CLI = SKILL / "scripts/port_case.py"


def sparse():
    head = struct.pack("<I4H4I", 0xed26ff3a, 1, 0, 28, 12, 4096, 1024, 4, 0)
    def chunk(kind, n, payload=b""):
        return struct.pack("<2H2I", kind, 0, n, 12 + len(payload)) + payload
    return (head + chunk(0xCAC1, 1, bytes(4096)) + chunk(0xCAC2, 1, b"abcd")
            + chunk(0xCAC3, 1022) + chunk(0xCAC4, 0, bytes(4)))


def boot(version=3):
    raw = bytearray(8192)
    raw[:8] = b"ANDROID!"
    for offset, n in [(40, version), (20, 1580 if version == 3 else 1584), (12, 4096)]:
        struct.pack_into("<I", raw, offset, n)
    return bytes(raw)


class Cases(unittest.TestCase):
    def run_cli(self, op, path, code=0):
        job = subprocess.run([sys.executable, "-B", "-X", "utf8", str(CLI), op, str(path)],
                             capture_output=True, encoding="utf8", timeout=15)
        self.assertEqual(job.returncode, code, (job.stdout, job.stderr))
        return json.loads(job.stdout) if code != 2 else job.stderr

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.case = Path(temp.name) / "资料 with spaces"
        self.run_cli("init", self.case)
        self.desc = self.case / "case.json"
        self.obj = json.loads(self.desc.read_bytes())
        self.obj.update(device=dict(variant="variant-1", board="board-x", architecture="arm64",
                                    identity_evidence="local inspection", unique=True),
                        support_evidence="synthetic release", route="official", boot_access="unlocked",
                        slot_scheme="ab", user_data_plan="backup verified", preserve_user_data=True,
                        data_effect="preserve", goal="native", recovery_plan="independent rescue")
        self.img = self.case / "test.img"
        self.a = self.obj["artifacts"][0]
        self.a.update(file=self.img.name, variant="variant-1", role="boot", target="boot_a",
                      target_kind="partition", mode="bootloader-fastboot", slot="a", match=True,
                      source="signed test release", target_bytes=8192, recovery="verified original")
        self.use(boot())

    def use(self, data):
        self.img.write_bytes(data)
        self.a["sha256"] = hashlib.sha256(data).hexdigest()

    def review(self, *expected):
        self.desc.write_text(json.dumps(self.obj), encoding="utf8")
        prior = {p: p.read_bytes() for p in self.case.iterdir()}
        response = self.run_cli("review", self.case, 1 if expected else 0)
        self.assertEqual({p: p.read_bytes() for p in self.case.iterdir()}, prior)
        self.assertEqual({v["code"] for v in response["findings"]}, set(expected))
        return response

    def test_new_case_unknown_without_device(self):
        res = self.run_cli("review", self.case, 1)
        self.assertIn("identity", [r["code"] for r in res["findings"]])
        with (self.case/"checks.csv").open(encoding="utf-8-sig") as f:
            self.assertTrue(all(r[2]=="未测" for r in list(csv.reader(f))[1:]))

    def test_init_does_not_overwrite(self):
        self.desc.write_bytes(b'private note')
        self.run_cli("init",self.case,2)
        self.assertEqual(self.desc.read_bytes(),b'private note')

    def test_ab(self):
        self.assertEqual(self.review()["artifacts"][0]["bytes_for_comparison"],8192)

    def test_external_disk(self):
        self.obj.update(boot_access="supported",slot_scheme="unknown",data_effect="external")
        raw = bytearray(4096)
        raw[512:520]=b"EFI PART"
        self.use(bytes(raw))
        self.a.update(target="removable",role="disk",slot=None,mode="external",target_kind="disk")
        self.review()
        self.obj["data_effect"]="preserve"
        self.review("impact")

    def test_ab_alias_overlap(self):
        self.obj["artifacts"].append(dict(self.a,target="boot"))
        self.review("overlap")
        self.obj["artifacts"][1].update(target="boot_a",slot="b")
        self.review("slot","overlap")

    def test_separate_slots(self):
        self.obj["artifacts"].append(dict(self.a,target="boot_b",slot="b"))
        self.review()

    def test_non_ab(self):
        self.obj.update(slot_scheme="single",route="community")
        self.a.update(target="boot")
        self.review("slot")
        self.a.update(slot=None)
        self.review()

    def test_logical(self):
        self.a.update(target_kind="logical",mode=" Bootloader-fastboot  ",target="os_a",role="root")
        self.obj.update(slot_scheme="virtual-ab")
        self.use(sparse())
        self.review("mode","size")
        self.a.update(mode="fastbootd",target_bytes=4194304)
        self.review()

    def test_sparse_extents(self):
        self.use(sparse())
        res=self.review("size")
        self.assertEqual(res["artifacts"][0]["logical_bytes"],4194304)
        self.a.update(size_basis="expanded",expanded_bytes=42)
        self.review("length","size")

    def test_sparse_invalid(self):
        for data in (sparse()[:-1],sparse()[:10],sparse()+bytes(2),sparse()[:28]+bytes(400)):
            self.use(data)
            self.run_cli("inspect",self.img,2)
            self.review("file")

    def test_truncated_boot(self):
        for b in (b"ANDROID!"+bytes(33), b"VNDRBOOT"+bytes(60),boot()[:4096],boot(7),b""):
            self.use(b)
            self.review("file")

    def test_hash_changed(self):
        self.img.write_bytes(boot(4))
        self.review("hash")

    def test_archive_not_raw(self):
        self.use(gzip.compress(boot()))
        self.a["size_basis"]="raw"
        self.review("container","size")

    def test_device_mismatch(self):
        self.obj["device"]["unique"]=False
        self.a.update(variant="variant-2",match=False)
        self.review("identity","match","variant")

    def test_no_supported_path(self):
        self.obj.update(route="research",boot_access="locked")
        self.review("route","access")
        self.obj.update(route="unsupported",boot_access="unknown")
        self.review("route","access")

    def test_no_data_loss(self):
        self.obj["data_effect"]="erase"
        self.review("conflict")

    def test_preservation_and_shared_data(self):
        self.a.update(target="userdata",slot="shared",role="storage",target_bytes=4194304)
        self.use(sparse())
        self.review("conflict")
        self.a.update(target="/dev/by-name/metadata")
        self.review("conflict")

    def test_json_boolean(self):
        self.obj.update(preserve_user_data="true",data_effect="erase")
        self.review("schema")

    def test_section_alignment(self):
        raw=bytearray(boot())
        struct.pack_into("<II",raw,8,4095,1)
        self.use(raw)
        self.review("file")
        self.use(raw+bytes(4096))
        self.a.update(target_bytes=12288)
        self.review()

    def test_utf8_pipe(self):
        path = self.case.parent / "phone-📱"
        result = subprocess.run([sys.executable,"-B",str(CLI),"init",str(path)],capture_output=True,
                                env=dict(os.environ, PYTHONIOENCODING="gbk"),timeout=10)
        self.assertEqual(result.returncode,0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["created"],str(path))

    def test_ext_in_boot(self):
        x=bytearray(4096)
        x[1080:1082]=bytes.fromhex("53ef")
        self.use(x)
        self.review("layout")

    def test_compressed_provenance(self):
        self.obj['observations']=[dict(file="source.img.xz",role="download")]
        self.review()

    def test_vendor_header_bounds(self):
        raw=bytearray(8192)
        raw[:8]=b"VNDRBOOT"
        struct.pack_into("<II",raw,8,4,4096)
        struct.pack_into("<I",raw,24,4096)
        struct.pack_into("<I",raw,2096,2128)
        self.a.update(target="vendor_boot_a")
        self.use(raw)
        self.review()
        self.use(raw[:-1])
        self.review("file")

    def test_unsupported_input(self):
        self.desc.write_text("{}",encoding="utf8")
        self.run_cli("review",self.case,2)
        self.run_cli("inspect",self.case,2)

    def test_missing_artifact(self):
        self.img.unlink()
        self.review("file")

    def test_reference_links(self):
        for file in SKILL.rglob('*.md'):
            for n in re.findall(r'\]\(([^)]+)\)',file.read_text(encoding="utf8")):
                if not n.startswith("https://"):
                    self.assertTrue((file.parent/n).is_file(),n)


if __name__=="__main__":
    unittest.main(verbosity=2)
