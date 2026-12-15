# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
# The pattern tables below keep one regex per line on purpose.
# ruff: noqa: E501
"""Lint a video script for slop tells, pace and voiceover traps (English and Russian).

Reads a script file: a markdown table with the columns In, Out, VO (or Said, Voice, Words),
On screen (or Text) and optionally Ref (the reference's words for that beat) and Job; or plain
lines, one beat per line, optionally starting with a time range ("0:02-0:05") and a "VO:" or
"TEXT:" prefix. A "lang: ru" line or --lang sets the language; otherwise it is guessed.

Every hit carries its line, the matched words and the fix. Kinds:
  tell     a pattern readers mark as machine-written; rewrite it, or note why it is earned
  check    look at it; often fine, sometimes the problem (a second hit of a family is a tell)
It measures and does not judge: a clean lint proves nothing about quality, and the word lists
date (December 2026); model habits drift with every generation. Exit code 0 unless the file
cannot be read.

Examples:
  uv run tools/script_lint.py videos/012-x/script.md
  uv run tools/script_lint.py script.md --lang ru --json
  uv run tools/script_lint.py script.md --wps 2.4
"""

from __future__ import annotations

import argparse
import json
import re
import statistics
import sys
from pathlib import Path


class ToolError(Exception):
    def __init__(self, code: str, message: str, hint: str = ""):
        super().__init__(message)
        self.code, self.message, self.hint = code, message, hint


# Families match the sections of skills/ralphy-script/references/slop.md.
# TELLS: rewrite on one sighting. CHECKS: look; two of a family in one script make a tell.
# Each entry: (regex, family, fix). Regexes run case-insensitively on one row's text.

EN_TELLS: list[tuple[str, str, str]] = [
    # contrast with a straw man
    (r"\bnot\s+(?:just|only|merely)\b[^.?!]{1,80}\bbut\b", "contrast", "say Y plainly and spend the time on its proof"),
    (r"\b(?:it'?s|this is|that'?s|they'?re|it was|this was|that was)\s+(?:not|never)\b[^.?!]{1,80}[.;:,!—–]\s*(?:it'?s|it is|it was|this is|that'?s|they'?re|but)\b", "contrast", "say Y plainly; keep a contrast only against a belief viewers hold"),
    (r"\b(?:isn'?t|wasn'?t|aren'?t|weren'?t|doesn'?t|didn'?t)\b[^.?!]{0,80}[.?!—–]\s+(?:it|they|this|that|these|those|he|she)(?:'s|'re|\s+(?:is|are|was|were))\b", "contrast", "describe what literally happened; let the viewer reach the label"),
    (r"\bnot because\b[^.?!]{1,80}[.,]\s*(?:but\s+)?because\b", "contrast", "give the one real reason"),
    (r"(?:\b(?:not|no)\s+(?:the\s+|a\s+|even\s+)?\w+(?:\s\w+)?[,.]\s*){2,}", "contrast", "open on the answer and prove it with one detail"),
    (r"\bno\s+\w+[,.]\s*no\s+\w+[,.]\s*(?:just|only)\b", "contrast", "one sentence with the specific fact"),
    (r"\bmore than just\b", "contrast", "say what it is"),
    # announcing instead of saying
    (r"\bhere'?s (?:the thing|the kicker|the catch|the twist|the deal)\b", "announcing", "say the thing"),
    (r"\bbut (?:that'?s not all|wait|here'?s (?:where|what|why))\b", "announcing", "say the next fact itself"),
    (r"\bit gets (?:even )?(?:crazier|weirder|worse|better)\b", "announcing", "order facts strong to stronger instead"),
    (r"\b(?:stay|watch) (?:until|till|to) the end\b|\bstay tuned\b", "announcing", "move the payoff earlier"),
    (r"\b(?:let'?s|let us) (?:dive|jump|get|break|talk|explore)\b(?: (?:in|into|down|about))?", "announcing", "cut it; start the beat"),
    (r"\b(?:dive|delve) (?:deep )?into\b|\bbuckle up\b|\bspoiler( alert)?:", "announcing", "cut it"),
    (r"\b(?:you won'?t believe|what happened next|this changes everything|mind[- ]?blowing|jaw[- ]dropping)\b", "announcing", "show the thing that earns it"),
    (r"\bplot twist\b", "announcing", "let the turn surprise on its own"),
    (r"\b(?:stay with me|stop scrolling|wait for it|prepare to be amazed|this will blow your mind|truth is stranger than fiction|stay curious)\b", "announcing", "cut it; the next fact does the work"),
    (r"\b(?:shrouded in mystery|the untold story|the hidden truth|ancient secrets?)\b", "inflation", "name the one specific unknown"),
    (r"\b(?:let me know in the comments|like and subscribe|smash (?:that|the) like)\b", "generic-cta", "a question the viewer can answer in five words, or nothing"),
    # question answered at once, colon reveals
    (r"\bthe (?:result|answer|catch|twist|kicker|truth|secret|problem|reason|best part|crazy part)\s*[?:]", "qa", "state it in the sentence"),
    (r"\bwhy\? because\b", "qa", "state the reason"),
    # punch closers
    (r"\b(?:read that again|let that sink in|full stop)\b", "staccato", "cut it; a beat of silence does this"),
    # moral and uplift inside a line
    (r"\ba (?:reminder|testament|lesson) (?:that|of|to)\b|\bproof that\b|\bgoes to show\b", "moral", "end on the fact; the viewer draws the moral"),
    (r"\b(?:in conclusion|to sum up|all in all|at the end of the day)\b", "moral", "end on the payoff, not a summary"),
    # significance inflation and jargon
    (r"\bplays? an? (?:crucial|pivotal|vital|key|significant|important) role\b", "inflation", "the consequence: what changed, for whom, by how much"),
    (r"\b(?:turning point|indelible mark|far[- ]reaching|double[- ]edged sword|delicate balance|at its core|the real question)\b", "inflation", "the consequence itself"),
    (r"\bin (?:today'?s|a|this) (?:fast[- ]paced|digital|modern|ever[- ]changing|rapidly evolving) (?:world|landscape)\b", "inflation", "start on the event"),
    (r"\bin a world where\b", "inflation", "start on the event"),
    (r"\bunlock (?:your|its|their|the) (?:full )?potential\b|\bnavigate the complexities\b|\bgame[- ]chang(?:er|ing)\b", "inflation", "the concrete action and its result"),
    # model vocabulary (tier 1)
    (r"\b(?:delv(?:e|es|ed|ing)|tapestry|testament|underscor(?:e|es|ed|ing)|pivotal|intricate(?:ly)?|multifaceted|realm|camaraderie|palpable|unspoken|amidst|solace|beacon|nestled|indelible|showcas(?:e|es|ed|ing)|foster(?:s|ed|ing)?|bolster(?:s|ed|ing)?|garner(?:s|ed|ing)?|meticulous(?:ly)?|vibrant|interplay|ever[- ]evolving|embark(?:s|ed|ing)?|unwavering|seamless(?:ly)?|harness(?:es|ed|ing)?|resonat(?:e|es|ed|ing)|symphony|kaleidoscope|labyrinth|enigmatic|ethereal|liminal)\b", "vocabulary", "the plain word a person says out loud, or the detail itself"),
    # copula avoidance and trailing commentary
    (r"\b(?:serves|stands|functions|acts) as an?\b|\bboasts\b", "copula", "use is / has / was"),
    (r",\s+(?:highlighting|underscoring|emphasizing|showcasing|reflecting|symbolizing|reminding us|proving|demonstrating|cementing|solidifying|making it)\b", "copula", "end on the fact; an interpretation gets its own sentence and evidence"),
    (r"\b(?:it'?s worth noting|it'?s important to (?:note|remember)|needless to say)\b", "throat-clearing", "cut the lead-in; keep the claim"),
    (r"\bwhether you'?re an? .{1,40} or an?\b", "distance", "pick the one viewer this is for"),
    # story stock phrases
    (r"\blittle did (?:they|he|she|we) know\b|\b(?:chill|shiver)s? (?:ran|run|runs|running) (?:down|up) .{0,10}spine\b|\bheart (?:pounding|hammering|raced|racing)\b|\bbreath caught\b|\bthe air (?:was )?thick with\b|\bvoice barely (?:above )?a whisper\b|\bsense of (?:purpose|unease|dread)\b", "story-stock", "an action specific to this person and place"),
    # chat residue
    (r"^(?:sure|certainly|of course|absolutely)[!,]|\bhere'?s (?:a|your) (?:script|version)\b|\[(?:insert|add|your)[^\]]*\]|\bwould you like\b|\blet me know\b|\bXX\b", "chat-residue", "delete"),
    (r"[​‌‍⁠﻿]", "chat-residue", "invisible character: delete"),
]

EN_CHECKS: list[tuple[str, str, str]] = [
    (r"\b(?:crucial|landscape|navigat(?:e|es|ing)|leverag(?:e|es|ing)|profound(?:ly)?|nuanced|robust|journey|transformative|revolutionary|cutting[- ]edge|next[- ]level)\b", "vocabulary", "the plain word, or the detail"),
    (r"\b(?:actually|truly|genuinely|honestly|literally|simply|deeply|fundamentally|quietly|really|very|basically|absolutely)\b", "intensifier", "delete; if the line goes flat, the fact is weak"),
    (r"\b(?:incredible|stunning|breathtaking|fascinating|amazing|insane|unbelievable)\b", "inflation", "the fact that made you want the adjective"),
    (r"\b(?:whispers?|echo(?:es|ed)?|humm?(?:ing)?|flicker(?:s|ed|ing)?|shimmer(?:s|ed|ing)?|linger(?:s|ed|ing)?|ghosts?)\b", "atmospherics", "only what is in the frame or the mix"),
    (r"\b(?:experts?|scientists|researchers|studies|research|many people|some people|critics)\s+(?:say|says|believe|suggest|show|shows|agree|argue|found|have found)\b", "vague-authority", "name the source in a few words, or cut the claim"),
    (r"\b(?:could|might|may) (?:potentially|possibly)\b|\bin certain cases\b", "hedge", "one qualifier on the uncertain claim only"),
    (r"\b(?:people tend to|many of us|society has)\b", "distance", "put the viewer or a named person in a concrete moment"),
    (r"\bas you can see\b|\bhere we see\b", "narrating", "say what the frame cannot show"),
    (r"\band then\b", "connective", "beats link with but or so; 'and then' means the beat adds no turn"),
    (r"\bfollow for (?:more|part)\b", "generic-cta", "a CTA about this video's offer, or none"),
]

EN_OPENERS = [
    (r"^(?:here'?s (?:the thing|why|what|how)|let'?s (?:dive|talk|break|explore)|picture this|imagine (?:this|a world|if)|ever (?:wondered|noticed)|did you know|have you ever|what if i told you|in today'?s (?:video|world)|in this video|buckle up|get ready|hey (?:guys|everyone)|let me tell you)\b",
     "open on the most surprising true claim or a concrete image, stated flat"),
    (r"^(?:in a world|throughout history|since the dawn of|for centuries)\b", "open on one dated, specific moment"),
]

EN_ENDINGS = [
    (r"^(?:so,? )?(?:next time|in the end|at the end of the day|ultimately|remember|the lesson|and that'?s why|because sometimes)\b",
     "end on the strongest fact, a callback to the hook image, or a question the comments can answer"),
]

EN_TRIAD = r"\b[\w'’-]+(?: [\w'’-]+){0,2}, [\w'’-]+(?: [\w'’-]+){0,2},? (?:and|or) [\w'’-]{2,}"
EN_ABBR = r"\b(?:Dr|St|Mr|Mrs|Ms|vs|etc|e\.g|i\.e|approx|min|sec)\."

RU_TELLS: list[tuple[str, str, str]] = [
    # contrast with a straw man (the narrow measured forms; a plain «не X, а Y» is human)
    (r"\bне\s+просто\b[^.!?]{1,40}?\b(?:а|это)\b", "contrast", "сказать Y прямо, картинкой или фактом"),
    (r"\bне\s+только\b[^.!?]{1,40}?\bно\s+и\b", "contrast", "оставить сильную половину"),
    (r"\bэто\s+не\s+про\b[^!?\n]{1,60}?\bэто\s+про\b", "contrast", "сказать, про что это, без соломенного X"),
    (r"\bэто\s+не\s+просто\b", "contrast", "сказать, что это"),
    (r"(?:^|[.!?…]\s*)(?:без|ни)\s+[^.!?\n]{1,40}[.!?]\s+(?:без|ни)\s+[^.!?\n]{1,40}[.!?]\s+(?:только|просто|лишь)\b", "staccato", "одна фраза вместо трёх обрывков"),
    # announcing instead of saying
    (r"\bдавайте\s+(?:разбер[её]мся|погрузимся|посмотрим|рассмотрим|поговорим|узнаем)\b", "announcing", "убрать анонс; сразу содержание"),
    (r"\bпогруз(?:имся|иться)\s+в\b", "announcing", "убрать анонс"),
    (r"\b(?:вот|и)\s+(?:здесь|тут)\s+начинается\s+самое\s+интересное\b|\bа\s+теперь\s+(?:самое\s+интересное|внимание)\b", "announcing", "убрать; пусть интересное начнётся"),
    (r"\bно\s+вот\s+в\s+ч[её]м\s+(?:подвох|фишка|секрет)\b|\bсейчас\s+расскажу\b|\bспойлер:", "announcing", "сказать сразу"),
    (r"\bи\s+знаете\s+что\?|\bхочешь\s+честно\?|\bесли\s+откликается\b", "intimacy", "убрать; следующий факт сам несёт поворот"),
    (r"\bвы\s+не\s+поверите\b|\bневероятно,?\s+но\s+факт\b", "announcing", "показать то, что удивляет"),
    (r"\b(?:но\s+)?самое\s+интересное\s+впереди\b|\bдосмотр(?:и|ите)\s+до\s+конца\b", "announcing", "перенести развязку раньше; не обещать её"),
    (r"\bпишите\s+в\s+комментари(?:ях|и)\b|\bставьте\s+лайк\b", "generic-cta", "вопрос, на который зритель ответит в пять слов, или ничего"),
    # question answered at once
    (r"\b(?:ответ|результат|секрет|причина|итог|разгадка)\?", "qa", "сказать прямо, без вопроса"),
    (r"\bпочему\?\s+(?:всё\s+просто|потому\s+что)\b", "qa", "сказать причину"),
    # throat-clearing and inflation (measured separators)
    (r"\b(?:стоит|важно|нужно|следует|необходимо)\s+(?:отметить|понимать|помнить|подчеркнуть|упомянуть|учитывать)\b", "throat-clearing", "убрать вводную; оставить факт"),
    (r"\bне\s+секрет,?\s+что\b|\bможно\s+с\s+уверенностью\s+сказать\b", "throat-clearing", "убрать; сказать факт"),
    (r"\bигра(?:ет|ют|л|ла|ли)\s+(?:важн|ключев|огромн|значительн|решающ)\w*\s+роль\b", "inflation", "сказать, что именно делает"),
    (r"\bоткрыва(?:ет|ют)\s+новые\s+(?:горизонт|перспектив|возможност)\w*|\bраскры(?:ть|ва\w*)\s+(?:\w+\s+)?потенциал\b|\bвыв(?:ести|одит|едет|одят)\s+на\s+новый\s+уровень\b|\bкомплексн\w+\s+(?:подход|решени)\w*", "inflation", "было → стало, с цифрой"),
    (r"\bв\s+(?:современном|нашем|сегодняшнем)\s+мире\b|\bв\s+мире,?\s+где\b", "inflation", "начать с предмета или события"),
    # канцелярит
    (r"\bданн(?:ый|ая|ое|ого|ой|ом|ую|ые|ым)\b", "kantselyarit", "«этот» или ничего"),
    (r"\bявля(?:ется|ются|лся|лась|лось|лись)\b", "kantselyarit", "без связки или живой глагол"),
    (r"\bпредставля(?:ет|ют)\s+собой\b", "kantselyarit", "«это»"),
    # moral and tidy ending
    (r"\b(?:подводя\s+итог|в\s+заключение)\b|(?:^|[.!?…]\s+)таким\s+образом,", "moral", "закончить последним действием или картинкой"),
    (r"\b(?:эта|вся\s+эта)\s+истори[яи]\s+(?:учит|научила)\b|\bмораль\s+(?:этой\s+истории|проста|такова)\b", "moral", "убрать мораль; вывод зритель сделает сам"),
    # fake intimacy, therapy, chat residue
    (r"\bбуду\s+(?:с\s+(?:вами|тобой)\s+)?(?:честен|честна|откровен\w*)\b|\bбез\s+(?:воды|прикрас)\b|\bэто\s+не\s+очередн\w*", "intimacy", "убрать ярлык; честность видна по фактам"),
    (r"\bты\s+имеешь\s+право\b|\bэто\s+не\s+слабость\b", "intimacy", "простое наблюдение голосом персонажа"),
    (r"\bотличный\s+вопрос\b|\bнадеюсь,?\s+(?:это\s+)?(?:было\s+)?полезно\b|\[(?:ваш|ваше|ваша|имя|название|дата)[^\]\n]{0,60}\]|utm_source=(?:chatgpt\.com|openai)|oaicite|contentReference", "chat-residue", "удалить"),
    (r"[​‌‍⁠﻿]", "chat-residue", "невидимый символ: удалить"),
    (r"(?<=[а-яё])[a-z](?=[а-яё])", "chat-residue", "латинская буква внутри русского слова"),
]

RU_CHECKS: list[tuple[str, str, str]] = [
    (r"\bключев\w+|\bуникальн\w+|\bважнейш\w+|\bколоссальн\w+|\bпереломн\w+|\bфундаментальн\w+|\bневозможно\s+переоценить\b|\bнельзя\s+недооценивать\b|\bстал[аои]?\s+символом\b", "inflation", "причина или следствие вместо оценки"),
    (r"\bневероятн\w+|\bпотрясающ\w+|\bудивительн\w+|\bидеальн\w+|\bнезабываем\w+|\bзавораживающ\w+|\bпоразительн\w+", "inflation", "одна видимая деталь вместо оценки"),
    (r"\bподч[её]ркива(?:ет|ют)\b|\bсвидетельству\w+\s+о\b|\bдемонстрир\w+|\bчто\s+дела(?:ет|ют)\s+(?:его|её|ее|их|это)\b|\b(?:заставля\w+|повод)\s+задуматься\b|\bнапомина\w+\s+(?:нам\s+)?(?:о|об|что)\b", "copula", "отдать глагол человеку или сказать наблюдаемый факт"),
    (r"\bможет\s+(?:стать|повлиять|помочь|привести)\b|\bспособ(?:ен|на|ны)\s+\w+|\bпризван\w*|\bпозволяет\s+достичь\b|\bодн(?:им|ой|ого)\s+из\s+(?:самых|наиболее)\b", "hedge", "сказать прямо там, где источник уверен"),
    (r"\b(?:учёные|ученые)\s+(?:доказали|выяснили|считают)\b|\bэксперты\s+(?:считают|отмечают)\b|\bисследования\s+показывают\b|\bмногие\s+(?:считают|думают)\b", "vague-authority", "назвать источник из брифа или убрать обёртку"),
    (r"осуществл\w+|\bреализаци\w+|\bвнедрени\w+|\bоптимизаци\w+|\bфункционировани\w+|\bобеспечени\w+|\bпроизв(?:одить|одит|одится|ести)\s+\w+(?:ание|ение|ку)\b|\bпринять\s+решение\b|\bоказыва\w+\s+(?:услуг|помощь|влияние)\w*", "kantselyarit", "глагол вместо отглагольного существительного"),
    (r"\bв\s+рамках\b|\bв\s+целях\b|\bс\s+целью\b|\bв\s+контексте\b|\bпосредством\b|\bв\s+соответствии\s+с\b|\bв\s+связи\s+с\b|\bв\s+качестве\b|\bв\s+настоящее\s+время\b|\bна\s+сегодняшний\s+день\b|\bв\s+наши\s+дни\b|\bимеет\s+место\b", "kantselyarit", "проще: для, из-за, как, сейчас; или убрать"),
    (r"\bопредел[её]нн\w+|\bсоответствующ\w+|\bв\s+той\s+или\s+иной\s+степени\b|\bцелый\s+ряд\b|\bширокий\s+спектр\b", "vague", "назвать, что и сколько"),
    (r"\bкроме\s+того\b|\bболее\s+того\b|\bне\s+менее\s+важн\w+|\bс\s+другой\s+стороны\b|\bтем\s+не\s+менее\b|\bчто\s+касается\b", "signposting", "связка «но» или «поэтому», или ничего"),
    (r"\b(?:очень|максимально|абсолютно|крайне|буквально|действительно|на\s+самом\s+деле|совершенно)\b", "intensifier", "убрать; если строка обмякла, факт слабый"),
    (r"\bв\s+эпоху\b|\bвс[её]\s+чаще\b|\bвы\s+когда-нибудь\s+задумывались\b|\bв\s+этом\s+видео\b", "announcing", "начать с предмета"),
    (r"\bподпиш(?:ись|итесь),?\s+чтобы\s+не\s+пропустить\b", "generic-cta", "CTA про оффер этого ролика или без него"),
    (r"\bкак\s+видите\b|\bкак\s+вы\s+видите\b|\bперед\s+нами\b", "narrating", "сказать то, чего не видно в кадре"),
    (r"\b(?:а|и)\s+потом\b|\bи\s+тогда\b", "connective", "биты связывает «но» или «поэтому»; «а потом» значит, что поворота нет"),
]

RU_OPENERS = [
    (r"^(?:а\s+)?(?:знали\s+ли\s+вы|вы\s+когда-нибудь|задумывались\s+ли\s+вы|представьте(?:\s+себе)?)\b", "начать с предмета, числа или спорного утверждения"),
    (r"^(?:в\s+этом\s+видео|сегодня\s+(?:я|мы)\s+(?:расскажу|расскажем|разбер[её]м|поговорим)|привет(?:,|\s+всем)|всем\s+привет|давайте)\b", "убрать преамбулу; первые слова несут обещание"),
    (r"^(?:с\s+древних\s+времён|на\s+протяжении\s+(?:веков|истории)|испокон\s+веков|с\s+давних\s+пор)\b", "начать с одного конкретного момента"),
]

RU_ENDINGS = [
    (r"^(?:так\s+что\s+)?(?:помните|запомните|в\s+следующий\s+раз|в\s+конце\s+концов|вот\s+почему|главное\s*[—:-]|иногда\s+(?:самое|нужно)|и\s+в\s+этом\s+(?:вся\s+)?суть)",
     "закончить картинкой, отсылкой к хуку или вопросом для комментариев"),
]

RU_TRIAD = r"\b[\w-]+(?: [\w-]+)?, [\w-]+(?: [\w-]+)?,? и [\w-]{2,}"
RU_ABBR = r"(?:\bт\.\s?е\.|\bт\.\s?к\.|\bт\.\s?д\.|\bт\.\s?п\.|\bи\s+др\.|\bмлн\b|\bмлрд\b|\bтыс\.|\bруб\.|\bгг?\.|\bвв?\.|\bсм\.|\bок\.|\bнапр\.)"

# Stress homographs and ё-words. A word carrying U+0301 is already marked and passes.
RU_STRESS = {
    "замок", "замки", "мука", "муки", "муку", "атлас", "атласа", "орган", "органы", "хлопок", "стрелки",
    "белки", "полки", "духи", "вина", "сорок", "кружки", "ирис", "плачу", "писать", "уже", "стоит",
    "вести", "парить", "воды", "руки", "ноги", "дорога", "мою", "пропасть", "косу", "гвоздики", "запах",
    "угольный", "трусы", "жаркое", "дорогой", "засыпал", "острота", "броня",
}
RU_YO = {
    "еще", "ее", "нее", "все", "идет", "берет", "ведет", "несет", "узнаем", "осел", "лен", "мел", "небо",
    "слезы", "передохнем", "совершенный", "пошел", "нашел", "пришел", "ушел", "шел", "черт", "елка",
    "темный", "зеленый", "желтый", "легкий", "мертвый", "теплый", "твое", "мое", "свое", "живет",
    "ждет", "дает", "зовет", "поет", "орел", "лед", "мед",
}

DEFAULT_WPS = {"en": 3.0, "ru": 2.3}
HOOK_MAX_WORDS = 8
SENTENCE_MAX = {"en": 16, "ru": 13}
ONSCREEN_MAX_WORDS = 7
ACUTE = "́"

WORD = re.compile(r"[\w'’́]+(?:-[\w'’́]+)*", re.U)


def words(text: str) -> list[str]:
    return WORD.findall(text or "")


def sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?…][\"»”’)])\s+|(?<=[.!?…])\s+", (text or "").strip())
    return [p for p in parts if words(p)]


# Parsing ---------------------------------------------------------------------------------------

COLS = {
    "in": ("in", "start", "from", "начало"),
    "out": ("out", "end", "to", "конец"),
    "time": ("time", "timecode", "время", "тайм"),
    "vo": ("vo", "voice", "voiceover", "voice-over", "said", "words", "speech", "озвучка", "голос", "текст озвучки"),
    "text": ("on screen", "on-screen", "onscreen", "text", "caption", "captions", "титр", "титры", "текст на экране"),
    "ref": ("ref", "reference", "original", "референс", "оригинал"),
    "job": ("job", "beat", "role", "задача", "бит"),
}
RANGE = re.compile(r"^\s*\[?\s*(\d+(?::\d+)?(?:[.,]\d+)?)\s*[-–—]\s*(\d+(?::\d+)?(?:[.,]\d+)?)\s*\]?\s*")


def secs(value: str) -> float | None:
    v = (value or "").strip().replace(",", ".")
    m = re.fullmatch(r"(?:(\d+):)?(\d+(?:\.\d+)?)", v)
    if not m:
        return None
    return int(m.group(1) or 0) * 60 + float(m.group(2))


def split_row(line: str) -> list[str]:
    return [c.strip() for c in line.strip().strip("|").split("|")]


def cell(cells: list[str], idx: dict[str, int], key: str) -> str:
    return cells[idx[key]] if key in idx and idx[key] < len(cells) else ""


def parse(text: str) -> tuple[list[dict], str | None]:
    """Rows of {line, start, end, vo, text, ref, job} from a markdown table or plain lines."""
    lang = None
    m = re.search(r"^\s*lang(?:uage)?\s*:\s*([a-z]{2})\b", text, re.M | re.I)
    if m:
        lang = m.group(1).lower()
    lines = text.splitlines()
    rows: list[dict] = []
    for i in range(len(lines) - 1):
        if not (lines[i].lstrip().startswith("|") and re.match(r"^\s*\|?\s*:?-{2,}", lines[i + 1])):
            continue
        head = [h.lower() for h in split_row(lines[i])]
        idx: dict[str, int] = {}
        for key, names in COLS.items():
            for n, h in enumerate(head):
                if h in names or any(h.startswith(x + " ") or h.startswith(x + "(") for x in names):
                    idx.setdefault(key, n)
        if "vo" not in idx and "text" not in idx:
            continue
        j = i + 2
        while j < len(lines) and lines[j].lstrip().startswith("|"):
            got = {k: cell(split_row(lines[j]), idx, k) for k in COLS}
            start, end = secs(got["in"]), secs(got["out"])
            if start is None and got["time"]:
                r = RANGE.match(got["time"])
                if r:
                    start, end = secs(r.group(1)), secs(r.group(2))
            vo = re.sub(r"^\s*(?:vo|voice|on cam)\s*:\s*", "", got["vo"], flags=re.I)
            rows.append(
                {
                    "line": j + 1,
                    "start": start,
                    "end": end,
                    "vo": vo.replace("<br>", " "),
                    "text": got["text"].replace("<br>", " / "),
                    "ref": got["ref"],
                    "job": got["job"],
                }
            )
            j += 1
        return rows, lang
    for n, raw in enumerate(lines, 1):
        s = raw.strip()
        if not s or s.startswith(("#", ">")) or re.match(r"^lang(?:uage)?\s*:", s, re.I):
            continue
        start = end = None
        r = RANGE.match(s)
        if r:
            start, end = secs(r.group(1)), secs(r.group(2))
            s = s[r.end() :].lstrip(" :|-")
        row = {"line": n, "start": start, "end": end, "vo": "", "text": "", "ref": "", "job": ""}
        t = re.match(r"^(?:text|on screen|caption|титр|текст)\s*:\s*(.*)$", s, re.I)
        v = re.match(r"^(?:vo|voice|on cam|голос|озвучка)\s*:\s*(.*)$", s, re.I)
        if t:
            row["text"] = t.group(1)
        else:
            row["vo"] = v.group(1) if v else s
        rows.append(row)
    return rows, lang


def guess_lang(rows: list[dict]) -> str:
    blob = " ".join(r["vo"] + " " + r["text"] for r in rows)
    cyr = len(re.findall(r"[а-яё]", blob, re.I))
    lat = len(re.findall(r"[a-z]", blob, re.I))
    return "ru" if cyr > lat else "en"


# Checks ----------------------------------------------------------------------------------------


def lint(rows: list[dict], lang: str, wps_max: float | None = None) -> dict:
    ru = lang == "ru"
    tells = RU_TELLS if ru else EN_TELLS
    checks = RU_CHECKS if ru else EN_CHECKS
    openers = RU_OPENERS if ru else EN_OPENERS
    endings = RU_ENDINGS if ru else EN_ENDINGS
    triad = RU_TRIAD if ru else EN_TRIAD
    wps_max = wps_max or DEFAULT_WPS["ru" if ru else "en"]
    sent_max = SENTENCE_MAX["ru" if ru else "en"]
    hits: list[dict] = []

    def hit(line, field, kind, family, match, fix):
        hits.append({"line": line, "field": field, "kind": kind, "family": family, "match": match, "fix": fix})

    for r in rows:
        for field in ("vo", "text"):
            t = r[field]
            if not words(t):
                continue
            plain = t.replace(ACUTE, "")
            spans: list[tuple[int, int]] = []
            for pat, family, fix in tells:
                for m in re.finditer(pat, plain, re.I | re.M):
                    if any(m.start() < b and a < m.end() for a, b in spans):
                        continue  # one stretch of words, one tell
                    spans.append(m.span())
                    hit(r["line"], field, "tell", family, m.group(0).strip(), fix)
            for pat, family, fix in checks:
                for m in re.finditer(pat, plain, re.I):
                    hit(r["line"], field, "check", family, m.group(0), fix)
            for m in re.finditer(triad, plain, re.I):
                hit(r["line"], field, "check", "triad", m.group(0),
                    "дважды или четыре раза; тройка по привычке звучит как нейросеть" if ru
                    else "two real items beat three padded ones; keep three only when the facts come in three")
        _on_screen(r, ru, hit)
        _voice(r, ru, sent_max, wps_max, hit)

    vo_rows = [r for r in rows if words(r["vo"])]
    all_vo = [(r["line"], s) for r in vo_rows for s in sentences(r["vo"].replace(ACUTE, ""))]
    if all_vo:
        line, first = all_vo[0]
        seen = [h["match"].lower() for h in hits if h["line"] == line and h["kind"] == "tell"]
        for pat, fix in openers:
            m = re.search(pat, first, re.I)
            if m and not any(s.startswith(m.group(0).lower()) for s in seen):
                hit(line, "vo", "tell", "announcing", m.group(0), fix)
        n = len(words(first))
        if n > HOOK_MAX_WORDS:
            hit(line, "vo", "check", "hook", f"{n} words: {first[:60]}",
                f"hook sentences stay at {HOOK_MAX_WORDS} words or fewer; the subject by word three")
        for line, s in all_vo[-2:]:
            for pat, fix in endings:
                m = re.search(pat, s, re.I)
                if m:
                    hit(line, "vo", "tell", "moral", m.group(0), fix)
    _rhythm(all_vo, ru, hit)
    _skeleton(rows, ru, hit)

    # Concentration: a second check of one family is a tell.
    fam: dict[str, int] = {}
    for h in hits:
        if h["kind"] == "check" and h["family"] not in ("tts", "stress", "ear", "on-screen", "pace"):
            fam[h["family"]] = fam.get(h["family"], 0) + 1
    for family, n in sorted(fam.items()):
        if n >= 2:
            hit(None, "vo", "tell", family, f"{n} hits in one script", "keep at most one, where it is the point")
    dashes = sum(len(re.findall(r"—|–", r["vo"])) for r in vo_rows)
    timed = [r for r in rows if r["start"] is not None and r["end"] is not None]
    duration = round(max(r["end"] for r in timed) - min(r["start"] for r in timed), 2) if timed else None
    if dashes > max(2, (duration or 30) / 15 * 2):
        hit(None, "vo", "check", "punctuation", f"{dashes} dashes",
            "тире — короткая и ненадёжная пауза; одно-два на 15 с" if ru
            else "a dash is an unreliable pause for the voice; one or two per 15 s")

    total_words = sum(len(words(r["vo"])) for r in rows)
    return {
        "lang": lang,
        "rows": len(rows),
        "words": total_words,
        "duration": duration,
        "wps": round(total_words / duration, 2) if duration else None,
        "wps_max": wps_max,
        "est_seconds": round(total_words / wps_max, 1),
        "tells": sum(1 for h in hits if h["kind"] == "tell"),
        "checks": sum(1 for h in hits if h["kind"] == "check"),
        "hits": hits,
    }


def _on_screen(r: dict, ru: bool, hit) -> None:
    t = r["text"]
    if not words(t):
        return
    n = len(words(t))
    if n > ONSCREEN_MAX_WORDS:
        hit(r["line"], "text", "check", "on-screen", f"{n} words",
            f"chunks of 2-5 words timed to the voice (max {ONSCREEN_MAX_WORDS})")
    if ACUTE in t or re.search(r"\[[a-z ]+\]", t):
        hit(r["line"], "text", "tell", "on-screen", "stress mark or audio tag",
            "the card is clean text; marks and tags belong to the VO column")
    for m in re.finditer(r"—|–", t):
        hit(r["line"], "text", "tell" if not ru else "check", "punctuation", m.group(0),
            "a line break or a colon on screen" if not ru else "глагол, запятая или двоеточие вместо тире")
    if ru:
        for m in re.finditer(r"[а-яё»)]\s+—\s+это\s", t, re.I):
            hit(r["line"], "text", "tell", "punctuation", m.group(0).strip(), "«X — это Y»: перестроить с глаголом")
    caps = [w for w in words(t) if len(w) > 3]
    if len(caps) >= 4 and sum(w[0].isupper() for w in caps) / len(caps) > 0.6 and not t.isupper():
        hit(r["line"], "text", "check", "on-screen", t[:40], "sentence case unless the account's style says otherwise")
    if re.match(r"^\s*[\U0001F300-\U0001FAFF☀-➿]", t):
        hit(r["line"], "text", "check", "on-screen", t[:2], "emoji only where the account's voice uses them")


def _voice(r: dict, ru: bool, sent_max: int, wps_max: float, hit) -> None:
    vo = r["vo"]
    if not words(vo):
        return
    line = r["line"]
    for s in sentences(vo):
        n = len(words(s))
        if n > sent_max:
            hit(line, "vo", "check", "ear", f"{n} words: {s[:60]}", f"split it; spoken sentences stay under ~{sent_max} words")
    for m in re.finditer(r"\d+(?:[.,:]\d+)*|[%$€₽£№°&#@/+=]", vo):
        hit(line, "vo", "check", "tts", m.group(0),
            "числа и символы словами, в нужном падеже" if ru else "numbers and symbols as words, the way they are said")
    for m in re.finditer(r"https?://\S+|www\.\S+|[()\[\];]", vo):
        if re.fullmatch(r"\[[a-z ]+\]", m.group(0)):
            continue
        hit(line, "vo", "check", "tts", m.group(0),
            "в речи нет скобок и ссылок: отдельная фраза" if ru else "speech has no brackets or links: make it its own sentence")
    if ru:
        for m in re.finditer(RU_ABBR, vo, re.I):
            hit(line, "vo", "check", "tts", m.group(0), "сокращение словами полностью")
        for m in re.finditer(r"\b[A-Za-z][A-Za-z.'-]+\b", vo):
            if not re.fullmatch(r"[IVXLC]+", m.group(0)):
                hit(line, "vo", "check", "tts", m.group(0), "латиницу кириллицей, как произносится: «айфон», «ютуб»")
        for m in re.finditer(r"\b[IVXLC]{1,6}\b|\b[А-ЯЁ]{2,}\b", vo):
            hit(line, "vo", "check", "tts", m.group(0), "римские цифры и аббревиатуры словами, как произносятся")
        for w in words(vo):
            if ACUTE in w:
                continue
            lw = w.lower()
            if lw in RU_STRESS:
                hit(line, "vo", "check", "stress", w, "омограф: ударение знаком U+0301 или другое слово")
            elif lw in RU_YO:
                hit(line, "vo", "check", "stress", w, "ё, если там ё")
    else:
        for m in re.finditer(EN_ABBR, vo):
            hit(line, "vo", "check", "tts", m.group(0), "spell the abbreviation out")
        for m in re.finditer(r"\b[A-Z]{4,}\b", vo):
            hit(line, "vo", "check", "tts", m.group(0), "caps are shouted emphasis on v3/v4; plain case unless meant")
    if r["start"] is not None and r["end"] is not None and r["end"] > r["start"]:
        dur = r["end"] - r["start"]
        n = len(words(vo))
        rate = n / dur
        if rate > wps_max * 1.1:
            hit(line, "vo", "tell", "pace", f"{n} words in {dur:.2f} s = {rate:.2f} w/s",
                f"cut to about {int(dur * wps_max)} words ({wps_max:.1f} w/s)")
    same_lang = bool(re.search(r"[а-яё]", r["ref"], re.I)) == ru
    if r["ref"] and same_lang:  # across languages the In–Out pace check above is the budget
        n, m_ = len(words(vo)), len(words(r["ref"]))
        if m_ and n > m_ * 1.15 + 1:
            hit(line, "vo", "tell", "budget", f"{n} words vs reference {m_}", "keep the reference line's length; cut, do not stretch the shot")


def _rhythm(all_vo: list[tuple[int, str]], ru: bool, hit) -> None:
    lens = [len(words(s)) for _, s in all_vo]
    # staccato: three or more sentences of 1-3 words in a row
    i = 0
    while i < len(all_vo):
        j = i
        while j < len(all_vo) and lens[j] <= 3 and not all_vo[j][1].endswith("?"):
            j += 1
        if j - i >= 3:
            hit(all_vo[i][0], "vo", "tell", "staccato", " ".join(s for _, s in all_vo[i:j])[:60],
                "одна фраза с конкретным фактом; один обрывок на удар" if ru
                else "merge into one sentence that carries a specific fact; one fragment for the hit")
            i = j
        else:
            i += 1
    # question answered in the next breath
    qa = [(all_vo[k][0], all_vo[k][1] + " " + all_vo[k + 1][1]) for k in range(len(all_vo) - 1)
          if all_vo[k][1].endswith("?") and len(words(all_vo[k][1])) <= 6 and lens[k + 1] <= 4]
    for line, s in qa:
        hit(line, "vo", "check", "qa", s[:60], "state it; keep one real question, the viewer's own")
    # same first word three sentences running
    firsts = [words(s)[0].lower() if words(s) else "" for _, s in all_vo]
    for k in range(len(firsts) - 2):
        if firsts[k] and firsts[k] == firsts[k + 1] == firsts[k + 2]:
            hit(all_vo[k][0], "vo", "check", "rhythm", f"3 sentences open with «{firsts[k]}»", "vary the openers")
    if ru:
        n_i = sum(1 for _, s in all_vo if re.match(r"^И\s", s))
        if n_i > max(1, len(all_vo) // 6):
            hit(None, "vo", "check", "rhythm", f"{n_i} sentences open with «И»", "одно «И» в начале на 15 секунд")
    if len(lens) >= 5:
        mean = statistics.mean(lens)
        cv = statistics.pstdev(lens) / mean if mean else 0
        if cv < 0.3:
            hit(None, "vo", "check", "rhythm", f"sentence length CV {cv:.2f}",
                "a long sentence that carries a chain of events, then a short one that lands a number")


def _skeleton(rows: list[dict], ru: bool, hit) -> None:
    # Words after the payoff: the video ends on it; a CTA lives on screen.
    jobs = [r["job"].strip().lower() for r in rows]
    if "payoff" in jobs:
        last = len(jobs) - 1 - jobs[::-1].index("payoff")
        for r in rows[last + 1 :]:
            if words(r["vo"]) and r["job"].strip().lower() != "loop":
                hit(r["line"], "vo", "tell", "tail", r["vo"][:50],
                    "после развязки голос молчит; CTA — текстом на экране" if ru
                    else "nothing spoken after the payoff; a CTA goes on screen or in the caption")
    # A remake keeps the reference's skeleton, never its sentences.
    for r in rows:
        if not (r["ref"] and r["vo"]):
            continue
        ref = [w.lower() for w in words(r["ref"])]
        ours = [w.lower() for w in words(r["vo"])]
        grams = {tuple(ref[i : i + 5]) for i in range(len(ref) - 4)}
        for i in range(len(ours) - 4):
            if tuple(ours[i : i + 5]) in grams:
                hit(r["line"], "vo", "tell", "copied", " ".join(ours[i : i + 5]),
                    "новые слова на том же скелете" if ru else "new words on the same skeleton")
                break


def human(r: dict, path: str) -> str:
    head = f"{path}: {r['lang']}, {r['rows']} rows, {r['words']} spoken words"
    if r["duration"]:
        head += f" in {r['duration']} s = {r['wps']} w/s (budget {r['wps_max']})"
    else:
        head += f", about {r['est_seconds']} s at {r['wps_max']} w/s"
    out = [head, f"{r['tells']} tells, {r['checks']} checks"]
    for h in sorted(r["hits"], key=lambda h: (h["line"] is None, h["line"] or 0, h["kind"] != "tell")):
        where = f"line {h['line']}" if h["line"] else "script"
        out.append(f"  {where:>9} {h['kind']:5} {h['family']:<16} «{h['match']}» → {h['fix']}")
    return "\n".join(out)


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("file", help="script file (markdown table or plain lines); - for stdin")
    p.add_argument("--lang", choices=["en", "ru"], help="script language (default: the file's lang: line, else guessed)")
    p.add_argument("--wps", type=float, help="spoken words per second budget; pass the reference's measured pace (default en 3.0, ru 2.3)")
    p.add_argument("--json", action="store_true", help="print one JSON object")
    args = p.parse_args(argv)
    try:
        if args.file == "-":
            text = sys.stdin.read()
        else:
            path = Path(args.file).expanduser()
            if not path.is_file():
                raise ToolError("E_NOT_FOUND", f"no such file: {path}")
            text = path.read_text(encoding="utf-8")
        rows, lang = parse(text)
        if not rows:
            raise ToolError("E_EMPTY", "no script rows found", "a markdown table with a VO column, or plain lines")
        result = lint(rows, args.lang or lang or guess_lang(rows), args.wps)
    except ToolError as e:
        if args.json:
            print(json.dumps({"ok": False, "error": {"code": e.code, "message": e.message, "hint": e.hint}}))
        else:
            print(f"error: {e.message}" + (f"\nhint: {e.hint}" if e.hint else ""), file=sys.stderr)
        return 1
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if args.json:
        print(json.dumps({"ok": True, "file": args.file, **result}, ensure_ascii=False))
    else:
        print(human(result, args.file))
    return 0


if __name__ == "__main__":
    sys.exit(main())
