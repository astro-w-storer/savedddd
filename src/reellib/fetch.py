import json
import random
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

import yt_dlp

from . import config, system
from .db import DATA, connect

MEDIA = DATA / "media"
VIDEO_EXT = {".mp4", ".webm", ".mkv", ".mov"}
IMAGE_EXT = {".jpg", ".jpeg", ".webp", ".png", ".heic"}
MAX_ATTEMPTS = 3
BLOCK_MARKERS = ("rate-limit", "rate limit", "429", "login required", "checkpoint", "please wait")
DEAD_MARKERS = ("not available", "removed", "404", "does not exist", "private")
NO_VIDEO_MARKERS = ("no video",)
NETWORK_MARKERS = ("failed to establish", "connection", "timed out", "name resolution",
                   "network is unreachable", "temporary failure", "max retries exceeded")


def wait_for_network(timeout: float = 300) -> bool:
    import socket
    end = time.time() + timeout
    while time.time() < end:
        try:
            socket.create_connection(("www.instagram.com", 443), timeout=5).close()
            return True
        except OSError:
            time.sleep(10)
    return False


class FetchError(Exception):
    pass


class _Quiet:
    def debug(self, msg): pass
    def info(self, msg): pass
    def warning(self, msg): pass
    def error(self, msg): pass


def _opts() -> dict:
    return {
        "cookiesfrombrowser": (*config.browser(), None, None),
        "outtmpl": str(MEDIA / "%(id)s.%(ext)s"),
        "format": "bv*+ba/b",
        "format_sort": ["res:1080"],
        "merge_output_format": "mp4",
        "writethumbnail": True,
        "postprocessors": [{"key": "FFmpegThumbnailsConvertor", "format": "jpg"}],
        "ffmpeg_location": system.ffmpeg(),
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "logger": _Quiet(),
    }


def _find(code: str, exts: tuple[str, ...]) -> str | None:
    for ext in exts:
        p = MEDIA / f"{code}.{ext}"
        if p.exists():
            return p.relative_to(DATA).as_posix()
    return None


def _about(folder: Path) -> dict:
    """Creator, caption and date, from the details saved beside each file. The details are then deleted."""
    about = {}
    for f in sorted(folder.glob("*.json")):
        if not about:
            d = json.loads(f.read_text("utf-8"))
            about = {"owner": d.get("username"), "caption": d.get("description")}
            if when := d.get("post_date"):
                about["posted"] = int(datetime.fromisoformat(when).replace(tzinfo=UTC).timestamp())
        f.unlink()
    return about


def _gallery(code: str, url: str) -> tuple[list[str], str | None, str | None, dict]:
    out = MEDIA / code
    out.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run(
        [sys.executable, "-m", "gallery_dl",
         "--cookies-from-browser", ":".join(filter(None, config.browser())),
         "-o", "downloader.ytdl.raw-options=" + json.dumps({"ffmpeg_location": system.ffmpeg()}),
         "--write-metadata", "-D", str(out), "-f", "{num:>02}.{extension}", url],
        capture_output=True, encoding="utf-8", errors="replace", timeout=600, **system.HIDDEN,
    )
    about = _about(out)
    files = sorted(f for f in out.iterdir() if f.suffix.lower() in VIDEO_EXT | IMAGE_EXT)
    if proc.returncode != 0 and not files:
        if not any(out.iterdir()):
            out.rmdir()
        raise FetchError((proc.stderr or proc.stdout).strip()[-500:] or "gallery-dl failed")
    rel = [f.relative_to(DATA).as_posix() for f in files]
    video = next((r for r in rel if Path(r).suffix.lower() in VIDEO_EXT), None)
    thumb = next((r for r in rel if Path(r).suffix.lower() in IMAGE_EXT), None)
    if not thumb and video:
        jpg = out / "thumb.jpg"
        subprocess.run([system.ffmpeg(), "-v", "error", "-y", "-i", str(DATA / video), "-frames:v", "1", str(jpg)], check=False, **system.HIDDEN)
        thumb = jpg.relative_to(DATA).as_posix() if jpg.exists() else None
    if not rel:
        raise FetchError("no video formats found by gallery-dl")
    return rel, video, thumb, about


def _classify(msg: str) -> str:
    m = msg.lower()
    if any(x in m for x in BLOCK_MARKERS) or any(x in m for x in NETWORK_MARKERS):
        return "blocked"
    if any(x in m for x in NO_VIDEO_MARKERS):
        return "no_video"
    if any(x in m for x in DEAD_MARKERS):
        return "dead"
    return "failed"


def _download(ydl, kind: str, code: str, url: str) -> tuple[list[str], str | None, str | None, dict]:
    """Files, video, thumbnail, and what the post says about itself."""
    if kind == "post":
        return _gallery(code, url)
    try:
        info = ydl.extract_info(url, download=True)
        video = _find(code, ("mp4", "webm", "mkv"))
        thumb = _find(code, ("jpg", "webp", "png"))
        if video:
            about = {"owner": info.get("channel"), "caption": info.get("description"),
                     "posted": info.get("timestamp"), "duration": info.get("duration")}
            return [p for p in (video, thumb) if p], video, thumb, about
    except yt_dlp.utils.DownloadError as e:
        if _classify(str(e)) != "no_video":
            raise
    return _gallery(code, url)


def pending(con, limit: int | None = None):
    return con.execute(
        "SELECT shortcode, kind, url, attempts FROM reels"
        " WHERE status IN ('new','failed','no_video')"
        " AND (next_attempt_at IS NULL OR next_attempt_at <= ?)"
        " ORDER BY sent_at DESC" + (" LIMIT ?" if limit else ""),
        (int(time.time()), limit) if limit else (int(time.time()),),
    ).fetchall()


def fetch(limit: int | None, delay: float, on_item=None) -> dict:
    MEDIA.mkdir(parents=True, exist_ok=True)
    if not wait_for_network():
        print("No network after 5 min; skipping downloads.", flush=True)
        return {}
    con = connect()
    rows = pending(con, limit)
    stats = {"fetched": 0, "dead": 0, "no_video": 0, "failed": 0, "gave_up": 0, "blocked": 0}
    blocked = 0
    with yt_dlp.YoutubeDL(_opts()) as ydl:
        for i, r in enumerate(rows):
            code = r["shortcode"]
            attempts = r["attempts"]
            files = video = thumb = None
            about = {}
            error, next_at = None, None
            try:
                files, video, thumb, about = _download(ydl, r["kind"], code, r["url"])
                status = "fetched"
                blocked = 0
            except (yt_dlp.utils.DownloadError, FetchError, subprocess.TimeoutExpired) as e:
                error = str(e)[:500]
                status = _classify(error)
                if status == "blocked":
                    blocked += 1
                    if not wait_for_network():
                        print("Network lost; stopping.", flush=True)
                        break
                    status = "failed"
                    stats["blocked"] += 1
                else:
                    attempts += 1
                    if status in ("failed", "no_video"):
                        if attempts >= MAX_ATTEMPTS:
                            status = "gave_up"
                        else:
                            next_at = int(time.time()) + 86400 * 2 ** (attempts - 1)
            with con:
                con.execute(
                    "UPDATE reels SET status=?, error=?, video_path=?, thumb_path=?, duration=?, media=?,"
                    " attempts=?, next_attempt_at=?, posted_at=coalesce(?, posted_at),"
                    " owner=coalesce(nullif(owner, ''), ?), caption=coalesce(nullif(caption, ''), ?) WHERE shortcode=?",
                    (status, error, video, thumb, about.get("duration"), json.dumps(files) if files else None,
                     attempts, next_at, about.get("posted"), about.get("owner"), about.get("caption"), code),
                )
            stats[status] += 1
            print(f"[fetch {i + 1}/{len(rows)}] {code} {status}" + (f" ({error[:120]})" if error else ""), flush=True)
            if on_item and status == "fetched":
                on_item(code)
            if blocked >= 3:
                print("Stopping: 3 consecutive rate-limit, login or network errors.", flush=True)
                break
            if i < len(rows) - 1:
                time.sleep(delay + random.uniform(0, delay / 3))
    return stats
