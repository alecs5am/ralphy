"""The CLI and panel share the same catalog, ordered links and format IDs."""

from __future__ import annotations

import io
import json
import sys

import pytest

from ralphy import files, model
from ralphy.panel import projects


@pytest.fixture
def change(run, monkeypatch):
    def apply(**payload):
        monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(payload)))
        return run("series", "change", "--json").json

    return apply


def test_series_list_keeps_account_scope_and_unassigned_ids(run, change):
    for account in ("studio", "other"):
        run("account", "new", account)
        change(action="create-format", account=account, name="Walkthroughs")
        run("content", "new", account, "First shot")
        run("content", "new", account, "Night", "--series", "night-shifts")
    run("content", "new", "inbox", "New idea")
    run("content", "new", "studio", "Archived")
    files.update_frontmatter(model.resolve_content("studio/archived").notes_path, {"panel_archived": True})
    result = run("series", "list", "--account", "studio", "--json").json
    assert [f["account"] for f in result["formats"]] == ["studio"]
    assert [s["key"] for s in result["series"]] == ["tag-night-shifts"]
    assert result["unassigned"] == ["studio/001-first-shot"]
    all_accounts = run("--json", "series", "list").json
    assert len(all_accounts["series"]) == len(all_accounts["formats"]) == 2
    assert sorted(all_accounts["unassigned"]) == ["inbox/001-new-idea", "other/001-first-shot", "studio/001-first-shot"]
    assert "tag-night-shifts" in run("series", "list").out


def test_stable_series_id_survives_rename_and_shows_assets(run, ralphy_env, change):
    run("account", "new", "Studio")
    home = ralphy_env["home"]
    folder = home / "client"
    folder.mkdir()
    (folder / "Lookbook.html").write_text("<main>Preview</main>")
    (folder / "Pitch deck.pdf").touch()
    parent = change(action="create-format", account="studio", name="Campaigns")["project"]
    saved = change(action="create", account="studio", name="Winter", format_id=parent["id"])["project"]
    key = saved["id"]
    run("content", "new", "studio", "Episode", "--series", key)
    episode = model.resolve_content("studio/episode")
    files.update_frontmatter(episode.notes_path, {"artifacts": ["client/Pitch deck.pdf"]})
    (episode.path / "Scene.blend").touch()
    change(action="edit", id=key, name="Snow")
    pinned = [{"path": "client/Lookbook.html", "label": "Client review"},
              {"path": "https://example.org/studio", "label": "Site"}]
    assert change(action="add", id=key, items=pinned)["project"]["items"] == pinned
    assert projects.list_projects(home)[0]["items"] == pinned
    shown = run("series", "show", "studio", key, "--json").json
    assert shown["series"]["name"] == "Snow"
    assert shown["series"]["format_id"] == parent["id"]
    assert shown["series"]["videos"] == [episode.folder]
    assert shown["truncated"] is False
    assert {row["kind"] for row in shown["assets"]} == {"web", "link", "deck", "model"}
    assert all("preview" not in row for row in shown["assets"])
    assert run("series", "list", "--json").json["unassigned"] == []
    assert change(action="delete", id=key)["project"] is None
    assert (folder / "Lookbook.html").is_file()
    assert run("series", "list", "--json").json["unassigned"] == [episode.id]
    assert run("series", "show", "studio", key, "--json").json["error"]["code"] == "E_NOT_FOUND"


def test_show_tagged_group_by_key_or_saved_id(run, change):
    run("account", "new", "Studio")
    run("content", "new", "studio", "Episode", "--series", "directions")
    saved = change(action="create", account="studio", name="Directions", format="directions")["project"]
    by_id = run("series", "show", "studio", saved["id"], "--json").json
    by_tag = run("series", "show", "studio", "tag-directions", "--json").json
    assert by_id == by_tag
    assert by_id["series"]["videos"] == ["001-episode"]


@pytest.mark.parametrize("text", ["", "[]", "null", '{"action":', '{"action":"unrecognized"}', "{}{}"])
def test_series_rejects_bad_input_without_writing(run, ralphy_env, monkeypatch, text):
    monkeypatch.setattr(sys, "stdin", io.StringIO(text))
    result = run("--json", "series", "change")
    assert result.code == 1
    assert result.json["error"]["code"] == "E_BAD_REQUEST"
    assert not (ralphy_env["home"] / projects.INDEX).exists()
