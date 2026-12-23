# savedddd

Turns the Instagram posts you save into a private library you can search, on your own computer.

![The library](docs/library.png)

- **Search by meaning.** Finds posts from what is said, shown and written in them.
- **Keeps the post.** Videos and pictures are downloaded, so they stay if the original goes. Public posts only.
- **Collections.** Group posts by hand, or ask your AI to. Every post in one is tagged `collection:name`.
- **Import once, update daily, or both.** Bring in what you have already saved, collect new saves every day, or do both.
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
| Claude account | A paid plan. savedddd uses it to write tags, and to read Google Drive for daily updates, whichever AI tool you use |
| Google account | Only for daily updates. Instagram sends your new posts to its Drive |
| Instagram | The account that holds your saved posts. savedddd never asks for your login |
| Disk space | 10 GB, plus about 10 MB a post |

## More

| Guide | Covers |
|---|---|
| [Import your older posts](docs/first-import.md) | The full export, how topics are made, changing your tags |
| [Look after it](docs/looking-after.md) | Update, fix or remove it, and where everything is kept |
| [Manual](docs/manual.md) | Setting it up by hand, every command and setting, using it from your AI |
| [Dependencies and token use](docs/dependencies.md) | What it installs and what it costs in Claude tokens |
| [Privacy and security](SECURITY.md) | What leaves your computer, and how to report a problem privately |
| [Issues and requests](CONTRIBUTING.md) | What to expect if you report something or suggest a change |
| [Use another AI for tags](AGENTS.md#using-another-ai-provider) | For people happy to change the code |
