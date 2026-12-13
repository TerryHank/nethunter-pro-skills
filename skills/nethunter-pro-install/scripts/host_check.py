"""Read local preparation facts; no downloads, device access or policy gates."""
import argparse
import json
from pathlib import Path
import platform
import os
import shutil
import sys

PROFILES = {
    'android': (('adb',),),
    'fastboot': (('fastboot',),),
    'native': (('ssh',), ('scp', 'sftp')),
    'external': (('lsblk', 'diskutil', 'Get-Disk'),),
    'port': (('git',), ('make',), ('patch',), ('bc',), ('bison',), ('flex',),
             ('aarch64-linux-gnu-gcc', 'clang'), ('dtc',), ('fdtget',), ('cpio',)),
    'image': (('simg2img',), ('e2fsck',), ('mkbootimg',)),
    'wsl-usb': (('wsl',), ('usbipd',)),
}
TOOLS = tuple(dict.fromkeys(('adb', 'fastboot', 'ssh', 'scp', 'git', 'wsl', 'meson', 'ninja',
                            'gcc', 'dtc', 'patch', 'curl', 'gpg', 'tar', 'xz', 'zstd', 'unzip',
                            'depmod', 'modinfo', 'fdtput', 'img2simg', 'unpack_bootimg',
                            *(tool for profile in PROFILES.values() for group in profile for tool in group))))


def directory(path):
    path = Path(path).resolve(strict=True)
    if not path.is_dir():
        raise ValueError('Expected an existing directory: ' + str(path))
    return path


def disk_space(path):
    usage = shutil.disk_usage(path)
    return {'total': usage.total, 'used': usage.used, 'free': usage.free}


def scoped_tool(name, directories):
    extensions = ('.exe', '.com', '.bat', '.cmd', '') if os.name == 'nt' else ('',)
    for folder in directories:
        for ext in extensions:
            path = folder / (name + ext)
            if path.is_file() and os.access(path, os.X_OK):
                return str(path)
    return None


def inspect_host(workspace, profiles=(), tool_dirs=(), volumes=()):
    workspace = directory(workspace)
    tool_dirs = tuple(map(directory, tool_dirs))
    paths = {name: shutil.which(name) for name in TOOLS}
    resolved = {name: scoped_tool(name, tool_dirs) or paths[name] for name in TOOLS}
    powershell = paths.get('pwsh') or shutil.which('pwsh') or shutil.which('powershell')
    if os.name == 'nt' and powershell:
        # Get-Disk is a PowerShell cmdlet, not a standalone executable.
        resolved['Get-Disk'] = powershell + ' (verify Get-Disk in PowerShell)'
    disks = {}
    for spec in volumes:
        label, sep, path = spec.partition('=')
        if not label.strip() or not sep or not path or label in disks:
            raise ValueError('Each --volume needs a unique NAME=PATH value.')
        resolved_path = directory(path)
        disks[label] = {'path': str(resolved_path), **disk_space(resolved_path)}
    return {
        'scope': 'Local diagnostics only; select tools and space needs for the actual route.',
        'system': platform.system(), 'architecture': platform.machine(),
        'python': platform.python_version(),
        'workspace_bytes': disk_space(workspace),
        'additional_volumes': disks,
        'tools_on_path': {name: path is not None for name, path in paths.items()},
        'tool_candidates': {name: path for name, path in resolved.items() if path},
        'profiles': {profile: {'missing_candidates': [list(group) for group in PROFILES[profile]
                                                       if not any(resolved[name] for name in group)]}
                     for profile in profiles},
        'device_connected_or_modified': False,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--workspace', type=Path, default=Path.cwd())
    parser.add_argument('--profile', action='append', choices=PROFILES, default=[])
    parser.add_argument('--tool-dir', action='append', type=Path, default=[])
    parser.add_argument('--volume', action='append', metavar='NAME=PATH', default=[])
    args = parser.parse_args()
    try:
        result = inspect_host(args.workspace, args.profile, args.tool_dir, args.volume)
    except (OSError, ValueError) as error:
        print(json.dumps({'error': type(error).__name__,
                          'message': 'Check workspace, tool directories and NAME=PATH volumes.'}))
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == '__main__':
    sys.exit(main())
