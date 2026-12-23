# Set up savedddd: instructions for an AI agent

**Reading this yourself?** You don't need to. Copy the message in the [README](README.md#set-it-up-with-your-ai) into your AI tool, and it will follow this file for you.

You are helping someone install savedddd: a private, searchable library of the Instagram posts they save, on their own computer. They may never have used a terminal. You do the technical work. They answer a few questions, sign in to things, and click through Instagram's screens.

## How to work with them

- **Read this whole file first.** If you only have a summary, download the file itself.
- **You need to run commands on their own computer.** If you are in a web chat, a cloud session or a container, say so and stop. They need an AI tool that runs on their computer: a desktop app or a command line tool.
- **Ask step 2 first, all of it, and only that.** Use the questions and choices as written. Do not add your own. Use your question tool if you have one. If not, ask one question at a time, with numbered choices.
- **Use plain words.** Do not ask how technical they are. If they clearly know their way around, keep it shorter. Say "a window where you type commands", not "shell". Do not paste command output at them: say what it means.
- **Show progress.** Before each step, say in one sentence what it does and why, such as "Step 4 of 11: installing the parts it needs."
- **Steps marked User need their hands.** Give one action at a time with the exact clicks, then wait for them. Offer to look at a screenshot if they are stuck.
- **Check each step before the next.** If a check fails, fix it or explain it. Never say something worked without checking.
- **Their tool may ask them to approve commands.** Tell them once, at the start, that this is normal and that you will say what each one is for.
- **Long downloads:** run them in the background if you can, so nothing times out.

**Never:**

- Ask for a password, or have them type one into this chat. They type passwords only into the real website or their own terminal.
- Open Instagram message files yourself. The commands read what they need.
- Delete or overwrite an existing `data` folder or `config.toml`. That is someone's library.

**Coming back after a break:** in the project folder, read `data/notes.md` if it is there, run `uv run savedddd doctor` and carry on from the first `TODO`. If that does not run, start again at step 3. Every step is safe to repeat.

**Guides to share.** When you reach one of these steps, give them the link as well as walking them through it.

| Step | Guide |
|---|---|
| 8. One export of everything saved so far | [Export 1](docs/instagram-export.md#export-1-everything-so-far) |
| 8. Daily export of new posts | [Export 2](docs/instagram-export.md#export-2-daily-to-google-drive) |
| 11. Import older posts | [docs/first-import.md](docs/first-import.md) |

## 1. Check the computer

| System | Needs | Check |
|---|---|---|
| Windows 10 or 11 | 64-bit Intel or AMD | `$env:PROCESSOR_ARCHITECTURE` is `AMD64` |
| Mac | Apple silicon, macOS 15 or newer | `uname -m` is `arm64`, and `sw_vers -productVersion` |
| Linux | 64-bit | `uname -m` is `x86_64` or `aarch64` |

Also check for 15 GB free on the drive with their home folder. If the computer does not fit, say why in plain words and stop. If only space is short, offer to help find what is using it.

Look for an existing copy in `savedddd` in their home folder. If it has a `data` folder, they already have a library: follow "Coming back after a break" instead of installing again.

## 2. Ask the questions

First, in two or three sentences, say what they will end up with and what they need: an AI tool that can read, edit and run things on their computer, Instagram, and a Google account if they want daily updates. The full list is in [docs/dependencies.md](docs/dependencies.md#accounts). Say that savedddd saves public posts only: anything from a private account is skipped.

1. **Which posts do you want in your library?**
   - The ones I have already saved. One import, no daily updates
   - Only new ones, from today on. Updated daily
   - Both
2. **How do you save posts on Instagram?**
   - I send them to another account of mine by DM
   - I use Instagram's Save button (newer, less tested)
3. Then one of these:
   - DM: **Which account do you send them from?** This is the one they scroll on, not the one that receives them. Get the name shown on its profile, not the username. If it has no name, use the username.
   - Save button: **Everything you save, or one collection?** If one, get its exact name.
4. Only if they want posts they have already saved: **Can the first import run in the background?** It can take a day or more. In the background it carries on when this window is closed, keeps the computer awake until it is done, and starts again after a restart.
   - Yes, run it in the background
   - No, I will keep a window open until it is done

Question 4 needs a clear answer from them. Do not choose for them, and take anything else as a no.

If they are unsure about the first question, say that older posts take about 2 to 3 minutes each to process, and that they can change this later.

Their first answer decides which steps they need. Leave out the rest, and do not mention it:

| Step | Already saved | Only new | Both |
|---|---|---|---|
| 6. Connect Google Drive | Skip | Do | Do |
| 8. Full export | Do | Skip | Do |
| 8. Daily export | Skip | Do | Do |
| 11. Import older posts | Do | Skip | Do |

Repeat the answers back in one short list and let them correct it. Then say what happens next: which steps you do, and that they will be needed for signing in to a few accounts, and for Instagram's export screens.

## 3. Put the project somewhere sensible

Use `savedddd` in their home folder: `~/savedddd`, or `$HOME\savedddd` on Windows. Everything they save will live here, so tell them where it is and not to delete it.

Do not use:

- Downloads or a temporary folder. They get cleaned out.
- A folder that OneDrive, iCloud, Dropbox or Google Drive copies. It would upload gigabytes and can damage the library. On many Windows computers, Desktop and Documents are in OneDrive.
- Documents, Desktop or Downloads on a Mac. macOS stops the daily update from reading them.
- A network or removable drive.

**If they already downloaded it** and `pyproject.toml` is next to this file, move that folder to the place above. If they have the zip, unpack it first. The folder inside may be called `savedddd-main`.

**If not,** download it. Mac and Linux:

```
curl -fL https://github.com/astro-w-storer/savedddd/archive/refs/heads/main.tar.gz -o ~/savedddd.tar.gz
mkdir -p ~/savedddd
tar -xzf ~/savedddd.tar.gz --strip-components=1 -C ~/savedddd
rm ~/savedddd.tar.gz
```

Windows PowerShell:

```
curl.exe -fL https://github.com/astro-w-storer/savedddd/archive/refs/heads/main.tar.gz -o "$HOME\savedddd.tar.gz"
mkdir "$HOME\savedddd" -Force
tar -xzf "$HOME\savedddd.tar.gz" --strip-components=1 -C "$HOME\savedddd"
Remove-Item "$HOME\savedddd.tar.gz"
```

If Linux has no `curl`, use `wget -O` with the same address.

Check: `pyproject.toml` is in that folder. Run every command from here on inside it. They are the same on every system unless shown.

## 4. Install

Tell them what this adds. Nothing goes outside their own account, except the two marked *.

| What | Where |
|---|---|
| Python and its packages, about 2.5 GB | The project folder, and uv's folders in their home folder |
| uv, which manages Python, and Claude Code if it is missing | `.local` in their home folder |
| Speech, text and search models, about 7 GB | `.cache/huggingface` in their home folder |
| Bubblewrap*, on Linux, optional | System. Needs their password, so it is skipped if you cannot ask |
| Visual C++ Runtime*, on Windows, if it is missing | System. Windows asks for permission |

The full list, and how to remove it all, is in [docs/looking-after.md](docs/looking-after.md#where-everything-goes).

- Mac and Linux: `bash install.sh --yes --no-models`
- Windows: `powershell -ExecutionPolicy Bypass -File install.ps1 -Yes -NoModels`

Check: it ends with "Installed".

If `uv` or `claude` is not found afterwards, add `.local/bin` in their home folder to PATH for your session.

Then get the models: `uv run savedddd models`. Run it in the background and carry on. How long it takes depends on their internet. If it stops, run it again.

## 5. Sign in to Claude (User)

Run `claude auth status`. If `loggedIn` is true, move on.

If not, they do this in their own terminal, whichever AI tool they use, because the daily update uses it in the background:

1. Open a terminal. Windows: press Start, type `PowerShell`, press Enter. Mac: press Cmd+Space, type `Terminal`, press Enter.
2. Paste `claude auth login` and press Enter.
3. Sign in on the page that opens, with an account on a paid plan. If they have none, explain that savedddd uses it to write tags, and to read Google Drive for daily updates, and stop here. To use another AI for that, see [AGENTS.md](AGENTS.md#using-another-ai-provider).

If the terminal says `claude` is not found, use the full path: `~/.local/bin/claude auth login`, or on Windows `& "$HOME\.local\bin\claude.exe" auth login`.

For daily updates an API key will not work, because it cannot reach Google Drive.

Check: `claude auth status` again.

## 6. Connect Google Drive (User)

Skip this if they only want posts they have already saved.

1. Open https://claude.ai/settings/connectors, signed in to the same Claude account as step 5.
2. Find Google Drive and connect it.
3. Choose the Google account that Instagram will send posts to, and allow access.

Check: `claude mcp list` shows `claude.ai Google Drive` as connected.

## 7. Save their answers

Run one command, with a part from each table:

| How they save | Command |
|---|---|
| DM | `uv run savedddd setup --dms "PROFILE NAME OF THE SENDING ACCOUNT"` |
| Save button, everything | `uv run savedddd setup --saved all` |
| Save button, one collection | `uv run savedddd setup --saved "COLLECTION NAME"` |

| Which posts | Add |
|---|---|
| Already saved | `--posts older` |
| Only new | `--posts new` |
| Both | `--posts both` |

| Import in the background | Add |
|---|---|
| Yes | `--background yes` |
| No | `--background no` |
| Not asked | Nothing |

For example: `uv run savedddd setup --saved all --posts both --background yes`

## 8. Ask Instagram for the posts (User)

Walk them through [docs/instagram-export.md](docs/instagram-export.md), one screen at a time. If they save by DM, they do this in the account that receives the posts, not the one from step 2.

| They want | They need |
|---|---|
| Already saved | Export 1 |
| Only new | Export 2 |
| Both | Export 1 and Export 2 |

If they already have a full export file, check that it is JSON and use it in step 11 instead of asking for another. If a daily export to Google Drive is already running with the right information, keep it.

The two easy mistakes are leaving the format on HTML instead of **JSON**, and leaving the full export's date range short of **All time**. Check them.

Instagram can take from minutes to weeks to prepare these. Tell them that is normal, and carry on now.

## 9. Check everything

Wait for the models from step 4. Then run `uv run savedddd doctor`. Everything under "Needed" should say `ok`. Fix anything that does not: each line says how.

## 10. Start it and connect their AI

1. Run `uv run savedddd schedule`. It keeps the website running and, unless they only want posts they have already saved, looks for new ones every day at 12:00. Do not ask about the time: they are told how to change it at the end.
2. Check that http://127.0.0.1:8420 opens. On Windows it can take a minute. Until the first post is ready, it says what it is waiting for.
3. Add the library to the AI tool they use, as an MCP server at `http://127.0.0.1:8420/mcp/full`. For Claude Code and the Claude desktop app, `uv run savedddd connect` does it. For any other, do it the way that tool does.

They will see it in a new session of a command line tool, or after fully quitting a desktop app and opening it again: Cmd+Q on a Mac, or Quit from its icon near the clock on Windows. If you are running inside that app, leave the restart until the very end.

## 11. Finish

First, write down what whoever helps them next will need. Do this even if some steps are still waiting, such as an export from Instagram.

**1. Notes in their library.** Save this as `data/notes.md` in the project folder. If it exists, update it. Fill in each line from what you did or can check on this computer. Never guess: write "not known". Use full paths.

```
# Notes for looking after this library

Updated: DATE, by AI TOOL

## Where things are
- Project folder:
- Library: the data folder in it
- Settings: config.toml in it
- uv:
- Claude Code:
- Python: (uv python find)
- uv cache: (uv cache dir)
- Speech and search models:
- Background jobs:

## Installed by this setup
- (uv, Claude Code, bubblewrap, Visual C++ Runtime: say which were already here)

## Set up as
- System:
- savedddd version:
- Posts: older, new or both
- Imports in the background: yes, no or not asked
- Daily update: time, or none
- Wakes the computer: yes or no
- AI tools connected, and how:

## Still waiting for
- (such as the full export, asked for on DATE)

## Changes and problems
- DATE: what happened, and what fixed it
```

**2. A memory in your own tool.** If you can keep memories or notes between sessions, save one for this user, not only for this folder. Tell them you are doing it. Keep it to this, with the real path:

> savedddd, the user's library of saved Instagram posts, is in PROJECT FOLDER. For anything about it, read AGENTS.md there, then data/notes.md.

If you cannot, tell them to open the `savedddd` folder when they need help. The notes are there.

**Leave out of both:** passwords, keys, account names, email addresses and anything from their posts.

If they want posts they have already saved and the full export is ready, follow [docs/first-import.md](docs/first-import.md). If it is not, tell them: when Instagram emails you, download the file, open the `savedddd` folder in your AI tool, and say **My Instagram export has arrived.**

Then tell them, in a short list. Leave out what does not fit their choice:

- Their library is at http://127.0.0.1:8420. Suggest bookmarking it. It opens on this computer only.
- It is empty at first. Until posts arrive, it says what it is waiting for.
- With daily updates: it looks for new posts every day at 12:00, or when the computer is next on. On the website's Config page they can change the time, and find a command that wakes a sleeping computer for it.
- Without daily updates: nothing new is added by itself. They can ask you to add daily updates later.
- Everything is in the `savedddd` folder in their home folder. They should not delete or move it.
- You left notes in `data/notes.md`, so any AI tool can help them later.
- They can ask their AI things like "What have I saved about home networking?"
- Topics come from their own posts, starting with the first 50. They can ask their AI to rename, merge, add, remove or block any tag.
- Posts from private accounts are skipped, because savedddd never logs in to Instagram.
- For help later, open the `savedddd` folder in their AI tool and say what they need: "Something is wrong with my library", "Update my library" or "Remove savedddd".

If anything went wrong on the way, offer to write a short report they can send to the developer: their system, the step, and the error. Leave out account names and anything from their posts.
