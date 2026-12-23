import tomllib

from .db import ROOT

PATH = ROOT / "config.toml"
POSTS = ("older", "new", "both")


def _get(key: str, default: str = "") -> str:
    return str(tomllib.loads(PATH.read_text("utf-8-sig")).get(key, default)) if PATH.exists() else default


def source() -> dict:
    if saved := _get("instagram_saved"):
        return {"type": "saved", "name": "" if saved.lower() == "all" else saved}
    return {"type": "messages", "name": _get("instagram_sender")}


def posts() -> str:
    return found if (found := _get("posts")) in POSTS else "both"


def daily() -> bool:
    return posts() != "older"


def since() -> str:
    return _get("since") if posts() == "new" else ""


def background() -> bool | None:
    return {"True": True, "False": False}.get(_get("background"))


def required_source() -> dict:
    found = source()
    if found["type"] == "messages" and not found["name"]:
        raise RuntimeError("Choose where posts come from. Run: uv run savedddd setup")
    return found
