import json
import re
import zipfile
from pathlib import Path

from . import config
from .db import connect

THREAD_RE = re.compile(r"messages/inbox/[^/]+/message_\d+\.json$")
SAVED_RE = re.compile(r"(^|/)saved_(posts|collections)(_\d+)?\.json$")
ID_CHARS = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_"
ID_EPOCH = 1314220021721
LINK_RE = re.compile(r"instagram\.com/(reel|reels|p|tv)/([A-Za-z0-9_-]+)")


def fix_text(s: str | None) -> str | None:
    if not s:
        return s
    try:
        return s.encode("latin-1").decode("utf-8")
    except (UnicodeEncodeError, UnicodeDecodeError):
        return s


def _files(src: Path, wanted: re.Pattern):
    if src.is_file() and src.suffix == ".json":
        yield json.loads(src.read_text("utf-8"))
    elif src.is_file() and src.suffix == ".zip":
        with zipfile.ZipFile(src) as z:
            for name in z.namelist():
                if wanted.search(name):
                    yield json.loads(z.read(name))
    else:
        for f in src.rglob("*.json"):
            if wanted.search(f.as_posix()):
                yield json.loads(f.read_text("utf-8"))


def _messages(data, sender: str):
    """(link, creator, caption, time) for each post the sender shared."""
    if not isinstance(data, dict) or fix_text(data.get("title")) != sender:
        return
    for m in data.get("messages", []):
        if fix_text(m.get("sender_name")) == sender:
            share = m.get("share") or {}
            yield share.get("link"), share.get("original_content_owner"), share.get("share_text"), m["timestamp_ms"] // 1000


def uploaded_at(code: str) -> int:
    """When a post went up. The time is the top bits of its short code."""
    number = 0
    for char in code[:11]:
        number = number * 64 + ID_CHARS.index(char)
    return ((number >> 23) + ID_EPOCH) // 1000


def _labels(values: list) -> dict:
    return {v.get("label") or v.get("title"): v.get("dict") or v.get("href") or v.get("value") or v.get("timestamp_value")
            for v in values if isinstance(v, dict)}


def _link(values) -> str | None:
    """The post's link, whatever its label is called. Instagram translates the labels."""
    texts = (t.strip() for v in values if isinstance(v, dict) for t in (v.get("href"), v.get("value")) if isinstance(t, str))
    return next((t for t in texts if LINK_RE.search(t) and " " not in t and "\n" not in t), None)  # a caption can mention a link


def _flat(values) -> list[dict]:
    """Every labelled value, however deeply it is grouped."""
    return [x for v in values or [] if isinstance(v, dict) for x in (_flat(v["dict"]) if isinstance(v.get("dict"), list) else [v])]


def _first(values, key: str):
    return next((v[key] for v in values if isinstance(v, dict) and v.get(key)), None)


def _saved_posts(data):
    """(collection, link, creator, caption, time) for each saved post. The collection is None in the list of all posts.

    Instagram has two layouts. The older lists a collection's name, then its posts. The newer nests posts in the collection.
    """
    entries = data if isinstance(data, list) else next((v for v in data.values() if isinstance(v, list)), [])
    group = None
    for e in (e for e in entries if isinstance(e, dict)):
        if "label_values" in e:
            values = e["label_values"]
            # A collection only has its own dates. The latest is never before a post was saved, so the real date wins later.
            when = max([e.get("timestamp") or 0, *(v.get("timestamp_value") or 0 for v in _flat(values))]) or None
            lists = [[x.get("dict") or [] for x in v["dict"] if isinstance(x, dict)] for v in values if isinstance(v.get("dict"), list)]
            nested = next((posts for posts in lists if any(map(_link, posts))), None)
            if _link(values):
                group, posts = None, [values]
            else:
                group, posts = fix_text(_labels(values).get("Name") or _first(values, "value")), nested or []
            for post in posts:
                fields = _labels(post)
                owner = fields["Owner"] if isinstance(fields.get("Owner"), list) else []
                yield group, _link(post), _labels(_flat(owner)).get("Username"), fields.get("Caption"), when
        else:
            values = list((e.get("string_map_data") or {}).values()) + list(e.get("string_list_data") or [])
            link = _link(values)
            if not link:
                group = fix_text(_first(values, "value")) or group
                continue
            name = next((v.get("value") for v in values if v.get("href") == link), None)
            yield group, link, e.get("title") or (name if name != link else None), None, _first(values, "timestamp")


def _saved(data, collection: str):
    for group, *post in _saved_posts(data):
        if not collection or (group or "").lower() == collection.lower():
            yield post


READERS = {"messages": (THREAD_RE, _messages), "saved": (SAVED_RE, _saved)}


def parse(src: Path):
    source = config.required_source()
    wanted, read = READERS[source["type"]]
    files, saved = list(_files(src, wanted)), {}
    if source["type"] == "saved":  # the list of all posts knows when each one was saved
        saved = {m[2]: when for data in files for group, link, _, _, when in _saved_posts(data)
                 if not group and (m := LINK_RE.search(link or ""))}
    for data in files:
        for link, owner, caption, when in read(data, source["name"]):
            match = LINK_RE.search(link or "")
            if not match:
                continue
            kind = "post" if match.group(1) == "p" else "reel"
            code = match.group(2)
            yield {
                "shortcode": code,
                "kind": kind,
                "url": f"https://www.instagram.com/{'p' if kind == 'post' else 'reel'}/{code}/",
                "owner": fix_text(owner),
                "caption": fix_text(caption) or None,
                "sent_at": saved.get(code) or when or uploaded_at(code),
            }


def ingest(src: Path) -> tuple[int, int, int]:
    con = connect()
    before = con.execute("SELECT count(*) FROM reels").fetchone()[0]
    deleted = {r[0] for r in con.execute("SELECT shortcode FROM deleted")}
    seen = 0
    with con:
        for r in parse(src):
            seen += 1
            if r["shortcode"] in deleted:
                continue
            con.execute(
                """INSERT INTO reels (shortcode, kind, url, owner, caption, sent_at)
                   VALUES (:shortcode, :kind, :url, :owner, :caption, :sent_at)
                   ON CONFLICT(shortcode) DO UPDATE SET
                     sent_at = min(sent_at, excluded.sent_at),
                     caption = coalesce(caption, excluded.caption),
                     owner = coalesce(owner, excluded.owner)""",
                r,
            )
    total = con.execute("SELECT count(*) FROM reels").fetchone()[0]
    return seen, total - before, total


def _outline(x):
    """The shape of a file, with labels but nothing personal."""
    if isinstance(x, dict):
        return {k: v if k == "label" or (k == "title" and "dict" in x) else _outline(v) for k, v in x.items()}
    return [_outline(v) for v in x[:2]] if isinstance(x, list) else type(x).__name__


def _why_no_saved(src: Path, wanted: str) -> str:
    files = list(_files(src, SAVED_RE))
    if not files:
        return "It has no saved posts in JSON. Export again with Saved ticked and the format set to JSON."
    found: dict[str, int] = {}
    for group, link, *_ in (p for data in files for p in _saved_posts(data)):
        if link and group:
            found[group] = found.get(group, 0) + 1
    if found and wanted:
        names = ", ".join(f'"{n}" ({found[n]})' for n in sorted(found, key=found.get, reverse=True))
        return f'It has no collection called "{wanted}" with posts in it. It has: {names}. Choose one with: uv run savedddd setup --saved NAME'
    if wanted and any(link for data in files for _, link, *_ in _saved_posts(data)):
        return f'It lists your saved posts, but no collections, so "{wanted}" cannot be picked out. To import everything: uv run savedddd setup --saved all'
    shape = json.dumps([_outline(data) for data in files], ensure_ascii=False)[:1500]
    return f"It has a saved posts file, but no posts in it that this version can read. If you do have saved posts, report this outline of the file: {shape}"


def why_empty(src: Path) -> str:
    """What to do when an export has no posts from the chosen source."""
    source = config.source()
    if source["type"] == "saved":
        return _why_no_saved(src, source["name"])
    found: dict[str, int] = {}
    for data in _files(src, THREAD_RE):
        for m in data.get("messages", []) if isinstance(data, dict) else []:
            if LINK_RE.search((m.get("share") or {}).get("link") or ""):
                name = fix_text(m.get("sender_name"))
                found[name] = found.get(name, 0) + 1
    if not found:
        return "Check the export is JSON and includes your messages."
    top = sorted(found, key=found.get, reverse=True)[:5]
    return (f'It has no posts sent by "{source["name"]}". These people sent the most: '
            + ", ".join(f'"{n}" ({found[n]})' for n in top) + ". Choose one with: uv run savedddd setup --dms NAME")
