"""tools/script_lint.py: parsing a script and the tells, pace and voiceover checks it reports."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

TOOL = Path(__file__).resolve().parents[1] / "tools" / "script_lint.py"


@pytest.fixture(scope="module")
def sl():
    spec = importlib.util.spec_from_file_location("script_lint", TOOL)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


TABLE = """\
# Script

| # | In | Out | Job | Ref | VO | On screen |
|---|---|---|---|---|---|---|
| 1 | 0:00 | 0:02.5 | hook | This text is a trap. | Did you know this text isn't a mistake — it's a script? | NO? |
| 2 | 2.5 | 6 | setup | He lost it all. | Dennis lost $12,000, a testament to how pivotal one link is. | |
| 3 | 6 | 9 | turn | | It came at night. | Step one is the accident and it is a very long card here |
| 4 | 9 | 12 | payoff | | Remember, the danger was the trust, the habit, and the link. | |
"""


def families(result, kind=None):
    return {h["family"] for h in result["hits"] if kind is None or h["kind"] == kind}


def test_table_rows_and_timing(sl):
    rows, lang = sl.parse(TABLE)
    assert lang is None
    assert [r["start"] for r in rows] == [0.0, 2.5, 6.0, 9.0]
    assert rows[0]["end"] == 2.5 and rows[0]["ref"] == "This text is a trap."
    assert sl.guess_lang(rows) == "en"


def test_english_tells(sl):
    rows, _ = sl.parse(TABLE)
    r = sl.lint(rows, "en")
    tells = families(r, "tell")
    assert {"announcing", "contrast", "vocabulary", "budget", "pace", "moral"} <= tells
    assert {"contrast", "triad", "tts", "on-screen"} <= families(r)
    assert r["duration"] == 12.0 and r["words"] > 0
    clean = [h for h in r["hits"] if h["line"] == 7 and h["field"] == "vo"]  # "It came at night."
    assert clean == []


def test_plain_russian_lines(sl):
    text = (
        "lang: ru\n"
        "0:00-0:02 Давайте разберёмся, почему это не просто картина, а эпоха.\n"
        "0:02-0:05 В 1503 году портрет является ключевым.\n"
        "TEXT: Леонардо, 1503\n"
        "0:05-0:08 Это не про краски. Это про замок и еще про свет.\n"
        "0:08-0:10 Помните: важное рядом.\n"
    )
    rows, lang = sl.parse(text)
    assert lang == "ru" and len(rows) == 5
    assert rows[2]["text"] == "Леонардо, 1503" and rows[2]["vo"] == ""
    r = sl.lint(rows, lang)
    assert {"announcing", "contrast", "kantselyarit", "moral", "pace"} <= families(r, "tell")
    assert "inflation" in families(r, "check")
    stress = {h["match"] for h in r["hits"] if h["family"] == "stress"}
    assert {"замок", "еще"} <= stress
    assert any(h["family"] == "tts" and h["match"] == "1503" for h in r["hits"])
    assert sum(1 for h in r["hits"] if h["family"] == "contrast") == 2


def test_skeleton_checks(sl):
    text = """\
| In | Out | Job | Ref | VO | On screen |
|---|---|---|---|---|---|
| 0 | 2 | hook | There is a skull in this painting. | There is a skull in this painting, look. | Замо́к |
| 2 | 5 | payoff | You only see it from the side. | It shows from the side, at the stairs. | |
| 5 | 7 | cta | | Follow the account for part two. | |
"""
    rows, _ = sl.parse(text)
    r = sl.lint(rows, "en")
    assert any(h["family"] == "copied" and h["line"] == 3 for h in r["hits"])
    assert any(h["family"] == "tail" and h["line"] == 5 for h in r["hits"])
    assert any(h["family"] == "on-screen" and h["kind"] == "tell" for h in r["hits"])


def test_marked_stress_passes(sl):
    rows, _ = sl.parse("lang: ru\nЗамо́к открыли ключом.\n")
    assert not [h for h in sl.lint(rows, "ru")["hits"] if h["family"] == "stress"]


def test_clean_script_has_no_tells(sl):
    text = "lang: en\n0:00-0:03 The ship sank in nine minutes.\n0:03-0:06 Four hundred people stayed below deck.\n"
    rows, lang = sl.parse(text)
    r = sl.lint(rows, lang)
    assert r["tells"] == 0, r["hits"]
    assert r["words"] == 12 and r["wps"] == 2.0


def test_cli_json(sl, tmp_path, capsys):
    f = tmp_path / "script.md"
    f.write_text(TABLE, encoding="utf-8")
    assert sl.main([str(f), "--json"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True and out["lang"] == "en" and out["tells"] >= 5
    assert sl.main([str(tmp_path / "missing.md"), "--json"]) == 1
    assert json.loads(capsys.readouterr().out)["error"]["code"] == "E_NOT_FOUND"
