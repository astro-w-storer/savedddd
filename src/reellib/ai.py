"""Everything that talks to the AI model. To use another provider, replace ask() and use_drive().

Both run Claude Code without a window, on the user's own login.
"""
import json
import os
import re
import subprocess
import threading
from pathlib import Path

from .db import DATA
from .system import HIDDEN, claude

NAME = "Haiku (via Claude)"
MODEL = "haiku"

SERVER = "claude.ai Google Drive"
TOOL = "mcp__claude_ai_Google_Drive__"
TOOLS = f"{TOOL}search_files,{TOOL}download_file_content"
OTHERS = "mcp__claude_ai_Gmail,mcp__claude_ai_Google_Calendar,mcp__claude_ai_Claude_Docs"
# Without this setting, claude -p starts before its connectors have loaded.
ENV = {"MCP_CONNECTION_NONBLOCKING": "false"}
SYSTEM = ("You move files. Call exactly the tools asked for. Never repeat file contents. "
          "If a tool is missing or fails, reply only: failed. Otherwise reply only: done.")
SAVED_RE = re.compile(r"googledrive://file/([\w-]+)\].*? saved to (.+?tool-results.+?\.json)", re.S)
TIMEOUT = 600


class NotConnected(RuntimeError):
    pass


def _tokens(usage: dict) -> int:
    return sum(usage.get(k, 0) for k in
               ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens"))


def ask(prompt: str, system: str) -> tuple[str, int]:
    """Send one prompt with no tools. Returns the reply and the tokens used."""
    DATA.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run(
        [claude() or "claude", "-p", "--model", MODEL, "--output-format", "json",
         "--tools", "", "--strict-mcp-config", "--setting-sources", "",
         "--disable-slash-commands", "--system-prompt", system],
        input=prompt, capture_output=True, encoding="utf-8", timeout=900, cwd=DATA, **HIDDEN,
    )
    if proc.returncode != 0:
        raise RuntimeError((proc.stderr or proc.stdout)[-500:])
    out = json.loads(proc.stdout)
    return out["result"], _tokens(out.get("usage", {}))


def _results(event: dict):
    content = (event.get("message") or {}).get("content")
    for part in content if isinstance(content, list) else []:
        if part.get("type") == "tool_result" and not part.get("is_error"):
            body = part.get("content") or ""
            yield body if isinstance(body, str) else "".join(x.get("text", "") for x in body)


def _drive_once(prompt: str) -> tuple[dict, dict, int]:
    listed, saved, tokens = {}, {}, 0
    DATA.mkdir(parents=True, exist_ok=True)
    proc = subprocess.Popen(
        [claude() or "claude", "-p", "--model", MODEL, "--output-format", "stream-json", "--verbose",
         "--tools", "ToolSearch", "--setting-sources", "", "--disable-slash-commands",
         "--system-prompt", SYSTEM, "--allowedTools", TOOLS, "--disallowedTools", OTHERS],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        encoding="utf-8", cwd=DATA, env={**os.environ, **ENV}, **HIDDEN,
    )
    timer = threading.Timer(TIMEOUT, proc.kill)
    timer.start()
    finished = False
    try:
        proc.stdin.write(prompt)
        proc.stdin.close()
        for line in proc.stdout:
            try:
                event = json.loads(line)
            except ValueError:
                continue
            if event.get("type") == "system" and event.get("subtype") == "init":
                status = {s["name"]: s["status"] for s in event.get("mcp_servers", [])}.get(SERVER, "missing")
                if status != "connected":
                    raise NotConnected(status)
            for text in _results(event):
                if match := SAVED_RE.search(text):
                    saved[match[1]] = Path(match[2])
                elif text.startswith("{"):
                    listed |= {f["id"]: f for f in json.loads(text).get("files", [])}
            if event.get("type") == "result":
                finished = True
                tokens = _tokens(event.get("usage", {}))
                if event.get("is_error"):
                    raise RuntimeError(str(event.get("result"))[:200])
    finally:
        timer.cancel()
        proc.kill()
        proc.wait()
        proc.stdout.close()
    if not finished:
        raise RuntimeError("Claude stopped before the download finished")
    return listed, saved, tokens


def use_drive(prompt: str, attempts: int = 3) -> tuple[dict, dict, int]:
    """Send one prompt with Google Drive search and download.

    Returns files listed {id: details}, files saved to disk {id: path}, and tokens used.
    Only tool results count. Without its tools a model can invent a file, so its own text is ignored.
    """
    for left in reversed(range(attempts)):
        try:
            return _drive_once(prompt)
        except NotConnected as e:
            if not left or str(e) == "needs-auth":
                raise NotConnected("Connect Google Drive at claude.ai/settings/connectors, "
                                   f"then check it with: uv run savedddd doctor ({e})") from None
