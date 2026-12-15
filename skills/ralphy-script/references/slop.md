# Slop in scripts

The families below are what viewers and editors hear as machine-written. Family names match the
`family` field of `script_lint`. Russian specifics (канцелярит, stress, ё, numbers): `russian.md`.

How to use it:

- **Structure before words.** A structural tell (the first block) is fixed on one sighting. A word
  tell needs a cluster: one "crucial" is a word, three are a voice.
- **Rewrite the line around a fact.** Swapping a flagged word for its synonym breeds the next tell.
  Ask what the
  phrase was standing in for (a number, a name, an object) and write that.
  Antislop found phrase banning unusable past about two thousand patterns.
- **Facts are locked.** A removed shell («учёные доказали», "studies show") is replaced by the real
  source from the material, or by nothing; never by an invented study, number or anecdote.
- **Short-form keeps its register.** Direct "you", one real question in the hook, a contrast against
  a belief viewers actually hold, contractions and particles (же, ведь, вот), a callback to the hook,
  one fragment for the hit. These are voice, not slop.
- **The lists date.** Word tells drift with every model generation (Wikipedia now files em dashes
  under historical signs); the structural families have held across generations.

## Structure: fix on one sighting

### contrast: the straw man

- "This isn't just a fish. It's a living fossil." / "Not the engine. Not the weather. It was a
  typo." / "That wasn't a meeting. It was a hostage situation." / «Это не просто кофе. Это ритуал.» /
  «Это не про продажи, это про отношения.» / «Не только ускоряет, но и экономит.»
- Why: Antislop measured "not X, but Y" at up to 6.3 times the human rate; it carries a quarter of
  EQ-Bench's slop score; viewers call it the biggest giveaway of AI YouTube scripts. The negative half
  rebuts a claim nobody made so the positive half sounds bigger without adding anything.
- Move: say Y plainly and spend the freed seconds on its proof.
- "This isn't just a fish. It's a living fossil." → "Scientists said this fish died out 66 million
  years ago. In 1938 a trawler pulled one up alive."
- Earned when X is what viewers really believe: "You've been told to brush right after breakfast.
  Dentists say wait 30 minutes." A plain Russian «не X, а Y» is as common in human text; the tell is
  the narrow «не просто / не только / это не про».

### announcing: promising instead of saying

- "Here's the thing." / "Let's dive in." / "But that's not all." / "It gets even crazier." / "Stay
  till the end." / «Давайте разберёмся» / «И вот здесь начинается самое интересное» / «Сейчас
  расскажу» / «Досмотрите до конца»
- Why: the line spends seconds on a promise the next line has to keep anyway; in the first three
  seconds it spends the only window the viewer gives.
- Move: delete the announcement, say the next fact, and order facts from strong to stronger.
- "But it gets even crazier. The ship was never found." → "Then the ship vanished. Divers found the
  hull in 2010, three kilometres from where the logbook put it."

### qa: the question answered in the next breath

- "The result? Total chaos." / "Why does this matter? Because…" / «Почему так? Всё просто.» /
  «Результат? Ноль.»
- Why: it stages a reveal for a fact that is not surprising. A single rhetorical question is human
  (measured on Russian corpora); the chain of question plus a one-to-three-word answer is the tell.
- Move: put the answer in the sentence. Keep one real question, the one the viewer would ask, and
  let the video, not the next breath, answer it.
- "The result? The bridge collapsed." → "Four months after opening, the bridge twisted itself apart
  in a 40 mph wind."

### staccato: fragment runs and punch closers

- "No warning. No plan. No way out." / "Let that sink in." / "Every. Single. Day." / «Без кофе. Без
  будильника. Только ты и рассвет.»
- Why: the 2025–2026 fingerprint is rhythm more than vocabulary; three or more fragments in a row is
  the pattern, a single short line is not.
- Move: one sentence that carries a specific fact; at most one fragment per video, on the payoff.
- "No warning. No plan. No way out." → "The ninth-floor stairwell door was locked. 146 workers died in
  about 18 minutes."

### triad: the reflex list of three

- "It's fast, cheap, and surprisingly effective." / "Discipline. Consistency. Patience." / «Это
  быстро, удобно и надёжно.»
- Move: count the real items. Two real ones beat three padded ones; develop the strongest with a
  detail. Three stays when the facts come in three.
- "Octopuses are smart, mysterious, and endlessly fascinating." → "An octopus can unscrew a jar from
  the inside."

### moral: the summary, the lesson, the uplift

- "So next time you see a crow, remember…" / "It's a reminder that small things change history." /
  "Proof that anything is possible." / «Эта история учит нас…» / «Таким образом…»
- Why: an explicit moral ends 77 % of model stories against 52 % of human ones; EQ-Bench scores
  unearned positivity.
- Move: end on the strongest fact, a callback to the hook's image, or a question the comments can
  answer. Good news is carried by a fact; mixed news is said mixed.
- "So next time you see a crow, remember: they never forget a face." → "Researchers trapped crows
  wearing one mask. Years later, crows that were never trapped still mobbed anyone wearing it."

### narrating: saying what the frame shows, saying it twice

- "As you can see, the wave is getting bigger." / "It was huge. Massive. The biggest of its kind." /
  «Перед нами картина…»
- Why: YouTube's 2026 originality note says added value is "not just VO descriptions of what's
  happening on screen"; density and relevance are the strongest predictors of what people label
  slop.
- Move: the voice says what the frame cannot: the number, the cause, the cost, the name. One fact,
  one mention; emphasis goes on screen, not into a second sentence.
- `[Goya, Saturn]` "Here we see Saturn eating his son." → "Goya painted this on his dining-room wall.
  It was never meant to leave the house."

### distance: arguing with no one, the narrator from afar

- "You might think it's just a myth, but…" / "People tend to underestimate this." / «Многие
  думают…»
- Move: name who holds the belief ("most textbooks still say…"), or put the viewer in a concrete
  moment with "you".
- "Many people struggle to fall asleep." → "You're in bed at 1 a.m., and your brain picks now to
  replay something you said in 2014."

### connective and rhythm: "and then", the metronome

- "Zeus fell for Europa. Then he turned into a bull. Then he carried her off." / six sentences of
  nine to twelve words / three sentences opening with the same word / "Tip two: Hydration."
- Move: link beats with "but" or "so"; a beat that only fits "and then" has no turn and gets cut or
  rebuilt. Vary length on purpose: a long sentence that carries a chain of events, then a short one
  that lands a number. A list label becomes the first claim of its item.
- → "Zeus wanted Europa, but she'd never go near a god. So he became a white bull, gentle enough to
  stroke. But the moment she climbed on, he ran into the sea."

### tail and copied: the skeleton rules

- `tail`: anything spoken after the payoff. The video ends on the payoff; a CTA lives on screen or in
  the caption.
- `copied`: five words in a row shared with the reference line. A remake keeps the reference's
  skeleton (hook family, timing, beat count, payoff position, loop) and none of its sentences; copied
  hook phrasings fade within weeks, and platforms cut reach for near-copies.
- In a series the skeleton stays (`ralphy` Series) and the words move: no hook opener or closing
  formula shared by two episodes.

## Words: a cluster, not a sighting

### vocabulary and inflation

- "delve", "tapestry", "testament", "underscore", "pivotal", "intricate", "realm", "palpable",
  "nestled", "showcase", "foster", "vibrant", "seamless", "unlock your potential", "game-changer",
  "plays a crucial role", "in today's fast-paced world" / «играет ключевую роль», «ключевой»,
  «уникальный», «открывает новые возможности», «выводит на новый уровень», «в современном мире»
- Why: GPT-4o uses "tapestry" 155 times and "intricate" 119 times as often as human writers (PNAS
  2025); «играет ключевую роль» is the strongest measured Russian separator.
- Move: the consequence instead of the claim of importance: what changed, for whom, by how much.
- "Penicillin played a pivotal role in modern medicine." → "Before penicillin, a scratch from a rose
  thorn could kill you."

### copula: dodging "is", trailing commentary, things that act

- "The Colosseum serves as a symbol of Roman power." / "They built the wall in six days, highlighting
  their desperation." / "History decided otherwise." / «Эта находка подчёркивает…» / «является»
- Why: trailing -ing clauses run at 5.3 times the human rate (PNAS 2025); inanimate subjects with
  intention verbs are corpus-mined model handwriting in Russian.
- Move: is / has / was; end the sentence on the fact; give the verb to the person who acted.
- → "They built the wall in six days, using gravestones when they ran out of brick." / "Congress voted
  it down, 31 to 30."

### throat-clearing and intensifier

- "It's worth noting that…" / "genuinely", "literally", "truly", "quietly" / «Важно отметить, что…»
  (144 model documents against 1 human) / «очень», «буквально», «на самом деле»
- Move: delete. If the line goes flat, the fact was weak: swap in a stronger one.

### hedge and vague-authority

- "This could potentially help some people." / "Studies show…" / «Учёные доказали…» / «может стать»
- Move: name the source in a few spoken words with its number ("in a NASA study, pilots who napped
  26 minutes…"); one qualifier, on the exact claim that is uncertain. No source, no claim.

### intimacy: fake closeness, honesty labels, quotables

- «И знаете что?» / «Хочешь честно?» / «Без воды» / «Ты имеешь право…» / "Your habits are the
  architecture of your future." / "Silence is the loudest answer."
- Move: drop the label and let the content prove it; replace a quotable with the specific claim it
  gestures at, something a viewer could repeat to a friend.

### atmospherics and story-stock

- "A quiet hum of history echoes through these halls." / "Her heart pounded in her chest." / "A chill
  ran down his spine." / «Сердце сжалось.» / characters named Elara or Kael
- Why: "heart hammered ribs" runs about 1,200 times its human rate in model fiction; "flickered" is
  over-used by 98.5 % of 67 models.
- Move: sensory words only for what is in the frame or the sound mix; an action specific to this
  person in this place; names from the setting's real pool.
- "Her heart pounded as the door creaked open." → "She counted the stairs out loud, the way her father
  taught her, and stopped at eleven. There were only ten."

## Content: needs a reader

- **No anchor.** "Throughout history, people have done strange things for beauty." Every sentence
  carries a name, a number, a place, a date, an object in the frame or a quote; a line with none gets
  one or goes. → "In the 1700s, English women whitened their faces with lead paste. It ate their
  skin, so they applied more."
- **False specificity.** "87 % of people do this wrong." A precise number is how a model fakes the
  anchor. Every number traces to the material with its source and year, rounded to what the source
  supports.
- **The modal angle.** The fact every model leads with (octopus: three hearts; Titanic: the iceberg).
  Seventy models give strikingly similar answers, so a different model does not help. Lead with the
  least-known verified fact from the material; the famous one is at most a setup the video goes past.
- **The unpaid hook.** "The real reason the pyramids were built will shock you", then the standard
  answer. Write the payoff first and the hook as its compressed promise; the last five seconds answer
  the first three.
- **One note.** Upbeat or solemn throughout, no doubt, no cost. Let one turn be sceptical or
  negative where the material allows.

## Surface: on screen and in the voice

- **punctuation.** On screen, a dash or «X — это Y» is the best-known tell: a line break or a colon
  carries the reveal ("3 hearts." / "Blue blood."). In the voice a dash is only an unreliable pause.
- **on-screen.** Sentence case unless the account's style says otherwise; emoji only where the
  account talks that way; no "Every. Single. Day." emphasis or ALL CAPS (the edit, a zoom or a held
  frame carries emphasis); no stress marks or audio tags in a card.
- **tts.** Digits, symbols, abbreviations, brackets and links in a VO line are read wrong; write them
  as said ("about two million", "Doctor", "one hundred percent"). Russian: `russian.md`.
- **chat-residue.** "Sure! Here's a 30-second script:", "[insert hook]", «Отличный вопрос!», invisible
  characters, a Latin letter inside a Russian word. One sighting; delete.
- **generic-cta.** "Follow for more", "Let me know in the comments", «Подписывайтесь, чтобы не
  пропустить». The CTA names this video's offer (`ralphy-remake/references/text-and-cta.md`), or
  there is none.

## For the blind reader

Model self-review under-detects: zero-shot LLM judges flagged slop in 3–8 % of passages where human
annotators flagged 34 %. So the reader gets this file and quotes every hit with its family, rather
than answering "is this slop?".

Sources: Wikipedia, Signs of AI writing; Paech et al., Antislop (arXiv 2510.15061) and slop-score;
Reinhart et al., PNAS 2025 (arXiv 2410.16107); Measuring AI "Slop" in Text (arXiv 2509.19163);
Artificial Hivemind (arXiv 2510.22954); humanizer-ru (github.com/ilyautov/humanizer-ru); blader/humanizer;
hardikpandya/stop-slop; slop-guard (eric-tramel.github.io); YouTube inauthentic-content and 2026
originality notes.
