"""Series membership, shared files and isolated HTML previews through the running panel."""

import zipfile
from unittest.mock import Mock
from urllib.parse import urlencode, urljoin

import pytest
from test_panel_support import start_panel

from ralphy import files, model
from ralphy.panel import asset_actions, series


@pytest.fixture
def panel(ralphy_env):
    yield from start_panel(ralphy_env)


def _catalog(panel):
    response = panel.get("/api/series")
    assert response.status == 200 and response.json["ok"]
    return {(p["account"], p["key"]): p for p in response.json["series"]}


def _assets(panel, **params):
    response = panel.get("/api/assets?" + urlencode(params))
    assert response.status == 200 and response.json["ok"]
    if "folder" not in params:
        assert not response.json["truncated"]
    assets = response.json["assets"]
    result = {item["path"]: item for item in assets}
    assert len(result) == len(assets)
    return result


def _create(panel, **props):
    payload = {"action": "create", "name": "Show", "account": "ui-effects", **props}
    response = panel.post("/api/series", payload)
    assert response.status == 200 and response.json["ok"]
    return response.json["project"]


def test_notes_group_episodes_within_their_account_and_prefer_explicit_series(panel):
    second = model.create_content("ui-effects", "Next", home=panel.home)[0]
    other = model.create_content("brand-worlds", "Different", home=panel.home)[0]
    for item in (panel.content, panel.inbox_content, other):
        files.update_frontmatter(item.notes_path, {"format": "weekly-show"})
    files.update_frontmatter(second.notes_path, {"format": "weekly-show", "series": "special"})
    groups = _catalog(panel)
    assert set(groups) == {("ui-effects", "tag-weekly-show"), ("ui-effects", "tag-special"),
                           ("brand-worlds", "tag-weekly-show")}
    show = groups["ui-effects", "tag-weekly-show"]
    assert show["id"] is None and show["videos"] == show["auto"] == [panel.content.folder]
    assert show["name"] == "Weekly Show" and show["format"] == "weekly-show"
    assert groups["brand-worlds", "tag-weekly-show"]["videos"] == [other.folder]
    assert groups["ui-effects", "tag-special"]["videos"] == [second.folder]
    assert not (panel.home / "projects.json").exists()


def test_saved_series_keeps_manual_overrides_when_new_episodes_arrive(panel):
    files.update_frontmatter(panel.content.notes_path, {"format": "weekly"})
    manual = model.create_content("ui-effects", "Pilot", home=panel.home)[0]
    project = _create(panel, format="weekly")
    pid = project["id"]
    update = {"action": "videos", "id": pid, "videos": [manual.folder], "excluded": [panel.content.folder]}
    assert panel.post("/api/series", update).json["project"]["videos"] == [manual.folder]
    assert panel.post("/api/series", {"action": "rename", "id": pid, "name": "New title"}).status == 200
    latest = model.create_content("ui-effects", "Latest", home=panel.home)[0]
    files.update_frontmatter(latest.notes_path, {"format": "weekly"})
    show = _catalog(panel)["ui-effects", "tag-weekly"]
    assert show["id"] == pid and show["name"] == "New title"
    assert set(show["auto"]) == {latest.folder, panel.content.folder}
    assert show["excluded"] == [panel.content.folder] and show["videos"] == [latest.folder, manual.folder]
    assert panel.post("/api/series", {"action": "delete", "id": pid}).json["project"] is None
    implicit = _catalog(panel)["ui-effects", "tag-weekly"]
    assert implicit["id"] is None and set(implicit["videos"]) == {latest.folder, panel.content.folder}
    assert panel.render.read_bytes() == panel.render_bytes


def test_series_writes_require_panel_and_valid_membership(panel):
    payload = {"action": "create", "name": "Draft", "account": "ui-effects"}
    assert panel.post("/api/series", payload, token=False).status == 403
    assert panel.post("/api/series", payload, headers={"Origin": "null"}).status == 403
    assert panel.post("/api/series", {**payload, "account": "brand-worlds",
                                      "videos": [panel.content.folder]}).status == 404
    assert panel.post("/api/series", {**payload, "items": [{"path": "../outside"}]}).status == 403
    assert _catalog(panel) == {}
    project = _create(panel)
    files.update_frontmatter(panel.content.notes_path, {"series": "Show"})
    assert _catalog(panel)["ui-effects", project["id"]]["videos"] == [panel.content.folder]
    assert panel.get(f"/api/assets?account=brand-worlds&key={project['id']}").status == 404
    assert panel.get(f"/api/assets?account=brand-worlds&key=video-{panel.content.folder}").status == 404
    assert panel.get(f"/api/assets?account=..%2Fui-effects&key={project['id']}").status == 400


def test_model_gallery_includes_linked_folders_and_unassigned_videos(panel):
    root = panel.home / "sets"
    root.mkdir()
    (root / "world.usda").write_bytes(b"asset")
    (root / "shot.jpg").write_bytes(b"asset")
    (root / "Models" / "props").mkdir(parents=True)
    (root / "Renders" / "props").mkdir(parents=True)
    chair = root / "Models" / "props" / "chair.glb"
    cover = root / "Renders" / "props" / "chair.png"
    chair.write_bytes(b"asset")
    cover.write_bytes(b"image")
    assert series.companion(panel.home, chair) == cover
    (panel.home / "main.ply").write_bytes(b"asset")
    files.update_frontmatter(panel.content.notes_path, {"artifacts": ["main.ply"]})
    project = _create(panel, videos=[panel.content.folder], items=[
        {"path": "sets"}, {"path": "sets/world.usda", "label": "World"},
    ])
    another = model.create_content("ui-effects", "Other", home=panel.home)[0]
    loose = another.media_dir / "character.glb"
    loose.write_bytes(b"asset")
    (panel.inbox_content.media_dir / "other.blend").write_bytes(b"asset")
    rows = _assets(panel, account="ui-effects", key="models")
    rel = loose.relative_to(panel.home).as_posix()
    assert set(rows) == {"sets/world.usda", "sets/Models/props/chair.glb", "main.ply", rel}
    assert "sets/Models/props/chair.glb" in _assets(panel, account="ui-effects", key=project["id"])
    assert rows["sets/world.usda"]["label"] == "World"
    assert rows["main.ply"]["series"] == rows["sets/world.usda"]["series"] == [project["id"]]
    assert rows[rel]["series"] == []
    files.update_frontmatter(another.notes_path, {"panel_archived": True})
    assert rel not in _assets(panel, account="ui-effects", key="models")


def test_model_previews_are_local_authenticated_and_range_readable(panel, monkeypatch):
    from ralphy.panel import model_preview

    url = "/api/model-preview"
    body = {"path": "sets/world.blend"}
    key = "0" * 64
    target = panel.home / f"{key}.glb"
    target.write_bytes(b"glTFbinary")
    prepare = Mock(return_value=target)
    monkeypatch.setattr(model_preview, "prepare", prepare)
    assert panel.get(f"/api/model-file/{key}").status == 404
    assert panel.post(url, body, token=False).status == 403
    assert panel.post(url, body, headers={"Origin": "null"}).status == 403
    prepare.assert_not_called()
    reply = panel.post(url, body)
    assert reply.status == 200 and reply.json["url"] == f"/api/model-file/{key}"
    assert prepare.call_args.args[:2] == (panel.home, body["path"])
    result = panel.get(reply.json["url"], headers={"Range": "bytes=0-3"})
    assert result.status == 206 and result.body == b"glTF"
    assert panel.get("/api/model-file/../projects.json").status == 404


def test_series_scan_preserves_pins_and_limits_automatic_discovery_to_members(panel, monkeypatch):
    media = panel.content.media_dir
    for filename in ("set.blend", "model.glb", "theme.wav", "still.PNG", "deck.pptx", "proof.html"):
        (media / filename).write_bytes(b"asset")
    (media / ".hidden.png").write_bytes(b"hidden")
    (media / "tmp").mkdir()
    (media / "tmp" / "draft.png").write_bytes(b"draft")
    another = model.create_content("ui-effects", "Other", home=panel.home)[0]
    (another.media_dir / "unrelated.png").write_bytes(b"unrelated")
    (panel.home / "pitch.pdf").write_bytes(b"deck")
    (panel.home / "client.jpg").write_bytes(b"art")
    files.update_frontmatter(panel.content.notes_path, {"artifacts": ["client.jpg", "../outside", "missing"]})
    prefix = media.relative_to(panel.home).as_posix() + "/"
    project = _create(panel, videos=[panel.content.folder], items=[
        {"path": prefix + "set.blend", "label": "Main set"},
        {"path": "pitch.pdf"}, {"path": "https://example.test/work"}, {"path": "brand-worlds"},
    ])
    params = {"account": "ui-effects", "key": project["id"]}
    rows = _assets(panel, **params)
    assert [row["pin"] for row in rows.values() if "pin" in row] == [0, 1, 2, 3]
    assert rows[prefix + "set.blend"]["label"] == "Main set"
    assert rows["pitch.pdf"]["kind"] == "deck" and rows["https://example.test/work"]["kind"] == "link"
    assert rows["brand-worlds"]["kind"] == "folder" and rows["client.jpg"]["episode"] == panel.content.folder
    assert {row["name"]: row["kind"] for row in rows.values() if "episode" in row} == {
        "set.blend": "model", "model.glb": "model", "theme.wav": "audio", "still.PNG": "image", "deck.pptx": "deck",
        "proof.html": "web", "clip.txt": "document", "loop.mp4": "video", "client.jpg": "image",
    }
    assert all(("preview" in row) == (row["kind"] == "web") for row in rows.values())
    single = _assets(panel, account="ui-effects", key="video-" + panel.content.folder)
    assert "pitch.pdf" not in single and single[prefix + "still.PNG"]["size"] == 5
    assert all("pin" not in row for row in single.values())
    (panel.home / "pitch.pdf").rename(panel.home / "moved.pdf")
    assert _assets(panel, **params)["pitch.pdf"]["kind"] == "missing"
    monkeypatch.setattr(series, "SCAN_LIMIT", 1)
    limited = panel.get("/api/assets?" + urlencode(params)).json
    assert limited["truncated"] and len([row for row in limited["assets"] if "pin" in row]) == 4


def test_direct_folder_listing_is_shallow_and_excludes_private_paths(panel):
    _create(panel)
    folder = panel.home / "Client art"
    folder.mkdir()
    (folder / "nested").mkdir()
    (folder / "nested" / "draft.png").write_bytes(b"draft")
    (folder / ".hidden.jpg").write_bytes(b"private")
    (folder / "node_modules").mkdir()
    (folder / "art.blend").write_bytes(b"scene")
    root = _assets(panel, folder="")
    assert "Client art" in root and "projects.json" not in root and "projects.json.lock" not in root
    rows = _assets(panel, folder="Client art")
    assert list(rows) == ["Client art/nested", "Client art/art.blend"]
    assert rows["Client art/nested"]["kind"] == "folder"
    for path in ("../", "Client art/../", "/ui-effects", r"ui-effects\videos", ".hidden"):
        assert panel.get("/api/assets?" + urlencode({"folder": path})).status == 403
    assert panel.get("/api/assets?folder=missing").status == 404


def test_stage_files_stay_in_the_signed_directory_and_load_adjacent_resources(panel):
    folder = panel.home / "Client art"
    (folder / "js").mkdir(parents=True)
    html = b'<script type="module" src="js/site.js"></script>'
    (folder / "test #1.html").write_bytes(html)
    (folder / "js" / "site.js").write_bytes(b"export default 1")
    (folder / ".private").write_bytes(b"private")
    (panel.home / "outside.png").write_bytes(b"outside")
    url = _assets(panel, folder="Client art")["Client art/test #1.html"]["preview"]
    assert url.startswith("/stage/") and panel.token not in url
    page = panel.get(url)
    assert page.status == 200 and page.body == html and page.headers["content-type"].startswith("text/html")
    assert page.headers["content-security-policy"] == "sandbox allow-scripts"
    headers = {"Origin": "null"}
    module = panel.get(urljoin(url, "js/site.js"), headers=headers)
    assert module.body == b"export default 1" and module.headers["access-control-allow-origin"] == "null"
    assert "access-control-allow-origin" not in panel.get("/api/series", headers=headers).headers
    assert "access-control-allow-origin" not in panel.get("/files/outside.png", headers=headers).headers
    assert panel.get(urljoin(url, "missing.png")).status == 404
    assert panel.get(urljoin(url, ".private")).status == 403
    assert panel.get(urljoin(url, "%2e%2e/outside.png")).status == 403
    _, _, signature, scope, filename = url.split("/")
    wrong = ("0" if signature[0] != "0" else "1") + signature[1:]
    assert panel.get(f"/stage/{wrong}/{scope}/{filename}").status == 403
    assert panel.get(f"/stage/{signature}/~/outside.png").status == 403


def test_model_preview_uses_the_sibling_render(panel):
    (panel.home / "set.blend").write_bytes(b"no embedded preview")
    (panel.home / "set.png").write_bytes(b"render")
    response = panel.get("/api/asset-preview?path=set.blend")
    assert response.status == 200 and response.headers["content-type"] == "image/png" and response.body == b"render"
    assert panel.get("/api/asset-preview?path=missing.blend").status == 404
    assert panel.get("/api/asset-preview?path=../outside.blend").status == 403


def test_presentation_routes_accept_only_local_decks(panel):
    with zipfile.ZipFile(panel.home / "Campaign deck.pptx", "w") as deck:
        deck.writestr("ppt/slides/slide1.xml", "<p><t>Preview</t></p>")
    response = panel.get("/api/slides?path=Campaign%20deck.pptx")
    assert response.json == {"ok": True, "slides": [{"text": ["Preview"], "image": None}]}
    assert panel.get("/api/slides?path=ui-effects/account.md").status == 400
    assert panel.get("/api/slides?path=../outside.pptx").status == 403


def test_local_asset_actions_require_panel_token_and_origin(panel, monkeypatch):
    for action, function in (("reveal", "reveal"), ("blender", "open_blender")):
        run = Mock()
        monkeypatch.setattr(asset_actions, function, run)
        url = f"/api/assets/{action}"
        payload = {"path": "studio.blend"}
        assert panel.get(url).status == 404
        assert panel.post(url, payload, token=False).status == 403
        assert panel.post(url, payload, headers={"Origin": "null"}).status == 403
        run.assert_not_called()
        assert panel.post(url, payload).json["ok"] is True
        run.assert_called_once_with(panel.home, "studio.blend")
