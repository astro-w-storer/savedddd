import json
import time
from datetime import datetime, timedelta

from . import config, drive
from .db import DATA, connect
from .ingest import ingest, save_dates

STATE = DATA / "sync.json"
STALE_DAYS = 10
TRIES, BREAK = 3, 2 * 3600
GOOGLE = "Google Drive"
LOOKBACK = timedelta(days=3)


def load_state() -> dict:
    return json.loads(STATE.read_text("utf-8")) if STATE.exists() else {}


def save_state(state: dict) -> None:
    tmp = STATE.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, indent=2), encoding="utf-8")
    tmp.replace(STATE)


def due(time: str) -> bool:
    hour, minute = map(int, time.split(":"))
    now = datetime.now()
    last = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if last > now:
        last -= timedelta(days=1)
    return load_state().get("last_run", 0) < last.timestamp()


def pull(state: dict) -> int:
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
    added, dates = 0, {}
    if source["type"] == "saved":
        if missed and config.since():
            for _, path in files:
                path.unlink()
            files = []
        for _, path in files:
            dates |= save_dates(path)
    for f, path in files:
        try:
            added += ingest(path, config.since(), dates)[1]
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


def _problems(stats: dict, more: bool = False) -> list[str]:
    found = []
    again = "They will be tried again in a few hours." if more else "They will be tried again at the next update." if config.daily() else "To carry on later, run this in the savedddd folder: uv run savedddd run"
    if stats.get("fetch") == {}:
        found.append(f"There was no internet connection, so no posts were downloaded. {again}")
    if (stats.get("fetch") or {}).get("blocked"):
        found.append(f"Instagram paused downloads, so some posts are still waiting. {again}")
    if stats.get("failed"):
        found.append("Some posts could not be tagged. Check the AI sign-in with: uv run savedddd doctor")
    return found


def once(delay: float, more: bool = False) -> dict:
    from .process import run
    stats, failed = {}, None
    try:
        stats = run(delay)
        problems = _problems(stats, more)
    except Exception as e:
        failed, problems = e, [f"Processing failed: {str(e)[:200]}"]
    state = load_state()
    state["problems"] = [p for p in state.get("problems", []) if p.startswith(GOOGLE)] + problems
    save_state(state)
    if failed:
        raise failed
    return stats


def waiting() -> int:
    con = connect()
    try:
        return con.execute("""SELECT count(*) FROM reels WHERE (status IN ('new', 'failed', 'no_video') AND coalesce(next_attempt_at, 0) <= ?)
            OR (status = 'fetched' AND tagged_at IS NULL AND (extracted_at IS NOT NULL OR error IS NULL))""", (int(time.time()),)).fetchone()[0]
    finally:
        con.close()


def until_done(delay: float) -> None:
    stuck = 0
    while left := waiting():
        last = stuck == TRIES - 1
        try:
            stats = once(delay, more=not last)
            held_up = (stats.get("fetch") or {}).get("blocked") or stats.get("fetch") == {} or stats.get("failed")
        except Exception as e:
            print(f"[run] failed: {e}", flush=True)
            held_up = True
        stuck = 0 if waiting() < left else stuck + 1
        if stuck >= TRIES:
            return
        if held_up or stuck:
            print("[run] taking a break", flush=True)
            time.sleep(BREAK)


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
        problems.append(f"{GOOGLE} sync failed: {str(e)[:200]}")
    try:
        stats = run(delay)
    except Exception as e:
        print(f"[run] failed: {e}", flush=True)
        stats = {}
        problems.append(f"Processing failed: {str(e)[:200]}")
    if state.get("last_import"):
        state["last_import"]["tokens"] += stats.get("tokens", 0)
    problems += _problems(stats)
    state["last_run"] = int(time.time())
    state["problems"] = problems
    save_state(state)
    return stats


def notices() -> list[str]:
    state = load_state()
    problems = list(state.get("problems", []))
    if not config.daily():
        return [p for p in problems if not p.startswith(GOOGLE)]
    newest = max(state.get("last_export", 0), state.get("since", 0))
    if newest and time.time() - newest > STALE_DAYS * 86400:
        problems.append(f"No new saved posts in Google Drive for {STALE_DAYS} days. The export schedule may have expired.")
    return problems
