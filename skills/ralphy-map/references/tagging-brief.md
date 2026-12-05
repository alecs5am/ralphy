# Tagging brief

One subagent per chunk from `ralphy map prepare`, all dispatched in one message on a cheaper
model. Give each its own temp folder; a shared one lets agents overwrite each other's files.

Fill in `<in>`, `<out>` and `<tmp>`:

```
Tag our short vertical videos for a content-strategy map (Ralphy content map).

Input: <in>, a JSON array of records {id, title, account, account_about, duration, caption,
notes, composition_text, composition, render, sheet}.
Vocabulary and rules: run `ralphy map schema` and read it in full first. Every field has a fixed
list of values (copy a value exactly) and a fallback for when nothing fits.
Output: write <out>, a JSON array, one object per input record, same order:
{"id": "<same id>", "summary": "<one plain English sentence, at most 24 words: what happens on
screen>", "tags": {"<field id>": ["<value>", "<quote>", "<channel>"], ... every field ...}}
Temp files: <tmp> only.

How to tag each record:
- Open its `sheet` image with the Read tool (8 frames in time order, left to right, top row
  first). `format`, `hook`, `look`, `people`, `pace`, `ending` and `text` mostly come from it.
  A `sheet` quote describes what you saw, at most 12 words.
- Read `notes` (the brief: often names the hook, CTA, sound, voice-over and reference) and
  `composition_text` (the on-screen words); open `composition` (index.html) for more. Quotes from
  `notes`, `composition`, `title` and `caption` are verbatim, 3 to 20 words; the channel says where.
- `sound`: the notes usually say (silent, music, effects, voice-over, original audio); if not,
  use the fallback.
- `cta`: "Comment PROMPT" or a similar keyword on screen or in the notes is `Comment keyword`.
- `language`: the language of the words on screen or spoken.
- `format` is how the video is made, not its topic. `pace` comes from how different the frames
  are and from cut timings in the notes.
- With the fallback value, quote and channel are "".
- Tag only what the record shows; do not guess from the account's name.

When the file is written, run `ralphy map tag --check <out>` and fix every problem until it
prints OK. Do not run `ralphy map tag` without `--check`, and do not edit any other file.
Report the record count, the validator's last line, and any video you were unsure about
(id, field, why).
```

## After the agents

- Read a few records of every chunk against their sheets. The usual drift: `format` describing
  the subject ("Interface") instead of the making ("Component loop"), and `hook` guessed without
  looking at the first frames.
- Store all chunks in one call: `ralphy map tag ~/.cache/ralphy/map/out/chunk-*.json`.
