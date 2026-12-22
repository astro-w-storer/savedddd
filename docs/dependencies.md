# Dependencies and token use

Everything savedddd uses, and what it costs in Claude tokens.

**In short:** your computer does the heavy work. Claude only writes a summary and tags, for about **685 tokens a post**. Having Claude look at the posts itself costs about 10 to 150 times more, depending on how it is done.

- [Why not just say "Claude, here are my reels"?](#why-not-just-say-claude-here-are-my-reels)
- [What you will use](#what-you-will-use)
- [What your computer does instead](#what-your-computer-does-instead)
- [Dependencies](#dependencies)
- [What leaves your computer](#what-leaves-your-computer)
- [How this was measured](#how-this-was-measured)

## Why not just say "Claude, here are my reels"?

Claude reads text and pictures, not video or sound. Each reel first has to become a transcript and a set of pictures, and then Claude has to look at every picture.

| How the posts are read | Tokens a post | For 812 posts | Source |
|---|---|---|---|
| Claude Code opens each picture | 83,000 to 108,000 | 67 to 87 million | Measured on 2 posts |
| The pictures alone, with no other cost | 9,000 to 11,000 | 7.4 to 9.0 million | Calculated for all 812 posts |
| Claude sees one small sheet of 4 frames | 6,600 to 6,900 | 5.4 to 5.6 million | Measured on 1 reel |
| **savedddd reads them on your computer** | **685** | **0.56 million** | Measured on 568 posts |

- **The first row is how this project began.** The transcript was already made on the computer. Claude opened each post's pictures, 4 for one and 8 for the other. Much of the total is Claude Code's own instructions, plugins and connectors, read again each time it opens a picture. About half was cached, which counts for less. With fewer plugins it would be lower.
- **The second row is the fair comparison.** It leaves all of that out and counts only the pictures, at full size. That is 13 to 16 times more than savedddd.
- **The third row is the cheapest way found to show Claude a reel.** It read the on-screen text well, but that was one reel with 4 frames. It still costs about 10 times more.

## What you will use

| When | Claude tokens |
|---|---|
| First import | About 650 a post, so 500 posts is about 325,000 |
| Daily check of Google Drive | 20,000 to 33,000, mostly cached, even when nothing is new |
| Tagging each day's new posts | About 750 a post |
| Searching on the website | 0 |
| Asking your AI about your posts | About 17,000 a question, from 7,000 to 41,000 |

- **A day with 18 new posts** is about 33,000 to 46,000 tokens. Most of that is the Google Drive check, not the posts.
- **Asking your AI** is cheap because search runs on your computer and sends back only the matches. This library's full text is about 530,000 tokens, which Claude would otherwise have to read for each question.

## What your computer does instead

| Job | Done by | Claude tokens |
|---|---|---|
| Download the posts | yt-dlp | 0 |
| Turn speech into text | Whisper large-v3 | 0 |
| Pick frames where the picture changes | ffmpeg | 0 |
| Read on-screen text | PP-OCRv6 | 0 |
| Index posts by meaning | bge-m3 | 0 |
| Search | SQLite, sqlite-vec | 0 |
| **Write a summary and tags** | **Claude Haiku** | **About 685 a post** |

For the 812 posts measured, that is 10.5 hours of video and about 6,000 pictures that Claude never had to look at.

Claude's share stays small because:

- It gets text only: the first 600 characters of the caption, 800 of the speech and 500 of the on-screen text.
- Up to 40 posts share one request.
- The list of topics to reuse stops at 100. That adds roughly 400 tokens a request, which is an estimate and is not in the figures above.
- The request loads no tools, plugins or settings.

**The trade is time and disk space:**

| | |
|---|---|
| Time | About 2 minutes a post, on a quad-core i7 from 2017 with no graphics card. 808 posts took 34 hours |
| Disk | About 10 GB to install, then about 10 MB a post |

## Dependencies

`install.sh` and `install.ps1` install everything marked "installer". Exact versions are in [uv.lock](../uv.lock).

### Programs

| Program | Does | Comes from | Licence |
|---|---|---|---|
| [uv](https://docs.astral.sh/uv/) | Installs Python and the packages | Installer | MIT or Apache 2.0 |
| [Python](https://www.python.org) 3.12 to 3.14 | Runs savedddd | Installer | PSF |
| [Claude Code](https://code.claude.com) | Writes summaries and tags, and reads Google Drive | Installer | Anthropic's terms |
| Visual C++ Runtime | Runs the models. Windows only, and most computers have it | Installer | Microsoft's terms |
| [bubblewrap](https://github.com/containers/bubblewrap) | Sandbox for the `run` tool. Linux only, optional | Installer | LGPL 2.1 or later |

### Python packages

About 2 GB. These are the ones savedddd uses directly. They bring in about 60 more.

| Package | Does | Licence |
|---|---|---|
| [yt-dlp](https://github.com/yt-dlp/yt-dlp) | Downloads reels and picture posts | Unlicense |
| [imageio-ffmpeg](https://github.com/imageio/imageio-ffmpeg) | Brings its own ffmpeg, which gets sound and frames. Runs as a separate program | BSD 2-Clause, ffmpeg itself is GPL |
| [av](https://github.com/PyAV-Org/PyAV) | Reads how long a video is | BSD 3-Clause. Its download includes GPL parts, x264 and x265 |
| [faster-whisper](https://github.com/SYSTRAN/faster-whisper) | Runs Whisper | MIT |
| [rapidocr](https://github.com/RapidAI/RapidOCR) | Runs PP-OCRv6 | Apache 2.0 |
| [sentence-transformers](https://github.com/UKPLab/sentence-transformers) | Runs bge-m3 | Apache 2.0 |
| [sqlite-vec](https://github.com/asg017/sqlite-vec) | Stores and searches the index | MIT or Apache 2.0 |
| [torch](https://pytorch.org) | Runs bge-m3. The processor version, so no graphics card is needed | BSD 3-Clause and others |
| [onnxruntime](https://onnxruntime.ai) | Runs PP-OCRv6 | MIT |

### Models

About 7 GB, downloaded once.

| Model | Does | Size | Licence |
|---|---|---|---|
| [Whisper large-v3](https://huggingface.co/Systran/faster-whisper-large-v3) | Speech to text | 2.9 GB | MIT |
| [bge-m3](https://huggingface.co/BAAI/bge-m3) | Search by meaning | 4.3 GB | MIT |
| [PP-OCRv6](https://github.com/PaddlePaddle/PaddleOCR) medium | On-screen text | 0.1 GB | Apache 2.0 |

### Accounts

| Account | Why |
|---|---|
| Claude, on a paid plan | Summaries, tags and the Google Drive connector |
| Google | Instagram sends its exports to your Google Drive |
| Instagram | Your saved posts |

### Font

[DM Sans](https://github.com/googlefonts/dm-fonts), on the website, is the only work by others that comes with savedddd. It stays under its own licence, the [SIL Open Font License 1.1](../src/reellib/fonts/OFL.txt).

Everything else above is downloaded from its makers when you install, under their licences. savedddd does not include or change it.

## Where everything goes

| What | Size | Where |
|---|---|---|
| The program, your posts, tags and settings | 10 MB a post | The `savedddd` folder. Your library is in `data`, your settings in `config.toml` |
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

## What leaves your computer

| Goes to | What |
|---|---|
| Claude | For each post: its creator and the clipped text above. For each daily check: a search of your Google Drive for new exports |
| Instagram | Requests for each public post, without logging in |
| Hugging Face, ModelScope, PyPI, PyTorch, GitHub | Downloads of models and packages. Nothing about your posts |

Videos, pictures, full transcripts and the search index stay on your computer. When you ask your AI about your posts, it sees the ones it finds.

## How this was measured

- **Tokens** are everything Claude Code reports for a request: input, cached input and output.
- **savedddd:** 568 posts in 12 logged runs, 8 to 20 December 2026, with Claude Haiku. The first import was 366 posts at 650 each. Daily runs were 202 posts at 748 each.
- **Claude Code opening each picture:** a reel with 4 pictures used 82,987 tokens and a post with 8 used 107,594, with Claude Sonnet. This is a small sample, so treat it as a rough size.
- **One small sheet:** one reel, 6,600 tokens with Claude Sonnet and 6,946 with Claude Haiku.
- **The pictures alone:** [Anthropic's formula](https://platform.claude.com/docs/en/build-with-claude/vision#evaluate-image-size) applied to the pictures savedddd itself reads, about 7 a post. The range is for standard and high-resolution models.
- **Daily check:** four checks on 20 December 2026. Three found nothing new and used 19,526 to 20,552 tokens. One fetched 3 files and used 33,065. A failed download is tried again, which costs more.
- **Asking your AI:** six questions, each asked once with Claude Sonnet, on an earlier version of the search tools. Input tokens only.
- **Full text of the library:** estimated at 4 characters a token.
- **The library:** 656 reels, 57 seconds long on average, and 156 picture posts. Yours will differ with the length of your posts and how much text is in them.
