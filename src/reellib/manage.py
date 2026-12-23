import json
import os
import re
import shutil
import sys
import time as clock
import urllib.request
from datetime import date
from pathlib import Path

from . import ai, config, service, system
from .db import DATA, ROOT
from .service import PORT, PROGRAM

MCP_NAME = "savedddd-mcp"
SCHEDULE = DATA / "schedule.json"
WAKE = service.WAKE
IMPORTING = DATA / "importing"


def setup(dms: str | None, saved: str | None, posts: str | None = None, background: bool | None = None) -> None:
    if dms and saved:
        raise SystemExit("Choose --dms or --saved, not both.")
    now = config.source()
    if (posts or background is not None) and not dms and not saved and (now["type"] == "saved" or now["name"]):
        dms, saved = (now["name"], None) if now["type"] == "messages" else (None, now["name"] or "all")
    if not dms and not saved:
        if not sys.stdin.isatty():
            raise SystemExit("Say where posts come from: --dms ACCOUNT, --saved all, or --saved COLLECTION")
        if input("Import from your Saved list (1) or from DMs (2)? ").strip() == "2":
            dms = input("Profile name of the account that sends you the posts: ").strip()
        else:
            saved = input("Collection name, or Enter for everything: ").strip() or "all"
        if not posts:
            answer = input("Get posts you have already saved (1), only new ones from today (2), or both (3)? ").strip()
            posts = {"1": "older", "2": "new"}.get(answer, "both")
        if posts != "new" and background is None:
            background = input("Run the import in the background, so you can close the window? It keeps this computer awake until it is done. [y/n] ").strip().lower() in ("y", "yes")
    key, value = ("instagram_sender", dms.strip().lstrip("@")) if dms else ("instagram_saved", saved.strip())
    posts = posts or config.posts()
    settings = {key: value, "posts": posts}
    if posts == "new":
        settings["since"] = config.since() or date.today().isoformat()
    if (background := config.background() if background is None else background) is not None:
        settings["background"] = background
    config.PATH.write_text("".join(f"{k} = {json.dumps(v, ensure_ascii=False)}\n" for k, v in settings.items()), encoding="utf-8")
    print(f"Saved {config.PATH}")
    if SCHEDULE.exists():
        print("To use this in the background too, run: uv run savedddd schedule --time " + json.loads(SCHEDULE.read_text("utf-8"))["time"])


def models() -> None:
    from .process import _model
    for name, what in (("whisper", "speech"), ("ocr", "on-screen text"), ("embed", "search")):
        print(f"Getting the {what} model", flush=True)
        _model(name)
    print("Models ready")


def upgrade() -> None:
    from .db import connect
    connect().close()
    if config.PATH.exists() and not _has_models():
        models()


def start_import() -> None:
    from .sync import waiting
    if IMPORTING.exists() and system.updating(DATA):
        print("The import is already running. It includes anything you have just added.")
        return
    if system.updating(DATA):
        raise SystemExit("Another update is running. Try again when it has finished.")
    if not waiting():
        print("Nothing is waiting to be imported.")
        return
    IMPORTING.touch()
    try:
        service.start_import()
    except SystemExit:
        service.stop_import()
        IMPORTING.unlink(missing_ok=True)
        raise
    end = clock.monotonic() + 90
    while IMPORTING.exists() and not system.updating(DATA):
        if clock.monotonic() > end:
            stop_import()
            raise SystemExit("The import did not start in the background. To run it in this window instead: uv run savedddd run --here")
        clock.sleep(0.5)
    print("The import is running in the background. You can close this window.\n"
          "It keeps this computer awake until it is done, and carries on after a restart. Keep a laptop plugged in with the lid open.\n"
          f"Progress: http://127.0.0.1:{PORT}\nTo stop it: uv run savedddd run --stop")


def import_job(delay: float) -> None:
    from .sync import until_done
    while not system.only_update(DATA):
        clock.sleep(30)
    system.stay_awake()
    until_done(delay)
    IMPORTING.unlink(missing_ok=True)
    service.finish_import()


def stop_import() -> None:
    if not IMPORTING.exists():
        print("No import is running in the background.")
        return
    service.stop_import()
    IMPORTING.unlink(missing_ok=True)
    print("Stopped the import. Finished posts are kept. To carry on: uv run savedddd run")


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
    older = "When Instagram emails you the export, see docs/first-import.md"
    first = {"older": older, "new": "Wait for the first daily update", "both": f"Wait for the first daily update. For older posts: {older[0].lower()}{older[1:]}"}
    later = [
        (f"Posts imported: {posts}", posts > 0, first[config.posts()]),
        ("Daily update", service.daily_is_on(), "Run: uv run savedddd schedule"),
        ("Website", _website(), "Run: uv run savedddd schedule, or uv run savedddd web"),
        ("Library in Claude", up(MCP_NAME), "Run: uv run savedddd connect. Not needed if you use another AI tool"),
    ]
    if not config.daily():
        needed = [row for row in needed if row[0] != "Google Drive connector"]
        later = [row for row in later if row[0] != "Daily update"]
    for title, rows in (("Needed", needed), ("Next steps", later)):
        print(title)
        for name, good, fix in rows:
            print(f"  ok   {name}" if good else f"  TODO {name}\n       {fix}")
    if not all(good for _, good, _ in needed + later):
        print("\nOr open this folder in your AI tool and paste this:\n"
              "  Read AGENTS.md, run \"uv run savedddd doctor\", and help me fix each TODO. Ask me before you change or delete anything in my library.")
    if not all(good for _, good, _ in needed):
        raise SystemExit(1)


def _is_time(value: str) -> bool:
    return bool(re.fullmatch(r"([01]?\d|2[0-3]):[0-5]\d", value))


def _save_schedule(time: str, lan: bool) -> None:
    SCHEDULE.parent.mkdir(parents=True, exist_ok=True)
    SCHEDULE.write_text(json.dumps({"time": time, "lan": lan}), encoding="utf-8")


def daily_time() -> str | None:
    return json.loads(SCHEDULE.read_text("utf-8"))["time"] if SCHEDULE.exists() and config.daily() else None


def move_daily(time: str) -> str | None:
    if not _is_time(time):
        raise ValueError("time must look like 12:00")
    if not daily_time():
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
    service.start(time, lan, config.daily())
    _save_schedule(time, lan)
    print(f"Updates run daily at {time}, or when this computer is next on." if config.daily()
          else "There are no daily updates. To add them: uv run savedddd setup --posts both")
    print(f"Website: http://127.0.0.1:{PORT}")
    if wake_time() not in (None, time):
        print("This computer still wakes for the old time. To change it: uv run savedddd wake")


def unschedule() -> None:
    service.stop()
    SCHEDULE.unlink(missing_ok=True)
    print("Removed the daily update and the website service. Your library is untouched.")


def wake_time() -> str | None:
    if not WAKE.exists():
        return None
    return daily_time() if system.WINDOWS else json.loads(WAKE.read_text("utf-8"))["time"]


def wake() -> None:
    time = daily_time()
    if not time:
        raise SystemExit("There is no daily update to wake for. Set it up with: uv run savedddd setup --posts both, then: uv run savedddd schedule")
    was = json.loads(WAKE.read_text("utf-8")) if WAKE.exists() else {}
    if system.WINDOWS:
        was = {"timers": was.get("timers") or service.wake_timers()}
        WAKE.write_text(json.dumps(was), encoding="utf-8")
    try:
        service.wake(time, json.loads(SCHEDULE.read_text("utf-8"))["lan"])
    except SystemExit:
        if system.WINDOWS:
            WAKE.unlink()
        raise
    WAKE.write_text(json.dumps({**was, "time": time}), encoding="utf-8")
    print(f"This computer wakes from sleep for the daily update at {time}. It cannot start one that is shut down.\n"
          "Keep a laptop plugged in with the lid open. To undo this: uv run savedddd wake --remove")


def unwake() -> None:
    if not WAKE.exists():
        print("This computer is not set to wake for savedddd.")
        return
    was = json.loads(WAKE.read_text("utf-8"))
    WAKE.unlink()
    try:
        service.unwake(daily_time(), was.get("timers"))
    except SystemExit:
        WAKE.write_text(json.dumps(was), encoding="utf-8")
        raise
    print("This computer no longer wakes for the daily update.")


def desktop_configs() -> list[Path]:
    name = "claude_desktop_config.json"
    if system.MAC:
        folders = [Path.home() / "Library/Application Support/Claude"]
    elif system.WINDOWS:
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
