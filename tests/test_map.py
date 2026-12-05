"""The content map: schema, tag store, map building, matrix cells, the `map` verb and `/api/map`."""

from __future__ import annotations

import json
import os
import shutil
import subprocess

import pytest
from test_panel_support import start_panel

from ralphy import contentmap, files, model, tags
from ralphy.errors import RalphyError

IG1 = "https://www.instagram.com/reel/AAA111/"
IG2 = "https://www.instagram.com/reel/BBB222/"


def good_tags(**overrides) -> dict:
    out = {}
    for field in tags.load_schema()["fields"]:
        out[field["id"]] = [field["values"][0], "a quote", "title"]
    out.update(overrides)
    return out


def record(cid: str, **overrides) -> dict:
    return {"id": cid, "summary": "A short summary.", "tags": good_tags(), **overrides}


@pytest.fixture
def world(ralphy_env):
    home = ralphy_env["home"]
    model.create_account("UI Effects", home=home)
    model.create_account("Brand Worlds", home=home)
    one, _ = model.create_content("ui-effects", "One", home=home)
    two, _ = model.create_content("ui-effects", "Two", home=home)
    three, _ = model.create_content("brand-worlds", "Three", home=home)
    return {**ralphy_env, "one": one, "two": two, "three": three}


def publish(account: str, home, content_id: str, url: str, platform: str = "instagram") -> None:
    acct = model.get_account(account, home)
    row = {"id": f"p_{abs(hash(url)) % 10**8:08d}", "content": content_id, "platform": platform,
           "handle": "@h", "status": "published", "url": url}
    files.append_csv(acct.posts_path, model.POSTS_COLUMNS, row)


def stats(account: str, home, url: str, views: int) -> None:
    acct = model.get_account(account, home)
    files.append_csv(acct.stats_path, model.STATS_COLUMNS, {
        "fetched_at": "2026-11-20T10:00:00Z", "platform": "instagram", "url": url, "views": views, "likes": 1})


# ------------------------------------------------------------ schema and store


def test_schema_loads():
    schema = tags.load_schema()
    assert schema["version"] >= 1 and schema["channels"]
    for field in schema["fields"]:
        assert field["values"] and field["fallback"] and field["fallback"] not in field["values"]
        assert set(field["hints"]) == set(field["values"])


def test_validate_catches_every_problem(world):
    home = world["home"]
    bad_tags = good_tags()
    fid = next(iter(bad_tags))
    other = list(bad_tags)[1]
    del bad_tags[list(bad_tags)[2]]
    bad_tags["bogus"] = ["x", "q", "title"]
    bad_tags[fid] = ["not a value", "q", "title"]
    bad_tags[other] = [tags.load_schema()["fields"][1]["values"][0], "", "nowhere"]
    third = list(tags.load_schema()["fields"])[3]
    bad_tags[third["id"]] = [third["values"][0], "x" * 241, "title"]
    fourth = tags.load_schema()["fields"][4]
    bad_tags[fourth["id"]] = ["only one"]
    records = [
        "nope", {"summary": "x"}, {"id": "ui-effects/999-none", "summary": "s", "tags": good_tags()},
        record(world["one"].id), record(world["one"].id),
        {"id": world["two"].id, "summary": " ".join(["w"] * 31), "tags": bad_tags},
        {"id": world["three"].id, "summary": "", "tags": good_tags()},
    ]
    good, problems = tags.validate(records, home)
    text = "\n".join(problems)
    assert [c.id for c, _ in good] == [world["one"].id]
    for needle in ("not an object", "`id` is missing", "999-none", "appears twice", "missing", "unknown field",
                   "not a value", "quote is empty", "channel 'nowhere'", "241 characters", "three strings",
                   "31 words", "summary is missing"):
        assert needle in text, needle


def test_fallback_needs_no_quote(world):
    fields = tags.load_schema()["fields"]
    t = good_tags(**{fields[0]["id"]: [fields[0]["fallback"], "", ""]})
    good, problems = tags.validate([record(world["one"].id, tags=t)], world["home"])
    assert problems == [] and len(good) == 1


def test_store_writes_and_merges(world):
    home = world["home"]
    result = tags.store([record(world["one"].id), record(world["three"].id)], home)
    assert result == {"stored": 2, "accounts": {"ui-effects": 1, "brand-worlds": 1}}
    data = json.loads((home / "ui-effects" / "tags.json").read_text())
    assert data["schema"] == tags.load_schema()["version"] and list(data["videos"]) == [world["one"].folder]
    assert data["videos"][world["one"].folder]["render_at"] is None
    tags.store([record(world["two"].id)], home)
    assert set(tags.read_tags(home / "ui-effects")) == {world["one"].folder, world["two"].folder}


def test_store_writes_nothing_on_problems(world):
    with pytest.raises(RalphyError) as caught:
        tags.store([record(world["one"].id), record("ui-effects/404-missing")], world["home"])
    assert caught.value.code == "E_BAD_TAGS" and "404-missing" in caught.value.hint
    assert not (world["home"] / "ui-effects" / "tags.json").exists()


def test_read_tags_rejects_bad_json(world):
    (world["home"] / "ui-effects" / "tags.json").write_text("{nope")
    with pytest.raises(RalphyError) as caught:
        tags.read_tags(world["home"] / "ui-effects")
    assert caught.value.code == "E_BAD_TAGS_FILE"


def test_state(world):
    one = world["one"]
    assert tags.state(one, None) == "untagged"
    one.render_file.write_bytes(b"x")
    tags.store([record(one.id)], world["home"])
    stored = tags.read_tags(one.account_path)[one.folder]
    assert stored["render_at"] and tags.state(one, stored) == "tagged"
    later = one.render_file.stat().st_mtime + 60
    os.utime(one.render_file, (later, later))
    assert tags.state(one, stored) == "stale"
    assert tags.state(one, {**stored, "schema": 0}) == "stale"


# ------------------------------------------------------------ build and cells


def test_build_dims_and_untagged(world):
    m = contentmap.build(world["home"])
    assert [d["id"] for d in m["dims"][:8]] == ["account", "status", "platform", "versions", "views", "perf",
                                                "hold", "length"]
    assert [d["id"] for d in m["dims"][8:]] == [f["id"] for f in tags.load_schema()["fields"]]
    assert m["dims"][0]["values"] == ["brand-worlds", "ui-effects"]
    assert m["dims"][0]["labels"]["ui-effects"] == "UI Effects"
    assert m["dims"][2]["multi"] is True and all(d["kind"] == "tag" for d in m["dims"][8:])
    for item in m["items"]:
        assert set(item["t"]) == {d["id"] for d in m["dims"]}
        assert item["tag_state"] == "untagged" and item["t"]["format"] == "Not tagged"
        assert item["t"]["status"] == "Not posted" and item["t"]["platform"] == ["Not posted"]
        assert item["t"]["views"] == "No data" and item["views"] is None and item["ev"] == {}
    assert m["totals"]["videos"] == 3 and m["totals"]["untagged"] == 3 and m["as_of"] is None


def test_build_numbers_perf_and_cross_account_posts(world):
    home = world["home"]
    one, two, three = world["one"], world["two"], world["three"]
    publish("ui-effects", home, one.id, IG1)
    publish("ui-effects", home, two.id, IG2)
    stats("ui-effects", home, IG1, 100)
    stats("ui-effects", home, IG2, 300)
    tags.store([record(one.id)], home)
    # `three` belongs to brand-worlds but is posted from ui-effects
    url = "https://www.instagram.com/reel/CCC333/"
    publish("ui-effects", home, three.id, url)
    stats("ui-effects", home, url, 200)
    items = {i["id"]: i for i in contentmap.build(home)["items"]}
    assert items[one.id]["views"] == 100 and items[one.id]["perf"] == 0.5
    assert items[one.id]["t"]["perf"] == "Below usual" and items[one.id]["t"]["views"] == "100–499"
    assert items[two.id]["perf"] == 1.5 and items[two.id]["t"]["perf"] == "1.5–3×"
    assert items[three.id]["views"] == 200 and items[three.id]["perf"] == 1.0
    assert items[three.id]["t"]["perf"] == "Usual" and items[three.id]["t"]["platform"] == ["Instagram"]
    assert items[three.id]["t"]["status"] == "Published"
    assert items[one.id]["tag_state"] == "tagged" and items[one.id]["ev"]["format"] == ["a quote", "title"]
    assert items[one.id]["summary"] == "A short summary."
    m = contentmap.build(home)
    assert m["totals"]["published"] == 3 and m["totals"]["with_numbers"] == 3
    assert m["totals"]["median_views"] == 200 and m["as_of"] == "2026-11-20T10:00:00Z"
    only = contentmap.build(home, account="brand-worlds")
    assert [i["id"] for i in only["items"]] == [three.id]


def test_cells_cover_every_combination(world):
    home = world["home"]
    tags.store([record(world["one"].id)], home)
    m = contentmap.build(home)
    grid = contentmap.cells(m, "format", "hook")
    rows, cols = grid["row_values"], grid["col_values"]
    assert len(grid["cells"]) == len(rows) * len(cols)
    by = {(c["row"], c["col"]): c for c in grid["cells"]}
    first = tags.load_schema()["fields"]
    assert by[(first[0]["values"][0], first[1]["values"][0])]["videos"] == 1
    assert by[("Not tagged", "Not tagged")]["ids"] == sorted([world["two"].id, world["three"].id])
    assert by[(first[0]["values"][1], first[1]["values"][1])]["videos"] == 0
    multi = contentmap.cells(m, "platform", "account")
    assert sum(c["videos"] for c in multi["cells"]) == 3
    with pytest.raises(RalphyError) as caught:
        contentmap.cells(m, "nope", "hook")
    assert caught.value.code == "E_USAGE"


# ------------------------------------------------------------ CLI


def test_cli_schema_tag_show(world, run, tmp_path):
    schema = run("map", "schema", "--json").json
    assert schema["ok"] and schema["fields"][0]["id"] == "format"
    assert "format — Format" in run("map", "schema").out
    good = tmp_path / "good.json"
    good.write_text(json.dumps([record(world["one"].id)]))
    stored = run("map", "tag", str(good), "--json")
    assert stored.code == 0 and stored.json["stored"] == 1
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps([record("ui-effects/404-missing")]))
    failed = run("map", "tag", str(bad), "--json")
    assert failed.code == 1 and failed.json["error"]["code"] == "E_BAD_TAGS"
    broken = tmp_path / "broken.json"
    broken.write_text("{")
    assert run("map", "tag", str(broken), "--json").json["error"]["code"] == "E_BAD_TAGS"
    shown = run("map", "show", "--json").json
    assert shown["totals"]["tagged"] == 1 and len(shown["items"]) == 3
    assert "format: " in run("map", "show").out
    grid = run("map", "show", "--rows", "format", "--cols", "hook", "--json").json
    assert grid["rows"] == "format" and grid["cells"]
    assert "·" in run("map", "show", "--rows", "format", "--cols", "hook").out
    assert run("map", "show", "--rows", "format", "--json").json["error"]["code"] == "E_USAGE"
    status = run("map", "status", "--json").json
    assert status["videos"] == 3 and status["rendered"] == 0 and status["untagged"] == []


@pytest.mark.skipif(shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None, reason="needs ffmpeg")
def test_cli_prepare(world, run):
    one = world["one"]
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=size=270x480:rate=10:duration=2",
                    "-pix_fmt", "yuv420p", str(one.render_file)], check=True)
    (one.path / "index.html").write_text(
        "<html><style>.a{}</style><body><!-- c --><h1>Hi &amp; bye</h1><script>x()</script></body></html>")
    out = run("map", "prepare", "--json").json
    assert out["videos"] == 1 and out["skipped"] == [] and len(out["chunks"]) == 1
    chunk = json.loads(open(out["chunks"][0]["path"]).read())
    assert chunk[0]["id"] == one.id and chunk[0]["composition_text"] == "Hi & bye"
    assert os.path.getsize(chunk[0]["sheet"]) > 0 and out["chunks"][0]["out"].endswith("out/chunk-01.json")
    assert run("map", "status", "--json").json["untagged"] == [one.id]
    tags.store([record(one.id)], world["home"])
    assert run("map", "prepare", "--json").json["videos"] == 0
    assert run("map", "prepare", "--all", "--json").json["videos"] == 1


# ------------------------------------------------------------ panel


@pytest.fixture
def panel(ralphy_env):
    yield from start_panel(ralphy_env)


def test_api_map(panel):
    home, cid = panel.home, panel.content.id
    publish("ui-effects", home, cid, IG1)
    stats("ui-effects", home, IG1, 150)
    tags.store([record(cid)], home)
    reply = panel.get("/api/map")
    body = reply.json
    assert reply.status == 200 and body["ok"] is True
    assert body["dims"][0]["id"] == "account" and len(body["items"]) == 2
    item = next(i for i in body["items"] if i["id"] == cid)
    assert item["color"] and item["account_name"] == "UI Effects" and item["poster"] and item["state"]
    assert item["media_url"] and item["views"] == 150
    assert {a["slug"] for a in body["accounts"]} == {"ui-effects", "inbox"}
    assert body["totals"]["tagged"] == 1 and body["home"] == str(home)
