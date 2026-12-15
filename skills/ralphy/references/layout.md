# Folders and files

Plain files are the state. Names are lowercase kebab-case.

## `~/ralphy` (`RALPHY_HOME`)

```
~/ralphy/
  projects.json                   account formats, series, episode selections and ordered asset links
  <account>/                      an Account, e.g. ui-effects
    account.md                    YAML frontmatter + markdown body (persona, style lock, rules)
    posts.csv                     one row per post
    stats.csv                     stat snapshots fetched from platforms
    analytics.jsonl               retention and watch time per video, one JSON object per fetch
    videos/<nnn>-<slug>/          one Content item
      index.html ...              the working tree: the HyperFrames composition and its files; new
                                  content references media as media/<file>, migrated content keeps its
                                  own paths (compositions/, assets/, params.js, vendor/)
      render.mp4                  the one working render of the working tree
      cover.jpg                   the post cover (9:16 still); never makes the render stale
      script.md                   the words per beat: In, Out, Job, Ref, VO, On screen (ralphy-script)
      versions/v1/ v2/ ...        code snapshots: no *.mp4, media/, versions/, render.mp4 or notes.md
      media/                      generated and source media, append-only
      notes.md                    YAML frontmatter + body
      .disliked                   present when the owner marks the video as disliked in the panel
    refs/<ref-slug>/              a pulled reference: source.mp4, source.json, frames/,
                                  cuts.json, beats.json, transcript.json, breakdown.md
    refs/review.json              the owner's review from the panel's References page: per ref slug a
                                  status (pick | skip), a rubric, comments and agent-set tags; `deleted`
                                  maps the refs the owner deleted there to their source URL
  inbox/                          the same shape without account.md: Content not assigned yet
```

Before planning or picking a reference, read `refs/review.json`: picked refs are what the owner wants made, the
comments say what to take from them, skipped refs are out. Set `tags` (what kind of reference it is) with the
panel's writer, `ralphy.panel.refs.update(home, account, slug, {"tags": [...]})`, so a running panel stays the
only other writer of that file. A ref deleted in the panel is erased; do not pull a URL listed under `deleted`
again.

`ralphy content path <id>` prints a Content folder; the account folder is two levels up.

## Formats, series and assets

Run `ralphy series list --account ui-effects --json` before organizing a series. Omit
`--account` to see all accounts, including the inbox. The result includes `formats`, `series`
and the full IDs of active `unassigned` videos. Use `ralphy series show ui-effects KEY --json`
with a listed `key` to inspect the episodes and assets. The panel discovers files inside each
episode. A pinned item has a zero-based `pin` position. Check `truncated` before assuming a
file is absent from a large collection.

The **3D models** view (`ralphy series show ui-effects models --json`) collects models
in the active account's video folders, its series pins, linked folders and episode
artifacts. Pin a shared file or a folder of models once.
The panel opens GLB and glTF directly. Blender runs locally on demand to preview a saved
pose for BLEND, FBX, OBJ, STL, PLY, Alembic and USD files. Use **Camera** for the saved
scene view when available. Previews use glTF materials and studio lighting. Pin the
finished render alongside the source to show the intended look.

Use `ralphy series change --json` to edit the same index as the panel. Pipe **one** JSON
object per call. Reuse an existing format or series when possible. For a new campaign,
the following examples use the previous call's `project.id` in place of each placeholder.

```sh
echo '{"action":"create-format","account":"ui-effects","name":"Campaigns"}' | ralphy series change --json
echo '{"action":"create","account":"ui-effects","name":"Winter","format_id":"FORMAT_ID"}' | ralphy series change --json
ralphy content new ui-effects "Winter opening" --series SERIES_ID --json
echo '{"action":"add","id":"SERIES_ID","items":[{"path":"winter/lookbook.html","label":"Lookbook"},{"path":"winter/scene.blend"},{"path":"https://example.org/winter"}]}' | ralphy series change --json
```

Use the saved series `id` for new episodes so a rename preserves membership. A series with
`id: null` comes from an existing notes tag. To save that group, use `create` with its
`account`, `name` and exact `format` tag. The separate `format_id` selects the parent format.

- Use `edit` or `edit-format` with the saved `id` and the fields to change, such as `name`
  or `description`. To set manual membership, `edit` accepts `videos` and `excluded` arrays
  of folder names like `001-winter-opening`. Each supplied array replaces its previous value.
- Use `add` for shared files, folders or HTTP(S) links. Local paths are relative to
  `RALPHY_HOME` and must exist when added. Use `label`, `move` or `remove` with the series
  `id` and item `path`. Supply `label` for a new display name or `index` for a new position.
  Removing a link leaves the original file in place.
- For an extra file belonging to a single episode, add its home-relative path to the
  `artifacts` list in that episode's `notes.md`. Keep existing entries and check the result
  with `series show`.

Use `move-video` with the destination series `id`, `account` and full video `folder` to
move one episode between series of the same account. This leaves shared pins and files
where they are. A pinned item can also carry a `cover` image path relative to the library.

## account.md

```yaml
---
name: UI Effects
niche: ui motion                      # optional: a trend niche slug or free text
schedule: daily 18:00 Europe/Moscow   # optional, free text
platforms:
  - platform: tiktok                  # youtube | tiktok | instagram | x
    handle: "@ui.effects"
    profile: ui-effects-tiktok        # browser profile folder under ~/.config/ralphy/profiles/
    status: unknown                   # ok | needs_login | unknown | paused
    checked_at: null
created_at: 2026-11-17T12:00:00Z
---
```

Body: free markdown. Keep a `## Style` section: the style lock (palette as hex, type families and
weights, caption look, pacing, voice, sound, do-not-do list). Remakes follow it. Optional
`## Niche` (creators, hashtags, search terms you watch) and `## Rules`.

Add a platform by editing the `platforms:` list; keep the YAML valid and check it with
`ralphy account show <account> --json`.

## notes.md

```yaml
---
title: Type Charge
account: ui-effects                   # null in inbox
series: "0123456789abcdef"            # optional saved series ID in this account
artifacts: [winter/pitch.pdf]         # optional extra paths relative to RALPHY_HOME
refs: [refs/type-charge-original]     # paths under the account folder, or URLs
caption: ""                           # optional default caption
created_at: 2026-11-17T12:00:00Z
---
```

Body: the brief, what was copied from which reference, the KEEP / CHANGE / DO NOT ADD list,
decisions, generation log (model, prompt file, cost, request id), what each version changed.

## posts.csv, stats.csv and analytics.jsonl

`posts.csv`: `id,content,platform,handle,status,scheduled_at,posted_at,url,render,caption,error`.
`render` is the path of `render.mp4` relative to `~/ralphy`.
Status: `planned` → `approved` → `uploading` → `published` | `unknown` | `failed` | `needs_login`,
or `cancelled`. Written by `ralphy post`; do not edit it by hand.

`stats.csv`: `fetched_at,platform,handle,url,content,views,likes,comments,shares,saves`. An empty
cell means unknown, never zero.

`analytics.jsonl`: one JSON object per video per `ralphy stats fetch`, only appended to. Keys:
`fetched_at, platform, handle, url, content` and, when the platform has them, `duration_s`, `views`,
`avg_watch_s`, `avg_watched` (0..1 of the length), `finished` (0..1 of views, TikTok), `stayed` (0..1 of
the Shorts feed viewers who did not swipe away, YouTube), `watch_time_s`, `new_followers`, `retention`
(`[[position 0..1 of the length, share of viewers]]`; YouTube counts rewatches, so it can start above 1),
`traffic` and `search_terms` (`{name: share}`). A missing key means unknown. Read it with
`ralphy stats show <content-id | account>`.

## Content ids

`<account>/<nnn>-<slug>`. A bare `<nnn>-<slug>` or `<slug>` works when it is unique.

## Config and cache

- `~/.config/ralphy/keys.env` (mode 0600): `NAME=value` lines (`FAL_KEY`, `ELEVENLABS_API_KEY`,
  `OPENROUTER_API_KEY`). Load into one shell command with `set -a; . ~/.config/ralphy/keys.env; set +a`.
  Never print it.
- `~/.config/ralphy/profiles/<account>-<platform>/`: browser profiles (mode 0700). Never open them
  yourself except through `ralphy account`.
- `~/.cache/ralphy/`: safe to delete. Use it for scratch copies (snapshots, experiments), not the
  Content folder.
  - `render/`: temp render folders (the tree is copied there for a render).
  - `post/<post-id>.mp4`: the upload copy of `render.mp4` made when `ralphy post run` starts.
  - `panel/`: panel server state and log (`server.log`).
  - `compare/`: scratch clones for render-vs-render comparisons.
  - trend and library caches.

## Write rules

- `media/` and `versions/` are append-only. A new take or a regeneration gets a new name
  (`vo-take-2.wav`, `scene-03.v2.png`). Never overwrite or delete; failed generations stay.
- `render.mp4` is the only file Ralphy overwrites. `ralphy render <id>` renders a copy of the working
  tree in `~/.cache/ralphy/render/`, moves the result to a hidden temp file next to `render.mp4`,
  checks it with ffprobe, then replaces `render.mp4`; a failed render leaves the old one in place.
- Edit the working tree (`index.html` and its files), then `ralphy content save <id> -m "<what changed>"`.
  A saved version is never edited; the next change is the next version. Versions are APFS clones.
- `ralphy content restore <id> vN` saves the current working tree first (note `before restore of vN`;
  skipped when it equals the latest version), then makes the working tree equal vN. It never touches
  `media/`, `render.mp4`, mp4 files or other versions.
- Reports (`content list/show --json`) include `render` (absolute path or null), `render_stale`
  (a working-tree file is newer than `render.mp4`), `rendered_at` and `versions`.
- Tool outputs: analysis files (`cuts.json`, `beats.json`, `transcript.json`, `ocr.json`, frame
  sheets, compare folders) can be regenerated; media outputs (`pull`, `matte`, `stems`,
  `loudness --normalize`) never overwrite, and `breakdown.md` is never replaced.
- Legacy data (`~/.ralphy`, a checkout's `.ralphy/`) is not read or written.
