"""Read local preparation facts; no downloads, device access or policy gates."""
import argparse
import json
from pathlib import Path
import platform
import shutil
import sys


def inspect_host(workspace):
    workspace = Path(workspace).resolve(strict=True)
    if not workspace.is_dir():
        raise ValueError('workspace must be an existing directory')
    usage = shutil.disk_usage(workspace)
    return {
        'scope': 'Local diagnostics only; select tools and space needs for the actual route.',
        'system': platform.system(), 'architecture': platform.machine(),
        'python': platform.python_version(),
        'workspace_bytes': {'total': usage.total, 'used': usage.used, 'free': usage.free},
        'tools_on_path': {name: shutil.which(name) is not None for name in
                          ('adb', 'fastboot', 'ssh', 'scp', 'git', 'wsl',
                           'meson', 'ninja', 'gcc', 'dtc', 'patch')},
        'device_connected_or_modified': False,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--workspace', type=Path, default=Path.cwd())
    args = parser.parse_args()
    try:
        result = inspect_host(args.workspace)
    except (OSError, ValueError) as error:
        print(json.dumps({'error': type(error).__name__,
                          'message': 'Workspace is missing, inaccessible or not a directory.'}))
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == '__main__':
    sys.exit(main())
