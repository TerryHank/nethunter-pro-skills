"""Verify local release hashes and independent Skill ZIPs; optionally run offline tests."""
import argparse, hashlib, json
from pathlib import Path
import subprocess, sys, zipfile

ROOT=Path(__file__).resolve().parent.parent

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--tests',action='store_true')
    args=parser.parse_args()
    checked=0
    for line in (ROOT/'SHA256SUMS').read_text(encoding='utf-8').splitlines():
        expected,name=line.split('  ',1)
        path=(ROOT/name).resolve()
        if not path.is_relative_to(ROOT) or not path.is_file():
            raise ValueError('Missing or external release file: '+name)
        if hashlib.sha256(path.read_bytes()).hexdigest()!=expected:
            raise ValueError('Checksum mismatch: '+name)
        checked+=1
    skills = ROOT / 'skills'
    expected = {p.relative_to(skills).as_posix(): p.read_bytes()
                for p in skills.rglob('*') if p.is_file() and '__pycache__' not in p.parts}
    names = ('android-device-inventory', 'nethunter-pro-install', 'nethunter-pro-app')
    for name in (*names, 'nethunter-pro-starter'):
        entries = expected if name == 'nethunter-pro-starter' else {
            p: data for p, data in expected.items() if p.startswith(name + '/')}
        with zipfile.ZipFile(ROOT / 'dist' / (name + '.zip')) as archive:
            if archive.testzip() is not None:
                raise ValueError('Damaged ZIP: ' + name)
            if sorted(archive.namelist()) != sorted(entries):
                raise ValueError('Skill ZIP file list differs: ' + name)
            for path, data in entries.items():
                if archive.read(path) != data:
                    raise ValueError('Skill ZIP content differs: ' + path)
    if args.tests:
        for test in ('test_install_skill.py','test_diagnostics.py','test_install_sop.py'):
            subprocess.run([sys.executable,'-B',str(ROOT/'tests'/test)],check=True)
    print(json.dumps({'verified_files':checked,'independent_skill_archives':3, 'starter_archive_verified':True,
                      'offline_tests_run':args.tests,'device_access':False},indent=2))

if __name__=='__main__':main()
