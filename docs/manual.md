# Manual

Setting it up by hand, and every command and setting. For the guided way, see the [README](../README.md#set-it-up-with-your-ai).

## Set it up yourself

Download this project. On a Mac, keep it out of Documents, Desktop and Downloads: macOS stops background jobs from reading them.

1. Install everything:
   - Mac and Linux: `bash install.sh`
   - Windows: `powershell -ExecutionPolicy Bypass -File install.ps1`
2. `claude auth login`
3. For daily updates, connect Google Drive at https://claude.ai/settings/connectors
4. `uv run savedddd setup`
5. [Set up the Instagram exports](instagram-export.md).
6. `uv run savedddd doctor`
7. `uv run savedddd schedule`
8. `uv run savedddd connect`
9. [Import your older posts](first-import.md), if you want them.

Then open http://127.0.0.1:8420

## How it works

1. Instagram sends a daily export to your Google Drive.
2. Claude's Google Drive connector finds new exports and saves them to disk.
3. yt-dlp downloads the public posts, without logging in. A few are skipped, because Instagram only shows them to people who are logged in, and a few videos come in a lower quality.
4. Whisper transcribes speech and RapidOCR reads on-screen text.
5. bge-m3 indexes each post by meaning.
6. Claude Haiku writes a summary and tags. [The topics come from your own posts](first-import.md#how-your-topics-are-made).

Steps 3 to 5 run on your computer. In daily use, checking Google Drive takes about 20,000 to 33,000 tokens, mostly cached, and tagging about 750 a post. Having Claude look at the posts itself costs about 10 to 150 times more: see [dependencies and token use](dependencies.md).

## Commands

Start each with `uv run savedddd`.

| Command | Does |
|---|---|
| `doctor` | Checks everything, and how to fix it |
| `setup` | Changes where posts come from. `--posts older` for one import, `new` for daily updates only, or `both`. `--background yes` or `no` for how imports run |
| `daily` | Updates now |
| `ingest FILE`, then `run` | Imports an export you downloaded. `run --here` stays in this window, `run --stop` stops one in the background |
| `schedule` | Starts the website and daily update. `--time 18:30`, which the Config page can also change, `--remove` to undo |
| `wake` | Wakes this computer from sleep for the daily update. `--remove` to undo |
| `connect` | Adds the library to Claude Code and the Claude desktop app. `--remove` to undo |
| `web` | Runs the website by hand |

In the background these run as `savedddd-daily` and `savedddd-website`, and an import as `savedddd-import` until it is done. In your AI tool, the library is `savedddd-mcp`.

## Use it from your AI

Any AI tool that supports MCP can use the library:

- Address: `http://127.0.0.1:8420/mcp/full`
- Command: `uv run --directory /path/to/this/folder savedddd mcp`

`uv run savedddd connect` does this for you in Claude Code and the Claude desktop app. Both ways need the website running.

| Tool | Does |
|---|---|
| `search` | Finds posts by meaning, words, topic, creator or date. Weak matches are left out |
| `read` | Gives the link, dates, caption, transcript and on-screen text of up to 5 posts |
| `collection` | Makes a collection of chosen posts and returns its link |
| `tags` | Lists, renames, merges, adds, removes or blocks tags, on saved posts and new ones |
| `run` | Counts and filters with Python, in a sandbox with no network or access to your files. Linux only, needs bubblewrap |

Your AI can change tags, but it cannot delete posts. The website's MCP page has this too, with things to ask.

## Settings

`config.toml`, written by `setup`:

| Key | Value |
|---|---|
| `instagram_saved` | `all`, or one collection's name |
| `instagram_sender` | Instead, for DMs: the profile name of the account that sends you posts |
| `posts` | `older`, `new` or `both` |
| `background` | `true` to run imports in the background, `false` to run them in a window |
| `since` | With `new`: the day it started. Posts saved before it are left out |

## Wake for the daily update

If the computer is asleep or off, the daily update runs when it is next on. To wake it from sleep at the right time instead, run `uv run savedddd wake`. The Config page shows this too.

| System | What it does | Password |
|---|---|---|
| Windows | Lets the daily task wake the computer, and turns on wake timers in the power plan. Follows the time if you change it | No |
| Mac | Sets a repeating wake with `pmset`, one minute early. Replaces any other repeating `pmset` schedule | Yes |
| Linux | Adds a system timer, `savedddd-wake`, one minute early | Yes |

It cannot start a computer that is shut down. Keep a laptop plugged in with the lid open. On Mac and Linux, run it again after changing the daily time.
