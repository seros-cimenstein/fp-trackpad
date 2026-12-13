#!/usr/bin/env python3
"""Use the ThinkPad fingerprint reader as a small trackpad.

Slide a finger over the sensor to move the pointer.
Tap = click, tap then hold = drag, quick double tap = double click.
Run with sudo. Stop with Ctrl+C.
"""
import argparse
import math
import os
import struct
import sys
import threading
import time

try:
    import numpy as np
    from evdev import UInput, ecodes as e
    from validitysensor import init
    from validitysensor.sensor import sensor, CaptureMode
    from validitysensor.tls import tls
    from validitysensor.usb import usb
    from validitysensor.util import assert_status
except ImportError as ex:
    sys.exit(f"Missing {ex.name}. See the install steps in the README.")


def tukey1d(n, alpha=0.25):
    x = np.linspace(0.0, 1.0, n, dtype=np.float32)
    w = np.ones(n, dtype=np.float32)
    lo = x < alpha / 2.0
    hi = x > 1.0 - alpha / 2.0
    w[lo] = 0.5 * (
        1.0 + np.cos(2.0 * np.pi / alpha * (x[lo] - alpha / 2.0))
    )
    w[hi] = 0.5 * (
        1.0 + np.cos(2.0 * np.pi / alpha * (x[hi] - 1.0 + alpha / 2.0))
    )
    return w


def make_bandpass(H, W, f_low=4.0, f_high=26.0):
    fy = np.fft.fftfreq(H) * H
    fx = np.fft.rfftfreq(W) * W
    r = np.hypot(fy[:, None], fx[None, :])
    return ((r >= f_low) & (r <= f_high)).astype(np.float32)


def grab_frame(cmd, frame_size, H, W, interleave):
    rsp = tls.cmd(cmd)
    assert_status(rsp)
    raw = usb.read_82()
    if len(raw) < frame_size:
        return None
    buf = np.frombuffer(raw, dtype=np.uint8, count=frame_size, offset=0)
    return buf.reshape(H, interleave, W).mean(axis=1).astype(np.float32)


def refine(c_minus, c_mid, c_plus):
    denom = c_minus - 2.0 * c_mid + c_plus
    if abs(denom) > 1e-6:
        return 0.5 * (c_minus - c_plus) / denom
    return 0.0


def phase_shift(prev_fft, curr_fft, H, W):
    cross = curr_fft * np.conj(prev_fft)
    cross /= (np.abs(cross) ** 0.75) + 1e-3
    corr = np.fft.irfft2(cross, s=(H, W))

    py, px = np.unravel_index(np.argmax(corr), corr.shape)
    peak = float(corr[py, px])
    psr = (peak - float(corr.mean())) / (float(corr.std()) + 1e-6)

    ym, yp = (py - 1) % H, (py + 1) % H
    xm, xp = (px - 1) % W, (px + 1) % W
    dy_sub = refine(corr[ym, px], corr[py, px], corr[yp, px])
    dx_sub = refine(corr[py, xm], corr[py, px], corr[py, xp])

    dy = (py if py <= H // 2 else py - H) + dy_sub
    dx = (px if px <= W // 2 else px - W) + dx_sub
    return dx, dy, psr


def rotate_vec(dx, dy, deg):
    deg = deg % 360
    if deg == 90:
        return -dy, dx
    if deg == 180:
        return -dx, -dy
    if deg == 270:
        return dy, -dx
    return dx, dy


def send_click(ui, btn=e.BTN_LEFT):
    ui.write(e.EV_KEY, btn, 1)
    ui.syn()
    time.sleep(0.015)
    ui.write(e.EV_KEY, btn, 0)
    ui.syn()


def main():
    p = argparse.ArgumentParser(
        description="Use the fingerprint reader as a trackpad.",
    )
    p.add_argument("--sens", type=float, default=2.4,
                   help="pointer speed (default 2.4)")
    p.add_argument("--accel", type=float, default=0.07,
                   help="extra speed for fast swipes (default 0.07)")
    p.add_argument("--thresh", type=float, default=8.0,
                   help="how hard a touch must be to count (default 8)")
    p.add_argument("--psr", type=float, default=6.5,
                   help="how sure a move must be to count, higher = steadier "
                        "(default 6.5)")
    p.add_argument("--lines", type=int, default=128,
                   help="sensor lines per frame, fewer = faster, 0 = all "
                        "(default 128)")
    p.add_argument("--rotate", type=int, default=90, choices=[0, 90, 180, 270],
                   help="turn the movement to match how the sensor sits "
                        "(default 90)")
    p.add_argument("--no-invert-x", dest="invert_x", action="store_false",
                   help="left/right is flipped by default; this turns it off")
    p.add_argument("--invert-y", action="store_true",
                   help="flip up/down")
    p.add_argument("--no-tap", action="store_true",
                   help="turn off tap to click")
    p.add_argument("--debug", action="store_true",
                   help="print every frame")
    args = p.parse_args()

    if os.geteuid() != 0:
        sys.exit("Run it with sudo: sudo fp-trackpad")

    try:
        init.open()
    except Exception as ex:
        sys.exit(
            f"Could not open the fingerprint reader ({ex}).\n"
            "Check that python-validity supports it (lsusb) and that no other\n"
            "service holds it: sudo systemctl stop python3-validity open-fprintd"
        )
    if getattr(sensor, "hardcoded_prog", None) is None:
        sensor.open()

    H_raw = sensor.lines_per_frame
    W = sensor.bytes_per_line
    interleave = H_raw // sensor.type_info.lines_per_calibration_data

    sensor.calibration_frames = 1
    cmd = sensor.build_cmd_02(CaptureMode.CALIBRATE)

    if args.lines > 0 and args.lines < H_raw:
        custom_lines = (args.lines // interleave) * interleave
        test_cmd = cmd[:3] + struct.pack("<H", custom_lines + 1) + cmd[5:]
        try:
            rsp = tls.cmd(test_cmd)
            assert_status(rsp)
            raw_test = usb.read_82()
            if len(raw_test) >= custom_lines * W:
                H_raw = custom_lines
                cmd = test_cmd
        except Exception:
            pass

    frame_size = H_raw * W
    H = H_raw // interleave

    print(f"Geometry: {W}x{H} (lines={H_raw}, rot={args.rotate})")
    print("Keep your finger OFF the sensor for 1 second...")

    bg_frames = []
    for _ in range(6):
        f = grab_frame(cmd, frame_size, H, W, interleave)
        if f is not None:
            bg_frames.append(f)
    bg = np.mean(bg_frames, axis=0)
    idle_std = float(np.mean([np.std(f - bg) for f in bg_frames]))
    thresh = max(args.thresh, idle_std * 2.2)

    win = np.outer(tukey1d(H, 0.25), tukey1d(W, 0.25)).astype(np.float32)
    bandpass = make_bandpass(H, W)

    cap = {
        e.EV_REL: [e.REL_X, e.REL_Y],
        e.EV_KEY: [e.BTN_LEFT, e.BTN_RIGHT],
    }
    ui = UInput(cap, name="Fingerprint Trackpad")

    lock = threading.Lock()
    pending = [0.0, 0.0]
    stop_ev = threading.Event()

    def emitter():
        rem_x = rem_y = 0.0
        while not stop_ev.is_set():
            with lock:
                step_x = pending[0] * 0.28
                step_y = pending[1] * 0.28
                if abs(pending[0]) < 0.6:
                    step_x = pending[0]
                if abs(pending[1]) < 0.6:
                    step_y = pending[1]
                pending[0] -= step_x
                pending[1] -= step_y

            rem_x += step_x
            rem_y += step_y
            mx, my = int(rem_x), int(rem_y)
            rem_x -= mx
            rem_y -= my
            if mx or my:
                ui.write(e.EV_REL, e.REL_X, mx)
                ui.write(e.EV_REL, e.REL_Y, my)
                ui.syn()
            time.sleep(1.0 / 120.0)

    t_emit = threading.Thread(target=emitter, daemon=True)
    t_emit.start()

    print(f"Ready! (thresh={thresh:.1f}) Tap=Click, Tap+Hold=Drag.")

    prev_fft = None
    touch_start = None
    touch_frames = 0
    total_move = 0.0
    last_move_t = 0.0
    pending_tap_t = None
    dragging = False
    n_frames = 0
    t_start = time.perf_counter()

    TAP_DUR = 0.24
    DRAG_WIN = 0.22
    TAP_MOVE = 4.0

    try:
        while True:
            img = grab_frame(cmd, frame_size, H, W, interleave)
            if img is None:
                continue
            n_frames += 1
            now = time.perf_counter()

            diff = img - bg
            energy = float(np.std(diff))

            if energy < thresh:
                bg = bg * 0.95 + img * 0.05

                if dragging:
                    dur = now - (touch_start or now)
                    ui.write(e.EV_KEY, e.BTN_LEFT, 0)
                    ui.syn()
                    dragging = False
                    if dur < 0.20 and total_move < TAP_MOVE:
                        time.sleep(0.015)
                        send_click(ui)
                        if args.debug:
                            print("DOUBLE CLICK")
                    elif args.debug:
                        print("DRAG RELEASE")
                elif not args.no_tap and touch_start is not None:
                    dur = now - touch_start
                    ok_tap = (
                        touch_frames >= 2
                        and dur < TAP_DUR
                        and total_move < TAP_MOVE
                        and (now - last_move_t) > 0.15
                    )
                    if ok_tap:
                        pending_tap_t = now
                elif pending_tap_t is not None:
                    if (now - pending_tap_t) >= DRAG_WIN:
                        send_click(ui)
                        pending_tap_t = None
                        if args.debug:
                            print("SINGLE CLICK")

                prev_fft = None
                touch_start = None
                touch_frames = 0
                total_move = 0.0
                continue

            if touch_start is None:
                if not args.no_tap and pending_tap_t is not None:
                    if (now - pending_tap_t) < DRAG_WIN:
                        ui.write(e.EV_KEY, e.BTN_LEFT, 1)
                        ui.syn()
                        dragging = True
                        pending_tap_t = None
                        if args.debug:
                            print("DRAG HOLD START")
                    else:
                        send_click(ui)
                        pending_tap_t = None
                touch_start = now
                touch_frames = 0
                total_move = 0.0
            touch_frames += 1

            # Auto-gain normalization for light touches
            norm = ((diff - diff.mean()) / (energy + 1e-6)) * win
            curr_fft = np.fft.rfft2(norm) * bandpass

            if prev_fft is not None:
                dx, dy, psr = phase_shift(prev_fft, curr_fft, H, W)
                max_jump = min(H, W) * 0.42
                if (
                    psr > args.psr
                    and abs(dx) < max_jump
                    and abs(dy) < max_jump
                ):
                    dx, dy = rotate_vec(dx, dy, args.rotate)
                    if args.invert_x:
                        dx = -dx
                    if args.invert_y:
                        dy = -dy

                    speed = math.hypot(dx, dy)
                    total_move += speed
                    if speed > 0.22:
                        last_move_t = now
                        gain = args.sens * (1.0 + args.accel * speed)
                        with lock:
                            pending[0] += dx * gain
                            pending[1] += dy * gain

                if args.debug:
                    print(
                        f"E={energy:4.1f} psr={psr:4.1f} "
                        f"dx={dx:+5.1f} dy={dy:+5.1f}"
                    )

            prev_fft = curr_fft
    except KeyboardInterrupt:
        elapsed = time.perf_counter() - t_start
        fps = n_frames / max(elapsed, 1e-6)
        print(f"\nStopped. {n_frames} frames ({fps:.1f} FPS)")
    finally:
        if dragging:
            ui.write(e.EV_KEY, e.BTN_LEFT, 0)
            ui.syn()
        stop_ev.set()
        t_emit.join(timeout=0.2)
        ui.close()


if __name__ == "__main__":
    main()
