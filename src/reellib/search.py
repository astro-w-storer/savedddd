import re
import threading

import numpy as np

from .db import connect
from .process import embed

RRF_K = 60
MIN_GAP = 0.12
STOP = set("a an and are as at be by do for from how i in is it me my of on or that the this to what when which with you your".split())
# Question words say nothing about the topic, and pull every post closer together.
FILLER = STOP | set("about any anything can could did find give had has have i'm i've im ive me please saved show some something tell "
                    "there us was were would".split())
_lock = threading.Lock()

LEAD = re.compile(r"\b(?:(?:did|have|had|do) i (?:saved?|have)|i(?:'ve| have)? saved?"
                  r"|(?:which|what|any|my|saved) (?:videos?|posts?|reels?)|(?:videos?|posts?|reels?)(?= (?:about|on)\b))\b", re.I)


def _topic(query: str) -> str:
    """The query without its filler words, or all of it if nothing else is left."""
    lead = LEAD.sub(" ", " ".join(query.replace("\u2019", "'").split()))
    return " ".join(w for w in re.findall(r"[\w'+#.-]+", lead) if w.lower().strip(".") not in FILLER) or query


def _fts_query(q: str) -> str:
    words = re.findall(r"\w+", q.lower())
    return " OR ".join(f'"{w}"' for w in words)


def rank(query: str, k: int = 50) -> list[tuple[int, float]]:
    query = _topic(query)
    with _lock:
        vec = np.asarray(embed([query])[0], dtype=np.float32)
    con = connect()
    try:
        lists = [con.execute(
            "SELECT rowid FROM reels_vec WHERE embedding MATCH ? AND k = ? ORDER BY distance", (vec.tobytes(), k)
        ).fetchall()]
        fq = _fts_query(query)
        if fq:
            lists.append(con.execute(
                "SELECT rowid FROM reels_fts WHERE reels_fts MATCH ? ORDER BY rank LIMIT ?", (fq, k)
            ).fetchall())
    finally:
        con.close()
    scores: dict[int, float] = {}
    for rows in lists:
        for n, r in enumerate(rows):
            scores[r["rowid"]] = scores.get(r["rowid"], 0) + 1 / (RRF_K + n)
    return sorted(scores.items(), key=lambda kv: kv[1], reverse=True)


def strong(query: str) -> set[int]:
    """Rows worth showing: every word typed is in the post, or the meaning is clearly closer than usual.

    Raw distances are not comparable between queries, so closeness is measured from each query's median.
    """
    query = _topic(query)
    with _lock:
        vec = np.asarray(embed([query])[0], dtype=np.float32)
    words = re.findall(r"\w+", query.lower())
    con = connect()
    try:
        near = con.execute("SELECT rowid, distance FROM reels_vec WHERE embedding MATCH ? AND k = 4096",
                           (vec.tobytes(),)).fetchall()
        # Posts with almost no text sit close to every query.
        empty = {r[0] for r in con.execute(
            "SELECT rowid FROM reels WHERE length(coalesce(caption,'') || coalesce(transcript,'') || coalesce(ocr_text,'')) < 20")}
        match = " AND ".join(f'"{w}"*' if len(w) > 3 else f'"{w}"' for w in words)
        keep = {r[0] for r in con.execute("SELECT rowid FROM reels_fts WHERE reels_fts MATCH ?", (match,))} if match else set()
    finally:
        con.close()
    if near:
        usual = float(np.median([r["distance"] for r in near]))
        keep |= {r["rowid"] for r in near if usual - r["distance"] >= MIN_GAP and r["rowid"] not in empty}
    return keep


def search(query: str) -> list[dict]:
    keep = strong(query)
    top = [(i, s) for i, s in rank(query, 4096) if i in keep]
    con = connect()
    try:
        out = []
        for rowid, score in top:
            row = con.execute("SELECT shortcode, owner, summary FROM reels WHERE rowid=?", (rowid,)).fetchone()
            if row:
                out.append({**dict(row), "score": score * RRF_K})
        return out
    finally:
        con.close()
