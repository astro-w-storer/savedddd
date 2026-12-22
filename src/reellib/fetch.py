import json
import random
import shutil
import subprocess
import time
from pathlib import Path

import yt_dlp
from yt_dlp.networking.exceptions import RequestError

from . import system
from .db import DATA, connect

MEDIA = DATA / "media"
VIDEO_EXT = {".mp4", ".webm", ".mkv", ".mov"}
IMAGE_EXT = {".jpg", ".jpeg", ".webp", ".png", ".heic"}
MAX_ATTEMPTS = 3
BLOCK_MARKERS = ("rate-limit", "rate limit", "429", "checkpoint", "please wait")
PRIVATE_MARKERS = ("who follow this account", "restricted video", "private")
DEAD_MARKERS = ("not available", "removed", "404", "does not exist")
EMPTY_IN_A_ROW = 5  # one empty reply is a private or deleted post; many in a row is Instagram refusing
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


def _opts(**more) -> dict:
    """No login is used, so only public posts can be downloaded."""
    return {
        "outtmpl": str(MEDIA / "%(id)s.%(ext)s"),
        "format": "bv*+ba/b",
        "format_sort": ["res:1080"],
        "merge_output_format": "mp4",
        "writethumbnail": True,
        "postprocessors": [{"key": "FFmpegThumbnailsConvertor", "format": "jpg"}],
        "ffmpeg_location": system.ffmpeg(),
        "ignore_no_formats_error": True,  # picture posts have no video, but their pictures are listed
        "quiet": True,
        "no_warnings": True,
        "logger": _Quiet(),
    } | more


def _find(code: str, exts: tuple[str, ...]) -> str | None:
    for ext in exts:
        p = MEDIA / f"{code}.{ext}"
        if p.exists():
            return p.relative_to(DATA).as_posix()
    return None


def _picture(ydl, item: dict, target: Path) -> Path:
    """Save the largest version of a picture. target has no file ending yet."""
    # Without a login the sizes are missing, but the list always runs from smallest to largest.
    with ydl.urlopen(item["thumbnails"][-1]["url"]) as reply:
        body, kind = reply.read(), (reply.headers.get("Content-Type") or "").partition(";")[0]
    if not body or not kind.startswith("image/"):
        raise FetchError("the picture did not download")
    path = target.with_suffix({"image/jpeg": ".jpg", "image/webp": ".webp", "image/png": ".png", "image/heic": ".heic"}.get(kind, ".jpg"))
    path.write_bytes(body)
    return path


def _album(ydl, code: str, items: list[dict]) -> tuple[list[str], str | None, str | None]:
    """Save pictures and videos in order, as 01.jpg, 02.mp4 and so on, in the post's own folder."""
    out = MEDIA / code
    shutil.rmtree(out, ignore_errors=True)  # left by a try that stopped half way
    out.mkdir(parents=True)
    try:
        for n, item in enumerate(items, 1):
            if item.get("formats"):
                with yt_dlp.YoutubeDL(_opts(outtmpl=str(out / f"{n:02}.%(ext)s"), writethumbnail=False, postprocessors=[])) as one:
                    one.process_ie_result(item, download=True)
            elif item.get("thumbnails"):
                _picture(ydl, item, out / f"{n:02}")
            else:
                raise FetchError(f"item {n} of the post is missing")
        files = sorted(f for f in out.iterdir() if f.suffix.lower() in VIDEO_EXT | IMAGE_EXT)
        if len(files) != len(items):
            raise FetchError(f"only {len(files)} of {len(items)} items downloaded")
    except BaseException:
        shutil.rmtree(out, ignore_errors=True)
        raise
    rel = [f.relative_to(DATA).as_posix() for f in files]
    video = next((r for r in rel if Path(r).suffix.lower() in VIDEO_EXT), None)
    thumb = next((r for r in rel if Path(r).suffix.lower() in IMAGE_EXT), None)
    if not thumb and video:
        jpg = out / "thumb.jpg"
        subprocess.run([system.ffmpeg(), "-v", "error", "-y", "-i", str(DATA / video), "-frames:v", "1", str(jpg)], check=False, **system.HIDDEN)
        thumb = jpg.relative_to(DATA).as_posix() if jpg.exists() else None
    return rel, video, thumb


def _seconds(video: Path) -> float | None:
    import av
    try:
        with av.open(str(video)) as f:
            return f.duration / av.time_base if f.duration else None
    except (av.FFmpegError, OSError):
        return None


def _classify(msg: str) -> str:
    m = msg.lower()
    if any(x in m for x in PRIVATE_MARKERS):
        return "dead"
    if any(x in m for x in BLOCK_MARKERS) or any(x in m for x in NETWORK_MARKERS):
        return "blocked"
    return "dead" if any(x in m for x in DEAD_MARKERS) else "failed"


def _download(ydl, code: str, url: str) -> tuple[list[str], str | None, str | None, dict]:
    """Files, video, thumbnail, and what the post says about itself."""
    info = ydl.extract_info(url, download=False, process=False)
    items = list(info.get("entries") or [info])
    about = {"owner": info.get("channel"), "caption": info.get("description"), "posted": info.get("timestamp")}
    if len(items) > 1 or not items[0].get("formats"):
        return *_album(ydl, code, items), about
    ydl.process_ie_result({**items[0], "id": code}, download=True)
    video = _find(code, ("mp4", "webm", "mkv"))
    thumb = _find(code, ("jpg", "webp", "png"))
    if not video:
        raise FetchError("the video did not download")
    return [p for p in (video, thumb) if p], video, thumb, about | {"duration": _seconds(DATA / video)}


def pending(con, limit: int | None = None):
    return con.execute(
        "SELECT shortcode, url, attempts FROM reels"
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
    stats = {"fetched": 0, "dead": 0, "failed": 0, "gave_up": 0, "blocked": 0}
    blocked = empty = 0
    with yt_dlp.YoutubeDL(_opts()) as ydl:
        for i, r in enumerate(rows):
            code = r["shortcode"]
            attempts = r["attempts"]
            files = video = thumb = None
            about = {}
            error, next_at = None, None
            try:
                files, video, thumb, about = _download(ydl, code, r["url"])
                status = "fetched"
                blocked = empty = 0
            except (yt_dlp.utils.DownloadError, RequestError, FetchError) as e:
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
                    empty = empty + 1 if "empty media response" in error else 0
                    if status == "failed":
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
                print("Stopping: 3 consecutive errors. Instagram is asking for a break, or the network is down.", flush=True)
                break
            if empty >= EMPTY_IN_A_ROW:
                stats["blocked"] += 1
                print(f"Stopping: {EMPTY_IN_A_ROW} posts in a row came back empty.", flush=True)
                break
            if i < len(rows) - 1:
                time.sleep(delay + random.uniform(0, delay / 3))
    if gone := stats["dead"] + stats["gave_up"]:
        print(f"{gone} posts are private or no longer on Instagram, so they were skipped.", flush=True)
    return stats
