#!/bin/sh
# Checks the installed system part on this machine (run after
# install-system.sh). Exits non-zero on the first failed check.
set -eu
bat=$(for d in /sys/class/power_supply/*; do
    [ -e "$d/charge_control_end_threshold" ] && echo "$d" && break
done)
[ -n "$bat" ] || { echo "FAIL: no battery with a charge limit"; exit 1; }
name=$(basename "$bat")

udevadm info "$bat" | grep -q 'CHARGE_LIMIT=' \
    || { echo "FAIL: udev did not import CHARGE_LIMIT for $name"; exit 1; }
echo "ok: udev imported CHARGE_LIMIT"

[ -w "$bat/charge_control_end_threshold" ] \
    || { echo "FAIL: limit file not writable by $(id -un)"; exit 1; }
echo "ok: limit file writable"

gdbus call --system --dest org.freedesktop.UPower \
    --object-path "/org/freedesktop/UPower/devices/battery_$name" \
    --method org.freedesktop.DBus.Properties.Get \
    org.freedesktop.UPower.Device ChargeThresholdSupported \
    | grep -q true \
    || { echo "FAIL: UPower does not offer the charge limit (no GNOME switch)"; exit 1; }
echo "ok: UPower offers the charge limit (GNOME switch available)"
