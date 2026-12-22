"""What differs between Linux, macOS and Windows."""
import os
import shutil
import sqlite3
import subprocess
import sys
from pathlib import Path

MAC = sys.platform == "darwin"
WINDOWS = os.name == "nt"
NAME = "macOS" if MAC else "Windows" if WINDOWS else "Linux"
# Without this, a background job on Windows flashes up a window for every program it starts.
HIDDEN = {"creationflags": subprocess.CREATE_NO_WINDOW} if WINDOWS else {}
_lock = None


def ffmpeg() -> str:
    """The ffmpeg that comes with the Python packages, so nobody has to install one."""
    from imageio_ffmpeg import get_ffmpeg_exe
    return get_ffmpeg_exe()


def claude() -> str | None:
    """Claude Code, even when its folder is not on PATH."""
    own = Path.home() / ".local/bin" / ("claude.exe" if WINDOWS else "claude")
    return shutil.which("claude") or (str(own) if own.exists() else None)


def call(*args: str, timeout: int = 120) -> subprocess.CompletedProcess:
    """Run a command and keep its output. A missing program counts as a failure."""
    try:
        return subprocess.run(args, capture_output=True, encoding="utf-8", errors="replace", timeout=timeout, **HIDDEN)
    except (OSError, subprocess.TimeoutExpired) as e:
        return subprocess.CompletedProcess(args, 127, "", str(e))


def stay_awake() -> None:
    """Stop Windows going to sleep until this program ends. The other systems do it in service.py."""
    if WINDOWS:
        import ctypes
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000001)


def only_update(folder: Path) -> bool:
    """Claim the right to update the library until this program ends. False if another update is running."""
    global _lock
    folder.mkdir(parents=True, exist_ok=True)
    # The website looks at this lock for an instant, now and then, so wait a moment before giving up.
    con = sqlite3.connect(folder / "update.lock", timeout=1, isolation_level=None, check_same_thread=False)
    try:
        con.execute("BEGIN EXCLUSIVE")
    except sqlite3.OperationalError:
        con.close()
        return False
    _lock = con
    return True


def updating(folder: Path) -> bool:
    """Is an update running, in this program or another?"""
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
    """Windows would otherwise use its own encoding. A background job there has no output at all, so it gets a log file."""
    if sys.stdout is None:
        log.parent.mkdir(parents=True, exist_ok=True)
        sys.stdout = sys.stderr = log.open("a", encoding="utf-8", buffering=1)
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
