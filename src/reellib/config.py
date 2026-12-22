"""Personal settings, read from config.toml."""
import tomllib

from .db import ROOT

PATH = ROOT / "config.toml"


def _get(key: str, default: str = "") -> str:
    return str(tomllib.loads(PATH.read_text("utf-8-sig")).get(key, default)) if PATH.exists() else default


def source() -> dict:
    """Where saved posts come from: DMs from one account, or the Saved list (name is a collection, or empty for all)."""
    if saved := _get("instagram_saved"):
        return {"type": "saved", "name": "" if saved.lower() == "all" else saved}
    return {"type": "messages", "name": _get("instagram_sender")}


def required_source() -> dict:
    found = source()
    if found["type"] == "messages" and not found["name"]:
        raise RuntimeError("Choose where posts come from. Run: uv run savedddd setup")
    return found


def browser() -> tuple[str, str | None]:
    """Browser logged in to Instagram, and its profile if one is set ("firefox" or "firefox:/path")."""
    name, _, profile = _get("browser", "firefox").partition(":")
    return name, profile or None
