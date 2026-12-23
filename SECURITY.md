# Privacy and security

savedddd runs on your own computer. There is no savedddd server or account, and it sends nothing to its developer.

## What leaves your computer

| Goes to | What |
|---|---|
| Claude | For each post: its creator, and the start of its caption, speech and on-screen text. For each daily check: a search of your Google Drive for new exports |
| Instagram | Requests for each public post, without logging in |
| Hugging Face, ModelScope, PyPI, PyTorch, GitHub | Downloads of models and packages. Nothing about your posts |

Videos, pictures, full transcripts and the search index stay on your computer. When you ask your AI about your posts, it sees the ones it finds.

## What it can reach

- **Instagram:** it never asks for your login, and never reads your browser or its cookies.
- **Google Drive:** it goes through Claude's connector, which you connect and can disconnect at https://claude.ai/settings/connectors
- **The website:** it has no password, and only this computer can open it. Anyone signed in to this computer can see your library.

## Report a security problem

Report it privately, not in a public issue: [open a private report](https://github.com/astro-w-storer/savedddd/security/advisories/new).

Say what you did, what happened and which version you have. Leave out account names, exports and anything from your posts.

There is no promised reply time or fix. Only the newest version gets fixes, so [update](docs/looking-after.md#update) first.
