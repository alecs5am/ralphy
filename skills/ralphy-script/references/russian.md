# Russian scripts

Russian slop has two sources: calques of English model habits («это не просто X, это Y», «давайте
разберёмся», «важно отметить, что») and the older disease Чуковский named канцелярит («является»,
«осуществляет», «в рамках»). The families and fixes are in `slop.md`; this file is what only
Russian needs: where the editorial school helps, where it hurts a video, and how to write for the
voice.

## Measured, not folk

From humanizer-ru (an MIT Claude Code skill whose patterns were measured on LLMTrace, AINL-Eval,
M4-ru and Pikabu; its generators are mostly 2023–2024), github.com/ilyautov/humanizer-ru:

- Strongest separators: «играет важную/ключевую роль» (lift 5.7–9.4), «важно помнить, что» (155
  machine documents against 3 human), «важно отметить, что» (144 against 1), «открывает новые
  возможности», inanimate subjects that intend («исследование подчёркивает»), modal hedges
  («может стать», «способен»), an explicit moral (77 % of model stories, 52 % of human).
- Not markers: a single rhetorical question, a plain «не X, а Y» (humans use it as often), and
  канцелярит as a detector. Keep a real question in the hook; cut only the narrow «не просто / не
  только / это не про X, это про Y» and chains of a question plus a one-to-three-word answer.
- The 2025–2026 fingerprint is rhythm: staccato fragments, «Без X. Без Y. Только Z.», «И знаете
  что?», «И вот здесь начинается самое интересное», «Если откликается…».
- Dashes: models add them where the human had none, and «X — это Y» shows up in about half of
  Claude's Russian texts against 3 % of human ones. On screen, rebuild with a verb, a comma or a
  colon. In the voice a dash is only a pause.

When editing, keep the facts locked: a removed shell («учёные доказали») is replaced by the real
source from the brief or by nothing, never by an invented study or number.

## The editorial school is a filter, not the voice

Ильяхов's «Пиши, сокращай» and Главред clean out what a listener cannot follow: вводные («как
известно», «в целом»), оценки without facts («уникальный», «мгновенный»), усилители («очень»,
«максимально»), штампы, отглагольные nouns («проведение», «оказание услуг»), неопределённость
(«ряд», «определённые»), модальность («можем создать»), паразиты времени («в наши дни»),
очевидные сущности («в этом видео»), эвфемизмы, the passive. Нора Галь's rules matter most aloud:

- a verb, not a verbal noun: «Первое погружение принесло разочарование» → «Первое погружение нас
  разочаровало»;
- no chain of genitives: «Снижение уровня потребления сахара населением» → «Люди стали есть
  меньше сахара»;
- a «который» clause or two sentences instead of a participle stack: «Учёные, изучавшие ворон,
  живущих в городах, заметили…» → «Учёные изучали городских ворон. И заметили…»

Infostyle by its own practitioners' account strips emotion and does not fit stories or video
scripts. Keep, because the ear needs them:

- the persona's reactions («Это мерзко.»), as opposed to ad claims («уникальный продукт»);
- particles and spoken glue at the persona's density: же, ведь, вот, ну, -то, прям;
- repetition for rhythm and a callback to the hook;
- obvious hyperbole as a joke, spoken word order and inversion («Видел я таких экспертов»);
- feeling words said plainly: страшно, стыдно, бесит.

The test is Чуковский's: if a line would sound like «Ты по какому вопросу плачешь?» said to a
friend, say it the way you would say it to that friend.

## Writing for the ear

- One thought per sentence; a short one after a long one.
- The new or surprising word goes last: neutral Russian intonation puts the phrase stress at the
  end. «Этот мост построили из сахара», not «Из сахара построили этот мост».
- The noun again instead of a distant «он», «она», «это»; a listener cannot glance back.
- One number per sentence, rounded when the claim survives it: «1 487 человек» → «почти полторы
  тысячи человек».
- Asides become their own sentence; brackets, semicolons and «см. выше» do not exist in speech.
- Russian runs longer than English: a translated line needs fewer ideas, not a faster voice.

## Writing for ElevenLabs

Keep two strings per row: the VO column is what the voice reads (stress marks, numbers in words),
the On screen column is clean. A stress mark or an audio tag in a caption is a bug.

- **Stress.** Put U+0301 after the stressed vowel: `замо́к`, `за́мок`. On `eleven_v4` with Nikolay
  (`3EuKHIEZbSzrHGNmdYsx`) a listening test got 37 of 40 marked homographs right; plain text cannot
  beat a coin flip on a pair. End-stressed forms slipped even when marked (вина́, духи́, соро́к):
  rewrite around them («парфюм», «бокал красного», «кто виноват»). Capitals for stress read as
  shouting; the Yandex `+` convention is not ElevenLabs'. RUAccent (COLING 2025, 0.96 on
  homographs) can place marks before the hand check.
- **Homographs to mark or rewrite:** за́мок/замо́к, му́ка/мука́, а́тлас/атла́с, о́рган/орга́н,
  хло́пок/хлопо́к, стре́лки/стрелки́, бе́лки/белки́, по́лки/полки́, ду́хи/духи́, ви́на/вина́,
  со́рок/соро́к, кру́жки/кружки́, и́рис/ири́с, пла́чу/плачу́, пи́сать/писа́ть, у́же/уже́,
  сто́ит/стои́т, ве́сти/вести́, па́рить/пари́ть, во́ды/воды́, ру́ки/руки́, до́рога/дорога́,
  про́пасть/пропа́сть, гво́здики/гвозди́ки, за́пах/запа́х. Also surnames, towns and brands the model
  has not met. Frequent ones (уже, стоит, руки) usually resolve from context: listen, mark only when
  both readings fit.
- **Ё everywhere in VO.** It is a stress cue, and without it все/всё, осел/осёл, узнаем/узнаём,
  берет/берёт, слезы/слёзы are homographs.
- **Numbers in words, in the right case:** «с пяти до десяти лет», «в две тысячи двадцать
  четвёртом году», «на тридцать процентов», «в девяностых». On screen, digits read better.
- **Abbreviations expanded:** «т.е.» → «то есть», «млн» → «миллионов», «XX век» → «двадцатый век»;
  an acronym is expanded or spelled as said («эм-гэ-у»), «ИИ» → «нейросеть».
- **Latin in Cyrillic as said:** «айфон», «ютуб», «чат джи-пи-ти»; otherwise the voice switches
  accent mid-sentence.
- **Pauses come from punctuation.** v4 and v3 take no SSML `<break>`. A period is a short pause
  with a fall, an ellipsis a longer hesitant one, a dash a short and less reliable one (one or two
  per 15 s), a comma a breath. A yes/no question is only intonation in Russian: use a question word
  or put the questioned word last. Capitals and «!» are emphasis on v4; one per beat.
- Audio tags (`[whispering]`, `[sighs]`) steer delivery on v4 but are not fully reliable, and a
  tag can be read aloud; check the take.

After the take: `ralphy tool transcribe <take> --language ru`, then read it word by word for
stress, case endings of numbers and the accent on Latin words (`ralphy-fal/references/audio.md`).

Sources: humanizer-ru catalog and markers (github.com/ilyautov/humanizer-ru); Ильяхов, Сарычева,
«Пиши, сокращай»; glvrd.ru; Нора Галь, «Слово живое и мёртвое»; Чуковский, «Живой как жизнь»;
ElevenLabs TTS best practices and the Eleven v4 page (elevenlabs.io/docs); the eleven_v4 stress
listening test (github.com/krambertech/lymi/pull/864); RUAccent (aclanthology.org/2025.coling-main.444).
