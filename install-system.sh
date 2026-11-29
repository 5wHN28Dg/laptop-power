#!/bin/sh
# System part of laptop-power. Run once with sudo from the repository:
#   sudo ./install-system.sh            install
#   sudo ./install-system.sh --uninstall
set -eu

RULE=/etc/udev/rules.d/61-laptop-power-battery.rules
HWDB=/etc/udev/hwdb.d/61-laptop-power-battery.hwdb
here=$(cd "$(dirname "$(readlink -f "$0")")" && pwd)

if [ "$(id -u)" -ne 0 ]; then
    echo "run with sudo" >&2
    exit 1
fi

reload() {
    systemd-hwdb update
    udevadm control --reload
    udevadm trigger --action=change --subsystem-match=power_supply
    udevadm settle
    # UPower reads the charge limit settings when it starts.
    systemctl try-restart upower.service
}

if [ "${1-}" = "--uninstall" ]; then
    rm -f "$RULE" "$RULE.tmp" "$HWDB"
    reload
    echo "removed $RULE and $HWDB (the limit file stays writable until reboot)"
    exit 0
fi
[ $# -eq 0 ] || { echo "usage: $0 [--uninstall]" >&2; exit 2; }

user=${SUDO_USER:-}
if [ -z "$user" ] || [ "$user" = root ]; then
    echo "run with sudo from your own account, so the rule uses your group" >&2
    exit 1
fi
group=$(id -gn "$user")
case $group in
    *[!A-Za-z0-9_.-]*|'') echo "unexpected group name: $group" >&2; exit 1 ;;
esac

install -d -m 0755 /etc/udev/rules.d /etc/udev/hwdb.d
trap 'rm -f "$RULE.tmp"' EXIT
sed "s/@GROUP@/$group/g" "$here/system/61-laptop-power-battery.rules.in" > "$RULE.tmp"
chmod 0644 "$RULE.tmp"
mv "$RULE.tmp" "$RULE"
install -m 0644 "$here/system/61-laptop-power-battery.hwdb" "$HWDB"
reload
echo "installed $RULE (group $group) and $HWDB"
