# Set up savedddd

Turns the Instagram posts you save into a private, searchable library on your own computer. An AI agent does the setup with you: it asks a few questions, then does everything it can.

## Start here

1. Get Claude Code. Either the [desktop app](https://claude.ai/download), using its **Code** tab, or the [terminal version](https://code.claude.com/docs/en/setup). Ordinary chat cannot install things.
2. Open the folder this file is in.
3. Say: **Follow SETUP.md**

| You need | |
|---|---|
| Computer | Windows 10 or 11 (64-bit Intel or AMD), a Mac with Apple silicon on macOS 15 or newer, or Linux |
| Claude | A paid plan. It writes the summaries and reads your Google Drive |
| Google account | Instagram sends your new posts to its Drive |
| Disk space | 10 GB, plus about 10 MB a post |

No API keys and no Google Cloud project.

Everything below is for the agent.

---

## Rules for the agent

- Ask every question in step 2 first. Use your question tool if you have one. After that, only stop where a step says **User**.
- Before each step, say in one sentence what it does. Check it worked before moving on.
- **User** steps need their hands. Give the exact clicks, then wait.
- Run commands from the project folder. They are the same on every system unless shown.
- If `uv` or `claude` is not found, look in the `.local/bin` folder of the user's home folder, and add that to PATH for your session.
- If something needs a password, have the user run it in their own terminal. Never ask for the password.
- Never open browser cookies or message files yourself. The commands read what they need.
- To carry on after a break, run `uv run savedddd doctor` and continue from the first `TODO`. If that fails, start at step 3.

## 1. Check the computer

| System | Needs | Check |
|---|---|---|
| Windows | 64-bit Intel or AMD | `$env:PROCESSOR_ARCHITECTURE` is `AMD64` |
| Mac | Apple silicon, macOS 15 or newer | `uname -m` is `arm64`, and `sw_vers -productVersion` |
| Linux | 64-bit | `uname -m` is `x86_64` or `aarch64` |

Also check for 15 GB of free disk. If the computer does not fit, say why and stop: the speech and search models have no version for it.

## 2. Ask the questions

1. **How do you save posts on Instagram?**
   - I send them to another account by DM
   - I use Instagram's Save button (new, testing to come soon)
2. Then one of these:
   - DM: **Which account do you send them from?** This is the one you scroll on, not the one that receives them. Get the name shown on its profile, not the username. If it has no name, use the username.
   - Save button: **Everything you save, or one collection?** If one, get its exact name.
3. **Do you want the posts you have already saved, or only new ones from today?**
4. **What time should it look for new posts each day?** Suggest 12:00. The computer should usually be on then. If it is off, the update runs when it is next on.
5. **Do you want to open the library on your phone or other devices at home?**

Repeat the answers back in one short list.

## 3. Get the project

If `pyproject.toml` is next to this file, you already have it. On a Mac, if it is inside Documents, Desktop or Downloads, move the whole folder to the user's home folder first. Then go to step 4.

Put it in `savedddd` in the user's home folder. On a Mac, do not use Documents, Desktop or Downloads: macOS stops the daily update from reading them.

Mac and Linux:

```
curl -L https://github.com/astro-w-storer/savedddd/archive/refs/heads/main.tar.gz -o library.tar.gz
mkdir -p ~/savedddd
tar -xzf library.tar.gz --strip-components=1 -C ~/savedddd
```

Windows PowerShell:

```
curl.exe -L https://github.com/astro-w-storer/savedddd/archive/refs/heads/main.tar.gz -o library.tar.gz
mkdir "$HOME\savedddd" -Force
tar -xzf library.tar.gz --strip-components=1 -C "$HOME\savedddd"
```

If Linux has no `curl`, use `wget -O library.tar.gz` with the same address. Then work in that folder.

## 4. Install

Tell the user what this adds, all in their own account: uv (which manages Python), Claude Code if it is missing, and about 2 GB of Python packages. On Linux it also offers bubblewrap, and on Windows the Visual C++ Runtime if it is missing. Windows may ask for permission for that one.

- Mac and Linux: `bash install.sh --yes --no-models`
- Windows: `powershell -ExecutionPolicy Bypass -File install.ps1 -Yes -NoModels`

Check: it ends with "Installed".

Then download the models, about 7 GB. Run this in the background and carry on: `uv run savedddd models`

## 5. Sign in to Claude (User)

Run `claude auth status`. If `loggedIn` is true, move on.

If not, have the user run `claude auth login` in their own terminal and sign in with their Claude account. Do this even if they use the desktop app: the daily update runs through Claude Code. An API key will not work, because it cannot reach Google Drive.

## 6. Connect Google Drive (User)

Open https://claude.ai/settings/connectors, find Google Drive and connect it. Use the same Claude account as step 5.

Check: `claude mcp list` shows `claude.ai Google Drive` as connected.

## 7. Save their answers

Run one of these:

- DM: `uv run savedddd setup --dms "PROFILE NAME OF THE SENDING ACCOUNT"`
- Save button, everything: `uv run savedddd setup --saved all`
- Save button, one collection: `uv run savedddd setup --saved "COLLECTION NAME"`

## 8. Log in to Instagram (User)

Log in to instagram.com in Firefox and stay logged in. The library uses that login to download posts. Other browsers lock their logins away from background jobs.

If Firefox is missing, get it from https://www.mozilla.org/firefox. On Windows, do not use the Microsoft Store version.

## 9. Ask Instagram for the posts (User)

Walk them through [docs/instagram-export.md](docs/instagram-export.md), one screen at a time. If they send posts by DM, do this in the account that receives them, not the one from step 2.

- Everyone needs the daily export to Google Drive.
- If they want posts they have already saved, they also need the full export.

Instagram can take from minutes to weeks to prepare them. Carry on now.

## 10. Check

Wait for the models from step 4, then run `uv run savedddd doctor`. Everything under "Needed" should say `ok`. Fix anything that does not: each line says how.

## 11. Start it

Run `uv run savedddd schedule --time 12:00` with their time. Add `--lan` if they said yes to other devices.

Check: http://127.0.0.1:8420 opens. On Windows it can take a minute.

## 12. Connect their AI

If they have the Claude desktop app, it must have been opened at least once.

Run `uv run savedddd connect`. It adds the library to Claude Code and to the desktop app. To see it, start a new Claude Code session, and quit the desktop app fully before opening it again: Cmd+Q on a Mac, or Quit from its icon near the clock on Windows. If you are running inside the desktop app, leave this until the end and let the user do it.

## 13. Finish

If they want older posts and the full export is ready, follow [docs/first-import.md](docs/first-import.md). If it is not ready, tell them to open this folder in Claude when Instagram emails them, and say: **My Instagram export has arrived.**

Then tell them, in a short list:

- Their library is at http://127.0.0.1:8420. For other devices, use this computer's name or address in place of `127.0.0.1`.
- It updates every day at the time they chose.
- They can ask Claude things like "What have I saved about home networking?"
- Topics come from their own posts, starting with the first 50. They can ask Claude to rename, merge, add, remove or block any tag.
- To get a new version, say "Update my library". Nothing they have saved is lost.
- If something looks wrong, say "Run the library's doctor command".
