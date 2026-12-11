#!/usr/bin/env bash
# Install/refresh this directory's unit as the user-level dsh-web service and
# restart it. Changes to the canonical unit are picked up by daemon-reload.
set -euo pipefail
here=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
unit_dir="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
mkdir -p "$unit_dir"
ln -vrsf "$here/dsh-web.service" "$unit_dir/dsh-web.service"
systemctl --user daemon-reload
systemctl --user enable dsh-web.service
systemctl --user restart dsh-web.service
systemctl --user --no-pager status dsh-web.service || true
