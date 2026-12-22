# Set up savedddd: instructions for an AI agent

**Reading this yourself?** You don't need to. Copy the message in the [README](README.md#set-it-up-with-your-ai) into your AI tool, and it will follow this file for you.

You are helping someone install savedddd: a private, searchable library of the Instagram posts they save, on their own computer. They may never have used a terminal. You do the technical work. They answer a few questions, sign in to things, and click through Instagram's screens.

## How to work with them

- **Read this whole file first.** If you only have a summary, download the file itself.
- **You need to run commands on their own computer.** If you are in a web chat, a cloud session or a container, say so and stop. They need a tool that runs on their computer, such as the Code tab of the Claude desktop app.
- **Ask step 2 first, all of it.** Use your question tool if you have one. If not, ask one question at a time, with numbered choices.
- **Match the level they pick in question 1.** When unsure, use plain words. Say "a window where you type commands", not "shell". Do not paste command output at them: say what it means.
- **Show progress.** Before each step, say in one sentence what it does and why, such as "Step 4 of 12: installing the parts it needs."
- **Steps marked User need their hands.** Give one action at a time with the exact clicks, then wait for them. Offer to look at a screenshot if they are stuck.
- **Check each step before the next.** If a check fails, fix it or explain it. Never say something worked without checking.
- **Their tool may ask them to approve commands.** Tell them once, at the start, that this is normal and that you will say what each one is for.
- **Long downloads:** run them in the background if you can, so nothing times out.

**Never:**

- Ask for a password, or have them type one into this chat. They type passwords only into the real website or their own terminal.
- Open browser cookies or Instagram message files yourself. The commands read what they need.
- Delete or overwrite an existing `data` folder or `config.toml`. That is someone's library.

**Coming back after a break:** in the project folder, run `uv run savedddd doctor` and carry on from the first `TODO`. If that does not run, start again at step 3. Every step is safe to repeat.

**Guides to share.** When you reach one of these steps, give them the link as well as walking them through it.

| Step | Guide |
|---|---|
| 9. Ask Instagram for the posts | [docs/instagram-export.md](docs/instagram-export.md) |
| 12. Import older posts | [docs/first-import.md](docs/first-import.md) |

## 1. Check the computer

| System | Needs | Check |
|---|---|---|
| Windows 10 or 11 | 64-bit Intel or AMD | `$env:PROCESSOR_ARCHITECTURE` is `AMD64` |
| Mac | Apple silicon, macOS 15 or newer | `uname -m` is `arm64`, and `sw_vers -productVersion` |
| Linux | 64-bit | `uname -m` is `x86_64` or `aarch64` |

Also check for 15 GB free on the drive with their home folder. If the computer does not fit, say why in plain words and stop. If only space is short, offer to help find what is using it.

Look for an existing copy in `savedddd` in their home folder. If it has a `data` folder, they already have a library: follow "Coming back after a break" instead of installing again.

## 2. Ask the questions

First, in two or three sentences, say what they will end up with and what they need: a paid Claude plan, a Google account and Instagram.

1. **How comfortable are you with computers?**
   - Tell me exactly what to click
   - I know my way around, keep it short
   - I'm technical, just do it
2. **Do you have a paid Claude plan and a Google account?** Both are needed. Claude writes the summaries and tags, and collects new posts from their Google Drive. This is true even if you are a different AI. If they have no Claude plan, stop here and say so. If they are technical and want to use another AI, show them [AGENTS.md](AGENTS.md#using-another-ai-provider).
3. **How do you save posts on Instagram?**
   - I send them to another account of mine by DM
   - I use Instagram's Save button (newer, less tested)
4. Then one of these:
   - DM: **Which account do you send them from?** This is the one they scroll on, not the one that receives them. Get the name shown on its profile, not the username. If it has no name, use the username.
   - Save button: **Everything you save, or one collection?** If one, get its exact name.
5. **Do you want the posts you have already saved, or only new ones from today?** Older posts take about 2 to 3 minutes each to process, in the background.
6. **What time should it look for new posts each day?** Suggest 12:00. The computer should usually be on then. If it is off, it catches up when it is next on.
7. **Do you want to open the library on your phone or other devices at home?** They would need to be on the same network.

Repeat the answers back in one short list and let them correct it. Then say what happens next: which steps you do, and that they will be needed for signing in to Claude, Google Drive and Instagram, and for Instagram's export screens.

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

If not, they do this in their own terminal, even if they use the desktop app, because the daily update runs through Claude Code:

1. Open a terminal. Windows: press Start, type `PowerShell`, press Enter. Mac: press Cmd+Space, type `Terminal`, press Enter.
2. Paste `claude auth login` and press Enter.
3. Sign in on the page that opens, with the account that has the paid plan.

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

## 8. Log in to Instagram (User)

They log in to instagram.com in Firefox and stay logged in. savedddd uses that login to download posts. It has to be Firefox: other browsers lock their logins away from background jobs. They can keep using their usual browser for everything else.

If Firefox is missing, they get it from https://www.mozilla.org/firefox. On Windows, not the Microsoft Store version.

## 9. Ask Instagram for the posts (User)

Walk them through [docs/instagram-export.md](docs/instagram-export.md), one screen at a time. If they save by DM, they do this in the account that receives the posts, not the one from step 2.

- Everyone needs the daily export to Google Drive.
- If they want posts they have already saved, they also need the full export.

The two easy mistakes are leaving the format on HTML instead of **JSON**, and leaving the full export's date range short of **All time**. Check both with them.

Instagram can take from minutes to weeks to prepare these. Tell them that is normal, and carry on now.

## 10. Check everything

Wait for the models from step 4. Then run `uv run savedddd doctor`. Everything under "Needed" should say `ok`. Fix anything that does not: each line says how.

## 11. Start it and connect their AI

1. Run `uv run savedddd schedule --time 12:00` with their time. Add `--lan` if they said yes to other devices.
2. Check that http://127.0.0.1:8420 opens. On Windows it can take a minute. It is empty until the first posts arrive.
3. Run `uv run savedddd connect`. It adds the library to Claude Code and the Claude desktop app. The desktop app must have been opened at least once.
4. If they use another AI app, add `http://127.0.0.1:8420/mcp/full` to it as an MCP server, in whatever way that app does it.

They will see it in a new Claude Code session, or after fully quitting the desktop app and opening it again: Cmd+Q on a Mac, or Quit from its icon near the clock on Windows. If you are running inside that app, leave the restart until the very end.

## 12. Finish

If they want older posts and the full export is ready, follow [docs/first-import.md](docs/first-import.md). If it is not, tell them: when Instagram emails you, download the file, open the `savedddd` folder in your AI tool, and say **My Instagram export has arrived.**

Then tell them, in a short list:

- Their library is at http://127.0.0.1:8420. Suggest bookmarking it. If they chose other devices, give the address with this computer's name in place of `127.0.0.1`.
- It is empty at first. New posts arrive after Instagram's first daily export, at the time they chose.
- Everything is in the `savedddd` folder in their home folder. They should not delete or move it.
- They can ask Claude things like "What have I saved about home networking?"
- Topics come from their own posts, starting with the first 50. They can ask Claude to rename, merge, add, remove or block any tag.
- For help later, open the `savedddd` folder in their AI tool and say what they need: "Something is wrong with my library", "Update my library" or "Remove savedddd".

If anything went wrong on the way, offer to write a short report they can send to the developer: their system, the step, and the error. Leave out account names and anything from their posts.
