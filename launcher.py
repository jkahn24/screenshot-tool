"""
SCREENSHOT TOOL — LAUNCHER (always running, no UI)

Registers Ctrl+Shift+P at the OS level via RegisterHotKey.
- If the main tool is running  → signals it to open the capture overlay
- If the main tool is closed   → launches it, then signals capture

This process is what goes in the Windows Startup folder.
It stays alive even when the user closes the tray tool.
"""

import ctypes
import ctypes.wintypes
import datetime
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

from proc_priority import use_normal_priority

use_normal_priority()   # the tool this spawns inherits it

STARTUP_DELAY_S = 120

def _log(msg):
    log_path = os.path.join(os.environ["TEMP"], "screenshot_launcher.log")
    with open(log_path, "a", encoding="utf-8") as f:
        f.write(f"{datetime.datetime.now()} — {msg}\n")

# Rotate once at startup — the append-only log otherwise grows forever.
try:
    _lp = Path(os.environ["TEMP"]) / "screenshot_launcher.log"
    if _lp.exists() and _lp.stat().st_size > 1_000_000:
        _lp.write_bytes(_lp.read_bytes()[-200_000:])
except Exception:
    pass

TOOL_SCRIPT = Path(__file__).parent / "screenshot_tool.py"

# Re-running the launcher only opens the capture overlay when asked for it
# explicitly (--capture). Without this flag a second launcher is a silent
# no-op: the Start Menu shortcut passes --capture, autostart never does.
WANT_CAPTURE = "--capture" in sys.argv[1:]

MUTEX_LAUNCHER = "ScreenshotTool_Launcher"
MUTEX_TOOL     = "ScreenshotTool_SingleInstance"
EVENT_CAPTURE  = "ScreenshotTool_CaptureEvent"

MOD_CTRL_SHIFT = 0x0002 | 0x0004   # MOD_CONTROL | MOD_SHIFT
VK_P           = 0x50
WM_HOTKEY      = 0x0312

user32   = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32

# ── AppUserModelID — prevents Windows grouping this with other pythonw.exe apps ──
try:
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("ScreenshotTool.Launcher.1")
except Exception:
    pass

# ── Single-instance guard ─────────────────────────────────────────────────────
# use_last_error handle + explicit clear: windll.GetLastError() can read a
# stale 183 left by an earlier API call (it survives a SUCCESSFUL
# CreateMutexW), making a fresh launcher exit 0 as if a twin were running —
# which silently killed the hotkey (2026-06-10, same bug across all tools).
_k32_le = ctypes.WinDLL("kernel32", use_last_error=True)
ctypes.set_last_error(0)
_mutex = _k32_le.CreateMutexW(None, True, MUTEX_LAUNCHER)
if ctypes.get_last_error() == 183:  # ERROR_ALREADY_EXISTS
    if WANT_CAPTURE:
        ev = kernel32.OpenEventW(0x0002, False, EVENT_CAPTURE)
        if ev:
            kernel32.SetEvent(ev)
            kernel32.CloseHandle(ev)
    else:
        _log("duplicate launcher, no --capture — exiting without signalling capture")
    sys.exit(0)

def _get_pythonw() -> Path:
    venv = Path(__file__).parent / "venv" / "Scripts" / "pythonw.exe"
    if venv.exists():
        return venv
    system = Path(sys.executable).parent / "pythonw.exe"
    if system.exists():
        return system
    return Path(sys.executable)

PYTHONW = _get_pythonw()

# ── Register global hotkeys (retry — previous process may not have released yet) ─
for _attempt in range(20):
    if user32.RegisterHotKey(None, 1, MOD_CTRL_SHIFT, VK_P):
        _log(f"RegisterHotKey Ctrl+Shift+P succeeded on attempt {_attempt + 1}")
        break
    err = kernel32.GetLastError()
    _log(f"RegisterHotKey Ctrl+Shift+P attempt {_attempt + 1} failed, error={err}")
    time.sleep(0.3)
else:
    _log("RegisterHotKey Ctrl+Shift+P failed after all retries")

# ── Launch the main tool on startup ──────────────────────────────────────────
def tool_is_running():
    h = kernel32.OpenMutexW(0x00100000, False, MUTEX_TOOL)  # SYNCHRONIZE
    if h:
        kernel32.CloseHandle(h)
        return True
    return False

def signal_capture():
    ev = kernel32.OpenEventW(0x0002, False, EVENT_CAPTURE)  # EVENT_MODIFY_STATE
    if ev:
        # Windows lets only the process that got the hotkey take the keyboard.
        # Pass that right on, or the overlay opens without it and S/F/B/R/Enter
        # go to the app underneath.
        user32.AllowSetForegroundWindow(-1)   # ASFW_ANY
        kernel32.SetEvent(ev)
        kernel32.CloseHandle(ev)
    return bool(ev)


def launch_tool_and_signal():
    subprocess.Popen(
        [str(PYTHONW), str(TOOL_SCRIPT)],
        creationflags=0x08000000    # CREATE_NO_WINDOW
    )
    # Wait for the tool to create its event — a slow start must not lose the press
    for _ in range(150):
        time.sleep(0.2)
        if signal_capture():
            return
    _log("tool did not come up within 30 s — capture press lost")

# Launch tool now if not already running (staggered — hotkey registers immediately)
_startup_timer = None
if WANT_CAPTURE:
    # Explicit capture request — no staggering, the user is waiting on it.
    if tool_is_running():
        signal_capture()
    else:
        launch_tool_and_signal()
elif not tool_is_running():
    if STARTUP_DELAY_S > 0:
        def _delayed_tool_start():
            if not tool_is_running():
                subprocess.Popen([str(PYTHONW), str(TOOL_SCRIPT)], creationflags=0x08000000)
        _startup_timer = threading.Timer(STARTUP_DELAY_S, _delayed_tool_start)
        _startup_timer.daemon = True
        _startup_timer.start()
    else:
        subprocess.Popen([str(PYTHONW), str(TOOL_SCRIPT)], creationflags=0x08000000)

# ── Windows message loop ──────────────────────────────────────────────────────
_log("message loop starting")
try:
    msg = ctypes.wintypes.MSG()
    while True:
        ret = user32.GetMessageW(ctypes.byref(msg), None, 0, 0)
        if ret == 0:
            _log("message loop exited normally (WM_QUIT received)")
            break
        if ret == -1:
            _log(f"GetMessageW returned -1 (error={kernel32.GetLastError()}) — exiting")
            break
        if msg.message == WM_HOTKEY:
            if msg.wParam == 1:   # Ctrl+Shift+P — capture
                if tool_is_running():
                    signal_capture()
                else:
                    # Cancel deferred startup and launch immediately.
                    if _startup_timer and _startup_timer.is_alive():
                        _startup_timer.cancel()
                    launch_tool_and_signal()
        user32.TranslateMessage(ctypes.byref(msg))
        user32.DispatchMessageW(ctypes.byref(msg))
except Exception as e:
    _log(f"message loop exception: {e}")
    import traceback
    with open(os.path.join(os.environ["TEMP"], "screenshot_launcher.log"), "a", encoding="utf-8") as _f:
        _f.write(traceback.format_exc())
finally:
    _log("launcher exiting — unregistering hotkeys")
    user32.UnregisterHotKey(None, 1)
    user32.UnregisterHotKey(None, 2)
