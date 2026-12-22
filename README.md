# savedddd

Turns the Instagram posts you save into a private library you can search, on your own computer.

![The library](docs/library.png)

- **Search by meaning.** Finds posts from what is said, shown and written in them.
- **Keeps the post.** Videos and pictures are downloaded, so they stay if the original goes.
- **Collections.** Group posts by hand, or ask your AI to. Every post in one is tagged `collection:name`.
- **Updates itself.** New saves arrive every day.
- **Works with your AI.** Ask Claude what you have saved about something and get a page of those posts.

## Set it up with your AI

1. Download [SETUP.md](SETUP.md) into an empty folder.
2. Open that folder in Claude Code: the terminal version, or the Code tab of the desktop app.
3. Say: **Follow SETUP.md**

It asks how you save posts, then installs and connects everything. You only step in to sign in and to click through Instagram's export screens.

It runs on Claude as shipped. [AGENTS.md](AGENTS.md) tells other AI tools how to adapt it to theirs. Only Claude has been tested.

## What you need

| | |
|---|---|
| Computer | Windows 10 or 11 (64-bit Intel or AMD), a Mac with Apple silicon on macOS 15 or newer, or Linux |
| Claude | A paid plan, for summaries, tags and reading Google Drive |
| Google account | Instagram sends your new posts to its Drive |
| Firefox | Downloads posts with your Instagram login |
| Disk space | 10 GB, plus about 10 MB a post |

No API keys and no Google Cloud project. It is used daily on Linux. Installing it and running it in the background are tested on Windows, Mac and Linux before each release. A full import has only been done on Linux so far, so please report problems.

## Set it up yourself

Download this project. On a Mac, keep it out of Documents, Desktop and Downloads: macOS stops background jobs from reading them.

1. Install everything:
   - Mac and Linux: `bash install.sh`
   - Windows: `powershell -ExecutionPolicy Bypass -File install.ps1`
2. `claude auth login`
3. Connect Google Drive at https://claude.ai/settings/connectors
4. `uv run savedddd setup`
5. Log in to instagram.com in Firefox.
6. [Set up the Instagram exports](docs/instagram-export.md).
7. `uv run savedddd doctor`
8. `uv run savedddd schedule`
9. `uv run savedddd connect`
10. [Import your older posts](docs/first-import.md).

Then open http://127.0.0.1:8420

## Update

`uv run update.py`

Your posts, videos, collections, tags and settings stay as they are. The update:

1. Stops if posts are being downloaded or processed.
2. Backs up the library and settings to `data/backups`. It keeps the last 3. Videos and pictures are never touched, so they are not copied.
3. Swaps the program files and packages.
4. Checks every post is still there, then starts the website and daily update again.

If a step fails, it puts the old version back. On Windows, quit Claude Desktop first and use PowerShell.

If you changed the code, it lists those files and stops. `uv run update.py --replace` carries on and keeps your versions in the backup.

## How it works

1. Instagram sends a daily export to your Google Drive.
2. Claude's Google Drive connector finds new exports and saves them to disk.
3. yt-dlp and gallery-dl download the posts.
4. Whisper transcribes speech and RapidOCR reads on-screen text.
5. bge-m3 indexes each post by meaning.
6. Claude Haiku writes a summary and tags. [The topics come from your own posts](docs/first-import.md#how-your-topics-are-made).

Steps 3 to 5 run on your computer. In daily use, checking Google Drive takes about 20,000 to 33,000 tokens, mostly cached, and tagging about 750 a post. Having Claude look at the posts itself costs about 10 to 150 times more: see [dependencies and token use](docs/dependencies.md).

## Commands

Start each with `uv run savedddd`.

| Command | Does |
|---|---|
| `doctor` | Checks everything, and how to fix it |
| `setup` | Changes where posts come from |
| `daily` | Updates now |
| `ingest FILE`, then `run` | Imports an export you downloaded |
| `schedule` | Starts the website and daily update. `--time 18:30`, `--lan` for other devices at home, `--remove` to undo |
| `connect` | Adds the library to Claude |
| `web` | Runs the website by hand |

In the background these run as `savedddd-daily` and `savedddd-website`. In Claude, the library is `savedddd-mcp`.

## Use it from your AI

`connect` sets this up for Claude. For any other MCP app:

- Address: `http://127.0.0.1:8420/mcp/full`
- Command: `uv run --directory /path/to/this/folder savedddd mcp`

Both need the website running. From another device, use `http://YOUR-COMPUTER:8420/mcp`, which has every tool except `run`.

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
| `browser` | `firefox`, or `firefox:/path/to/profile`. Others work on some systems, but often not in the background |

## Licence

Free to use, change and share, at home or at work. You cannot sell it, charge for hosting or supporting it, or put it in anything that is sold, and neither can anyone who copies it. The source is available, but this is not an open source licence. The exact terms are in [LICENSE](LICENSE).

The DM Sans font is under the [SIL Open Font License](src/reellib/fonts/OFL.txt).
