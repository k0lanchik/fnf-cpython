#!/usr/bin/env python3
"""Headless driver for the embedded-CPython smoke test mod.

The game is started under an X server (normally `xvfb-run`), the driver performs
a scripted input sequence with `xdotool`, checks the log for the expected
Python bridge output, and closes the game window gracefully.

Modes:
  end   - wait for the first notes (on_note_hit/on_note_miss), end the song with
          the debug key 1, leave the result screen, verify on_song_end,
          PlayState cleanup, on_destroy and Py_FinalizeEx.
  reset - open the pause menu, select "Restart Song", verify hot reload
          (on_destroy + on_create again without a second CPython initialization).
  miss  - only verify that on_note_hit/on_note_miss events reach Python.

Usage:
  xvfb-run -a -s "-screen 0 1280x720x24" python3 scripts/run_python_smoke.py \
      --mode end --bin-dir fnf/export/debug/linux/bin

Environment used for the game process:
  LIBGL_ALWAYS_SOFTWARE=1 ALSOFT_DRIVERS=null SDL_VIDEODRIVER=x11
"""

from __future__ import annotations

import argparse
import ctypes
import os
import pathlib
import subprocess
import sys
import threading
import time


class XClientMessageEvent(ctypes.Structure):
    _fields_ = [
        ("type", ctypes.c_int),
        ("serial", ctypes.c_ulong),
        ("send_event", ctypes.c_int),
        ("display", ctypes.c_void_p),
        ("window", ctypes.c_ulong),
        ("message_type", ctypes.c_ulong),
        ("format", ctypes.c_int),
        ("data", ctypes.c_long * 5),
    ]


class XEvent(ctypes.Union):
    _fields_ = [("xclient", XClientMessageEvent), ("pad", ctypes.c_long * 24)]


def close_window(wid: int) -> None:
    """Send WM_DELETE_WINDOW to the game window (works without a WM)."""
    x11 = ctypes.CDLL("libX11.so.6")
    x11.XOpenDisplay.restype = ctypes.c_void_p
    x11.XOpenDisplay.argtypes = [ctypes.c_char_p]
    x11.XInternAtom.restype = ctypes.c_ulong
    x11.XInternAtom.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int]
    x11.XSendEvent.argtypes = [
        ctypes.c_void_p,
        ctypes.c_ulong,
        ctypes.c_int,
        ctypes.c_long,
        ctypes.POINTER(XEvent),
    ]
    x11.XFlush.argtypes = [ctypes.c_void_p]
    x11.XCloseDisplay.argtypes = [ctypes.c_void_p]

    dpy = x11.XOpenDisplay(None)
    if not dpy:
        raise RuntimeError("cannot open X display for WM_DELETE_WINDOW")

    wm_protocols = x11.XInternAtom(dpy, b"WM_PROTOCOLS", 0)
    wm_delete = x11.XInternAtom(dpy, b"WM_DELETE_WINDOW", 0)

    ev = XEvent()
    ev.xclient.type = 33  # ClientMessage
    ev.xclient.send_event = 1
    ev.xclient.display = dpy
    ev.xclient.window = wid
    ev.xclient.message_type = wm_protocols
    ev.xclient.format = 32
    ev.xclient.data[0] = wm_delete

    x11.XSendEvent(dpy, wid, 0, 0, ctypes.byref(ev))
    x11.XFlush(dpy)
    x11.XCloseDisplay(dpy)


class SmokeDriver:
    def __init__(self, mode: str, bin_dir: pathlib.Path, log_path: pathlib.Path) -> None:
        self.mode = mode
        self.bin_dir = bin_dir
        self.log_path = log_path
        self.start_time = time.time()
        self.lines: list[str] = []
        self.lock = threading.Lock()
        self.log_f = open(log_path, "w", buffering=1)
        self.env = os.environ.copy()
        self.env.update(
            {
                "LIBGL_ALWAYS_SOFTWARE": "1",
                "ALSOFT_DRIVERS": "null",
                "SDL_VIDEODRIVER": "x11",
            }
        )
        self.proc: subprocess.Popen[bytes] | None = None
        self.wid: str | None = None

    def elapsed(self) -> str:
        return f"{time.time() - self.start_time:6.2f}s"

    def emit(self, message: str) -> None:
        print(f"[{time.strftime('%H:%M:%S')}] {message}", flush=True)
        self.log_f.write(f"[DRIVER] {message}\n")

    def reader(self, pipe) -> None:
        for raw in iter(pipe.readline, b""):
            text = raw.decode("utf-8", "replace").rstrip("\r\n")
            with self.lock:
                self.lines.append(text)
                self.log_f.write(f"[+{self.elapsed()}] {text}\n")
            if "SMOKE_" in text or "[python]" in text or "Traceback" in text or "CPython runtime" in text:
                print(f"[+{self.elapsed()}] {text[:240]}", flush=True)
        pipe.close()

    def has(self, pattern: str) -> bool:
        with self.lock:
            return any(pattern in line for line in self.lines)

    def count(self, pattern: str) -> int:
        with self.lock:
            return sum(1 for line in self.lines if pattern in line)

    def wait_for(self, pattern: str, timeout: float, min_count: int = 1) -> bool:
        deadline = time.time() + timeout
        while time.time() < deadline:
            if self.count(pattern) >= min_count:
                self.emit(f"OBSERVED ({self.elapsed()}): {pattern} x{self.count(pattern)}")
                return True
            time.sleep(0.2)
        self.emit(f"TIMEOUT ({self.elapsed()}) waiting for {pattern!r} x{min_count} (have x{self.count(pattern)})")
        return False

    def xdo(self, *args: str) -> subprocess.CompletedProcess[str]:
        res = subprocess.run(["xdotool", *args], env=self.env, capture_output=True, text=True)
        self.emit(f"xdotool {' '.join(args)} -> rc={res.returncode}")
        return res

    def tap(self, key: str, hold: float = 0.25) -> None:
        self.xdo("keydown", key)
        time.sleep(hold)
        self.xdo("keyup", key)

    def find_window(self) -> bool:
        for _ in range(60):
            if self.proc.poll() is not None:
                self.emit(f"GAME_EXITED_EARLY rc={self.proc.returncode}")
                return False
            res = subprocess.run(
                ["xdotool", "search", "--onlyvisible", "--name", "Friday Night Funkin"],
                env=self.env,
                capture_output=True,
                text=True,
            )
            if not res.stdout.strip():
                res = subprocess.run(
                    ["xdotool", "search", "--onlyvisible", "--class", "Funkin"],
                    env=self.env,
                    capture_output=True,
                    text=True,
                )
            wids = res.stdout.strip().splitlines()
            if wids:
                self.wid = wids[0].strip()
                self.emit(f"FOUND WINDOW {self.wid}")
                return True
            time.sleep(1)
        self.emit("NO_WINDOW")
        return False

    def run(self) -> bool:
        self.proc = subprocess.Popen(
            ["./Funkin"],
            cwd=self.bin_dir,
            env=self.env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
        )
        self.emit(f"GAME_PID={self.proc.pid} MODE={self.mode} BIN_DIR={self.bin_dir} LOG={self.log_path}")
        threading.Thread(target=self.reader, args=(self.proc.stdout,), daemon=True).start()

        if not self.find_window():
            self.proc.kill()
            self.proc.wait()
            return False

        time.sleep(1)
        self.xdo("windowfocus", "--sync", self.wid)
        self.xdo("mousemove", "--window", self.wid, "640", "360")
        self.xdo("click", "1")
        time.sleep(0.3)
        self.xdo("windowfocus", "--sync", self.wid)

        if not self.wait_for("SMOKE_SONG_START", 240):
            self.emit("FAILED: song did not start")
            self.proc.kill()
            self.proc.wait()
            return False

        checks: list[tuple[str, int]] = []
        cleanup_ok = True

        if self.mode == "end":
            self.wait_for("SMOKE_A_NOTE_HIT", 25)
            self.wait_for("SMOKE_A_NOTE_MISS", 25)
            self.emit("sending debug key 1 (endSong)")
            self.tap("1", 0.7)
            cleanup_ok &= self.wait_for("SMOKE_SONG_END", 20)
            self.emit("waiting for result screen")
            cleanup_ok &= self.wait_for("Clear percent target", 60)
            time.sleep(3.0)
            self.emit("leaving result screen with Return")
            self.tap("Return", 0.3)
            cleanup_ok &= self.wait_for("SMOKE_SONG_DESTROY", 90)
            # Let the next UI state finish synchronous loading so the SDL event
            # loop can pump the close request.
            if not self.wait_for("EnteringFreeplay -> Idle", 120):
                cleanup_ok &= self.wait_for("EnteringMainMenu -> Idle", 60)
            time.sleep(2.0)
            checks += [
                ("SMOKE_CHARACTER_CREATE", 1),
                ("SMOKE_NOTESTYLE_FALLBACK_CREATE", 1),
                ("SMOKE_NOTETYPE_CREATE", 1),
                ("SMOKE_STAGE_CREATE", 1),
                ("SMOKE_SONG_CREATE", 1),
                ("SMOKE_A_CREATE ", 1),
                ("SMOKE_A_CREATE_POST", 1),
                ("SMOKE_B_CREATE", 1),
                ("SMOKE_BROKEN_READY", 1),
                ("SMOKE_A_UPDATE_ONCE", 1),
                ("SMOKE_A_UPDATE_POST_ONCE", 1),
                ("SMOKE_A_STEP_ONCE", 1),
                ("SMOKE_A_BEAT", 4),
                ("SMOKE_A_API", 1),
                ("SMOKE_A_PROP", 1),
                ("SMOKE_A_ON_EVENT", 1),
                ("SMOKE_A_EVENT_ROUNDTRIP", 1),
                ("SMOKE_B_ON_EVENT", 1),
                ("SMOKE_A_NOTE_HIT", 1),
                ("SMOKE_A_NOTE_MISS", 1),
                ("SMOKE_SONG_START", 1),
                ("SMOKE_SONG_END", 1),
                ("SMOKE_A_DESTROY", 1),
                ("SMOKE_B_DESTROY", 1),
                ("SMOKE_BROKEN_DESTROY", 1),
                ("SMOKE_SONG_DESTROY", 1),
                ('Disabled hook "on_beat_hit"', 1),
                ("cpython=True", 3),
                ("is_main=False", 3),
                ("RuntimeError: intentional smoke-test error #3", 1),
                ("Loaded 8 of 8 Python script(s).", 1),
            ]
        elif self.mode == "reset":
            before_create = self.count("SMOKE_A_CREATE ")
            before_destroy = self.count("SMOKE_A_DESTROY")
            before_start = self.count("SMOKE_SONG_START")
            time.sleep(1.5)
            self.emit("opening pause menu with Escape")
            self.tap("Escape", 0.3)
            time.sleep(3.0)
            self.emit("selecting Restart Song (Down) and confirming (Return)")
            self.tap("Down", 0.2)
            time.sleep(1.0)
            self.tap("Return", 0.3)
            cleanup_ok &= self.wait_for("SMOKE_A_DESTROY", 30, before_destroy + 1)
            cleanup_ok &= self.wait_for("SMOKE_A_CREATE ", 60, before_create + 1)
            cleanup_ok &= self.wait_for("SMOKE_SONG_START", 60, before_start + 1)
            time.sleep(1.0)
            checks += [
                ("SMOKE_A_CREATE ", 2),
                ("SMOKE_A_DESTROY", 2),
                ("SMOKE_SONG_START", 2),
                ("SMOKE_A_REVISION rev=2", 2),
                ("SMOKE_A_CREATE_POST", 2),
                ("SMOKE_SONG_DESTROY", 2),
            ]
        elif self.mode == "miss":
            self.wait_for("SMOKE_A_NOTE_HIT", 90)
            self.wait_for("SMOKE_A_NOTE_MISS", 90)
            time.sleep(0.5)
            checks += [("SMOKE_A_NOTE_HIT", 1), ("SMOKE_A_NOTE_MISS", 1)]
        else:
            self.emit(f"unknown mode {self.mode!r}")
            self.proc.kill()
            self.proc.wait()
            return False

        rc = self.proc.poll()
        if rc is None:
            self.emit("closing window via WM_DELETE_WINDOW")
            close_window(int(self.wid))
            try:
                rc = self.proc.wait(timeout=30)
            except subprocess.TimeoutExpired:
                self.emit("close timeout, sending SIGTERM")
                self.proc.terminate()
                try:
                    rc = self.proc.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    self.emit("SIGTERM timeout, killing")
                    self.proc.kill()
                    rc = self.proc.wait()
        self.emit(f"GAME_RC={rc}")

        time.sleep(0.5)
        self.log_f.flush()

        initialized = self.count("CPython runtime initialized.")
        finalized = self.count("CPython runtime finalized.")
        failures: list[str] = []
        if rc != 0:
            failures.append(f"game exited with code {rc}")
        if not cleanup_ok:
            failures.append("scripted flow did not reach all expected checkpoints")
        if initialized != 1:
            failures.append(f"expected exactly one CPython initialization, got {initialized}")
        if finalized != 1:
            failures.append(f"expected exactly one CPython finalization, got {finalized}")
        for pattern, expected in checks:
            actual = self.count(pattern)
            if actual < expected:
                failures.append(f"missing log {pattern!r}: expected >= {expected}, got {actual}")
        if self.mode in ("end", "reset"):
            if self.count("Traceback") < 3:
                failures.append("expected at least 3 intentional tracebacks from smoke_broken.py")
            if self.mode == "end" and self.count("Loaded 8 of 8 Python script(s).") != 1:
                failures.append("expected all 8 smoke-test scripts to be discovered")
            if self.count('Disabled hook "on_beat_hit"') < (1 if self.mode == "end" else 2):
                failures.append("smoke_broken.py hook was not disabled after 3 errors")

        if failures:
            for failure in failures:
                self.emit(f"FAIL: {failure}")
        else:
            self.emit(f"PASS ({self.mode}): all checks succeeded")
        self.emit(
            f"SUMMARY mode={self.mode} rc={rc} init={initialized} finalize={finalized} "
            f"creates={self.count('SMOKE_A_CREATE ')} destroys={self.count('SMOKE_A_DESTROY')} "
            f"note_hits={self.count('SMOKE_A_NOTE_HIT')} note_misses={self.count('SMOKE_A_NOTE_MISS')}"
        )
        return not failures

    def close_log(self) -> None:
        self.log_f.close()


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Run the FNF embedded CPython smoke test headlessly.")
    parser.add_argument("--mode", choices=["end", "reset", "miss"], default="end")
    parser.add_argument("--bin-dir", default="fnf/export/debug/linux/bin")
    parser.add_argument("--log", default=None)
    args = parser.parse_args(argv[1:])

    bin_dir = pathlib.Path(args.bin_dir).resolve()
    if not (bin_dir / "Funkin").is_file():
        print(f"Funkin binary not found in {bin_dir}", file=sys.stderr)
        return 2
    if not os.environ.get("DISPLAY"):
        print("DISPLAY is not set; run under xvfb-run or an X server.", file=sys.stderr)
        return 2

    log_path = pathlib.Path(args.log).resolve() if args.log else pathlib.Path(f"smoke-{args.mode}.log").resolve()
    driver = SmokeDriver(args.mode, bin_dir, log_path)
    try:
        ok = driver.run()
    finally:
        driver.close_log()
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
