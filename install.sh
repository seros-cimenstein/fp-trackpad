#!/usr/bin/env bash
# Install fp-trackpad.
#   ./install.sh             put the command in /usr/local/bin
#   ./install.sh --service   also start it now and at every boot
#   ./install.sh --uninstall remove everything again
set -euo pipefail
cd "$(dirname "$0")"

BIN=/usr/local/bin/fp-trackpad
UNIT=/etc/systemd/system/fp-trackpad.service

if [[ ${1:-} == --uninstall ]]; then
  sudo systemctl disable --now fp-trackpad.service 2>/dev/null || true
  sudo rm -f "$BIN" "$UNIT"
  sudo systemctl daemon-reload
  echo "Removed fp-trackpad."
  exit 0
fi

missing=()
for mod in numpy evdev validitysensor; do
  python3 -c "import $mod" 2>/dev/null || missing+=("$mod")
done
if (( ${#missing[@]} )); then
  echo "Missing Python packages: ${missing[*]}"
  echo
  echo "Arch:          yay -S python-validity python-evdev python-numpy"
  echo "Ubuntu/Debian: sudo add-apt-repository ppa:uunicorn/open-fprintd"
  echo "               sudo apt install python3-validity python3-evdev python3-numpy"
  echo "Fedora:        sudo dnf copr enable sneexy/python-validity"
  echo "               sudo dnf install python3-validity python3-evdev python3-numpy"
  echo
  echo "Then run ./install.sh again."
  exit 1
fi

sudo install -m 755 fp_trackpad.py "$BIN"
echo "Installed: $BIN"

if [[ ${1:-} == --service ]]; then
  sudo install -m 644 fp-trackpad.service "$UNIT"
  sudo systemctl daemon-reload
  sudo systemctl enable --now fp-trackpad.service
  echo "Running now and at every boot. Logs: journalctl -u fp-trackpad -f"
else
  echo "Try it: sudo fp-trackpad   (Ctrl+C to stop)"
fi
