"""Library API for the MCP server and the website's collections."""
import json
import secrets
import threading
from datetime import datetime

from .db import connect
from .ingest import uploaded_at
from .search import rank, strong
from .topics import Tags, fold

PART_CHARS = 6000
MAX_READ = 5
_lock = threading.Lock()


def _rows(sql: str, args=()) -> list:
    con = connect()
    try:
        return con.execute(sql, args).fetchall()
    finally:
        con.close()


def _write(*steps: tuple) -> None:
    con = connect()
    try:
        with con:
            for step in steps:
                con.execute(*step)
    finally:
        con.close()


def posted_at(row) -> int:
    """When Instagram says it was posted. Older rows do not have that, so use the upload time."""
    return min(row["posted_at"] or uploaded_at(row["shortcode"]), row["sent_at"])


def _day(when: int) -> str:
    return datetime.fromtimestamp(when).strftime("%Y-%m-%d")


# ---------- reading ----------

def posts() -> list[dict]:
    tags: dict[str, list[str]] = {}
    for c in collections():
        for code in c["codes"]:
            tags.setdefault(code, []).append(TAG + c["title"])
    return [{
        "id": r["id"],
        "date": _day(r["sent_at"]),
        "creator": r["owner"] or "",
        "summary": r["summary"] or (r["caption"] or "").strip().split("\n")[0][:140],
        "topics": json.loads(r["topics"] or "[]") + tags.get(r["shortcode"], []),
        "keywords": json.loads(r["keywords"] or "[]"),
        "url": r["url"],
    } for r in _rows("SELECT rowid AS id, * FROM reels WHERE extracted_at IS NOT NULL ORDER BY sent_at DESC")]


def search(query: str = "", limit: int = 10, topic: str = "", creator: str = "", since: str = "") -> list[dict]:
    found = posts()
    if topic:
        con = connect()
        try:
            named = Tags(con).topic(topic)
        finally:
            con.close()
        found = [p for p in found if any(topic.lower() in t.lower() or named.lower() in t.lower() or fold(t) == fold(named)
                                         for t in p["topics"])]
    if creator:
        found = [p for p in found if creator.lower().lstrip("@") in p["creator"].lower()]
    if since:
        try:
            datetime.strptime(since, "%Y-%m-%d")
        except ValueError:
            raise ValueError("since must be a date like 2026-12-01.") from None
        found = [p for p in found if p["date"] >= since]
    if query.strip():
        fits = strong(query)
        by_id = {p["id"]: p for p in found if p["id"] in fits}
        found = [by_id[i] for i, _ in rank(query, 4096) if i in by_id]
    return found[:max(1, min(int(limit), 50))]


def _post(id: int):
    rows = _rows("SELECT * FROM reels WHERE rowid=? AND extracted_at IS NOT NULL", (int(id),))
    if not rows:
        raise ValueError(f"There is no post {id}. Use an id from search.")
    return rows[0]


def _part(value: str | None) -> str:
    value = value or ""
    return value if len(value) <= PART_CHARS else f"{value[:PART_CHARS]} [cut: first {PART_CHARS:,} of {len(value):,} characters]"


def text(id: int) -> dict:
    r = _post(id)
    return {"caption": _part(r["caption"]), "transcript": _part(r["transcript"]), "screen": _part(r["ocr_text"])}


def read(ids: list[int]) -> str:
    out = []
    for i in ids[:MAX_READ]:
        r = _post(i)
        facts = {"link": r["url"], "creator": "@" + (r["owner"] or "unknown"), "posted": _day(posted_at(r)), "saved": _day(r["sent_at"])}
        out.append(f"# {i}\n" + "\n".join(f"{k}: {v}" for k, v in (facts | text(i)).items() if v))
    if left := ids[MAX_READ:]:
        out.append(f"Only {MAX_READ} posts can be read at once. Not read: {', '.join(map(str, left))}")
    return "\n\n".join(out)


# ---------- collections ----------
# Each one is a title and an ordered list of posts. Posts in it act as if tagged "collection:Title".

TAG = "collection:"


def collections() -> list[dict]:
    return [{"key": r["key"], "title": r["title"], "codes": json.loads(r["codes"])}
            for r in _rows("SELECT * FROM collections ORDER BY rowid DESC")]


def _title(value) -> str:
    title = " ".join(str(value).split())
    if title.lower().startswith(TAG):
        title = title[len(TAG):].strip()
    if not title:
        raise ValueError("title is empty. Give the collection a name.")
    return title[:80].strip()


def _named(title: str) -> dict | None:
    return next((c for c in collections() if c["title"].lower() == title.lower()), None)


def _add(title: str, codes: list[str]) -> dict:
    new = {"key": secrets.token_hex(4), "title": title, "codes": codes}
    _write(("INSERT INTO collections VALUES (?, ?, ?)", (new["key"], title, json.dumps(codes))))
    return new


def create(title: str) -> dict | None:
    """Make an empty collection. None if the title is taken."""
    title = _title(title)
    with _lock:
        return None if _named(title) else _add(title, [])


def collect(code: str, titles: list[str]) -> None:
    """Put a post in exactly these collections, making any that do not exist."""
    wanted = {t.lower(): t for t in map(_title, titles)}
    if not _rows("SELECT 1 FROM reels WHERE shortcode=?", (code,)):
        raise ValueError(f"There is no post {code}.")
    with _lock:
        steps = []
        for c in collections():
            keep = wanted.pop(c["title"].lower(), None) is not None
            if keep != (code in c["codes"]):
                codes = [*c["codes"], code] if keep else [x for x in c["codes"] if x != code]
                steps.append(("UPDATE collections SET codes=? WHERE key=?", (json.dumps(codes), c["key"])))
        _write(*steps)
        for title in wanted.values():
            _add(title, [code])


def drop(key: str) -> None:
    """Delete a collection. Its posts stay."""
    _write(("DELETE FROM collections WHERE key=?", (key,)))


def forget(code: str) -> None:
    """Take a deleted post out of every collection."""
    with _lock:
        _write(*(("UPDATE collections SET codes=? WHERE key=?", (json.dumps([x for x in c["codes"] if x != code]), c["key"]))
                 for c in collections() if code in c["codes"]))


def collection(title: str, ids: list[int]) -> str:
    """Make a collection of these posts, in this order. Returns its path. A taken title gets a number."""
    codes = dict(_rows("SELECT rowid, shortcode FROM reels WHERE extracted_at IS NOT NULL"))
    ids = list(dict.fromkeys(int(i) for i in ids))
    unknown = [i for i in ids if i not in codes]
    if unknown or not ids:
        raise ValueError(f"These posts do not exist: {', '.join(map(str, unknown))}. Use ids from search." if unknown
                         else "ids is empty. Give at least one post id from search.")
    title = _title(title)
    with _lock:
        free, n = title, 2
        while _named(free):
            free, n = f"{title} {n}", n + 1
        return "/c/" + _add(free, [codes[i] for i in ids])["key"]
