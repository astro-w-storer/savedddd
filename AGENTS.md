# savedddd: guide for AI agents

Turns the Instagram posts someone saves into a private, searchable library on their own computer.

| The user wants to | Do this |
|---|---|
| Set it up | Follow [SETUP.md](SETUP.md) |
| Import an export that has arrived | Follow [docs/first-import.md](docs/first-import.md) |
| Stop or carry on an import | `uv run savedddd run --stop`, or `uv run savedddd run` |
| Add daily updates, or change which posts it collects | Run `uv run savedddd setup --posts older`, `new` or `both`, then `uv run savedddd schedule`. For daily updates, also do steps 6 and 8 of [SETUP.md](SETUP.md) |
| Wake the computer for the daily update | `uv run savedddd wake`. On Mac and Linux it needs their password, so they run it in their own terminal |
| Update it | Run `uv run update.py`. If it lists changed files, ask before using `--replace`, then make their changes again from the backup |
| Remove it | Ask if they want to keep their saved posts. Keep: `uv run uninstall.py --yes`. Delete: say how many posts and that it cannot be undone, get a clear yes, then add `--delete-library`. [Details](docs/looking-after.md#remove-it) |
| Fix something | Run `uv run savedddd doctor` |
| Use an AI other than Claude | Read [Using another AI provider](#using-another-ai-provider) |

Never open Instagram message files yourself. The commands read what they need.

## Notes about this computer

`data/notes.md` says where things are installed, how this library is set up, and what has gone wrong before. It belongs to the user and stays through updates.

- **Read it first**, before fixing, updating, changing or removing anything. Check a path before you rely on it.
- **Keep it true.** After you change something or fix a problem, update the lines it affects and the date.
- **If it is missing,** make it from the template in [step 11 of SETUP.md](SETUP.md#11-finish), with what you can check.
- **Leave out** passwords, keys, account names, email addresses and anything from their posts.
- **After removing savedddd,** also delete the memory your own tool keeps about it. If they kept their library, say in the notes that the program is not installed.

## Using another AI provider

The AI does two jobs, both in `src/reellib/ai.py`. Nothing else in the project calls a model.

| Function | Job | Must return |
|---|---|---|
| `ask(prompt, system)` | Summaries and tags. No tools. | `(reply text, tokens used)` |
| `use_drive(prompt)` | Search Google Drive and download files. | `(files listed, files saved, tokens used)` |

To switch:

1. Rewrite `ask()` to call the provider's command line tool or API. Any model that returns clean JSON works. Set `NAME`, which the website shows.
2. Find out if the provider can use Google Drive without a window open, and save a file to disk.
   - If it can, rewrite `use_drive()`. `files listed` maps each Drive id to its `id`, `mimeType`, `modifiedTime` and `fileSize`. `files saved` maps ids to local paths. Build both from tool results, never from the model's own words: models have invented files when the tool was missing.
   - Change `TOOL` and the tool names in `src/reellib/drive.py` to match.
   - If it cannot, make `use_drive()` raise `NotConnected` with a clear message. The user can still download exports and run `uv run savedddd ingest FILE`, then `uv run savedddd run`.
3. In `src/reellib/manage.py`, change the Claude checks in `doctor()`. In `install.sh`, `install.ps1` and `SETUP.md`, replace the Claude Code steps.
4. Run `uv run savedddd doctor`, then `uv run savedddd daily`, and confirm a new post appears on the website.

The MCP server works with any MCP app: http://127.0.0.1:8420/mcp/full, or the command `uv run savedddd mcp` for apps that start servers themselves.

Only Claude has been tested.

## Changing the code

| File | Does |
|---|---|
| `manage.py` | Setup commands |
| `service.py`, `system.py` | Everything that differs between Linux, Mac and Windows |
| `sync.py`, `drive.py`, `ingest.py` | Find, download and read exports |
| `fetch.py` | Download the posts |
| `process.py` | Speech, on-screen text, search index, tags |
| `topics.py` | Topics the AI has picked, and the user's rules for tags. Never put a list of topics in the code |
| `ai.py` | Every call to a model |
| `web.py`, `web.html` | Website |
| `mcp.py`, `library.py`, `sandbox.py` | MCP server |

- Try changes on a separate library: set `REELLIB_HOME` to an empty folder.
- It has to work on Linux, Mac and Windows. Use `system.py` to find or run other programs, always give `encoding="utf-8"`, and store paths with `/`.
- If you change what `install.sh`, `install.ps1` or `pyproject.toml` installs, update `PLATFORMS` in `web.html`, which the Config page shows, and [docs/dependencies.md](docs/dependencies.md). If you change an MCP tool, update `TOOLS` there, which the MCP page shows.
- People update with `update.py` and keep their library, so the database only ever gains tables and columns. Anything else a new version must do once goes in `upgrade()` in `manage.py`, and must be safe to run twice.
- `data/`, `config.toml` and exports are private. Never commit them.

