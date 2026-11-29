#!/bin/sh
# User part of laptop-power: scripts to ~/.local/bin, systemd user units.
set -eu
here=$(cd "$(dirname "$(readlink -f "$0")")" && pwd)
bin=$HOME/.local/bin
units=${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user

if [ "${1-}" = "--uninstall" ]; then
    systemctl --user disable --now ac-power-sync.service \
        charge-limit-restore.service 2>/dev/null || true
    rm -f "$bin/ac-power-sync" "$bin/charge-limit" \
        "$units/ac-power-sync.service" "$units/charge-limit-restore.service"
    systemctl --user daemon-reload
    echo "removed; your saved limit stays in ~/.config/charge-limit"
    exit 0
fi
[ $# -eq 0 ] || { echo "usage: $0 [--uninstall]" >&2; exit 2; }

install -d "$bin" "$units"
install -m 0755 "$here/ac-power-sync" "$here/charge-limit" "$bin/"
install -m 0644 "$here/systemd/ac-power-sync.service" \
    "$here/systemd/charge-limit-restore.service" "$units/"
systemctl --user daemon-reload
systemctl --user enable ac-power-sync.service charge-limit-restore.service
systemctl --user restart ac-power-sync.service charge-limit-restore.service
echo "installed; charge-limit-restore runs at each login"
