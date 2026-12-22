"""Find and download new Instagram exports in Google Drive."""
from pathlib import Path

from .ai import TOOL, use_drive

CHUNK = 10


def message_files(name: str) -> str:
    quoted = name.replace("\\", "\\\\").replace("'", "\\'")
    return f"fullText contains '{quoted}' and title contains 'message_'"


SAVED_FILES = "(title contains 'saved_posts' or title contains 'saved_collections')"


def exports(match: str, after: str | None, done) -> tuple[list[tuple[dict, Path]], list[dict], int]:
    """Download export files that fit match and are not in done. Returns (file, path) pairs, missed files, tokens."""
    query = (f"{match} and (mimeType = 'application/json' or mimeType = 'text/html')"
             + (f" and modifiedTime > '{after}'" if after else ""))
    skip = f" Skip these ids: {', '.join(done)}." if done else ""
    listed, saved, tokens = use_drive(
        f'1. Call {TOOL}search_files once with query "{query}", orderBy "modifiedTime asc", pageSize 100'
        " and excludeContentSnippets true. Ignore nextPageToken.\n"
        f"2. Call {TOOL}download_file_content for the first {CHUNK} .json files found, all in one message.{skip}"
        " If there are none, stop.")
    new = {i: f for i, f in listed.items() if i not in done}
    wanted = {i: f for i, f in new.items() if f["mimeType"] == "application/json"}
    if new and not wanted:
        raise RuntimeError("The export is in HTML. Set its format to JSON in Accounts Center.")
    got = _keep(saved, wanted)
    while missing := [i for i in wanted if i not in got]:
        _, saved, used = use_drive(f"Call {TOOL}download_file_content once for each of these fileIds, all in one message: "
                              + ", ".join(missing[:CHUNK]))
        tokens += used
        more = _keep(saved, wanted)
        if not more.keys() - got.keys():
            break
        got |= more
    return [(wanted[i], got[i]) for i in wanted if i in got], [wanted[i] for i in wanted if i not in got], tokens


def _keep(saved: dict, wanted: dict) -> dict:
    """Keep complete files we asked for. Delete the rest."""
    good = {}
    for i, path in saved.items():
        if i in wanted and path.exists() and path.stat().st_size == int(wanted[i]["fileSize"]):
            good[i] = path
        else:
            path.unlink(missing_ok=True)
    return good
