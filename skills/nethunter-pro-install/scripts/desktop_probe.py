"""Read native Linux desktop facts as its session user; never start a session."""
import json
import os
from pathlib import Path
import platform
import subprocess


def packages():
    try:
        job = subprocess.run(['dpkg-query', '-W', '-f=${Package} ${Version}\n',
                              'phoc', 'phosh', 'python3-gi', 'libegl-mesa0'],
                             capture_output=True, text=True, timeout=10)
        return job.stdout.splitlines()
    except (OSError, subprocess.TimeoutExpired):
        return []


def probe_display():
    uid = os.getuid()
    if uid == 0:
        return {'status': 'not-tested', 'reason': 'Run as the existing desktop session user.'}
    address = os.environ.get('DBUS_SESSION_BUS_ADDRESS')
    if not address:
        runtime = os.environ.get('XDG_RUNTIME_DIR')
        socket = Path(runtime) / 'bus' if runtime else None
        if socket is None or not socket.is_socket():
            return {'status': 'not-tested', 'reason': 'No existing session bus was provided.'}
        address = 'unix:path=' + str(socket)
    if not address.startswith('unix:'):
        return {'status': 'not-tested', 'reason': 'Only an existing local Unix bus is sampled.'}
    try:
        import gi
        from gi.repository import Gio
        bus = Gio.DBusConnection.new_for_address_sync(address,
            Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT |
            Gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION, None, None)
        try:
            state = bus.call_sync('org.gnome.Mutter.DisplayConfig',
                '/org/gnome/Mutter/DisplayConfig', 'org.gnome.Mutter.DisplayConfig',
                'GetCurrentState', None, None,
                Gio.DBusCallFlags.NO_AUTO_START, 3000, None).unpack()
            monitors = []
            for spec, modes, properties in state[1]:
                current = next((mode for mode in modes if mode[6].get('is-current')), None)
                # Deliberately omit connector serial, vendor serial and raw D-Bus replies.
                monitors.append({'mode': None if current is None else
                    {'width': current[1], 'height': current[2], 'refresh_hz': current[3]}})
            logical = [{'scale': row[2], 'transform': row[3], 'primary': row[4]}
                       for row in state[2]]
            return {'status': 'observed', 'monitors': monitors, 'logical': logical,
                    'note': 'A disabled output or unsupported interface is not a display failure.'}
        finally:
            bus.close_sync(None)
    except Exception as error:
        return {'status': 'not-tested', 'reason': type(error).__name__,
                'note': 'Missing PyGObject, bus access or display interface; no settings changed.'}


def main():
    result = {'scope': 'Local read-only diagnostics; no waking, unlocking or reconfiguration.',
              'system': platform.system(), 'architecture': platform.machine(),
              'kernel': platform.release(), 'device_connected_or_modified': False}
    if platform.system() != 'Linux':
        result['desktop'] = {'status': 'not-tested', 'reason': 'Run on native Linux.'}
    else:
        values = {}
        try:
            for line in Path('/etc/os-release').read_text().splitlines():
                key, separator, value = line.partition('=')
                if separator and key in ('ID', 'VERSION_ID', 'PRETTY_NAME'):
                    values[key] = value.strip('"')
        except OSError:
            pass
        result.update(distribution=values, packages=packages(), desktop=probe_display())
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
