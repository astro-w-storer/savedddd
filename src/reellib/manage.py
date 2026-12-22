"""Setup commands: settings, models, checks, the daily job and connecting Claude."""
import json
import os
import re
import shutil
import sys
import urllib.request
from pathlib import Path

from . import ai, config, service, system
from .db import DATA, ROOT
from .service import PORT, PROGRAM

MCP_NAME = "savedddd-mcp"
SCHEDULE = DATA / "schedule.json"  # update.py reads this to set the jobs up again


# ---------- settings ----------

def setup(dms: str | None, saved: str | None) -> None:
    if dms and saved:
        raise SystemExit("Choose --dms or --saved, not both.")
    if not dms and not saved:
        if not sys.stdin.isatty():
            raise SystemExit("Say where posts come from: --dms ACCOUNT, --saved all, or --saved COLLECTION")
        if input("Import from your Saved list (1) or from DMs (2)? ").strip() == "2":
            dms = input("Profile name of the account that sends you the posts: ").strip()
        else:
            saved = input("Collection name, or Enter for everything: ").strip() or "all"
    key, value = ("instagram_sender", dms.strip().lstrip("@")) if dms else ("instagram_saved", saved.strip())
    config.PATH.write_text(f"{key} = {json.dumps(value, ensure_ascii=False)}\n", encoding="utf-8")
    print(f"Saved {config.PATH}")


def models() -> None:
    from .process import _model
    for name, what in (("whisper", "speech"), ("ocr", "on-screen text"), ("embed", "search")):
        print(f"Getting the {what} model", flush=True)
        _model(name)
    print("Models ready")


def upgrade() -> None:
    """update.py runs this in the new version, on the library from the old one. One-off changes to the library go here."""
    from .db import connect
    connect().close()  # adds any new tables and columns
    if config.PATH.exists() and not _has_models():
        models()


# ---------- checks ----------

def _has_models() -> bool:
    from faster_whisper import download_model
    from huggingface_hub import snapshot_download

    from .process import EMBED_MODEL, WHISPER_MODEL
    try:
        download_model(WHISPER_MODEL, local_files_only=True)
        snapshot_download(EMBED_MODEL, local_files_only=True)
        return True
    except Exception:
        return False


def _source() -> str:
    source = config.source()
    if source["type"] == "saved":
        return f"Saved posts, {source['name'] or 'all'}"
    return f"DMs from {source['name']}" if source["name"] else ""


def _website() -> bool:
    try:
        return urllib.request.urlopen(f"http://127.0.0.1:{PORT}/api/config", timeout=5).status == 200
    except OSError:
        return False


def _posts() -> int:
    from .db import DB_PATH, connect
    return connect().execute("SELECT count(*) FROM reels").fetchone()[0] if DB_PATH.exists() else 0


def doctor() -> None:
    claude = system.claude()
    servers = system.call(claude, "mcp", "list").stdout.splitlines() if claude else []
    up = lambda name: any(line.startswith(name + ":") and "✔" in line for line in servers)
    posts, source = _posts(), _source()
    needed = [
        ("Claude Code", bool(claude), "Run the install script"),
        ("Claude sign-in", bool(claude) and system.call(claude, "auth", "status").returncode == 0, "Run: claude auth login"),
        ("Google Drive connector", up(ai.SERVER), "Connect Google Drive at claude.ai/settings/connectors, with the account from Claude sign-in"),
        ("Models", _has_models(), "Run: uv run savedddd models"),
        (f"Source: {source}" if source else "Source", bool(source), "Run: uv run savedddd setup"),
    ]
    later = [
        (f"Posts imported: {posts}", posts > 0, "Run: uv run savedddd daily. For older posts see docs/first-import.md"),
        ("Daily update", service.daily_is_on(), "Run: uv run savedddd schedule"),
        ("Website", _website(), "Run: uv run savedddd schedule, or uv run savedddd web"),
        ("Library in Claude", up(MCP_NAME), "Run: uv run savedddd connect. Not needed if you use another AI tool"),
    ]
    for title, rows in (("Needed", needed), ("Next steps", later)):
        print(title)
        for name, good, fix in rows:
            print(f"  ok   {name}" if good else f"  TODO {name}\n       {fix}")
    if not all(good for _, good, _ in needed):
        raise SystemExit(1)


# ---------- daily job and website ----------

def _is_time(value: str) -> bool:
    return bool(re.fullmatch(r"([01]?\d|2[0-3]):[0-5]\d", value))


def _save_schedule(time: str, lan: bool) -> None:
    SCHEDULE.parent.mkdir(parents=True, exist_ok=True)
    SCHEDULE.write_text(json.dumps({"time": time, "lan": lan}), encoding="utf-8")


def daily_time() -> str | None:
    """When the daily update runs, or None if it is not set up."""
    return json.loads(SCHEDULE.read_text("utf-8"))["time"] if SCHEDULE.exists() else None


def move_daily(time: str) -> str | None:
    """Change when the daily update runs. Returns what is in the way, if anything."""
    if not _is_time(time):
        raise ValueError("time must look like 12:00")
    if not SCHEDULE.exists():
        return "The daily update is not set up yet. In the savedddd folder, run: uv run savedddd schedule"
    if system.updating(DATA):
        return "Posts are being added right now. Try again when that has finished."
    lan = json.loads(SCHEDULE.read_text("utf-8"))["lan"]
    service.set_time(time, lan)
    _save_schedule(time, lan)
    return None


def schedule(time: str = "12:00", lan: bool = False) -> None:
    if not _is_time(time):
        raise SystemExit("--time must look like 12:00")
    config.required_source()
    service.start(time, lan)
    _save_schedule(time, lan)
    print(f"Updates run daily at {time}, or when this computer is next on.\nWebsite: http://127.0.0.1:{PORT}")


def unschedule() -> None:
    service.stop()
    SCHEDULE.unlink(missing_ok=True)
    print("Removed the daily update and the website service. Your library is untouched.")


# ---------- Claude ----------

def desktop_configs() -> list[Path]:
    """Settings files of the Claude Desktop apps on this computer. The app makes one when it first opens."""
    name = "claude_desktop_config.json"
    if system.MAC:
        folders = [Path.home() / "Library/Application Support/Claude"]
    elif system.WINDOWS:
        # It has moved between versions, and Windows can redirect each place into the app's own package folder.
        roaming, local = Path(os.environ["APPDATA"]), Path(os.environ["LOCALAPPDATA"])
        own = [p / "LocalCache" for p in local.glob("Packages/Claude_*")]
        folders = [f / "Claude" for f in (roaming, *(p / "Roaming" for p in own))]
        moved = [f / "Claude-Data" for f in (local, *(p / "Local" for p in own))]
        folders += moved
        if found := [f for folder in (*folders, *(m / "*" for m in moved)) for f in folder.parent.glob(f"{folder.name}/{name}")]:
            return found
    else:
        folders = [Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "Claude"]
    return [f / name for f in folders if f.is_dir()]


def _add_to_desktop(path: Path) -> None:
    try:
        data = json.loads(path.read_text("utf-8") or "{}") if path.exists() else {}
    except ValueError:
        raise SystemExit(f"{path} is not valid JSON. Fix it, then run this again.") from None
    entry = {"command": str(PROGRAM), "args": ["mcp"], "env": {"REELLIB_HOME": str(ROOT)}}
    data.setdefault("mcpServers", {})[MCP_NAME] = entry
    _write_desktop(path, data)


def _write_desktop(path: Path, data: dict) -> None:
    if path.exists():
        shutil.copy(path, path.with_suffix(".json.bak"))
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
    tmp.replace(path)


def connect() -> None:
    added = False
    if claude := system.claude():
        if system.call(claude, "mcp", "get", MCP_NAME).returncode:
            done = system.call(claude, "mcp", "add", "--scope", "user", "--transport", "http", MCP_NAME, f"http://127.0.0.1:{PORT}/mcp/full")
            if done.returncode:
                raise SystemExit(f"Claude Code refused it: {done.stderr.strip() or done.stdout.strip()}")
        print("Claude Code: connected")
        added = True
    for path in (found := desktop_configs()):
        _add_to_desktop(path)
    if found:
        print("Claude Desktop: connected. Quit it fully, then open it again to see the library.")
        added = True
    elif added:
        print("Claude Desktop: not found. If you have it, open it once, then run this again.")
    if not added:
        print(f"Found neither Claude Code nor Claude Desktop. Any MCP app can use http://127.0.0.1:{PORT}/mcp/full")


def disconnect() -> None:
    """Undo connect(). Leaves other servers, and a copy of the library in another folder, alone."""
    if (claude := system.claude()) and not system.call(claude, "mcp", "get", MCP_NAME).returncode:
        done = system.call(claude, "mcp", "remove", "--scope", "user", MCP_NAME)
        if done.returncode:
            raise SystemExit(f"Claude Code refused it: {done.stderr.strip() or done.stdout.strip()}")
        print("Claude Code: removed")
    for path in desktop_configs():
        if _remove_from_desktop(path):
            print("Claude Desktop: removed. Quit it fully, then open it again.")


def _remove_from_desktop(path: Path) -> bool:
    try:
        data = json.loads(path.read_text("utf-8") or "{}") if path.exists() else {}
    except ValueError:
        raise SystemExit(f"{path} is not valid JSON. Take out {MCP_NAME} by hand.") from None
    entry = data.get("mcpServers", {}).get(MCP_NAME)
    if not entry or entry.get("env", {}).get("REELLIB_HOME") != str(ROOT):
        return False
    del data["mcpServers"][MCP_NAME]
    _write_desktop(path, data)
    return True
