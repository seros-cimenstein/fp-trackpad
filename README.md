<div align="center">

# fp-trackpad

**Use the fingerprint reader on a ThinkPad as a tiny trackpad.**

Slide a finger over the reader and the pointer moves.
Tap to click. Tap, then hold, to drag.

![Python 3](https://img.shields.io/badge/Python-3-3776ab?logo=python&logoColor=white) ![Linux](https://img.shields.io/badge/Linux-uinput-36465a?logo=linux&logoColor=white) ![MIT](https://img.shields.io/badge/license-MIT-7c9cff)

**Page:** https://seros-cimenstein.github.io/fp-trackpad/

</div>

---

## Does it work on my laptop?

It needs a Synaptics/Validity reader that
[python-validity](https://github.com/uunicorn/python-validity) supports.
Run `lsusb` and look for one of these IDs:

- `06cb:009a`
- `138a:0097`
- `138a:009d`
- `138a:0090`

Tested on a ThinkPad T480 (`06cb:009a`) running Arch.
The others use the same driver but have not been tried.

## Install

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

**2. Free the reader**

Only one program can use the reader at a time,
so stop the fingerprint login service:

```sh
sudo systemctl disable --now python3-validity open-fprintd
```

This turns off fingerprint login while the trackpad runs.
Turn it back on any time with `enable --now`.

**3. Install fp-trackpad**

```sh
git clone https://github.com/seros-cimenstein/fp-trackpad.git
cd fp-trackpad
./install.sh
```

**4. Try it**

```sh
sudo fp-trackpad
```

Keep your finger off the reader for the first second,
while it learns what "empty" looks like.
Press Ctrl+C to stop.

**Optional: start it at every boot**

```sh
./install.sh --service
```

## Using it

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

With the boot service, put your flags in the service:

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
  pad(("Virtual mouse<br/>uinput<br/>moves and clicks"))
  calc -->|"move x, y"| pad
  pad -.->|"pointer moves"| you
```

1. The reader takes small grey pictures of your fingerprint, many per second.
2. Each picture is compared with the one before (phase correlation with an FFT).
   The ridges shifted by some amount: that is how far the finger moved.
3. Shifts the match is unsure about are thrown away, so the pointer does not jump.
4. The move is sent to a virtual mouse through `/dev/uinput`, spread over a few
   small steps so it looks smooth.
5. Short touches that barely moved count as taps.

## Problems

- **"Could not open the fingerprint reader"**: another service still holds it
  (step 2), or the reader needs its firmware once: `sudo validity-sensors-firmware`.
- **Pointer drifts with no finger:** raise `--thresh`.
- **Jerky or misses moves:** lower `--psr` a little (like `5.5`).
- **Stops after sleep:** `sudo systemctl restart fp-trackpad`.

## Uninstall

```sh
./install.sh --uninstall
sudo systemctl enable --now python3-validity open-fprintd   # fingerprint login back
```

## License

MIT
