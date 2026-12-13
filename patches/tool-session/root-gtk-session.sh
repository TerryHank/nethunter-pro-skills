#!/bin/bash
set -eu
app=$1
case "$app" in hijacker|nethunter) ;; *) exit 2 ;; esac
caller_runtime=${XDG_RUNTIME_DIR:-/run/user/${SUDO_UID:-1000}}
case "${WAYLAND_DISPLAY:-wayland-0}" in
  /*) display=$WAYLAND_DISPLAY ;;
  *) display=$caller_runtime/${WAYLAND_DISPLAY:-wayland-0} ;;
esac
install -d -m700 -o root -g root /run/cezanne-tool-session
runtime=$(mktemp -d "/run/cezanne-tool-session/$app.XXXXXX")
export XDG_RUNTIME_DIR="$runtime" WAYLAND_DISPLAY="$display"
unset DBUS_SESSION_BUS_ADDRESS DBUS_SESSION_BUS_PID AT_SPI_BUS_ADDRESS
cd "/usr/lib/in.fossfrog.$app"
exec /usr/bin/dbus-run-session --dbus-daemon=/usr/local/libexec/cezanne-tool-dbus -- /usr/bin/python3 "$app.py"
