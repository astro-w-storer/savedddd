# /// script
# requires-python = ">=3.12"
# ///
"""Remove savedddd from this computer. Your library stays unless you ask for it to be deleted.

Usage: uv run uninstall.py [--yes] [--keep-models] [--delete-library]

  --yes             Do not ask first
  --keep-models     Leave the speech and search models, if another program uses them
  --delete-library  Also delete every saved post, video, collection, tag and setting. This cannot be undone
"""
import shutil
import sys
from pathlib import Path

import update
from update import Problem

MODELS = ("model/Systran/faster-whisper-large-v3", "model/BAAI/bge-m3")
FILES = (".gitattributes", ".github", ".gitignore", "AGENTS.md", "CLAUDE.md", "CONTRIBUTING.md", "LICENSE", "README.md", "SECURITY.md", "SETUP.md", "docs", "install.ps1", "install.sh",
         "pyproject.toml", "src", "uninstall.py", "update.py", "uv.lock", "__pycache__")
LEFT = """
Still to do by hand, if you want to:
  Instagram: stop the daily export, in Accounts Center, Export your information
  Google Drive: delete the old exports, and disconnect it at https://claude.ai/settings/connectors
Not removed, because other programs may use them: uv and Claude Code. uv cache clean frees more space."""


def attempt(what: str, *args) -> None:
    try:
        update.run(*args)
    except (Problem, OSError) as e:
        print(f"Could not remove {what}: {e}", file=sys.stderr, flush=True)


def delete(path: Path) -> None:
    if path.is_dir() and not path.is_symlink():
        shutil.rmtree(path)
    else:
        path.unlink(missing_ok=True)


def plan(keep_models: bool, delete_library: bool) -> str:
    try:
        saved = f"{update.counts().get('reels', 0):,} posts"
    except Exception:
        saved = "your posts"
    lines = ["This removes:", "  The website and the daily update", "  The link to your AI app", "  The Python packages, about 2 GB"]
    if not keep_models:
        lines.append("  The speech and search models, about 7 GB. Use --keep-models if another program needs them")
    if delete_library:
        lines += [f"  YOUR LIBRARY: {saved}, with their videos, collections, tags and settings, in {update.DATA}", "  This cannot be undone."]
    else:
        lines += ["This keeps:", f"  Your library: {saved}, in {update.DATA}"]
    return "\n".join(lines)


def agreed(delete_library: bool) -> bool:
    if not sys.stdin.isatty():
        raise Problem("Nothing was removed. To go ahead, run it again with --yes.")
    if delete_library:
        return input('Type "delete my library" to go ahead: ').strip().lower() == "delete my library"
    return input("Go ahead? [y/N] ").strip().lower() in ("y", "yes")


def remove(keep_models: bool = False, delete_library: bool = False) -> None:
    venv, scheduled = update.ROOT / ".venv", update.DATA / "schedule.json"
    if (update.DATA / "importing").exists() and update.PROGRAM.exists():
        attempt("the import", update.PROGRAM, "run", "--stop")
    lock = update.claim() if update.DATA.exists() else None
    try:
        if (update.DATA / "wake.json").exists() and update.PROGRAM.exists():
            attempt("the wake-up time", update.PROGRAM, "wake", "--remove")
        if scheduled.exists():
            if not update.PROGRAM.exists():
                raise Problem("The background jobs cannot be removed, because the program is missing. Run the install script, then this again.")
            update.run(update.PROGRAM, "schedule", "--remove")
        update.wait_for_website()
        if update.PROGRAM.exists():
            attempt("the link to your AI app", update.PROGRAM, "connect", "--remove")
            for model in () if keep_models else MODELS:
                attempt(model, update.PROGRAM.with_name("hf.exe" if update.WINDOWS else "hf"), "cache", "rm", "--yes", model)
    finally:
        if lock:
            lock.close()
    delete(venv)
    if not delete_library:
        print(f"\nRemoved savedddd. Your library is still in {update.DATA}\nTo use it again, run the install script in {update.ROOT}")
        return
    delete(update.DATA)
    delete(update.CONFIG)
    if (update.ROOT / ".git").exists():
        print(f"\nRemoved savedddd and your library. The code is still in {update.ROOT}, because it is a git copy.")
        return
    for name in FILES:
        delete(update.ROOT / name)
    try:
        update.ROOT.rmdir()
        print("\nRemoved savedddd and your library.")
    except OSError:
        print(f"\nRemoved savedddd and your library. You can delete what is left of {update.ROOT}")


def main() -> None:
    options = set(sys.argv[1:])
    if options - {"--yes", "--keep-models", "--delete-library"}:
        raise SystemExit(__doc__)
    keep_models, delete_library = "--keep-models" in options, "--delete-library" in options
    print(plan(keep_models, delete_library), flush=True)
    try:
        if "--yes" not in options and not agreed(delete_library):
            raise SystemExit("Nothing was removed.")
        remove(keep_models, delete_library)
    except Problem as e:
        raise SystemExit(str(e)) from None
    except OSError as e:
        hint = " Quit any AI app that uses the library, then run this again." if update.WINDOWS else " Run this again to finish."
        raise SystemExit(f"Some files could not be deleted: {e}.{hint}") from None
    print(LEFT)


if __name__ == "__main__":
    main()
