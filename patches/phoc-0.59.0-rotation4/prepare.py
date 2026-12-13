"""Prepare the pinned, editable Phoc source; optionally build without installing."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tarfile

HERE = Path(__file__).resolve().parent


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def prepare(destination):
    manifest = json.loads((HERE/'sources.json').read_text(encoding='utf-8'))
    for name, expected in manifest['package_inputs'].items():
        if digest(HERE/name) != expected:
            raise ValueError('Input checksum mismatch: '+name)
    destination = destination.resolve()
    destination.mkdir(parents=True, exist_ok=False)
    with tarfile.open(HERE/'upstream/phoc_0.59.0.orig.tar.xz', 'r:xz') as archive:
        # The pinned archive contains ordinary files and directories only.
        for member in archive:
            target = destination/member.name
            if not target.resolve().is_relative_to(destination):
                raise ValueError('Archive path outside destination')
            if member.isdir():
                target.mkdir(parents=True, exist_ok=True)
            elif member.isfile():
                target.parent.mkdir(parents=True, exist_ok=True)
                with archive.extractfile(member) as source, target.open('xb') as output:
                    shutil.copyfileobj(source, output)
                target.chmod(member.mode & 0o777)
            else:
                raise ValueError('Unexpected archive member type')
    source = destination/'phoc-0.59.0'
    for patch in ('distribution.patch', 'rotation4.patch'):
        command = ['git', '-c', 'core.autocrlf=false', 'apply']
        subprocess.run([*command, '--check', str(HERE/patch)], cwd=source, check=True)
        subprocess.run([*command, str(HERE/patch)], cwd=source, check=True)
    for name, expected in manifest['patched_files'].items():
        if digest(source/name) != expected:
            raise ValueError('Prepared source differs from tested input: '+name)
    return source


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True, help='New work directory')
    parser.add_argument('--build', action='store_true', help='Run Meson/Ninja, never install')
    parser.add_argument('--jobs', type=int, default=2)
    args = parser.parse_args()
    if args.jobs < 1:
        parser.error('--jobs must be positive')
    source = prepare(args.out)
    if args.build:
        subprocess.run(['meson', 'setup', 'build', '--buildtype=release',
                        '--prefix=/opt/phoc-rotation4', '-Ddefault_library=static',
                        '-Dembed-wlroots=enabled', '-Dtests=true', '-Dgtk_doc=false',
                        '-Dman=false', '-Dsysprof=disabled', '-Ddtrace=disabled'],
                       cwd=source, check=True)
        subprocess.run(['ninja', '-C', 'build', '-j', str(args.jobs)], cwd=source, check=True)
    print(json.dumps({'source': str(source), 'matched_tested_source': True,
                      'installed_or_restarted_desktop': False}, indent=2))


if __name__ == '__main__':
    main()
