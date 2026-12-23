# Look after it

Open the `savedddd` folder in your AI tool and ask, or run the command in that folder yourself.

| To | Tell your AI | Or run |
|---|---|---|
| Update | Update my library | `uv run update.py` |
| Fix a problem | Something is wrong with my library | `uv run savedddd doctor` |
| Remove it | Remove savedddd | `uv run uninstall.py` |

Updating and removing keep your posts, unless you ask for them to be deleted.

## Update

`uv run update.py`

Your posts, videos, collections, tags and settings stay as they are. The update:

1. Stops if posts are being downloaded or processed.
2. Backs up the library and settings to `data/backups`. It keeps the last 3. Videos and pictures are never touched, so they are not copied.
3. Swaps the program files and packages.
4. Checks every post is still there, then starts the website and daily update again.

If a step fails, it puts the old version back. On Windows, quit any AI app that uses the library first, and use PowerShell.

If you changed the code, it lists those files and stops. `uv run update.py --replace` carries on and keeps your versions in the backup.

## Where everything goes

| What | Size | Where |
|---|---|---|
| The program, your posts, tags and settings | 10 MB a post | The `savedddd` folder. Your library is in `data`, your settings in `config.toml` |
| Notes your AI keeps for looking after it: paths, choices and past fixes | | `data/notes.md` in the `savedddd` folder. Your AI tool may also remember where the folder is |
| Python packages | 2.2 GB | `.venv` in the `savedddd` folder |
| Python, and uv's download cache | 0.4 GB, plus up to 2 GB of cache | Home folder: `.local/share/uv` and `.cache/uv`. On Windows the cache is `AppData\Local\uv` |
| Speech and search models | 7 GB | Home folder: `.cache/huggingface`. Other AI programs can share it |
| uv and Claude Code | | Home folder: `.local` |
| Background jobs | | Linux: `.config/systemd/user`. Mac: `Library/LaunchAgents`. Windows: Task Scheduler |

`uv cache clean` frees the download cache at any time.

## Remove it

In the `savedddd` folder, run `uv run uninstall.py`. It says what it will remove and asks first. On Windows, quit any AI app that uses the library before you start.

| | Removed | Kept |
|---|---|---|
| `uv run uninstall.py` | The website, daily update, link to your AI app, packages and models | **Your library**, so you can install again later |
| With `--keep-models` | The same, without the models | The models too, if another program uses them |
| With `--delete-library` | Everything, with **every post you saved**. This cannot be undone | Nothing |

uv and Claude Code stay, because you may use them for something else. In Instagram, stop the daily export. In Google Drive, delete the old exports.
