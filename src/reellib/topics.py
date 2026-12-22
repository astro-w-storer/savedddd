"""Tags: the topics the AI has picked from this library's own posts, and the user's rules for them.

Nothing is built in. The first batch of posts sets the first topics and later batches reuse or add to them.
Rules live in the library's own database (tag_rules). use is the name to write instead, or empty for a blocked tag.
"""
import json
import re
from collections import Counter
from collections.abc import Callable

from .db import connect

KNOWN = 100  # topics shown to the AI with each batch
LISTED = 100
MAX_NAME = 60
ACTIONS = ("list", "rename", "add", "remove", "block", "reset")


def fold(tag: str) -> str:
    """What spellings of one tag share: Home Lab, home-lab and Homelab are all homelab."""
    text = " ".join(str(tag).split()).casefold()
    return re.sub(r"[^\w#+>]|_", "", text.replace("&", "and")) or text


def _unique(tags) -> list[str]:
    out = {}
    for tag in tags:
        out.setdefault(fold(tag), tag)
    return list(out.values())


class Tags:
    """Every topic in the library and every rule, as they are now."""

    def __init__(self, con):
        self.rules = {r["tag"]: dict(r) for r in con.execute("SELECT * FROM tag_rules ORDER BY rowid")}
        self.counts = Counter(t for row in con.execute("SELECT topics FROM reels WHERE topics IS NOT NULL")
                              for t in json.loads(row[0]))
        self.spelling: dict[str, str] = {}
        for tag, _ in self.counts.most_common():
            self.spelling.setdefault(fold(tag), tag)
        self.spelling |= {fold(r["use"]): r["use"] for r in self.rules.values() if r["use"]}

    def blocked(self) -> list[str]:
        return [r["name"] for r in self.rules.values() if not r["use"]]

    def added(self) -> list[str]:
        return [r["use"] for key, r in self.rules.items() if r["use"] and fold(r["use"]) == key]

    def known(self) -> list[str]:
        """Topics for the AI to reuse: the user's own first, then the most used."""
        return _unique([*self.added(), *(t for t, _ in self.counts.most_common())])[:KNOWN]

    def topic(self, tag: str) -> str:
        key = fold(tag)
        return self.rules.get(key, {}).get("use") or self.spelling.get(key) or " ".join(str(tag).split())

    def topics(self, tags, by_hand: bool = False) -> list[str]:
        """Blocked tags are dropped, unless the user typed them in by hand."""
        return _unique(self.topic(t) for t in tags if fold(t) and (by_hand or not self._blocks(t)))

    def keywords(self, tags, by_hand: bool = False) -> list[str]:
        out = {}
        for tag in tags:
            rule = self.rules.get(fold(tag))
            if rule and rule["keywords"]:
                if rule["use"]:
                    tag = rule["use"].lower()
                elif not by_hand:
                    continue
            out.setdefault(str(tag).lower(), str(tag))
        return list(out.values())

    def _blocks(self, tag: str) -> bool:
        rule = self.rules.get(fold(tag))
        return bool(rule) and not rule["use"]


# ---------- changes the user asks for ----------

def edit(action: str, tag: str = "", to: str = "", ids: list[int] | None = None) -> str:
    """Do one of ACTIONS and say what happened."""
    if action not in ACTIONS:
        raise ValueError(f"action must be one of: {', '.join(ACTIONS)}.")
    tag, to = (" ".join(value.split()) for value in (tag, to))
    if action != "list" and not tag:
        raise ValueError(f"{action} needs tag.")
    if action == "rename" and not to:
        raise ValueError("rename needs to: the name to use instead.")
    if to and action != "rename":
        raise ValueError(f"{action} does not take to. Only rename does.")
    if ids and action not in ("add", "remove"):
        raise ValueError(f"{action} works on the whole library, so leave out ids.")
    for name in (tag, to):
        if name.lower().startswith("collection:"):
            raise ValueError("Collections are not tags. The user can change them on the website.")
        if len(name) > MAX_NAME:
            raise ValueError(f"A tag can be up to {MAX_NAME} characters.")
    con = connect()
    try:
        with con:
            con.execute("BEGIN IMMEDIATE")  # the daily update may be tagging at the same time
            tags = Tags(con)
            if action == "list":
                return _list(con, tags, tag)
            if action == "rename":
                return _rename(con, tags, tag, to)
            if action == "add":
                return _add(con, tags, tag, ids)
            if action == "reset":
                return _reset(con, tags, tag)
            return _remove(con, tags, tag, ids, block=action == "block")
    finally:
        con.close()


def _posts(n: int) -> str:
    return f"{n:,} post{'' if n == 1 else 's'}"


def _save(con, rules: dict) -> None:
    con.execute("DELETE FROM tag_rules")
    con.executemany("INSERT INTO tag_rules (tag, name, use, keywords) VALUES (:tag, :name, :use, :keywords)", rules.values())


def _change(con, change: Callable, ids: list[int] | None = None) -> int:
    """Run change(topics, keywords) on these posts, or all of them. Returns how many are different."""
    changed = 0
    for row in con.execute("SELECT rowid AS id, topics, keywords FROM reels WHERE topics IS NOT NULL OR keywords IS NOT NULL").fetchall():
        if ids is not None and row["id"] not in ids:
            continue
        old = json.loads(row["topics"] or "[]"), json.loads(row["keywords"] or "[]")
        new = change(*old)
        if new != old:
            con.execute("UPDATE reels SET topics=?, keywords=? WHERE rowid=?", (*map(json.dumps, new), row["id"]))
            changed += 1
    return changed


def _check_ids(con, ids: list[int]) -> None:
    ready = {r[0] for r in con.execute("SELECT rowid FROM reels WHERE tagged_at IS NOT NULL")}
    if missing := [i for i in ids if i not in ready]:
        raise ValueError(f"These posts do not exist or are not tagged yet: {', '.join(map(str, missing))}. Use ids from search.")


def _rename(con, tags: Tags, tag: str, to: str) -> str:
    key, target, rules = fold(tag), fold(to), tags.rules
    # Keywords are for exact searches, so merging two topics leaves them alone.
    keywords = key == target or all(fold(t) != key for t in tags.counts)
    for rule in rules.values():
        if rule["use"] and fold(rule["use"]) in (key, target):
            rule["use"] = to
    if target in rules and (not rules[target]["use"] or fold(rules[target]["use"]) != target):
        del rules[target]
    rules[key] = {"tag": key, "name": tag, "use": to, "keywords": int(keywords)}
    _save(con, rules)

    def swap(old, name):
        return _unique(name if fold(t) in (key, target) else t for t in old) if any(fold(t) in (key, target) for t in old) else old
    n = _change(con, lambda topics, words: (swap(topics, to), swap(words, to.lower()) if keywords else words))
    return f'Changed "{tag}" to "{to}" on {_posts(n)}. New posts will use "{to}" too.'


def _add(con, tags: Tags, tag: str, ids: list[int] | None) -> str:
    key = fold(tag)
    if tags._blocks(tag):
        del tags.rules[key]
    name = tags.topic(tag)
    if ids:
        _check_ids(con, ids)
        _save(con, tags.rules)
        n = _change(con, lambda topics, words: (_unique([*topics, name]), words), ids)
        return f'Added "{name}" to {_posts(n)}.' + (" The rest already had it." if n < len(set(ids)) else "")
    if key not in tags.rules:
        tags.rules[key] = {"tag": key, "name": name, "use": name, "keywords": 0}
    _save(con, tags.rules)
    return f'"{name}" is now a topic new posts can get. To put it on posts already saved, find them with search and add it with their ids.'


def _remove(con, tags: Tags, tag: str, ids: list[int] | None, block: bool) -> str:
    key, rules = fold(tag), tags.rules
    if ids:
        _check_ids(con, ids)
    elif block:
        # Names that were merged into this one are blocked with it.
        for rule in rules.values():
            if rule["use"] and fold(rule["use"]) == key:
                rule["use"] = None
        rules[key] = {"tag": key, "name": tag, "use": None, "keywords": 1}
    elif key in rules and fold(rules[key]["use"] or "") == key:
        del rules[key]
    _save(con, rules)
    n = _change(con, lambda topics, words: tuple([t for t in old if fold(t) != key] for old in (topics, words)), ids)
    return f'Removed "{tag}" from {_posts(n)}.' + (
        " It will not be used again." if block else "" if ids else " New posts can still get it. Use block to stop that.")


def _reset(con, tags: Tags, tag: str) -> str:
    if not tags.rules.pop(fold(tag), None):
        raise ValueError(f'There is no rule for "{tag}". Use list to see the rules.')
    _save(con, tags.rules)
    return f'Forgot the rule for "{tag}". New posts can get it again. Posts already saved stay as they are.'


def _list(con, tags: Tags, tag: str) -> str:
    def lines(counts: Counter, limit: int) -> str:
        found = [(t, n) for t, n in counts.most_common() if fold(tag) in fold(t)]
        rest = f"; and {len(found) - limit:,} more" if len(found) > limit else ""
        return "; ".join(f"{t} ({n})" for t, n in found[:limit]) + rest or "none"
    out = [f"Topics, with how many posts have each: {lines(tags.counts, LISTED)}"]
    if tag:
        words = Counter(w for r in con.execute("SELECT keywords FROM reels WHERE keywords IS NOT NULL") for w in json.loads(r[0]))
        out.append(f"Keywords: {lines(words, LISTED)}")
    renamed = [f"{r['name']} -> {r['use']}" for key, r in tags.rules.items() if r["use"] and fold(r["use"]) != key]
    for title, names in (("Added or respelled by the user", tags.added()), ("Renamed", renamed), ("Blocked", tags.blocked())):
        if names:
            out.append(f"{title}: {'; '.join(names)}")
    return "\n".join(out)
