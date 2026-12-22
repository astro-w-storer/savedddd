"""Daily update: pull new Instagram exports from Google Drive, add new posts, process them."""
import json
import time
from datetime import datetime, timedelta

from . import config, drive
from .db import DATA
from .ingest import ingest

STATE = DATA / "sync.json"
STALE_DAYS = 10
# Drive can index a file late, so each search looks back past the newest one already added.
LOOKBACK = timedelta(days=3)


def load_state() -> dict:
    return json.loads(STATE.read_text("utf-8")) if STATE.exists() else {}


def save_state(state: dict) -> None:
    tmp = STATE.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, indent=2), encoding="utf-8")
    tmp.replace(STATE)


def due(time: str) -> bool:
    """Has this time of day passed since the last update?"""
    hour, minute = map(int, time.split(":"))
    now = datetime.now()
    last = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if last > now:
        last -= timedelta(days=1)
    return load_state().get("last_run", 0) < last.timestamp()


def pull(state: dict) -> int:
    """Add posts from exports not seen before. Returns the number of new posts."""
    done = state.setdefault("done", {})
    after = None
    if done:
        newest = max(map(datetime.fromisoformat, done.values()))
        state["last_export"] = int(newest.timestamp())
        after = (newest - LOOKBACK).strftime("%Y-%m-%dT%H:%M:%SZ")
    recent = [i for i, t in done.items() if datetime.fromisoformat(t) > newest - LOOKBACK] if done else []
    source = config.required_source()
    match = drive.SAVED_FILES if source["type"] == "saved" else drive.message_files(source["name"])
    files, missed, tokens = drive.exports(match, after, recent)
    added = 0
    for f, path in files:
        try:
            added += ingest(path)[1]
        finally:
            path.unlink()
        done[f["id"]] = f["modifiedTime"]
        state["last_export"] = max(state.get("last_export", 0), int(datetime.fromisoformat(f["modifiedTime"]).timestamp()))
        save_state(state)
    print(f"[sync] {len(files)} new export files, {added} new posts, {tokens} tokens", flush=True)
    if added:
        state["last_import"] = {"added": added, "tokens": tokens}
    if missed:
        raise RuntimeError(f"{len(missed)} export files did not download. They will be tried again next time.")
    return added


def daily(delay: float) -> dict:
    from .fetch import wait_for_network
    from .process import run
    state, problems = load_state(), []
    wait_for_network()
    state.setdefault("since", int(time.time()))
    try:
        pull(state)
    except Exception as e:
        print(f"[sync] failed: {e}", flush=True)
        problems.append(f"Google Drive sync failed: {str(e)[:200]}")
    try:
        stats = run(delay)
    except Exception as e:
        print(f"[run] failed: {e}", flush=True)
        stats = {}
        problems.append(f"Processing failed: {str(e)[:200]}")
    if state.get("last_import"):
        state["last_import"]["tokens"] += stats.get("tokens", 0)
    if (stats.get("fetch") or {}).get("blocked"):
        problems.append("Instagram paused downloads. The rest will be tried at the next update.")
    if stats.get("failed"):
        problems.append("Some posts could not be tagged. Check the AI sign-in with: uv run savedddd doctor")
    state["last_run"] = int(time.time())
    state["problems"] = problems
    save_state(state)
    return stats


def notice() -> str | None:
    """What the website shows when updates need attention."""
    state = load_state()
    problems = list(state.get("problems", []))
    newest = max(state.get("last_export", 0), state.get("since", 0))
    if newest and time.time() - newest > STALE_DAYS * 86400:
        problems.append(f"No new saved posts in Google Drive for {STALE_DAYS} days. The export schedule may have expired.")
    return " ".join(problems) or None
