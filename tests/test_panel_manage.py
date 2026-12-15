"""Reversible account and episode edits via the panel's authenticated management endpoint."""

import pytest
from test_panel_support import start_panel

from ralphy import files, model


@pytest.fixture
def panel(ralphy_env):
    yield from start_panel(ralphy_env)


def _manage(panel, kind, action, **fields):
    reply = panel.post("/api/manage", {"kind": kind, "action": action, **fields})
    assert reply.status == 200 and reply.json["ok"], reply.text
    return reply.json


def _account(panel, slug):
    return next(row for row in panel.get("/api/accounts").json["accounts"] if row["slug"] == slug)


def _video(panel, identifier):
    return next(row for row in panel.get("/api/content").json["content"] if row["id"] == identifier)


def _series(panel, identifier):
    return next(row for row in panel.get("/api/series").json["series"] if row["id"] == identifier)


def test_account_create_edit_archive_restore_keeps_slug_and_body(panel):
    created = _manage(panel, "account", "create", name="New Client", niche="Culture", schedule="Fridays")
    slug = created["account"]
    assert slug == "new-client"
    initial = _account(panel, slug)
    assert initial["niche"] == "Culture" and initial["schedule"] == "Fridays"
    account_path = panel.home / slug / model.ACCOUNT_FILE
    files.update_frontmatter(account_path, {"platforms": [{"platform": "tiktok", "handle": "@example"}]})
    before, body = files.read_frontmatter(account_path)
    edited = _manage(panel, "account", "edit", account=slug, name="Client Studio", niche="")
    assert edited["account"] == slug
    assert files.read_frontmatter(account_path) == ({**before, "name": "Client Studio", "niche": None}, body)
    _manage(panel, "account", "archive", account=slug)
    assert _account(panel, slug)["archived"] is True
    _manage(panel, "account", "restore", account=slug)
    restored = _account(panel, slug)
    assert not restored.get("archived") and restored["name"] == "Client Studio"
    assert restored["path"] == initial["path"] and restored["platforms"] == before["platforms"]


def test_create_video_uses_series_id_and_archived_videos_leave_membership_until_restored(panel):
    project = panel.post("/api/series", {"action": "create", "account": "ui-effects", "name": "Studio",
                                         "videos": [panel.content.folder]}).json["project"]
    pid = project["id"]
    created = _manage(panel, "video", "create", account="ui-effects", title="New episode", series=pid)
    item = model.resolve_content(created["id"], panel.home)
    assert item.folder == "002-new-episode" and item.notes()[0]["series"] == pid
    assert (item.path / "index.html").is_file() and item.media_dir.is_dir()
    assert set(_series(panel, pid)["videos"]) == {item.folder, panel.content.folder}
    for member in (panel.content, item):
        target = {"account": member.account, "folder": member.folder}
        _manage(panel, "video", "archive", **target)
        assert _video(panel, member.id)["archived"] is True
        assert member.folder not in _series(panel, pid)["videos"]
        _manage(panel, "video", "restore", **target)
        assert not _video(panel, member.id).get("archived")
        assert set(_series(panel, pid)["videos"]) == {item.folder, panel.content.folder}
    assert item.notes()[0]["series"] == pid


def test_video_and_account_changes_preserve_media_snapshots_posts_and_notes(panel):
    item = panel.content
    target = {"account": item.account, "folder": item.folder}
    originals = [panel.render, panel.posts_path, item.media_dir / "clip.txt", item.path / "index.html",
                 item.versions_dir / "v1" / "index.html", item.versions_dir / "v2" / "index.html"]
    saved = {path: path.read_bytes() for path in originals}
    before, body = item.notes()
    edited = _manage(panel, "video", "edit", title="Final cut", **target)
    assert edited["id"] == item.id and _video(panel, item.id)["title"] == "Final cut"
    assert item.notes() == ({**before, "title": "Final cut"}, body)
    _manage(panel, "account", "edit", account=item.account, name="Renamed account")
    for action in ("archive", "restore"):
        _manage(panel, "video", action, **target)
        _manage(panel, "account", action, account=item.account)
        assert {path: path.read_bytes() for path in originals} == saved
    assert item.notes()[0]["refs"] == before["refs"] and item.notes()[1] == body
    assert _video(panel, item.id)["account_name"] == "Renamed account"


def test_series_must_exist_in_target_account_before_creating_a_video(panel):
    project = panel.post("/api/series", {"action": "create", "account": "ui-effects", "name": "Show"}).json["project"]
    payload = {"action": "create", "kind": "video", "account": "brand-worlds", "title": "Draft"}
    for identifier in ("missing", project["id"]):
        assert panel.post("/api/manage", {**payload, "series": identifier}).status == 404
    assert not model.list_content("brand-worlds", home=panel.home)
    inbox_id = _manage(panel, "video", "create", account="inbox", title="Unassigned")["id"]
    assert model.resolve_content(inbox_id, panel.home).account == "inbox"


def test_manage_rejects_bad_requests_and_keeps_source_files(panel):
    target = {"kind": "video", "action": "archive", "account": "ui-effects", "folder": panel.content.folder}
    before = panel.content.notes_path.read_bytes()
    assert panel.get("/api/manage").status == 404
    assert panel.post("/api/manage", target, token=False).status == 403
    assert panel.post("/api/manage", target, headers={"Origin": "null"}).status == 403
    for bad in ({"account": "../ui-effects"}, {"account": r"..\ui-effects"}, {"folder": "../001-type-charge"},
                {"folder": r"001-type-charge\..\001-type-charge"}, {"action": "delete"},
                {"action": "edit", "title": "  "}, {"action": "edit", "title": "a\nb"},
                {"kind": "account", "account": "inbox"}, {"kind": "account", "action": "edit", "name": 1}):
        assert panel.post("/api/manage", {**target, **bad}).status == 400
    assert panel.post("/api/manage", {**target, "folder": "999-missing"}).status == 404
    assert panel.post("/api/manage", {**target, "account": "unknown"}).status == 404
    assert panel.content.notes_path.read_bytes() == before


def test_duplicate_and_reserved_account_names_are_client_errors(panel):
    payload = {"kind": "account", "action": "create"}
    assert panel.post("/api/manage", {**payload, "name": "UI Effects"}).status == 409
    assert panel.post("/api/manage", {**payload, "name": "Inbox"}).status == 400
    assert not (panel.home / model.INBOX / model.ACCOUNT_FILE).exists()
