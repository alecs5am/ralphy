"""Series and formats share ordered references across sessions and leave the underlying files alone."""

import json
from concurrent.futures import ThreadPoolExecutor

import pytest

from ralphy import model
from ralphy.errors import RalphyError
from ralphy.panel import projects


def test_move_episode_preserves_pinned_files_and_custom_cover(home):
    video = model.create_content("studio", "Episode", home=home)[0]
    (home / "look.png").touch()
    src = projects.change(home, {"action": "create", "account": "studio", "name": "First", "videos": [video.folder],
                                 "items": [{"path": "scene.blend", "cover": "look.png"}]})
    dst = projects.change(home, {"action": "create", "account": "studio", "name": "Second"})
    assert projects.change(home, {"action": "move-video", "id": dst["id"],
                                  "folder": video.folder})["videos"] == [video.folder]
    old = next(p for p in projects.list_projects(home) if p["id"] == src["id"])
    assert old["videos"] == [] and old["items"][0]["cover"] == "look.png"
    with pytest.raises(RalphyError):
        projects.change(home, {"action": "label", "id": src["id"], "path": "scene.blend",
                               "label": "Something", "cover": "../hidden.png"})


@pytest.fixture
def home(ralphy_env):
    root = ralphy_env["home"]
    model.create_account("Studio", home=root)
    (root / "work").mkdir(parents=True)
    (root / "work" / "site.html").write_bytes(b"preview")
    (root / "scene.blend").write_bytes(b"model")
    return root


def test_project_lifecycle_and_order(home, monkeypatch):
    monkeypatch.setattr(projects.files, "utc_now", lambda: "2026-01-01T00:00:00Z")
    assert projects.list_projects(home) == []
    assert not (home / "projects.json").exists()
    site = home / "work" / "site.html"
    first = projects.change(home, {"action": "create", "account": "studio", "name": "  A series  ", "items": [
        {"path": f'"{site}"', "label": " Preview "}, {"path": r"work\site.html"}, {"path": "work/"}
    ]})
    assert first["name"] == "A series"
    assert first["items"] == [{"path": "work/site.html", "label": "Preview"}, {"path": "work", "label": ""}]
    second = projects.change(home, {"action": "create", "account": "studio", "name": "Another"})
    assert second["videos"] == second["excluded"] == [] and second["format"] == ""
    assert projects.list_projects(home) == [second, first]

    def update(action, **fields):
        return projects.change(home, {"action": action, "id": first["id"], **fields})

    renamed = update("rename", name="New name")
    assert renamed["name"] == "New name" and projects.list_projects(home) == [renamed, second]
    link = "https://example.test/Art?q=1#Slide"
    added = update("add", items=[{"path": "HTTPS://EXAMPLE.test/Art?q=1#Slide"}, {"path": link},
                                 {"path": "./work/site.html"}, {"path": "scene.blend"}])
    assert [item["path"] for item in added["items"]] == ["work/site.html", "work", link, "scene.blend"]
    moved = update("move", path="work", index=2)
    assert [item["path"] for item in moved["items"]] == ["work/site.html", link, "work", "scene.blend"]
    assert update("label", path=str(site), label="Ready")["items"][0]["label"] == "Ready"
    assert update("label", path=str(site), label="")["items"][0]["label"] == ""
    (home / "scene.blend").rename(home / "new.blend")
    assert projects.list_projects(home)[0]["items"][-1]["path"] == "scene.blend"
    assert len(update("remove", path="scene.blend")["items"]) == 3
    assert update("delete") is None
    assert projects.list_projects(home) == [second]
    assert site.read_bytes() == b"preview" and (home / "new.blend").read_bytes() == b"model"


@pytest.mark.parametrize("bad_path", [
    "../other", "work/../scene.blend", ".secret", "/outside", "work/.cache", ".", "", None, 2,
    "file:///scene.blend", "javascript:alert(1)", "https://", "https://example.test:BAD", "https://u:p@site",
    "https://[bad", "https://bad host", r"https://example.test\@host", "http://example.test\n", "missing.pptx",
    "projects.json", "projects.json.lock", "work/site.html:hidden",
])
def test_invalid_item_rejects_the_whole_batch(home, bad_path):
    project = projects.change(home, {"action": "create", "account": "studio", "name": "Draft"})
    with pytest.raises(RalphyError):
        projects.change(home, {"action": "add", "id": project["id"],
                               "items": [{"path": "work"}, {"path": bad_path}]})
    assert projects.list_projects(home) == [project]


def test_bad_changes_do_not_write(home):
    p = projects.change(home, {"action": "create", "account": "studio", "name": "Draft", "items": [{"path": "work"}]})
    for bad in ({"action": "bad"}, {"action": "rename", "name": "  "}, {"action": "rename", "name": "a" * 161},
                {"action": "add", "items": ["work"]}, {"action": "add", "items": {}},
                {"action": "move", "path": "work", "index": False}, {"action": "move", "path": "work", "index": 1},
                {"action": "label", "path": "work", "label": []}, {"action": "remove", "path": "scene.blend"},
                {"action": "delete", "id": "stale"}):
        with pytest.raises(RalphyError):
            projects.change(home, {"id": p["id"], **bad})
    assert projects.list_projects(home) == [p]


@pytest.mark.parametrize("bad", ["{", "[]", '{"version": 1, "projects": [null]}', '{"version": 2, "projects": []}'])
def test_broken_or_newer_index_is_never_overwritten(home, bad):
    index = home / "projects.json"
    index.write_text(bad, encoding="utf-8")
    with pytest.raises(RalphyError):
        projects.change(home, {"action": "create", "account": "studio", "name": "New"})
    assert index.read_text(encoding="utf-8") == bad


def test_absolute_path_must_be_inside_home(home):
    outside = home.parent / "other"
    outside.write_bytes(b"outside")
    with pytest.raises(RalphyError) as err:
        projects.change(home, {"action": "create", "account": "studio", "name": "New",
                               "items": [{"path": str(outside)}]})
    assert err.value.code == "E_FORBIDDEN"
    assert not (home / "projects.json").exists()


def test_no_outside_symlink_targets_or_symlink_index(home):
    outside = home.parent / "other"
    outside.write_bytes(b"outside")
    try:
        (home / "work" / "alias").symlink_to(outside)
    except OSError:
        pytest.skip("Symlinks are unavailable")
    with pytest.raises(RalphyError) as err:
        projects.change(home, {"action": "create", "account": "studio", "name": "New",
                               "items": [{"path": "work/alias"}]})
    assert err.value.code == "E_FORBIDDEN"
    (home / "projects.json").symlink_to(outside)
    with pytest.raises(RalphyError) as err:
        projects.change(home, {"action": "create", "account": "studio", "name": "New"})
    assert err.value.code == "E_FORBIDDEN" and outside.read_bytes() == b"outside"


def test_concurrent_additions_are_preserved(home):
    project = projects.change(home, {"action": "create", "account": "studio", "name": "Draft"})

    def add(i):
        return projects.change(home, {"action": "add", "id": project["id"],
                                      "items": [{"path": f"http://localhost:3000/{i}"}]})

    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(add, range(8)))
    assert len(projects.list_projects(home)[0]["items"]) == 8


def test_series_membership_and_account_scoped_format(home):
    model.create_account("Other", home=home)
    one = model.create_content("studio", "One", home=home)[0].folder
    two = model.create_content("studio", "Two", home=home)[0].folder
    params = {"action": "create", "account": "studio", "name": "Show", "format": "weekly"}
    series = projects.change(home, {**params, "videos": [one, one], "excluded": [two]})
    assert series["account"] == "studio" and series["format"] == "weekly"
    assert series["videos"] == [one] and series["excluded"] == [two]
    with pytest.raises(RalphyError) as err:
        projects.change(home, {**params, "name": "Duplicate"})
    assert err.value.code == "E_EXISTS"
    other = projects.change(home, {**params, "account": "other"})
    changed = projects.change(home, {"action": "videos", "id": series["id"], "videos": [two, one], "excluded": []})
    assert changed["videos"] == [two, one] and changed["excluded"] == []
    assert changed["format"] == "weekly" and projects.list_projects(home) == [changed, other]


def test_reject_unknown_accounts_cross_account_content_and_invalid_membership(home):
    model.create_account("Other", home=home)
    wrong = model.create_content("other", "Other title", home=home)[0].folder
    one = model.create_content("studio", "One", home=home)[0].folder
    for bad_account in (None, "inbox", "missing", "../studio", "Studio"):
        with pytest.raises(RalphyError):
            projects.change(home, {"action": "create", "name": "Test", "account": bad_account})
    project = projects.change(home, {"action": "create", "name": "Weekly", "account": "studio"})
    for bad in ({"videos": [wrong]}, {"excluded": [wrong]}, {"videos": [one], "excluded": [one]},
                {"videos": [f"../other/{wrong}"]}, {"videos": one}, {"excluded": [1]}):
        with pytest.raises(RalphyError):
            projects.change(home, {"action": "videos", "id": project["id"], "videos": [], "excluded": [], **bad})
    assert projects.list_projects(home) == [project]


def test_format_edits_keep_series_and_deleting_detaches_all_children(home):
    family = projects.change(home, {"action": "create-format", "account": "studio", "name": "  Interviews  ",
                                    "description": "First line.\nSecond line."})
    assert family["name"] == "Interviews" and int(family["id"], 16)
    assert projects.list_formats(home) == [family]
    params = {"action": "create", "account": "studio", "format_id": family["id"]}
    one = projects.change(home, {**params, "name": "One", "format": "episode", "description": "Pilot",
                                 "items": [{"path": "scene.blend"}]})
    two = projects.change(home, {**params, "name": "Two"})
    edited = projects.change(home, {"action": "edit-format", "id": family["id"], "name": "Conversations"})
    assert edited == {**family, "name": "Conversations"}
    assert projects.list_projects(home) == [two, one]
    assert projects.change(home, {"action": "delete-format", "id": family["id"]}) is None
    assert projects.list_formats(home) == []
    detached = {p["id"]: p for p in projects.list_projects(home)}
    for before in (one, two):
        after = detached[before["id"]]
        assert after == {**before, "format_id": "", "updated_at": after["updated_at"]}
    assert (home / "scene.blend").read_bytes() == b"model"


def test_full_edit_commits_items_membership_and_parent_together(home):
    folder = model.create_content("studio", "Episode", home=home)[0].folder
    family = projects.change(home, {"action": "create-format", "account": "studio", "name": "Worlds"})
    before = projects.change(home, {"action": "create", "account": "studio", "name": "Draft", "format": "weekly",
                                    "items": [{"path": "work"}], "excluded": [folder]})
    update = {"action": "edit", "id": before["id"], "name": "Show", "format_id": family["id"],
              "description": "Production\nnotes", "videos": [folder], "excluded": [],
              "items": [{"path": "scene.blend", "label": "Set"}]}
    with pytest.raises(RalphyError):
        projects.change(home, {**update, "videos": ["999-missing"]})
    assert projects.list_projects(home) == [before]
    saved = projects.change(home, update)
    assert saved == {**before, **{k: v for k, v in update.items() if k != "action"}, "updated_at": saved["updated_at"]}
    assert projects.list_projects(home) == [saved]
    (home / "scene.blend").rename(home / "moved.blend")
    detached = projects.change(home, {"action": "edit", "id": saved["id"], "format_id": None, "items": saved["items"]})
    assert detached == {**saved, "format_id": "", "updated_at": detached["updated_at"]}
    assert projects.change(home, {"action": "edit", "id": saved["id"], "items": []})["items"] == []


def test_names_and_format_membership_are_scoped_by_account(home):
    model.create_account("Other", home=home)
    first = projects.change(home, {"action": "create-format", "account": "studio", "name": "Format"})
    second = projects.change(home, {"action": "create-format", "account": "studio", "name": "Other format"})
    one = projects.change(home, {"action": "create", "account": "studio", "name": "First"})
    two = projects.change(home, {"action": "create", "account": "studio", "name": "Second"})
    other = projects.change(home, {"action": "create-format", "account": "other", "name": "Format"})
    for bad in ({"action": "create-format", "account": "studio", "name": "format"},
                {"action": "edit-format", "id": second["id"], "name": " FORMAT "},
                {"action": "create", "account": "studio", "name": "first"},
                {"action": "rename", "id": two["id"], "name": " FIRST "},
                {"action": "edit", "id": one["id"], "name": "second"}):
        with pytest.raises(RalphyError) as err:
            projects.change(home, bad)
        assert err.value.code == "E_EXISTS"
    for bad in ({"action": "create", "account": "other", "name": "Cross", "format_id": first["id"]},
                {"action": "edit", "id": two["id"], "format_id": other["id"]},
                {"action": "edit", "id": two["id"], "format_id": "missing"},
                {"action": "edit-format", "id": first["id"], "description": "x" * 4001},
                {"action": "delete-format", "account": "other", "id": first["id"]},
                {"action": "create-format", "account": "missing", "name": "Test"}):
        with pytest.raises(RalphyError):
            projects.change(home, bad)
    assert projects.list_projects(home) == [two, one]
    assert projects.list_formats(home) == [other, second, first]


def test_inbox_requires_an_existing_videos_folder(home):
    params = {"action": "create-format", "account": "inbox", "name": "Client"}
    (home / "inbox").mkdir()
    with pytest.raises(RalphyError):
        projects.change(home, params)
    item = model.create_content("inbox", "Work", home=home)[0]
    family = projects.change(home, params)
    project = projects.change(home, {"action": "create", "account": "inbox", "name": "Preview",
                                     "format_id": family["id"], "videos": [item.folder]})
    assert project["account"] == "inbox" and project["videos"] == [item.folder]
    assert project["format_id"] == family["id"]


def test_old_index_reads_without_migration_and_gains_defaults_on_write(home):
    project = {"id": "def123", "account": "studio", "name": "Legacy", "format": "legacy-tag", "videos": [],
               "excluded": [], "items": [], "updated_at": "2026-01-01T00:00:00Z"}
    index = home / "projects.json"
    old = json.dumps({"version": 1, "projects": [project]})
    index.write_text(old, encoding="utf-8")
    assert projects.list_formats(home) == []
    assert projects.list_projects(home) == [{**project, "description": "", "format_id": ""}]
    assert index.read_text(encoding="utf-8") == old
    family = projects.change(home, {"action": "create-format", "account": "studio", "name": "Parent"})
    data = json.loads(index.read_text(encoding="utf-8"))
    assert data["formats"] == [family] and data["projects"][0]["format"] == "legacy-tag"
