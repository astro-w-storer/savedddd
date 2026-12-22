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

**Coming back after a break:** in the project folder, run `uv run savedddd doctor` and carry on from the first `TODO`. If that does not run, start again at step 3. Every step is safe to repeat.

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

First, in two or three sentences, say what they will end up with and what they need: an AI tool that can read, edit and run things on their computer, a Google account and Instagram. The full list is in [docs/dependencies.md](docs/dependencies.md#accounts). Say that savedddd saves public posts only: anything from a private account is skipped.

1. **How do you save posts on Instagram?**
   - I send them to another account of mine by DM
   - I use Instagram's Save button (newer, less tested)
2. Then one of these:
   - DM: **Which account do you send them from?** This is the one they scroll on, not the one that receives them. Get the name shown on its profile, not the username. If it has no name, use the username.
   - Save button: **Everything you save, or one collection?** If one, get its exact name.
3. **Do you want the posts you have already saved, or only new ones from today?** Older posts take about 2 to 3 minutes each to process, in the background.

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

The full list, and how to remove it all, is in [docs/dependencies.md](docs/dependencies.md#where-everything-goes).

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
3. Sign in on the page that opens, with an account on a paid plan. If they have none, explain that savedddd uses it to write tags and read Google Drive, and stop here. To use another AI for that, see [AGENTS.md](AGENTS.md#using-another-ai-provider).

If the terminal says `claude` is not found, use the full path: `~/.local/bin/claude auth login`, or on Windows `& "$HOME\.local\bin\claude.exe" auth login`.

An API key will not work, because it cannot reach Google Drive.

Check: `claude auth status` again.

## 6. Connect Google Drive (User)

1. Open https://claude.ai/settings/connectors, signed in to the same Claude account as step 5.
2. Find Google Drive and connect it.
3. Choose the Google account that Instagram will send posts to, and allow access.

Check: `claude mcp list` shows `claude.ai Google Drive` as connected.

## 7. Save their answers

Run one of these:

- DM: `uv run savedddd setup --dms "PROFILE NAME OF THE SENDING ACCOUNT"`
- Save button, everything: `uv run savedddd setup --saved all`
- Save button, one collection: `uv run savedddd setup --saved "COLLECTION NAME"`

## 8. Ask Instagram for the posts (User)

Walk them through [docs/instagram-export.md](docs/instagram-export.md), one screen at a time. If they save by DM, they do this in the account that receives the posts, not the one from step 2.

- Everyone needs the daily export to Google Drive.
- If they want posts they have already saved, they also need the full export.

The two easy mistakes are leaving the format on HTML instead of **JSON**, and leaving the full export's date range short of **All time**. Check both with them.

Instagram can take from minutes to weeks to prepare these. Tell them that is normal, and carry on now.

## 9. Check everything

Wait for the models from step 4. Then run `uv run savedddd doctor`. Everything under "Needed" should say `ok`. Fix anything that does not: each line says how.

## 10. Start it and connect their AI

1. Run `uv run savedddd schedule`. It looks for new posts every day at 12:00. Do not ask about the time: they are told how to change it at the end.
2. Check that http://127.0.0.1:8420 opens. On Windows it can take a minute. Until the first post is ready, it says what it is waiting for.
3. Add the library to the AI tool they use, as an MCP server at `http://127.0.0.1:8420/mcp/full`. For Claude Code and the Claude desktop app, `uv run savedddd connect` does it. For any other, do it the way that tool does.

They will see it in a new session of a command line tool, or after fully quitting a desktop app and opening it again: Cmd+Q on a Mac, or Quit from its icon near the clock on Windows. If you are running inside that app, leave the restart until the very end.

## 11. Finish

If they want older posts and the full export is ready, follow [docs/first-import.md](docs/first-import.md). If it is not, tell them: when Instagram emails you, download the file, open the `savedddd` folder in your AI tool, and say **My Instagram export has arrived.**

Then tell them, in a short list:

- Their library is at http://127.0.0.1:8420. Suggest bookmarking it. It opens on this computer only.
- It is empty at first. New posts arrive after Instagram's first daily export.
- It looks for new posts every day at 12:00, or when the computer is next on. They can change the time on the website's Config page.
- Everything is in the `savedddd` folder in their home folder. They should not delete or move it.
- They can ask their AI things like "What have I saved about home networking?"
- Topics come from their own posts, starting with the first 50. They can ask their AI to rename, merge, add, remove or block any tag.
- Posts from private accounts are skipped, because savedddd never logs in to Instagram.
- For help later, open the `savedddd` folder in their AI tool and say what they need: "Something is wrong with my library", "Update my library" or "Remove savedddd".

If anything went wrong on the way, offer to write a short report they can send to the developer: their system, the step, and the error. Leave out account names and anything from their posts.
