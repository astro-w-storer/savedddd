import json
import re
import subprocess
import threading
import time
from pathlib import Path

from . import ai, system
from .db import DATA, connect
from .topics import Tags

FRAMES = DATA / "frames"
TAXONOMY = DATA / "taxonomy.json"
VIDEO_EXT = {".mp4", ".webm", ".mkv", ".mov"}
IMAGE_EXT = {".jpg", ".jpeg", ".webp", ".png"}

WHISPER_MODEL = "large-v3"
EMBED_MODEL = "BAAI/bge-m3"
BATCH = 40
FIRST_BATCH = 50  # posts read together to set the first topics
FRAMES_PER_VIDEO = 8
MIN_FRAMES = 4
MAX_IMAGES = 20
SCENE_THRESHOLD = 0.2
CLIP = {"caption": 600, "transcript": 800, "ocr": 500}
EMBED_CHARS = 6000

SYSTEM = "You tag saved social media posts for a personal search index. Reply with JSON only."
TAG_PROMPT = """Tag each item below. Return ONLY a JSON object keyed by item id:
{{"<id>": {{"s": "summary, max 15 words", {topics_field}"k": ["5-10 lowercase search keywords incl. named tools/people/brands, not the creator handle"]}}}}
{topics_note}
{items}"""
TOPICS_FIELD = '"t": ["1-3 broad topics, Title Case, acronyms in capitals"], '
FIRST_TOPICS = "This library has no topics yet and these items set the first ones. Choose broad topics that several items can share."
KNOWN_TOPICS = "Topics in this library: {}\nReuse these, spelled the same, whenever one fits. Add a new topic only when none does."
BLOCKED_TAGS = "Never use these as topics or keywords: {}"

_models: dict = {}
_lock = threading.Lock()


def _model(name: str):
    with _lock:
        if name not in _models:
            if name == "whisper":
                from faster_whisper import WhisperModel
                _models[name] = WhisperModel(WHISPER_MODEL, device="cpu", compute_type="int8")
            elif name == "ocr":
                from rapidocr import RapidOCR
                from rapidocr.utils.typings import ModelType, OCRVersion
                _models[name] = RapidOCR(params={
                    "Global.log_level": "error",
                    "Det.ocr_version": OCRVersion.PPOCRV6, "Det.model_type": ModelType.MEDIUM,
                    "Rec.ocr_version": OCRVersion.PPOCRV6, "Rec.model_type": ModelType.MEDIUM,
                })
            elif name == "embed":
                from sentence_transformers import SentenceTransformer
                _models[name] = SentenceTransformer(EMBED_MODEL, device="cpu")
        return _models[name]


def _media(row) -> list[Path]:
    files = json.loads(row["media"] or "null") or [f for f in (row["video_path"], row["thumb_path"]) if f]
    return [DATA / f for f in files if (DATA / f).exists()]


def _split(files: list[Path]) -> tuple[list[Path], list[Path]]:
    return ([f for f in files if f.suffix.lower() in VIDEO_EXT],
            [f for f in files if f.suffix.lower() in IMAGE_EXT and f.stem != "thumb"])


# ---------- transcription ----------

def _audio(v: Path):
    import numpy as np
    raw = subprocess.run(
        [system.ffmpeg(), "-v", "error", "-i", str(v), "-vn", "-ac", "1", "-ar", "16000", "-f", "f32le", "-"],
        capture_output=True, **system.HIDDEN,
    ).stdout
    return np.frombuffer(raw, np.float32) if raw else None


def _context(row) -> str:
    caption = re.sub(r"#\w+", "", row["caption"] or "")
    return re.sub(r"\s+", " ", f"@{row['owner']}. {caption}").strip()[:220]


def transcribe(row, videos: list[Path]) -> str:
    parts = []
    for v in videos:
        audio = _audio(v)
        if audio is None or len(audio) < 16000:
            continue
        segments, _ = _model("whisper").transcribe(
            audio, vad_filter=True, beam_size=5, initial_prompt=_context(row), condition_on_previous_text=False,
        )
        text = " ".join(s.text.strip() for s in segments).strip()
        if text:
            parts.append(text)
    return "\n\n".join(parts)


# ---------- frames + OCR ----------

def _duration(v: Path) -> float:
    import av
    try:
        with av.open(str(v)) as f:
            return (f.duration or 0) / av.time_base
    except av.error.FFmpegError:
        return 0.0


def _even(seq: list, n: int) -> list:
    if len(seq) <= n:
        return seq
    return [seq[round(i * (len(seq) - 1) / (n - 1))] for i in range(n)]


def _scene_frames(code: str, v: Path, limit: int) -> list[Path]:
    out_dir = FRAMES / code / v.stem
    if out_dir.exists() and any(out_dir.glob("*.jpg")):
        return sorted(out_dir.glob("*.jpg"))
    out_dir.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [system.ffmpeg(), "-v", "error", "-y", "-i", str(v),
         "-vf", f"select='eq(n\\,0)+gt(scene\\,{SCENE_THRESHOLD})',scale=720:-2",
         "-fps_mode", "vfr", str(out_dir / "s%03d.jpg")],
        check=False, **system.HIDDEN,
    )
    scenes = sorted(out_dir.glob("s*.jpg"))
    if len(scenes) < MIN_FRAMES:
        d = _duration(v) or 1.0
        for i in range(MIN_FRAMES):
            f = out_dir / f"e{i}.jpg"
            subprocess.run(
                [system.ffmpeg(), "-v", "error", "-y", "-ss", f"{d * (i + 0.5) / MIN_FRAMES:.2f}", "-i", str(v),
                 "-frames:v", "1", "-vf", "scale=720:-2", str(f)],
                check=False, **system.HIDDEN,
            )
    frames = sorted(out_dir.glob("*.jpg"))
    keep = set(_even(frames, limit))
    for f in frames:
        if f not in keep:
            f.unlink()
    return sorted(keep)


def frames(code: str, files: list[Path]) -> list[Path]:
    videos, images = _split(files)
    per_video = FRAMES_PER_VIDEO if len(videos) <= 1 else max(2, FRAMES_PER_VIDEO // len(videos))
    out = list(images)
    for v in videos:
        out += _scene_frames(code, v, per_video)
    return out[:MAX_IMAGES]


def _norm(text: str) -> str:
    return re.sub(r"\W+", "", text.lower())


def ocr(images: list[Path]) -> str:
    lines, keys = [], []
    for im in images:
        result = _model("ocr")(str(im))
        for text, score in zip(result.txts or [], result.scores or []):
            text = text.strip()
            key = _norm(text)
            if score < 0.8 or len(key) < 3 or any(key in k for k in keys):
                continue
            keys = [k for k in keys if k not in key] + [key]
            lines = [l for l in lines if _norm(l) not in key] + [text]
    return "\n".join(lines)


# ---------- embeddings + topics ----------

def _embed_text(row) -> str:
    parts = [row["caption"], row["transcript"], row["ocr_text"]]
    return "\n\n".join(p for p in parts if p)[:EMBED_CHARS] or f"@{row['owner']}"


def embed(texts: list[str]):
    return _model("embed").encode(texts, normalize_embeddings=True, batch_size=4)


def load_taxonomy() -> dict | None:
    if not TAXONOMY.exists():
        return None
    return json.loads(TAXONOMY.read_text("utf-8"))


def approved_topics() -> list[dict] | None:
    t = load_taxonomy()
    if not t or t.get("status") != "approved":
        return None
    leaves = []
    for cat in t["categories"]:
        subs = cat.get("subcategories") or [{"name": "General", "description": cat.get("description", "")}]
        for sub in subs:
            leaves.append({
                "path": f"{cat['name']} > {sub['name']}",
                "text": f"{cat['name']} > {sub['name']}: {sub.get('description', '')} ({cat.get('description', '')})",
            })
    return leaves


_topic_vecs: dict = {}


def assign_topics(vec, leaves: list[dict], margin: float = 0.04, floor: float = 0.3) -> list[str]:
    import numpy as np
    key = json.dumps(leaves, sort_keys=True)
    if key not in _topic_vecs:
        _topic_vecs.clear()
        _topic_vecs[key] = embed([l["text"] for l in leaves])
    sims = _topic_vecs[key] @ np.asarray(vec)
    order = sims.argsort()[::-1]
    best = sims[order[0]]
    picked = [leaves[i]["path"] for i in order[:3] if sims[i] >= max(floor, best - margin)]
    return picked or [leaves[order[0]]["path"]]


def store_embedding(con, code: str, vec) -> None:
    import numpy as np
    rowid = con.execute("SELECT rowid FROM reels WHERE shortcode=?", (code,)).fetchone()[0]
    con.execute("DELETE FROM reels_vec WHERE rowid=?", (rowid,))
    con.execute("INSERT INTO reels_vec(rowid, embedding) VALUES (?, ?)",
                (rowid, np.asarray(vec, dtype=np.float32).tobytes()))


# ---------- per-item local stage ----------

def extract_one(con, row) -> None:
    code, t0 = row["shortcode"], time.time()
    files = _media(row)
    videos, _ = _split(files)
    transcript = transcribe(row, videos)
    text = ocr(frames(code, files))
    with con:
        con.execute("UPDATE reels SET transcript=?, ocr_text=?, extracted_at=? WHERE shortcode=?",
                    (transcript, text, int(time.time()), code))
    row = con.execute("SELECT * FROM reels WHERE shortcode=?", (code,)).fetchone()
    vec = embed([_embed_text(row)])[0]
    topics = approved_topics()
    with con:
        store_embedding(con, code, vec)
        con.execute("UPDATE reels SET embedded_at=? WHERE shortcode=?", (int(time.time()), code))
        if topics:
            con.execute("UPDATE reels SET topics=? WHERE shortcode=?", (json.dumps(Tags(con).topics(assign_topics(vec, topics))), code))
    print(f"[extract] {code} ({time.time() - t0:.0f}s)", flush=True)


def to_extract(con, limit: int | None = None):
    return con.execute(
        "SELECT * FROM reels WHERE status='fetched' AND (extracted_at IS NULL OR embedded_at IS NULL)"
        " ORDER BY sent_at DESC" + (" LIMIT ?" if limit else ""),
        (limit,) if limit else (),
    ).fetchall()


# ---------- tagging ----------

def _clip(s: str | None, n: int) -> str:
    return re.sub(r"\s+", " ", s or "").strip()[:n]


def _json(text: str):
    match = re.search(r"[\{\[].*[\}\]]", text, re.S)
    if not match:
        raise RuntimeError(f"no JSON in reply: {text[:300]}")
    return json.loads(match.group(0))


def topics_note(tags: Tags, with_topics: bool) -> str:
    """What the AI is told about this library's topics so far."""
    known, blocked = tags.known(), tags.blocked()
    lines = []
    if with_topics:
        lines.append(KNOWN_TOPICS.format("; ".join(known)) if known else FIRST_TOPICS)
    if blocked:
        lines.append(BLOCKED_TAGS.format("; ".join(blocked)))
    return "\n" + "\n".join(lines) + "\n" if lines else ""


def tag_batch(rows, with_topics: bool, tags: Tags) -> tuple[dict, int]:
    items = "\n\n".join(
        f"### id: {r['shortcode']}\ncreator: @{r['owner']}\n"
        f"caption: {_clip(r['caption'], CLIP['caption'])}\n"
        f"speech: {_clip(r['transcript'], CLIP['transcript'])}\n"
        f"on-screen: {_clip(r['ocr_text'], CLIP['ocr'])}"
        for r in rows
    )
    prompt = TAG_PROMPT.format(items=items, topics_field=TOPICS_FIELD if with_topics else "",
                               topics_note=topics_note(tags, with_topics))
    result, tokens = ai.ask(prompt, SYSTEM)
    return _json(result), tokens


def to_tag(con, limit: int | None = None):
    return con.execute(
        "SELECT * FROM reels WHERE status='fetched' AND tagged_at IS NULL AND extracted_at IS NOT NULL"
        " ORDER BY sent_at DESC" + (" LIMIT ?" if limit else ""),
        (limit,) if limit else (),
    ).fetchall()


def batch_size(con) -> int:
    """The first batch waits for more posts, so the first topics come from a fair sample of the library."""
    started = con.execute("SELECT 1 FROM reels WHERE tagged_at IS NOT NULL LIMIT 1").fetchone()
    return BATCH if started else FIRST_BATCH


TAG_PAUSE = DATA / "tagging.paused"


def tag(con, rows) -> dict:
    stats = {"tagged": 0, "failed": 0, "tokens": 0}
    if TAG_PAUSE.exists():
        return stats
    with_topics = approved_topics() is None
    first = batch_size(con)
    queue = [list(rows[:first])] + [list(rows[i:i + BATCH]) for i in range(first, len(rows), BATCH)] if rows else []
    retried = set()
    while queue:
        batch = queue.pop(0)
        try:
            result, tokens = tag_batch(batch, with_topics, Tags(con))
        except Exception as e:
            print(f"[tag] batch of {len(batch)} failed: {str(e)[:200]}", flush=True)
            result, tokens = {}, 0
        stats["tokens"] += tokens
        now = int(time.time())
        missing = []
        with con:
            con.execute("BEGIN IMMEDIATE")
            tags = Tags(con)  # read again: the user may have changed a rule while the AI was working
            for r in batch:
                t = result.get(r["shortcode"])
                if not t or not t.get("k"):
                    missing.append(r)
                    continue
                con.execute(
                    "UPDATE reels SET summary=?, keywords=?, entities=NULL, tagged_at=?, error=NULL WHERE shortcode=?",
                    (t.get("s"), json.dumps(tags.keywords(t["k"])), now, r["shortcode"]),
                )
                if with_topics:
                    con.execute("UPDATE reels SET topics=? WHERE shortcode=?", (json.dumps(tags.topics(t.get("t", []))), r["shortcode"]))
                stats["tagged"] += 1
        for r in missing:
            if r["shortcode"] in retried:
                stats["failed"] += 1
                with con:
                    con.execute("UPDATE reels SET error='tag: missing from the reply' WHERE shortcode=?", (r["shortcode"],))
            else:
                retried.add(r["shortcode"])
                queue.append([r])
        print(f"[tag] +{len(batch) - len(missing)} tagged, tokens so far {stats['tokens']}", flush=True)
    return stats


# ---------- orchestration ----------

def process(limit: int | None = None) -> dict:
    con = connect()
    for row in to_extract(con, limit):
        try:
            extract_one(con, row)
        except Exception as e:
            print(f"[extract] {row['shortcode']} failed: {str(e)[:200]}", flush=True)
            with con:
                con.execute("UPDATE reels SET error=? WHERE shortcode=?", (f"extract: {e}"[:500], row["shortcode"]))
    return tag(con, to_tag(con, limit))


def worker(fetch_done: threading.Event, stats: dict) -> None:
    con = connect()
    failed: set[str] = set()
    while True:
        rows = [r for r in to_extract(con, 5) if r["shortcode"] not in failed]
        if rows:
            row = rows[0]
            try:
                extract_one(con, row)
            except Exception as e:
                failed.add(row["shortcode"])
                print(f"[extract] {row['shortcode']} failed: {str(e)[:200]}", flush=True)
                with con:
                    con.execute("UPDATE reels SET error=? WHERE shortcode=?", (f"extract: {e}"[:500], row["shortcode"]))
            size = batch_size(con)
            ready = to_tag(con, size)
            if len(ready) >= size:
                for k, v in tag(con, ready).items():
                    stats[k] = stats.get(k, 0) + v
            continue
        if fetch_done.is_set():
            for k, v in tag(con, to_tag(con)).items():
                stats[k] = stats.get(k, 0) + v
            return
        time.sleep(5)


def run(delay: float) -> dict:
    from .fetch import fetch
    done = threading.Event()
    stats: dict = {}
    t = threading.Thread(target=worker, args=(done, stats), daemon=True)
    t.start()
    try:
        stats["fetch"] = fetch(None, delay)
    finally:
        done.set()
        t.join()
    return stats


# ---------- taxonomy ----------

TAXONOMY_PROMPT = """Below are one-line descriptions of {n} saved social media posts from one person's library.
They are pre-grouped locally by similarity; group sizes show where the library is dense.

Design a two-level taxonomy for browsing and filtering this library.
- 8 to 15 main categories, Title Case, distinct from each other.
- Each main category has subcategories. Dense areas (large groups) get more, finer subcategories
  (e.g. an AI category might split into skills, workflows, prompting, agents, tools, news).
  Sparse areas get 1 to 3.
- Every subcategory should plausibly hold at least 3 posts.
- One-line description for every category and subcategory, saying what belongs there.
Return ONLY JSON:
[{{"name": "...", "description": "...", "subcategories": [{{"name": "...", "description": "..."}}]}}]

{items}"""


def _kmeans(x, k: int, iters: int = 30, seed: int = 0):
    import numpy as np
    rng = np.random.default_rng(seed)
    centers = x[rng.choice(len(x), k, replace=False)]
    for _ in range(iters):
        labels = (x @ centers.T).argmax(1)
        for j in range(k):
            members = x[labels == j]
            if len(members):
                c = members.mean(0)
                centers[j] = c / (np.linalg.norm(c) or 1)
    return labels


def propose_taxonomy(cap: int = 600) -> dict:
    import numpy as np
    con = connect()
    rows = con.execute(
        "SELECT r.summary, r.caption, r.ocr_text, v.embedding FROM reels r JOIN reels_vec v ON v.rowid = r.rowid"
        " WHERE r.status='fetched' ORDER BY random() LIMIT ?",
        (cap,),
    ).fetchall()
    rows = [r for r in rows if r["summary"] or r["caption"] or r["ocr_text"]]
    x = np.stack([np.frombuffer(r["embedding"], dtype=np.float32) for r in rows])
    k = max(2, min(30, len(rows) // 12))
    labels = _kmeans(x, k)
    groups = sorted(range(k), key=lambda j: -(labels == j).sum())
    blocks = []
    for n, j in enumerate(groups, 1):
        members = [rows[i] for i in np.where(labels == j)[0]]
        if not members:
            continue
        lines = "\n".join(f"- {_clip(r['summary'] or r['caption'] or r['ocr_text'], 140)}" for r in members)
        blocks.append(f"## group {n} ({len(members)} posts)\n{lines}")
    result, tokens = ai.ask(TAXONOMY_PROMPT.format(n=len(rows), items="\n\n".join(blocks)),
                            "You design content taxonomies. Reply with JSON only.")
    data = {"status": "proposed", "sample": len(rows), "tokens": tokens, "categories": _json(result)}
    TAXONOMY.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    return data


def apply_taxonomy() -> int:
    import numpy as np
    topics = approved_topics()
    if not topics:
        raise SystemExit("No approved taxonomy. Run: uv run savedddd taxonomy approve")
    con = connect()
    rows = con.execute(
        "SELECT r.shortcode, v.embedding FROM reels r JOIN reels_vec v ON v.rowid = r.rowid"
    ).fetchall()
    tags = Tags(con)
    with con:
        for r in rows:
            vec = np.frombuffer(r["embedding"], dtype=np.float32)
            con.execute("UPDATE reels SET topics=? WHERE shortcode=?", (json.dumps(tags.topics(assign_topics(vec, topics))), r["shortcode"]))
    return len(rows)
