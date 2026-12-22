# Import everything saved so far

Do this once, when Instagram emails you the full export.

1. Download the zip. There may be several.
2. Add the posts to the library. Repeat for each zip:

   `uv run savedddd ingest ~/Downloads/instagram-export.zip`

   On Windows, use `"$HOME\Downloads\instagram-export.zip"`.

3. Download and process them:

   `uv run savedddd run`

Keep the computer on. It is safe to stop with Ctrl+C: run the same command to carry on. The daily update waits while this runs.

## What to expect

- **Time:** under 3 minutes a post on a quad-core computer from 2017, so about a day for 500 posts.
- **Disk:** about 10 MB a post.
- **AI use:** about 750 tokens a post. Speech, on-screen text and search run on your computer for free. [See the numbers](dependencies.md).
- **On the website:** it shows how many posts are downloaded and processed, and updates by itself. Posts appear as they finish. Summaries and tags start after the first 50, then come in batches of 40.

## How your topics are made

There is no built-in list. Your topics come from what you save.

1. The first 50 posts are downloaded and read on your computer. They have no tags yet.
2. The AI reads those 50 together and picks the first topics. With fewer than 50 posts, it starts when they are all ready.
3. Each later batch is given your 100 most used topics. It reuses them, and adds a new one only when none fits.
4. Daily updates carry on the same way, so the list grows with your library.

Different spellings, such as Home Lab and Homelab, become one topic without any help.

To change your tags, ask your AI once the [MCP server is connected](manual.md#use-it-from-your-ai):

| Say | What happens |
|---|---|
| Show me my tags | Lists your topics and the rules you have set |
| Use Homelab instead of Home Lab | Renames it on every post, and on new ones |
| Merge Meal Prep into Recipes | Makes them one topic |
| Add Woodworking as a topic | New posts can get it |
| Add Woodworking to those three posts | Tags just those posts |
| Take Travel off that post | Removes it from that post only |
| Never use Motivation | Removes it from every post, and blocks it |
| Allow Motivation again | Lifts the block. Posts that had it do not get it back |

Your rules are stored in your library, on your computer. You can also edit one post's tags on the website.

## If something goes wrong

| Message | Do this |
|---|---|
| Nothing to import | The message says what it found. It lists the names or collections you can choose from |
| Another update is running | Wait for it to finish. Only one can run at a time |
| Stopping: 3 consecutive errors | Instagram is asking for a break, or the network is down. Wait a few hours, run it again |
| Posts are private or no longer on Instagram | Nothing. savedddd can only save posts that anyone can see without logging in |
| Batch failed | The AI tool hit its limit or is signed out. Run it again later |
