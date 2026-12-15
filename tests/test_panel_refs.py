"""The References page's API: every pulled ref with its review, and the owner's picks and comments on disk."""

from __future__ import annotations

import json
import sys

import pytest
from test_panel_support import pattern_bytes, start_panel

from ralphy import model
from ralphy.commands.account import account_detail
from ralphy.errors import RalphyError
from ralphy.panel import refs


@pytest.fixture
def panel(ralphy_env):
    yield from start_panel(ralphy_env)


def _liked_ref(home, slug="artist-abc123", rank=3):
    folder = model.get_account("ui-effects", home).path / "refs" / slug
    folder.mkdir(parents=True)
    (folder / "source.mp4").write_bytes(pattern_bytes(2, 4096))
    (folder / "source.json").write_text(json.dumps({
        "url": "https://www.instagram.com/reel/abc123/", "webpage_url": "https://www.instagram.com/reel/abc123/",
        "platform": "instagram", "author": "Artist", "author_id": "artist", "description": "made with ASCII",
        "likes": 1200, "comments": 40, "duration": 12.5, "published_at": "2026-12-01T10:00:00Z",
        "liked": {"rank": rank}}), encoding="utf-8")
    return folder


def test_refs_list_every_ref_with_its_numbers_and_an_empty_review(panel):
    _liked_ref(panel.home)
    body = panel.get("/api/refs").json
    assert body["ok"] is True and body["statuses"] == ["pick", "skip"]
    by_id = {r["id"]: r for r in body["refs"]}
    assert set(by_id) == {"ui-effects/artist-abc123", "ui-effects/ref-one"}
    liked = by_id["ui-effects/artist-abc123"]
    assert body["refs"][0]["id"] == liked["id"]  # liked refs lead, in like order
    assert liked["video"] == "/files/ui-effects/refs/artist-abc123/source.mp4"
    assert liked["poster"].startswith("/poster/ui-effects/refs/artist-abc123/source.mp4")
    assert (liked["handle"], liked["author"], liked["likes"], liked["liked_rank"]) == ("artist", "Artist", 1200, 3)
    assert liked["author_url"] == "https://www.instagram.com/artist/" and liked["caption"] == "made with ASCII"
    assert liked["review"] == {"status": None, "rubric": None, "tags": [], "comments": [], "updated_at": None}
    assert by_id["ui-effects/ref-one"]["video"] is None  # metadata only: listed, nothing to play
    assert panel.get(liked["video"]).body == pattern_bytes(2, 4096)


def test_review_writes_picks_rubrics_and_comments_to_the_account_file(panel):
    _liked_ref(panel.home)
    url = "/api/refs/ui-effects/artist-abc123/review"
    assert panel.post(url, {"status": "pick", "rubric": "Specimen"}).json["ref"]["review"]["status"] == "pick"
    reply = panel.post(url, {"comment": "  the lotus opening, but as a ring  "})
    review = reply.json["ref"]["review"]
    assert review["rubric"] == "Specimen"
    assert [c["text"] for c in review["comments"]] == ["the lotus opening, but as a ring"]
    panel.post(url, {"comment": "second thought"})
    panel.post(url, {"delete_comment": 0})
    stored = json.loads((model.get_account("ui-effects", panel.home).path / "refs" / "review.json").read_text("utf-8"))
    entry = stored["refs"]["artist-abc123"]
    assert stored["version"] == 1 and entry["status"] == "pick" and entry["rubric"] == "Specimen"
    assert [c["text"] for c in entry["comments"]] == ["second thought"] and entry["comments"][0]["at"].endswith("Z")
    listed = {r["id"]: r for r in panel.get("/api/refs").json["refs"]}["ui-effects/artist-abc123"]
    assert listed["review"]["status"] == "pick" and len(listed["review"]["comments"]) == 1

    panel.post(url, {"status": None, "rubric": None, "delete_comment": 0})  # nothing left: the entry drops out
    stored = json.loads((model.get_account("ui-effects", panel.home).path / "refs" / "review.json").read_text("utf-8"))
    assert stored["refs"] == {}


def test_review_refuses_bad_input_and_writes_without_the_token(panel):
    _liked_ref(panel.home)
    url = "/api/refs/ui-effects/artist-abc123/review"
    assert panel.post(url, {"status": "maybe"}).status == 400
    assert panel.post(url, {"comment": "   "}).status == 400
    assert panel.post(url, {"delete_comment": 5}).status == 400
    assert panel.post(url, {"colour": "red"}).status == 400
    assert panel.post("/api/refs/ui-effects/no-such-ref/review", {"status": "pick"}).status == 404
    assert panel.post("/api/refs/ui-effects/..%2Fvideos/review", {"status": "pick"}).status == 404
    assert panel.post(url, {"status": "pick"}, token=False).status == 403
    assert not (model.get_account("ui-effects", panel.home).path / "refs" / "review.json").exists()


def test_the_handle_comes_from_the_title_when_the_id_is_numeric():
    meta = {"author": "Ascii & Pixels Video Games", "author_id": "49112347722", "title": "Video by ascii_and_pixels"}
    assert refs.handle_of(meta) == "ascii_and_pixels"
    assert refs.handle_of({"author_id": "49112347722", "author_url": "https://www.tiktok.com/@someone"}) == "someone"
    assert refs.handle_of({"author_id": "49112347722"}) is None


def test_delete_erases_the_ref_and_its_review_and_remembers_the_source_url(panel):
    folder = _liked_ref(panel.home)
    account = model.get_account("ui-effects", panel.home)
    review_file = account.path / "refs" / "review.json"
    panel.post("/api/refs/ui-effects/artist-abc123/review", {"status": "skip", "comment": "not for this account"})

    reply = panel.post("/api/refs/ui-effects/artist-abc123/delete")
    assert reply.status == 200 and reply.json["id"] == "ui-effects/artist-abc123"
    assert not folder.exists()
    assert [p.name for p in (account.path / "refs").iterdir() if p.is_dir()] == ["ref-one"]  # nothing left behind
    stored = json.loads(review_file.read_text("utf-8"))
    assert stored["refs"] == {} and stored["deleted"] == {"artist-abc123": "https://www.instagram.com/reel/abc123/"}
    assert [r["id"] for r in panel.get("/api/refs").json["refs"]] == ["ui-effects/ref-one"]
    assert account_detail(account)["counts"]["refs"] == 1
    assert panel.post("/api/refs/ui-effects/artist-abc123/delete").status == 404  # already gone


def test_delete_refuses_without_the_token_and_outside_the_refs(panel):
    folder = _liked_ref(panel.home)
    assert panel.post("/api/refs/ui-effects/artist-abc123/delete", token=False).status == 403
    assert panel.post("/api/refs/ui-effects/no-such-ref/delete").status == 404
    assert panel.post("/api/refs/ui-effects/..%2Fvideos/delete").status == 404
    assert panel.post("/api/refs/inbox/artist-abc123/delete").status == 404
    assert folder.is_dir()


def test_a_delete_that_could_not_finish_is_swept_by_the_next(ralphy_env):
    home = ralphy_env["home"]
    model.create_account("UI Effects", home=home)
    refs_dir = model.get_account("ui-effects", home).path / "refs"
    leftover = refs_dir / ".deleting-old-ref-a1b2c3"
    leftover.mkdir(parents=True)
    (leftover / "source.mp4").write_bytes(b"left behind")
    _liked_ref(home)
    assert refs.list_refs(home)["refs"][0]["id"] == "ui-effects/artist-abc123"  # the leftover is not listed
    refs.delete(home, "ui-effects", "artist-abc123")
    assert [p.name for p in refs_dir.iterdir() if p.is_dir()] == []


@pytest.mark.skipif(sys.platform != "win32", reason="only Windows keeps an open file's folder from moving")
def test_a_ref_with_an_open_file_stays_whole(ralphy_env, monkeypatch):
    home = ralphy_env["home"]
    model.create_account("UI Effects", home=home)
    folder = _liked_ref(home)
    monkeypatch.setattr(refs.time, "sleep", lambda _s: None)
    with open(folder / "source.mp4", "rb"), pytest.raises(RalphyError) as caught:
        refs.delete(home, "ui-effects", "artist-abc123")
    assert caught.value.code == "E_BUSY"
    assert (folder / "source.mp4").is_file() and (folder / "source.json").is_file()


def test_tags_set_by_an_agent_survive_the_owners_changes(ralphy_env):
    home = ralphy_env["home"]
    model.create_account("UI Effects", home=home)
    _liked_ref(home)
    refs.update(home, "ui-effects", "artist-abc123", {"tags": ["ascii", "gothic"]})
    refs.update(home, "ui-effects", "artist-abc123", {"status": "skip"})
    entry = refs.list_refs(home)["refs"][0]["review"]
    assert entry["tags"] == ["ascii", "gothic"] and entry["status"] == "skip"
