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
    for name in ('android-device-inventory','nethunter-pro-install','nethunter-pro-app'):
        with zipfile.ZipFile(ROOT/'dist'/(name+'.zip')) as archive:
            if archive.testzip() is not None:raise ValueError('Damaged ZIP: '+name)
            expected={p.relative_to(ROOT/'skills').as_posix():p.read_bytes()
                      for p in (ROOT/'skills'/name).rglob('*') if p.is_file() and '__pycache__' not in p.parts}
            if set(archive.namelist())!=set(expected):raise ValueError('Skill ZIP file list differs: '+name)
            for file,data in expected.items():
                if archive.read(file)!=data:raise ValueError('Skill ZIP content differs: '+file)
    if args.tests:
        for test in ('test_install_skill.py','test_diagnostics.py'):
            subprocess.run([sys.executable,'-B',str(ROOT/'tests'/test)],check=True)
    print(json.dumps({'verified_files':checked,'independent_skill_archives':3,
                      'offline_tests_run':args.tests,'device_access':False},indent=2))

if __name__=='__main__':main()
