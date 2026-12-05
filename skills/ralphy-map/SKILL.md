---
name: ralphy-map
description: >-
  The content map: tag every video of our accounts by what it is made of (format, hook, subject,
  promise, call to action, text, sound, pace, look, ending, people, language), join the tags with
  the posts' numbers, and read the result in the panel's Map (a treemap of posters sized by views
  and a matrix whose empty cells are gaps) or with `ralphy map show`. Use it to see what works for
  us, where the gaps are, and which videos to make next. Triggers: "content map", "map our videos",
  "what works for us", "where are the gaps", "tag the videos", "what to make next from our numbers",
  "карта контента", "карта креативов", "что у нас работает", "где пустоты", "разметь ролики",
  "что снимать дальше по статистике".
---

# ralphy-map

The map shows our own videos, not the trend base. Each video is one tile; the tile's slices are
its tags (from agents) and its numbers (from the platforms). Two views:

- **Map**: a treemap grouped by any slice. Tile area is views (or one per video); the ring says
  how the video did against the usual of its account and platform. A group opens into its own map.
- **Matrix**: any two slices crossed. A cell's fill grows with the number of our videos there, its
  dot is their median result, an empty cell is a gap.

The panel shows it under Content (the map icon next to Trends, or `#/map`). Agents read the same
data with `ralphy map show`.

## 1. Fresh numbers

Numbers come from `ralphy stats fetch`, one account at a time, for the accounts that have
platforms (`ralphy account list --json`). Videos are often posted from another account than the
one that owns them; the map joins them by content id, so fetch the account that posted.

```bash
ralphy stats fetch <account>           # opens Chrome with that account's profiles; 1-3 min
ralphy map status                      # videos, tagged, stale, published, numbers as of
```

A platform that says `needs_login` is skipped; tell the owner to run
`ralphy account login <account> <platform>` and carry on with the rest.

## 2. Tag the videos

Tags live in `~/ralphy/<account>/tags.json`, written only by `ralphy map tag`. A video is
untagged until tagged, and stale once its render is newer than its tags. The vocabulary is fixed:
`ralphy map schema` prints every field, value and fallback.

1. `ralphy map prepare [--account <a>] [--all]` makes a contact sheet per video (8 frames) and
   writes chunks of about 15 videos to `~/.cache/ralphy/map/in/chunk-NN.json`. Only untagged and
   stale videos go in, unless `--all`.
2. Dispatch one subagent per chunk, all in one message, on a cheaper model, with the brief in
   [references/tagging-brief.md](references/tagging-brief.md). Each writes its out file and runs
   `ralphy map tag --check <out>` until it prints OK.
3. Read three or four results against their sheets yourself. Agents drift on `format` (how it is
   made, not what it shows) and on `hook`. Fix those records in the out file.
4. Store them: `ralphy map tag ~/.cache/ralphy/map/out/chunk-*.json`. One bad record stops the
   whole batch and nothing is written; fix it and run again.

Done when `ralphy map status` shows no untagged or stale video with a render.

## 3. Read the map

```bash
ralphy map show                                   # every slice with its counts
ralphy map show --rows format --cols hook --json  # one matrix: videos, views, median result per cell
ralphy map show --account ui-effects              # one account's videos and the ones posted to it
```

- `perf` is a video's views over the median views of its posting account on that platform,
  averaged over its posts. 1.0 is usual; "3× and more" is a breakout for us.
- `hold3` is the share of viewers still watching at 3 s (YouTube and TikTok analytics).
- "No data" means unknown: not posted, or the numbers have not arrived. It is never bad.

Then open the panel (`ralphy panel`) and give the owner the URL with `#/map`.

## 4. What to make next

Present 3 to 5 next videos, each as a cell with its reason in numbers:

- **Proven cell.** Two or more of our videos above usual in the same cell: make another one there.
  Find a fresh reference that fits the cell (`ralphy-trendwatch`), then reverse and remake it.
- **Gap beside a proven cell.** An empty cell that shares a row or a column with a proven one: the
  same idea in the next format, hook or subject.
- **Stop.** Three or more videos below usual in one cell, and none above: say so and stop making
  them until a reference shows a fix.

Fewer than three videos with numbers in a cell is "insufficient data"; say so instead of a trend.
The owner picks. The panel's matrix cell has the same hand-off as a ready task for the agent.

## Do not

- Do not tag from the account's name or persona; tag what the video shows and the notes say.
- Do not edit `tags.json` by hand or change the vocabulary for one video. The vocabulary is
  plugin code (`ralphy/map_schema.yaml`); a change is a proposal to the owner, then
  `ralphy map prepare --all` and a full retag.
- Do not present numbers older than a week as current; fetch first and say the date.
