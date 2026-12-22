# /// script
# requires-python = ">=3.12"
# ///
"""Update savedddd to the newest version and keep your library.

Usage: uv run update.py [--replace]

It backs up the library, swaps the program files, then checks every post is still there. If anything fails, it puts the old version back.
This runs outside the installed program, because Windows cannot replace a program that is running.
"""
import json
import os
import re
import shutil
import socket
import sqlite3
import subprocess
import sys
import tarfile
import tempfile
import time
import tomllib
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = Path(os.environ.get("REELLIB_HOME") or ROOT) / "data"
CONFIG = DATA.parent / "config.toml"
BACKUPS = DATA / "backups"
ARCHIVE = "https://github.com/astro-w-storer/savedddd/archive/refs/{}.tar.gz"
PORT = 8420
KEEP = 3
PRIVATE = {"data", "config.toml", ".venv", ".git"}  # an update never writes to these
WINDOWS = os.name == "nt"
PROGRAM = ROOT / ".venv" / ("Scripts/savedddd.exe" if WINDOWS else "bin/savedddd")


class Problem(Exception):
    pass


def run(*args) -> None:
    env = {k: v for k, v in os.environ.items() if k != "VIRTUAL_ENV"}
    if WINDOWS:  # as in install.ps1
        env.setdefault("UV_PYTHON_INSTALL_DIR", str(Path.home() / ".local/share/uv/python"))
    if subprocess.run([str(a) for a in args], cwd=ROOT, env=env).returncode:
        raise Problem(f"This did not work: {' '.join(Path(str(a)).name for a in args)}")


def git(*args: str) -> str:
    done = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, encoding="utf-8")
    if done.returncode:
        raise Problem(f"git {args[0]} failed: {done.stderr.strip()}")
    return done.stdout.strip()


def install_packages() -> None:
    run(os.environ.get("UV") or shutil.which("uv") or "uv", "sync", "--locked", "--managed-python")


def version(pyproject: str) -> str:
    return tomllib.loads(pyproject)["project"]["version"]


def number(text: str) -> tuple[int, ...]:
    return tuple(map(int, re.findall(r"\d+", text)))


# ---------- the new version ----------

def download(ref: str, folder: Path) -> Path:
    """Get one version of the project. Returns its folder."""
    folder.mkdir()
    packed = folder / "project.tar.gz"
    with urllib.request.urlopen(ARCHIVE.format(ref), timeout=60) as reply, packed.open("wb") as f:
        shutil.copyfileobj(reply, f)
    with tarfile.open(packed) as tar:
        tar.extractall(folder, filter="data")
    packed.unlink()
    project = next(folder.iterdir())
    if not (project / "pyproject.toml").exists() or PRIVATE & {p.name for p in project.iterdir()}:
        raise Problem("The download is not a savedddd release.")
    return project


def files(folder: Path) -> dict[str, bytes]:
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in folder.rglob("*") if p.is_file() and "__pycache__" not in p.parts}


def edited(release: Path) -> list[str]:
    """Files that differ from the release they came from, so the user has changed them."""
    shipped = files(release)
    here = {name: (ROOT / name).read_bytes() for name in shipped if (ROOT / name).is_file()}
    here |= {f"src/{name}": body for name, body in files(ROOT / "src").items()}
    return sorted(name for name, body in here.items() if shipped.get(name) != body)


def swap(new: Path, saved: Path) -> None:
    """Put each file and folder of new in the project, after copying the old one to saved."""
    saved.mkdir()
    for item in new.iterdir():
        copy(ROOT / item.name, saved / item.name)
    for item in new.iterdir():
        copy(item, ROOT / item.name)


def copy(source: Path, target: Path) -> None:
    if not source.exists():
        return
    if target.is_dir():
        shutil.rmtree(target)
    if source.is_dir():
        shutil.copytree(source, target, ignore=shutil.ignore_patterns("__pycache__"))
    else:
        shutil.copy2(source, target)


# ---------- the library ----------

def counts() -> dict[str, int]:
    """How many posts, collections and tag rules there are. Fails if the library is damaged."""
    if not (DATA / "library.db").exists():
        return {}
    con = sqlite3.connect(DATA / "library.db")
    try:
        if con.execute("PRAGMA quick_check").fetchone()[0] != "ok":
            raise Problem("The library file is damaged.")
        tables = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        return {t: con.execute(f"SELECT count(*) FROM {t}").fetchone()[0]
                for t in ("reels", "deleted", "collections", "tag_rules") if t in tables}
    finally:
        con.close()


def back_up(folder: Path) -> None:
    folder.mkdir(parents=True)
    for path in (CONFIG, DATA / "sync.json", DATA / "review.json", DATA / "schedule.json"):
        if path.exists():
            shutil.copy2(path, folder / path.name)
    if (DATA / "library.db").exists():
        source, target = sqlite3.connect(DATA / "library.db"), sqlite3.connect(folder / "library.db")
        try:
            source.backup(target)
        finally:
            source.close()
            target.close()


def restore_library(folder: Path) -> None:
    if (folder / "library.db").exists():
        for end in ("", "-wal", "-shm"):
            (DATA / f"library.db{end}").unlink(missing_ok=True)
        shutil.copy2(folder / "library.db", DATA / "library.db")
    for path in (CONFIG, DATA / "sync.json", DATA / "review.json"):
        if (folder / path.name).exists():
            shutil.copy2(folder / path.name, path)


# ---------- background jobs ----------

def claim() -> sqlite3.Connection:
    """Keep the daily update out. It uses the same lock."""
    DATA.mkdir(parents=True, exist_ok=True)
    lock = sqlite3.connect(DATA / "update.lock", timeout=0, isolation_level=None)
    try:
        lock.execute("BEGIN EXCLUSIVE")
    except sqlite3.OperationalError:
        lock.close()
        raise Problem("Posts are being downloaded or processed. Try again when that has finished.") from None
    return lock


def website_is_up() -> bool:
    try:
        socket.create_connection(("127.0.0.1", PORT), timeout=3).close()
        return True
    except OSError:
        return False


def stop_jobs() -> dict | None:
    """Stop the website and the daily update. Returns how they were set up."""
    path = DATA / "schedule.json"
    jobs = json.loads(path.read_text("utf-8")) if path.exists() else None
    if jobs:
        run(PROGRAM, "schedule", "--remove")
        path.write_text(json.dumps(jobs), encoding="utf-8")  # so running this again still knows, if it is cut short
    return jobs


def wait_for_website() -> None:
    end = time.monotonic() + 20
    while website_is_up():
        if time.monotonic() > end:
            raise Problem(f"The website is still running on port {PORT}. Stop it, then run this again.")
        time.sleep(0.5)


def start_jobs(jobs: dict | None) -> None:
    if jobs:
        run(PROGRAM, "schedule", "--time", jobs["time"], *(["--lan"] if jobs["lan"] else []))


# ---------- all of it ----------

def update(replace: bool = False) -> None:
    old = version((ROOT / "pyproject.toml").read_text("utf-8"))
    cloned = (ROOT / ".git").exists()
    if not PROGRAM.exists():
        raise Problem("savedddd is not installed yet. Follow SETUP.md.")
    with tempfile.TemporaryDirectory() as temp:
        if cloned:
            git("fetch", "-q")
            new = version(git("show", "@{u}:pyproject.toml"))
        else:
            release = download("heads/main", Path(temp) / "new")
            new = version((release / "pyproject.toml").read_text("utf-8"))
        if number(new) <= number(old):
            print(f"You have the newest version, {old}.")
            return
        if cloned:
            if git("status", "--porcelain", "--untracked-files=no"):
                raise Problem("You have changed files in this copy. Commit them, then run this again.")
        elif not replace:
            try:
                mine = edited(download(f"tags/v{old}", Path(temp) / "old"))
            except urllib.error.HTTPError:
                raise Problem(f"Version {old} could not be found, so there is no way to tell if you changed any files. "
                              "To update anyway, run: uv run update.py --replace") from None
            if mine:
                raise Problem(f"You have changed these files: {', '.join(mine)}\nTo update anyway, run: uv run update.py --replace\n"
                              f"Your versions are kept in {BACKUPS}, so the changes can be made again.")

        print(f"Updating {old} to {new}", flush=True)
        lock = claim()
        backup, before, was, jobs = BACKUPS / f"{time.strftime('%Y%m%d-%H%M%S')}-{old}", None, "", None
        try:
            jobs = stop_jobs()
            wait_for_website()
            before = counts()
            back_up(backup)
            if cloned:
                was = git("rev-parse", "HEAD")
                git("merge", "-q", "--ff-only", "@{u}")
            else:
                swap(release, backup / "program")
            install_packages()
            run(PROGRAM, "upgrade")
            after = counts()
            if lost := [t for t, n in before.items() if after.get(t) != n]:
                raise Problem(f"The library did not match afterwards: {', '.join(lost)}")
        except BaseException as e:
            print(f"\nThe update failed: {e or type(e).__name__}\nPutting version {old} back.", file=sys.stderr, flush=True)
            changed = bool(was) or (backup / "program").exists()
            if changed:
                if cloned:
                    git("reset", "-q", "--keep", was)
                else:
                    for item in (backup / "program").iterdir():
                        copy(item, ROOT / item.name)
                restore_library(backup)
                install_packages()
            lock.close()
            start_jobs(jobs)
            hint = " If an AI app is using the library, quit it fully and try again from PowerShell." if WINDOWS and changed else ""
            raise Problem(f"Nothing was lost. You still have version {old}.{hint}") from e
        lock.close()
        start_jobs(jobs)
    for extra in sorted(BACKUPS.iterdir())[:-KEEP]:
        shutil.rmtree(extra)
    print(f"Updated to {new}. All {before.get('reels', 0):,} posts are still here. Backup: {backup}")


def main() -> None:
    if set(sys.argv[1:]) - {"--replace"}:
        raise SystemExit(__doc__)
    try:
        update("--replace" in sys.argv)
    except Problem as e:
        raise SystemExit(str(e)) from None
    except OSError as e:
        raise SystemExit(f"Could not update: {e}") from None


if __name__ == "__main__":
    main()
