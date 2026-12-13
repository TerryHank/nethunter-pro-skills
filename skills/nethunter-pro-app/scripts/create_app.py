#!/usr/bin/env python3
"""Create an independent, editable Python/GTK 4 phone app. Does not touch a device."""
import argparse
import json
from pathlib import Path
import sys

SOURCE = Path(__file__).resolve().parents[1] / 'assets' / 'app'
sys.dont_write_bytecode = True
sys.path.insert(0, str(SOURCE))
from bundle import validate_meta, FILES


def create(folder, app_id, name, name_en):
    meta = dict(id=app_id, name_zh=name, name_en=name_en or name, version='0.1.0')
    validate_meta(meta)
    resources = [n for n in FILES if n != 'app.json']
    data = {n: (SOURCE / n).read_bytes() for n in resources}
    folder.mkdir(parents=True, exist_ok=False)
    for name, value in data.items():
        with (folder / name).open('xb') as f:
            f.write(value)
    with (folder / 'app.json').open('x', encoding='utf8', newline='\n') as f:
        f.write(json.dumps(meta, ensure_ascii=False, indent=2) + '\n')
    return meta


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    parser.add_argument('--id', required=True, dest='app_id', help='Stable reverse-DNS application ID')
    parser.add_argument('--name', required=True, help='Chinese display name')
    parser.add_argument('--name-en', help='English display name (defaults to the Chinese name)')
    args = parser.parse_args()
    try:
        meta = create(args.directory, args.app_id, args.name, args.name_en)
    except (OSError, ValueError) as exc:
        parser.exit(2, str(exc) + '\n')
    print(json.dumps(dict(directory=str(args.directory), app=meta), ensure_ascii=False))


if __name__ == '__main__':
    main()
