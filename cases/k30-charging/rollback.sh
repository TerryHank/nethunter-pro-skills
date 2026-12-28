#!/bin/sh
# Roll back only the wall controller on the verified K30 installation.
# Leave the gauge, charge thresholds, existing PD hook, and guards unchanged.
set -eu
case "${1:---check}" in
    --check|--restore) ;;
    *) echo 'use --check or --restore' >&2; exit 2 ;;
esac
test "$(id -u)" -eq 0
bin=/usr/local/sbin/k30-wall-charge
backup=/var/backups/k30-wall-20261228/k30-wall-charge.v31
unit=k30-wall-charge.service
check() { printf '%s  %s\n' "$1" "$2" | sha256sum -c -; }
check 085f57729f9cf7d1d247941a44812a027b841f4c7a452124ea6a4ad9f383288a "$bin"
check 8e89c17486ba91c5cac66d09e1e6cb721cc3ce5e6794af3dea53d8e7b547f8a5 "$backup"
check c334862477f94fed6ad236db606b0f49a2789ef541d30f792db912e4f746d1b8 "/etc/systemd/system/$unit"
systemctl is-active "$unit"
test "${1:---check}" = --restore || exit 0
# ExecStopPost of the active release unwinds a live QC session if needed.
work=$(mktemp -d /usr/local/sbin/.k30-restore.XXXXXXXX)
cp -p "$bin" "$work/current"
install -m0755 "$backup" "$work/prior"
systemctl stop "$unit"
recover() {
    systemctl stop "$unit"
    mv -f "$work/current" "$bin"
    systemctl start "$unit"
}
trap recover EXIT
test ! -e /run/k30-wall-qc2
test ! -e /run/k30-wall-owned.json
mv -f "$work/prior" "$bin"
systemctl start "$unit"
sleep 3
systemctl is-active "$unit"
check 8e89c17486ba91c5cac66d09e1e6cb721cc3ce5e6794af3dea53d8e7b547f8a5 "$bin"
trap - EXIT
rm -f -- "$work/current"
rmdir "$work"
