# savedddd

Turns the Instagram posts you save into a private library you can search, on your own computer.

![The library](docs/library.png)

- **Search by meaning.** Finds posts from what is said, shown and written in them.
- **Keeps the post.** Videos and pictures are downloaded, so they stay if the original goes. Public posts only.
- **Collections.** Group posts by hand, or ask your AI to. Every post in one is tagged `collection:name`.
- **Updates itself.** New saves arrive every day.
- **Works with your AI.** Ask what you have saved about something and get a page of those posts.

## Set it up with your AI

No coding needed. Your AI tool installs it and asks a few questions on the way.

1. Open an AI tool that can work on your computer: a desktop app or a command line tool. A chat in your browser cannot install things.
2. Paste this:

   > Install savedddd on this computer for me. Download https://raw.githubusercontent.com/astro-w-storer/savedddd/main/SETUP.md, read all of it, and follow it.

Already downloaded the project? Open its folder in your AI tool and say **Follow SETUP.md**.

## What you need

| | |
|---|---|
| Computer | Windows 10 or 11 (64-bit Intel or AMD), a Mac with Apple silicon on macOS 15 or newer, or Linux |
| AI tool | A desktop app or command line tool that can read, edit and run things on your computer |
| Claude account | A paid plan. savedddd uses it to write tags and read Google Drive, whichever AI tool you use |
| Google account | Instagram sends your new posts to its Drive |
| Instagram | The account that holds your saved posts. savedddd never asks for your login |
| Disk space | 10 GB, plus about 10 MB a post |

## Later

| To | Tell your AI | Or run |
|---|---|---|
| Update | Update my library | `uv run update.py` |
| Fix a problem | Something is wrong with my library | `uv run savedddd doctor` |
| Remove it | Remove savedddd | `uv run uninstall.py` |

Updating and removing keep your posts, unless you ask for them to be deleted.

## More

- [Import your older posts](docs/first-import.md)
- [Set it up by hand, commands and settings](docs/manual.md)
- [What it installs, token use and what leaves your computer](docs/dependencies.md)
- [Use another AI for tags](AGENTS.md#using-another-ai-provider)
