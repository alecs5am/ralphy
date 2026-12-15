---
name: ralphy-script
description: >-
  The words of a video: voiceover, on-screen text, the hook line. Rewrites a reference's script
  for the account beat by beat inside each beat's word budget, takes the slop out (AI-tell
  phrases, not-X-but-Y, reflex triads, tidy morals, канцелярит), readies it for the voice, then
  checks it with `script_lint` and a blind read. Also fixes a script the user brings. Triggers:
  "write the voiceover", "fix the script", "it sounds like AI", "unslop the text", "напиши текст",
  "перепиши сценарий", "убери слоп", "звучит как нейросеть".
---

# ralphy-script

A first draft from any model sounds like every other model: the safe word, the tidy list of three,
the contrast that denies a claim nobody made, the moral at the end. Viewers hear it within a line
and swipe. The cure is the one Ralphy uses for pictures: start from words that already held an
audience, keep what each line does and how long it takes, and write new words into that
**skeleton**.

The script lives in the Content folder as `script.md`, one row per beat, so every saved version
keeps its words. The VO column is what the voice reads; the On screen column is what the card shows.

```markdown
lang: ru

| # | In | Out | Job | Ref | VO | On screen |
|---|---|---|---|---|---|---|
| 1 | 0:00 | 0:02.1 | hook | the reference's words | our words | our card |
```

## 1. Beat map

Fill In, Out and Ref for every spoken line and every card from `refs/<slug>/breakdown.md` (the
Shots table's `Said` column) and `transcript.json`. A beat is one line of speech or one card,
usually one shot. Name each row's **job**, what the line does for the viewer rather than what it
says: `hook`, `promise`, `setup`, `turn`, `escalation`, `payoff`, `loop`, `cta`. Then read the
reference the way `references/craft.md` lays out (words before the subject, first value, hook
family, payoff position and tail, loop type, pace) and write those numbers into `notes.md`.

Done when every spoken line and card of the reference has a row with a job, and the reference's
pace in words per second is written down.

- A reference without speech: the rows are its cards; the steps are the same.
- No reference transcript for this format yet (a client brief, a new series): take the beat map from
  the nearest reference with speech in the same format (`ralphy-trendwatch`). Every script starts
  from a beat map of real words.

## 2. Draft

Write in this order: the promise (one sentence naming the question the payoff answers), the hook in
the reference's family and length, the last line, the promise line, then the middle row by row.
Each row keeps its job and fits its In–Out at the reference's pace (in the same language, within
15 % of the Ref's word count), with every sentence new: the skeleton is copied, the words never are. The subject and the voice are the account's (`account.md`); the facts come from
the material, led by the least-known one that checks out. Every row carries:

- an **anchor**: a name, number, date, object or place the viewer can picture;
- words that add to the frame: the voice says what the picture cannot show;
- a link to the row before it that reads "but" or "so";
- one idea per sentence, in words a person says out loud.

The subject arrives by word three, the payoff lands in the last one or two seconds, and nothing is
spoken after it. Rules, hook families and word budgets with before → after: `references/craft.md`.

## 3. Unslop

```bash
ralphy tool script_lint videos/<nnn>-<slug>/script.md --wps <the reference's pace>
```

Every `tell` is rewritten, or `notes.md` says why it is **earned**: the reference does the same thing
at the same beat, and it is the point of the video. Every `check` gets a look; a second check of one
family counts as a tell. Then read the script once per family in `references/slop.md`: the lint
catches phrases, while a missing anchor, a false number, the modal angle and an unpaid hook need a
reader. Rewrite each hit around a fact; a synonym swap breeds the next tell.

Done when the lint shows no unexplained tell and every family in `slop.md` was read against the
script.

## 4. Ear pass

Read each VO row aloud against its In–Out. Write it as the voice must say it: numbers, symbols and
abbreviations as words; Russian with ё, stress marks on homographs, Latin names in Cyrillic
(`references/russian.md`). Voice it as `ralphy-fal/references/audio.md` says (one take, stress
check), transcribe the take and hold each beat against its In–Out. A beat that runs long loses
words and the take is redone.

## 5. Blind read

Model self-review misses most slop, so the check comes from outside. Give a subagent that did not
see the drafting only `script.md`, the reference transcript and `references/slop.md`. Ask it to quote
every line a viewer would hear as machine-written or generic and name its family, every line that
does not earn its seconds, and the second where a viewer would swipe. No score. Fix what holds against
this skill and lint again. Two rounds at most, then show the user.

## 6. Hand off

The on-screen text in `index.html` matches the On screen column word for word. Save the state
(`ralphy content save <id> -m "script: ..."`). Show the user the VO and On screen columns, the lint
counts before → after, and what the blind read left open. Post captions get the same unslop pass
(`ralphy-publish`).

## A script the user brings

Put their text into `script.md` (the VO column; In and Out when timed) and start at step 3. Keep
each line's job and length unless the user asks otherwise; show before → after for every changed
line.
