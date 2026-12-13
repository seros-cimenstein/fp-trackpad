<div align="center">

# fp-trackpad

**Use the fingerprint reader on a ThinkPad as a tiny trackpad.**

Slide a finger over the reader and the pointer moves.
Tap to click. Tap, then hold, to drag.

![Python 3](https://img.shields.io/badge/Python-3-3776ab?logo=python&logoColor=white) ![Linux](https://img.shields.io/badge/Linux-uinput-36465a?logo=linux&logoColor=white) ![Windows](https://img.shields.io/badge/Windows-10%20%2F%2011-0078d4?logo=windows&logoColor=white) ![MIT](https://img.shields.io/badge/license-MIT-7c9cff)

**Page:** https://seros-cimenstein.github.io/fp-trackpad/

</div>

---

## Does it work on my laptop?

It needs a Synaptics/Validity reader that
[python-validity](https://github.com/uunicorn/python-validity) supports,
with one of these USB IDs:

- `06cb:009a`
- `138a:0097`
- `138a:009d`
- `138a:0090`

Linux: run `lsusb`.
Windows: Device Manager > the fingerprint reader > Properties > Details > Hardware Ids.

Tested on a ThinkPad T480 (`06cb:009a`) running Arch Linux.
The other IDs use the same driver but have not been tried.
Windows support is new: the Windows-only parts were checked under Wine,
but not yet on a real Windows laptop with the reader.

Either way, the reader works as a trackpad **or** for fingerprint login,
not both at once.

## Install on Linux

**1. Get the driver and two Python packages**

Arch:

```sh
yay -S python-validity python-evdev python-numpy
```

Ubuntu / Debian:

```sh
sudo add-apt-repository ppa:uunicorn/open-fprintd
sudo apt install python3-validity python3-evdev python3-numpy
```

Fedora:

```sh
sudo dnf copr enable sneexy/python-validity
sudo dnf install python3-validity python3-evdev python3-numpy
```

**2. Free the reader** from the fingerprint login service:

```sh
sudo systemctl disable --now python3-validity open-fprintd
```

**3. Install and try it**

```sh
git clone https://github.com/seros-cimenstein/fp-trackpad.git
cd fp-trackpad
./install.sh
sudo fp-trackpad
```

Start it at every boot: `./install.sh --service`

## Install on Windows

Open PowerShell (no admin needed) and paste:

```powershell
irm https://raw.githubusercontent.com/seros-cimenstein/fp-trackpad/main/install.ps1 | iex
```

It installs Python if missing, the Python packages, and an `fp-trackpad` command.
Then it opens **Zadig** to switch the reader to the WinUSB driver, which is how
Python talks to it. In Zadig:

1. Options > List All Devices
2. Pick the fingerprint reader (USB ID `06CB 009A` or `138A ...`)
3. Driver: **WinUSB**
4. Click **Replace Driver**

This turns off Windows Hello fingerprint login (see Uninstall to undo).

Then open a new terminal and run:

```powershell
fp-trackpad
```

The first run downloads the reader firmware from Lenovo (7 MB, checksum
verified) and may ask for admin once to unpack it.

Start it at every login (no window):

```powershell
& ([scriptblock]::Create((irm https://raw.githubusercontent.com/seros-cimenstein/fp-trackpad/main/install.ps1))) -Startup
```

## Using it

Keep your finger off the reader for the first second,
while it learns what "empty" looks like. Ctrl+C stops it.

- **Move:** slide a finger across the reader.
- **Click:** a short tap.
- **Drag:** tap, then touch again and hold, then slide.
- **Double click:** two quick taps.

## Tuning

All settings are flags. `fp-trackpad --help` lists them with their defaults.

- `--sens 3` faster pointer (default 2.4)
- `--accel 0.1` more speed on fast swipes (default 0.07)
- `--rotate 0|90|180|270` if up feels like left
- `--no-invert-x` / `--invert-y` if a direction is backwards
- `--thresh 12` if it moves on its own, `--thresh 6` if light touches are missed
- `--no-tap` turn off tap to click
- `--debug` print what the reader sees, frame by frame

Linux boot service with flags:

```sh
sudo systemctl edit fp-trackpad
```

```ini
[Service]
ExecStart=
ExecStart=/usr/local/bin/fp-trackpad --sens 3
```

## How it works

```mermaid
flowchart LR
  you(("You<br/>finger on reader<br/>slides or taps"))
  fp(("Reader<br/>python-validity<br/>takes pictures"))
  you -->|"finger ridges"| fp
  calc(("fp-trackpad<br/>compares frames<br/>finds the shift"))
  fp -.->|"small images"| calc
  pad(("Virtual mouse<br/>uinput or SendInput<br/>moves and clicks"))
  calc -->|"move x, y"| pad
  pad -.->|"pointer moves"| you
```

1. The reader takes small grey pictures of your fingerprint, many per second.
2. Each picture is compared with the one before (phase correlation with an FFT).
   The ridges shifted by some amount: that is how far the finger moved.
3. Shifts the match is unsure about are thrown away, so the pointer does not jump.
4. The move goes to a virtual mouse (`/dev/uinput` on Linux, `SendInput` on
   Windows), spread over a few small steps so it looks smooth.
5. Short touches that barely moved count as taps.

On Windows, python-validity talks to the reader through libusb and WinUSB.
fp-trackpad points its Linux-only paths at `%LOCALAPPDATA%\fp-trackpad` and reads
the laptop model and serial from SMBIOS, the same values Linux uses. The
reader's pairing key comes from them, so a reader paired under Linux should
also open under Windows when dual booting (not tried yet).

## Problems

- **"Could not open the fingerprint reader"**
  - Linux: another service still holds it (step 2), or the reader needs its
    firmware once: `sudo validity-sensors-firmware`.
  - Windows: the reader is not on WinUSB yet; run Zadig again
    (`%LOCALAPPDATA%\fp-trackpad\zadig.exe`).
  - Still failing: `fp-trackpad --factory-reset` (with `sudo` on Linux).
    This wipes the reader's pairing and any fingerprints saved on it.
- **Pointer drifts with no finger:** raise `--thresh`.
- **Jerky or misses moves:** lower `--psr` a little (like `5.5`).
- **Stops after sleep:** restart it (`sudo systemctl restart fp-trackpad` on Linux).

## Uninstall

Linux:

```sh
./install.sh --uninstall
sudo systemctl enable --now python3-validity open-fprintd   # fingerprint login back
```

Windows:

```powershell
& ([scriptblock]::Create((irm https://raw.githubusercontent.com/seros-cimenstein/fp-trackpad/main/install.ps1))) -Uninstall
```

To give the reader back to Windows Hello: Device Manager > the fingerprint
reader > Uninstall device, tick "delete the driver", then Action > Scan for
hardware changes.

## License

MIT
