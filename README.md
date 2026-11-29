# laptop-power

Small tools for an ASUS laptop on GNOME (Ubuntu 26.04).

- **ac-power-sync**: on battery, the built-in screen runs at 60 Hz with the
  power-saver profile; on the charger, 120 Hz with balanced. Runs as a systemd
  user service.
- **charge-limit**: show or set the battery charge limit without sudo.
  `charge-limit 60`, `charge-limit off` (100%), `charge-limit hold` (stop
  charging at the current level), or no argument to show the state. Also makes
  GNOME's own switch, Settings → Power → "Preserve Battery Health" (80%), work
  on this laptop.

## Install

```sh
./install.sh                    # user part: scripts, user services
sudo ./install-system.sh        # once: udev rule + hwdb entry
sh tests/check-installed.sh     # confirm the system part works
```

`install-system.sh` adds two files:

- `/etc/udev/hwdb.d/61-laptop-power-battery.hwdb` tells UPower the limit is
  80% and that this battery has no start threshold.
- `/etc/udev/rules.d/61-laptop-power-battery.rules` does UPower's limit lookup
  for batteries without a start threshold, which UPower's own rule skips. It
  also makes `charge_control_end_threshold` writable by your group.
  Anyone in that group (on Ubuntu, your own group, which only you are in)
  can then change the charge limit, and nothing else.
- The hwdb entry matches ASUS machines only.

Remove them with `sudo ./install-system.sh --uninstall`, and the user part
with `./install.sh --uninstall`.

## How charge-limit and the GNOME switch fit together

Setting a limit below 100 turns the GNOME switch on; 100 turns it off.
Flipping the switch in Settings sets 80% (or 100% when off). At each login,
`charge-limit-restore.service` re-applies the last value set with
`charge-limit`, unless the GNOME switch was toggled since (UPower's
`/var/lib/upower/charging-threshold-status` changed); then the switch wins.
Restore never flips the switch itself. `charge-limit` refuses to run under
sudo, since it saves your choice in your own config.

UPower puts back its own 80% whenever it starts (for example after a package
upgrade), so the restore service keeps running and re-applies your value each
time UPower appears.

The limit file is writable by your group, so any program running as you can
set any value the kernel accepts, including ones below the command's 20%
minimum.

## Bypass-style use

Above the limit, this laptop stops charging and runs from the charger; the
battery current reads 0. That keeps the battery out of the charge cycle, but
the battery still sits at whatever level it had. A full battery held at 100%
wears faster than one held around 80%, so let it drop to the limit once.

## Tests

```sh
python3 -m unittest discover -s tests
```

## License

GPL-3.0-or-later. See [LICENSE](LICENSE).
