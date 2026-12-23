import ipaddress
import json
import mimetypes
import re
import shutil
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

from . import ai, config, manage, mcp, process, system
from . import library as lib
from .db import DATA, ROOT, connect
from .sync import load_state, notices
from .topics import Tags

PAGE = Path(__file__).with_name("web.html")
FONTS = Path(__file__).with_name("fonts")
MEDIA = (DATA / "media").resolve()
FRAMES = DATA / "frames"
REVIEW = DATA / "review.json"
CHUNK = 1 << 18
FIELDS = ("shortcode", "kind", "url", "owner", "caption", "sent_at", "duration", "video_path",
          "thumb_path", "transcript", "ocr_text", "summary", "tagged_at")
_review_lock = threading.Lock()


def load_review() -> dict:
    return json.loads(REVIEW.read_text("utf-8")) if REVIEW.exists() else {}


def save_review(code: str, flagged: bool, note: str) -> None:
    with _review_lock:
        data = load_review()
        if flagged:
            data[code] = {"note": note}
        else:
            data.pop(code, None)
        tmp = REVIEW.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        tmp.replace(REVIEW)


def clean_tags(values) -> list[str]:
    out = {}
    for v in values:
        v = " ".join(str(v).split())[:60]
        if v:
            out.setdefault(v.lower(), v)
    return list(out.values())


def save_tags(code: str, topics, keywords) -> bool:
    con = connect()
    try:
        with con:
            tags = Tags(con)
            return con.execute(
                "UPDATE reels SET topics=?, keywords=? WHERE shortcode=? AND tagged_at IS NOT NULL",
                (json.dumps(tags.topics(clean_tags(topics), by_hand=True)),
                 json.dumps(tags.keywords(clean_tags(keywords), by_hand=True)), code),
            ).rowcount == 1
    finally:
        con.close()


def post_paths(code: str) -> list[Path]:
    if not re.fullmatch(r"[A-Za-z0-9_-]+", code):
        return []
    return [p for p in (*MEDIA.glob(f"{code}.*"), MEDIA / code, FRAMES / code) if p.exists()]


def size_of(paths: list[Path]) -> int:
    return sum(f.stat().st_size for p in paths for f in ([p] if p.is_file() else p.rglob("*")) if f.is_file())


def _remove(path: Path) -> None:
    for left in reversed(range(10)):
        try:
            return shutil.rmtree(path) if path.is_dir() else path.unlink()
        except PermissionError:
            if not left:
                print(f"[web] could not delete {path}", flush=True)
            time.sleep(0.3)


def delete_post(code: str) -> int | None:
    con = connect()
    try:
        with con:
            row = con.execute("SELECT rowid AS id, * FROM reels WHERE shortcode=?", (code,)).fetchone()
            if not row:
                return None
            con.execute("DELETE FROM reels_vec WHERE rowid=?", (row["id"],))
            con.execute("DELETE FROM reels WHERE shortcode=?", (code,))
            record = {k: row[k] for k in row.keys() if k != "id" and row[k] is not None} | {"status": "deleted"}
            con.execute("INSERT OR REPLACE INTO deleted VALUES (?, ?, ?)",
                        (code, int(time.time()), json.dumps(record, ensure_ascii=False)))
    finally:
        con.close()
    save_review(code, False, "")
    lib.forget(code)
    paths = post_paths(code)
    freed = size_of(paths)
    for p in paths:
        _remove(p)
    return freed


def library() -> dict:
    con = connect()
    try:
        rows = con.execute("SELECT * FROM reels WHERE extracted_at IS NOT NULL ORDER BY sent_at DESC").fetchall()
        total = con.execute("SELECT count(*) FROM reels").fetchone()[0]
    finally:
        con.close()
    review = load_review()
    reels = []
    for r in rows:
        item = {f: r[f] for f in FIELDS}
        item["topics"] = json.loads(r["topics"] or "[]")
        item["keywords"] = json.loads(r["keywords"] or "[]")
        item["media"] = json.loads(r["media"] or "null") or [f for f in (r["video_path"], r["thumb_path"]) if f]
        item["posted_at"] = lib.posted_at(r)
        item["flag"] = review.get(r["shortcode"])
        reels.append(item)
    return {"total": total, "reels": reels, "collections": lib.collections(), "notice": notices()}


def stats() -> dict:
    con = connect()
    try:
        row = con.execute("""SELECT count(*) AS posts, max(extracted_at) AS last_added, max(sent_at) AS last_saved,
            sum(sent_at > unixepoch() - 30 * 86400) AS month
            FROM reels WHERE extracted_at IS NOT NULL""").fetchone()
        deleted = con.execute("SELECT count(*) FROM deleted").fetchone()[0]
    finally:
        con.close()
    state = load_state()
    return {**dict(row), "deleted": deleted, "last_check": state.get("last_run"),
            "last_import": state.get("last_import"), "bytes": size_of([MEDIA])}


def progress() -> dict:
    con = connect()
    try:
        row = con.execute("""SELECT count(*) AS found, count(CASE WHEN status='fetched' THEN 1 END) AS downloaded,
            count(extracted_at) AS ready, count(tagged_at) AS tagged FROM reels WHERE status NOT IN ('dead', 'gave_up')""").fetchone()
        skipped = con.execute("SELECT count(*) FROM reels WHERE status IN ('dead', 'gave_up')").fetchone()[0]
    finally:
        con.close()
    return {**dict(row), "skipped": skipped, "running": system.updating(DATA), "daily": manage.daily_time(), "posts": config.posts(),
            "last_check": load_state().get("last_run")}


def setup() -> dict:
    return {"source": config.source(),
            "models": {"speech": process.WHISPER_MODEL, "meaning": process.EMBED_MODEL.split("/")[-1], "tags": ai.NAME},
            "system": system.NAME, "daily": manage.daily_time(), "wake": manage.wake_time(),
            "run": len(mcp.MODES["/mcp/full"]) > len(mcp.MODES["/mcp"])}


def _known_host(header: str) -> bool:
    name = header.rsplit(":", 1)[0].lower()
    me = socket.gethostname().lower()
    if name in {"localhost", me, f"{me}.local"}:
        return True
    try:
        ipaddress.IPv4Address(name)
        return True
    except ValueError:
        return False


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    def _local(self) -> bool:
        if _known_host(self.headers.get("Host", "")):
            return True
        self._send(403, b"forbidden", "text/plain")
        return False

    def _send(self, code: int, body: bytes, ctype: str, cache: str = "no-store") -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", cache)
        self.end_headers()
        self.wfile.write(body)

    def _json(self, data, code: int = 200) -> None:
        self._send(code, json.dumps(data, ensure_ascii=False).encode(), "application/json; charset=utf-8")

    def do_GET(self):
        if not self._local():
            return
        url = urlsplit(self.path)
        try:
            if url.path == "/" or url.path in ("/collections", "/stats", "/config", "/mcp-guide", "/keys", "/about") or re.fullmatch(r"/c/[0-9a-f]+", url.path):
                self._send(200, PAGE.read_bytes(), "text/html; charset=utf-8")
            elif url.path == "/api/reels":
                self._json(library())
            elif url.path == "/api/search":
                from .search import search
                q = parse_qs(url.query).get("q", [""])[0].strip()
                hits = search(q) if q else []
                self._json([h["shortcode"] for h in hits])
            elif url.path == "/api/stats":
                self._json(stats())
            elif url.path == "/api/progress":
                self._json({**progress(), **self._folder()})
            elif url.path == "/api/config":
                self._json({**setup(), **self._folder()})
            elif url.path == "/api/size":
                self._json(size_of(post_paths(parse_qs(url.query).get("code", [""])[0])))
            elif re.fullmatch(r"/fonts/[a-z-]+\.woff2", url.path) and (FONTS / url.path[7:]).is_file():
                self._send(200, (FONTS / url.path[7:]).read_bytes(), "font/woff2", "max-age=31536000")
            elif url.path.startswith("/media/"):
                self._media(unquote(url.path))
            else:
                self._send(404, b"not found", "text/plain")
        except (BrokenPipeError, ConnectionResetError):
            self.close_connection = True

    def do_POST(self):
        if not self._local():
            return
        if (self.headers.get("Content-Type") or "").split(";")[0].strip() != "application/json":
            self.close_connection = True
            self._send(400, b"bad request", "text/plain")
            return
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
            if self.path in mcp.MODES:
                self._mcp(body)
                return
            if self.path == "/api/collection":
                made = lib.create(body["title"])
                self._json({"collections": lib.collections()}, 200 if made else 409)
                return
            if self.path == "/api/collection/delete":
                lib.drop(str(body["key"]))
                self._json({"collections": lib.collections()})
                return
            if self.path == "/api/daily-time":
                problem = manage.move_daily(str(body["time"]))
                self._json({"problem": problem, "daily": manage.daily_time(), "wake": manage.wake_time()})
                return
            code = str(body["shortcode"])
            if self.path == "/api/post-collections":
                lib.collect(code, list(body["collections"]))
                self._json({"collections": lib.collections()})
            elif self.path == "/api/flag":
                save_review(code, bool(body["flagged"]), str(body.get("note", "")))
                self._json({"ok": True})
            elif self.path == "/api/tags":
                ok = save_tags(code, body["topics"], body["keywords"])
                self._json({"ok": ok}, 200 if ok else 409)
            elif self.path == "/api/delete":
                freed = delete_post(code)
                self._json({"freed": freed}, 404 if freed is None else 200)
            else:
                self._send(404, b"not found", "text/plain")
        except (KeyError, TypeError, ValueError):
            self._send(400, b"bad request", "text/plain")
        except (Exception, SystemExit) as e:
            print(f"[web] {self.path} failed: {e}", flush=True)
            self._send(500, b"failed", "text/plain")

    def _folder(self) -> dict:
        if not ipaddress.ip_address(self.client_address[0]).is_loopback:
            return {}
        return {"folder": f"~/{ROOT.relative_to(Path.home()).as_posix()}" if ROOT.is_relative_to(Path.home()) else str(ROOT)}

    def _mcp(self, body) -> None:
        if self.path != "/mcp" and not ipaddress.ip_address(self.client_address[0]).is_loopback:
            self._send(403, b"this address only works on this machine. Use /mcp", "text/plain")
            return
        reply = mcp.handle(body, f"http://{self.headers['Host']}", self.path)
        if reply is None:
            self._send(202, b"", "application/json")
        else:
            self._json(reply)

    def _media(self, path: str) -> None:
        file = (DATA / path.lstrip("/")).resolve()
        if not file.is_relative_to(MEDIA) or not file.is_file():
            self._send(404, b"not found", "text/plain")
            return
        size = file.stat().st_size
        start, end, code = 0, size - 1, 200
        m = re.fullmatch(r"bytes=(\d*)-(\d*)", self.headers.get("Range", ""))
        if m and (m[1] or m[2]):
            if m[1]:
                start = int(m[1])
                end = min(int(m[2]), size - 1) if m[2] else size - 1
            else:
                start = max(0, size - int(m[2]))
            if start > end:
                self.send_response(416)
                self.send_header("Content-Range", f"bytes */{size}")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            code = 206
        self.send_response(code)
        self.send_header("Content-Type", mimetypes.guess_type(file.name)[0] or "application/octet-stream")
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Cache-Control", "private, max-age=86400")
        self.send_header("Content-Length", str(end - start + 1))
        if code == 206:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.end_headers()
        with file.open("rb") as f:
            f.seek(start)
            left = end - start + 1
            while left > 0 and (chunk := f.read(min(CHUNK, left))):
                self.wfile.write(chunk)
                left -= len(chunk)


def serve(port: int = 8420, host: str = "127.0.0.1") -> None:
    from .process import embed
    ThreadingHTTPServer.allow_reuse_address = not system.WINDOWS
    server = ThreadingHTTPServer((host, port), Handler)
    print(f"http://{host}:{port}", flush=True)

    threading.Thread(target=embed, args=(["warm up"],), daemon=True).start()
    server.serve_forever()
