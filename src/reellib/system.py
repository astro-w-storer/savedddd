import os
import shutil
import sqlite3
import subprocess
import sys
from pathlib import Path

MAC = sys.platform == "darwin"
WINDOWS = os.name == "nt"
NAME = "macOS" if MAC else "Windows" if WINDOWS else "Linux"
HIDDEN = {"creationflags": subprocess.CREATE_NO_WINDOW} if WINDOWS else {}
_lock = None


def ffmpeg() -> str:
    from imageio_ffmpeg import get_ffmpeg_exe
    return get_ffmpeg_exe()


def claude() -> str | None:
    own = Path.home() / ".local/bin" / ("claude.exe" if WINDOWS else "claude")
    return shutil.which("claude") or (str(own) if own.exists() else None)


def call(*args: str, timeout: int = 120) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(args, capture_output=True, encoding="utf-8", errors="replace", timeout=timeout, **HIDDEN)
    except (OSError, subprocess.TimeoutExpired) as e:
        return subprocess.CompletedProcess(args, 127, "", str(e))


def stay_awake() -> None:
    if WINDOWS:
        import ctypes
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000001)


def only_update(folder: Path) -> bool:
    global _lock
    folder.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(folder / "update.lock", timeout=1, isolation_level=None, check_same_thread=False)
    try:
        con.execute("BEGIN EXCLUSIVE")
    except sqlite3.OperationalError:
        con.close()
        return False
    _lock = con
    return True


def updating(folder: Path) -> bool:
    if not (folder / "update.lock").exists():
        return False
    con = sqlite3.connect(folder / "update.lock", timeout=0.2, isolation_level=None)
    try:
        con.execute("BEGIN EXCLUSIVE")
        return False
    except sqlite3.OperationalError:
        return True
    finally:
        con.close()


def use_utf8(log: Path) -> None:
    if sys.stdout is None:
        log.parent.mkdir(parents=True, exist_ok=True)
        sys.stdout = sys.stderr = log.open("a", encoding="utf-8", buffering=1)
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
