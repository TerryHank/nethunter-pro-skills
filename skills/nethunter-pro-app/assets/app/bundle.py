#!/usr/bin/env python3
"""Local release helper for this user-owned app. No root, no package or service changes."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sys
import tempfile
import xml.etree.ElementTree as ET
import zipfile

ROOT = Path(__file__).resolve().parent
RUNTIME = ('app.json', 'app.py', 'model.py', 'icon.svg')
FILES = (*RUNTIME, 'smoke.py', 'bundle.py')


def validate_meta(meta):
    app_id = meta.get('id')
    if not isinstance(app_id, str) or len(app_id) > 255 or not re.fullmatch(
            r'[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)+', app_id):
        raise ValueError('Use a reverse-DNS app ID with letters, underscores and digits')
    for key in ('name_zh', 'name_en', 'version'):
        field = meta.get(key)
        if not isinstance(field, str) or not field.strip() or any(ord(c) < 32 for c in field):
            raise ValueError('Invalid metadata field ' + key)
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9.+_-]*', meta['version']):
        raise ValueError('Invalid version')


def source_files():
    files = {}
    for name in FILES:
        path = ROOT / name
        if path.is_symlink() or not path.is_file():
            raise ValueError('Expected a regular file: ' + name)
        files[name] = path.read_bytes()
        if name.endswith('.py'):
            compile(files[name], name, 'exec')
    if not ET.fromstring(files['icon.svg']).tag.endswith('svg'):
        raise ValueError('Invalid icon')
    return files


def digest(files):
    return {n: hashlib.sha256(b).hexdigest() for n, b in files.items()}


def fingerprint(files):
    return hashlib.sha256(json.dumps(digest(files), sort_keys=True).encode()).hexdigest()[:20]


def local_data():
    raw = os.environ.get('XDG_DATA_HOME', '')
    return Path(raw) if os.path.isabs(raw) else Path.home() / '.local' / 'share'


def entry(meta, app_dir):
    script = str(app_dir / 'current' / 'app.py')
    if any(q in script for q in ('\n', '\r', '\x00')):
        raise ValueError('Invalid install directory')
    # Desktop Entry Exec quoting is independent of shell quoting.
    path = re.sub(r'(["\\\x60$])', r'\\\1', script).replace('%', '%%').replace('\\', '\\\\')
    def esc(n):
        return meta[n].strip().replace('\\', '\\\\')
    return ('[Desktop Entry]\nType=Application\nName=' + esc('name_zh') +
            '\nName[zh_CN]=' + esc('name_zh') + '\nName[en]=' + esc('name_en') +
            '\nExec=/usr/bin/python3 -B "' + path + '"\nIcon=' + meta['id'] +
            '\nTerminal=false\nCategories=Utility;\nStartupNotify=true\n'
            'X-Purism-FormFactor=Mobile;Workstation;\n').encode()


def exists(f):
    return os.path.lexists(f)


def same_link(p, target):
    return p.is_symlink() and os.readlink(p) == str(target)


def replace_link(p, target):
    with tempfile.TemporaryDirectory(dir=p.parent, prefix='.switch-') as tmp:
        link = Path(tmp) / 'link'
        link.symlink_to(target)
        os.replace(link, p)


def verify_release(base, release, app_id):
    if not re.fullmatch('[0-9a-f]{20}', release):
        raise ValueError('Unexpected release name')
    folder = base / release
    if folder.is_symlink() or not folder.is_dir():
        raise ValueError('Unexpected release path')
    required = set(RUNTIME) | {app_id + '.desktop'}
    if {p.name for p in folder.iterdir()} != required:
        raise ValueError('Release contents changed')
    data = {}
    for n in required:
        f = folder / n
        if f.is_symlink() or not f.is_file():
            raise ValueError('Invalid installed file ' + n)
        data[n] = f.read_bytes()
    if fingerprint(data) != release or json.loads(data['app.json'])['id'] != app_id:
        raise ValueError('Installed release differs from its recorded content')
    return data


def manage(action, meta, files):
    if not sys.platform.startswith('linux'):
        raise ValueError('Install and manage on the target Linux desktop, as the desktop user')
    app_id = meta['id']
    root = local_data()
    base = root / 'phone-apps' / app_id
    current = base / 'current'
    previous = base / 'previous'
    desktop = app_id + '.desktop'
    entries = {root / 'applications' / desktop: current / desktop,
               root / 'icons/hicolor/scalable/apps' / (app_id + '.svg'): current / 'icon.svg'}
    if base.is_symlink():
        raise ValueError('Unexpected application directory link')
    for link, dest in entries.items():
        if exists(link) and not same_link(link, dest):
            raise ValueError('Existing launcher or icon belongs to another install')
    old = None
    if exists(base):
        if not base.is_dir() or not current.is_symlink():
            raise ValueError('Unmanaged application directory')
        old = os.readlink(current)
        verify_release(base, old, app_id)
        if exists(previous):
            if not previous.is_symlink():
                raise ValueError('Unexpected previous version')
            verify_release(base, os.readlink(previous), app_id)
    elif action != 'install':
        raise ValueError('Not installed')
    if action == 'uninstall':
        # Only remove releases that still match the stored content identifier.
        releases = [f.name for f in base.iterdir() if f.name not in ('current', 'previous')]
        for n in releases:
            verify_release(base, n, app_id)
        for link in entries:
            link.unlink(missing_ok=True)
        previous.unlink(missing_ok=True)
        current.unlink()
        for n in releases:
            for f in (*RUNTIME, desktop):
                (base / n / f).unlink()
            (base / n).rmdir()
        base.rmdir()
        print('Removed application. User state preserved.')
        return
    if action == 'verify':
        if not all(same_link(k, v) and k.is_file() for k, v in entries.items()):
            raise ValueError('Missing launcher or icon')
        print('Verified', app_id, old)
        return
    if action == 'rollback':
        if not previous.is_symlink():
            raise ValueError('No previous version')
        new = os.readlink(previous)
    else:
        if not Path('/usr/bin/python3').is_file():
            raise ValueError('System Python not available')
        data = {n: files[n] for n in RUNTIME}
        data[desktop] = entry(meta, base)
        new = fingerprint(data)
        base.mkdir(mode=0o700, parents=True, exist_ok=True)
        if not exists(base / new):
            stage = Path(tempfile.mkdtemp(prefix='.release-', dir=base))
            try:
                for name, content in data.items():
                    (stage / name).write_bytes(content)
                stage.rename(base / new)
            finally:
                if stage.exists():
                    shutil.rmtree(stage)
        verify_release(base, new, app_id)
    linked = []
    previous_target = os.readlink(previous) if previous.is_symlink() else None
    try:
        for link, dest in entries.items():
            link.parent.mkdir(parents=True, exist_ok=True)
            if not exists(link):
                link.symlink_to(dest)
                linked.append(link)
        if old is not None and old != new:
            replace_link(previous, old)
        replace_link(current, new)
    except Exception:
        for link in linked:
            link.unlink(missing_ok=True)
        if previous_target is None:
            previous.unlink(missing_ok=True)
        else:
            replace_link(previous, previous_target)
        if old is None:
            for n in (*RUNTIME, desktop):
                (base / new / n).unlink(missing_ok=True)
            (base / new).rmdir()
            base.rmdir()
        raise
    print(app_id, action, new, 'previous', old)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['check', 'pack', 'install', 'verify', 'rollback', 'uninstall'])
    parser.add_argument('--out', type=Path, default=ROOT / 'dist')
    args = parser.parse_args()
    try:
        files = source_files()
        meta = json.loads(files['app.json'])
        validate_meta(meta)
        if args.action == 'pack':
            args.out.mkdir(exist_ok=True, parents=True)
            name = meta['id'] + '-' + meta['version'] + '.zip'
            path = args.out / name
            with zipfile.ZipFile(path, 'x', zipfile.ZIP_DEFLATED) as z:
                for file, data in files.items():
                    z.writestr(meta['id'] + '/' + file, data)
                z.writestr(meta['id'] + '/release.sha256.json', json.dumps(digest(files), indent=2))
            with zipfile.ZipFile(path) as z:
                if z.testzip() is not None or any(z.read(meta['id']+'/'+n) != b for n,b in files.items()):
                    raise ValueError('Archive verification failed')
            print(hashlib.sha256(path.read_bytes()).hexdigest(), path)
            return
        manifest = ROOT / 'release.sha256.json'
        if manifest.exists() and json.loads(manifest.read_bytes()) != digest(files):
            raise ValueError('Release files changed. Use the editable project to build a new version.')
        if args.action == 'check':
            print(meta['id'], meta['version'], 'source OK')
        else:
            manage(args.action, meta, files)
    except (ValueError, OSError, SyntaxError, ET.ParseError) as err:
        parser.exit(2, str(err)+'\n')


if __name__ == '__main__':
    main()
