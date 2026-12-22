import argparse
import json
import os
from pathlib import Path

from . import system


def main():
    ap = argparse.ArgumentParser(prog="savedddd")
    ap.add_argument("--home", type=Path, help=argparse.SUPPRESS)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("ingest", help="Ingest an Instagram export folder or zip")
    p.add_argument("src", type=Path)
    p = sub.add_parser("fetch", help="Download videos and images")
    p.add_argument("--limit", type=int)
    p.add_argument("--delay", type=float, default=30)
    p = sub.add_parser("process", help="Transcribe, OCR, embed and tag fetched items")
    p.add_argument("--limit", type=int)
    p = sub.add_parser("run", help="Download and process in parallel until done")
    p.add_argument("--delay", type=float, default=30)
    p = sub.add_parser("daily", help="Pull new exports from Google Drive, then download and process")
    p.add_argument("--delay", type=float, default=30)
    p.add_argument("--if-due", metavar="TIME", help="Do nothing if it has already run since this time of day")
    p = sub.add_parser("taxonomy", help="Propose, approve or apply the topic list")
    p.add_argument("action", choices=["propose", "show", "approve", "apply"])
    p = sub.add_parser("search", help="Search the library by words and meaning")
    p.add_argument("query")
    p.add_argument("-n", type=int, default=5)
    p = sub.add_parser("setup", help="Choose where saved posts come from")
    p.add_argument("--dms", metavar="ACCOUNT", help="Import posts sent by DM from the account with this profile name")
    p.add_argument("--saved", metavar="NAME", help="Import your Saved list: all, or one collection's name")
    p.add_argument("--browser", help="Browser logged in to Instagram: firefox, or firefox:/path/to/profile")
    sub.add_parser("models", help="Download the speech, text and search models")
    sub.add_parser("upgrade", help="Bring the library up to date. update.py runs this for you")
    sub.add_parser("doctor", help="Check everything is set up, and how to fix what is not")
    p = sub.add_parser("schedule", help="Run the daily update and the website in the background")
    p.add_argument("--time", default="12:00", help="When to update each day (default 12:00)")
    p.add_argument("--lan", action="store_true", help="Let other devices on your network open the website")
    p.add_argument("--remove", action="store_true", help="Stop and remove both")
    p = sub.add_parser("connect", help="Add the library to Claude Code and Claude Desktop")
    p.add_argument("--remove", action="store_true", help="Take it out again")
    sub.add_parser("mcp", help="MCP server for apps that start one as a program; needs the website running")
    p = sub.add_parser("web", help="Serve the search and filter page on this machine")
    p.add_argument("--port", type=int, default=8420)
    p.add_argument("--host", default="127.0.0.1", help="0.0.0.0 opens it to the local network")
    a = ap.parse_args()
    if a.home:
        os.environ["REELLIB_HOME"] = str(a.home)
    from .db import DATA
    system.use_utf8(DATA / "logs" / f"{a.cmd}.log")

    if a.cmd == "ingest":
        from .ingest import ingest
        src = a.src.expanduser()
        if not src.exists():
            raise SystemExit(f"{src} does not exist")
        seen, added, total = ingest(src)
        print(f"{seen} posts found, {added} new, {total} in the library")
        if not seen:
            from .ingest import why_empty
            raise SystemExit(f"Nothing to import. {why_empty(src)}")
    elif a.cmd == "fetch":
        from .fetch import fetch
        print(fetch(a.limit, a.delay))
    elif a.cmd == "process":
        from .process import process
        print(process(a.limit))
    elif a.cmd == "run":
        from .process import run
        if not system.only_update(DATA):
            raise SystemExit("Another update is running. Try again when it has finished.")
        system.stay_awake()
        print(run(a.delay))
    elif a.cmd == "daily":
        from .sync import daily, due
        if a.if_due and not due(a.if_due):
            return
        if not system.only_update(DATA):
            print("Another update is running, so this one is not needed.")
            return
        system.stay_awake()
        print(daily(a.delay))
    elif a.cmd == "taxonomy":
        from . import process as P
        if a.action == "propose":
            data = P.propose_taxonomy()
            subs = sum(len(c.get("subcategories", [])) for c in data["categories"])
            print(f"{len(data['categories'])} categories, {subs} subcategories from {data['sample']} reels"
                  f" ({data['tokens']} tokens) -> {P.TAXONOMY}")
        elif a.action == "show":
            print(json.dumps(P.load_taxonomy(), indent=2, ensure_ascii=False))
        elif a.action == "approve":
            data = P.load_taxonomy() or {}
            data["status"] = "approved"
            P.TAXONOMY.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
            print(f"approved {len(data.get('categories', []))} categories; now run: uv run savedddd taxonomy apply")
        else:
            print(f"topics assigned to {P.apply_taxonomy()} items")
    elif a.cmd == "search":
        from .search import search
        for r in search(a.query)[:a.n]:
            print(f"{r['score']:.3f}  {r['shortcode']}  @{r['owner']}  {r['summary'] or ''}")
    elif a.cmd == "mcp":
        from .service import PORT
        from .mcp import stdio
        stdio(f"http://127.0.0.1:{PORT}/mcp/full")
    elif a.cmd in ("setup", "models", "upgrade", "doctor", "schedule", "connect"):
        from . import manage
        if a.cmd == "setup":
            manage.setup(a.dms, a.saved, a.browser)
        elif a.cmd == "schedule":
            manage.unschedule() if a.remove else manage.schedule(a.time, a.lan)
        elif a.cmd == "connect":
            manage.disconnect() if a.remove else manage.connect()
        else:
            getattr(manage, a.cmd)()
    elif a.cmd == "web":
        from .web import serve
        serve(a.port, a.host)


if __name__ == "__main__":
    main()
