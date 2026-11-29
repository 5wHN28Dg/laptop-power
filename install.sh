#!/bin/sh
# User part of laptop-power: scripts to ~/.local/bin, systemd user units.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
bin=$HOME/.local/bin
units=${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user

install -d "$bin" "$units"
install -m 0755 "$here/ac-power-sync" "$here/charge-limit" "$bin/"
install -m 0644 "$here/systemd/ac-power-sync.service" \
    "$here/systemd/charge-limit-restore.service" "$units/"
systemctl --user daemon-reload
systemctl --user enable ac-power-sync.service charge-limit-restore.service
systemctl --user restart ac-power-sync.service
echo "installed; charge-limit-restore runs at each login"
