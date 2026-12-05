"""The content map: every video with its tags and numbers, as dims (columns of the map) and items (videos).

`build` combines `tags.json` of every account with the posts, stats and analytics of every account (a video is
often posted from another account than the one that owns it). `cells` counts videos for two dims, the matrix
the panel and `ralphy map show --rows a --cols b` draw. Stdlib only.
"""

from __future__ import annotations

from pathlib import Path
from statistics import mean, median

from . import model, tags
from .errors import RalphyError
from .post.analytics import at, newest
from .post.platforms import post_id

NOT_TAGGED = "Not tagged"
ACTIVE = ("planned", "approved", "uploading")
PLATFORM_NAMES = {"instagram": "Instagram", "youtube": "YouTube", "tiktok": "TikTok", "x": "X"}

STATUS = ["Published", "Scheduled", "Not posted"]
PLATFORMS = ["Instagram", "YouTube", "TikTok", "X", "Not posted"]
VERSIONS = ["1 version", "2–5 versions", "6+ versions", "No versions"]
VIEWS = ["Under 100", "100–499", "500–1.9K", "2K–9.9K", "10K+", "No data"]
PERF = ["Below usual", "Usual", "1.5–3×", "3× and more", "No data"]
HOLD = ["Under 40%", "40–60%", "60–80%", "80% and more", "No data"]
LENGTH = ["Under 10 s", "10–20 s", "20–40 s", "40–60 s", "60 s and more", "No data"]

_BUILTIN = (
    ("account", "Account", "Source", False),
    ("status", "Posts", "Source", False),
    ("platform", "Platforms", "Source", True),
    ("versions", "Versions", "Source", False),
    ("views", "Views", "Numbers", False),
    ("perf", "Against usual", "Numbers", False),
    ("hold", "Held at 3 s", "Numbers", False),
    ("length", "Length", "Numbers", False),
)
_FIXED = {"status": STATUS, "platform": PLATFORMS, "versions": VERSIONS, "views": VIEWS, "perf": PERF,
          "hold": HOLD, "length": LENGTH}


def _bucket(value: float | None, edges: list[float], names: list[str]) -> str:
    if value is None:
        return names[-1]
    for edge, name in zip(edges, names, strict=False):
        if value < edge:
            return name
    return names[len(edges)]


def _versions_bucket(count: int) -> str:
    if count == 0:
        return VERSIONS[3]
    return VERSIONS[0] if count == 1 else VERSIONS[1] if count <= 5 else VERSIONS[2]


def _status(posts: dict) -> str:
    return STATUS[0] if posts["published"] else STATUS[1] if posts["scheduled"] else STATUS[2]


def _number(value) -> float | None:
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def _sum(values: list) -> float | int | None:
    numbers = [v for v in values if isinstance(v, (int, float))]
    return sum(numbers) if numbers else None


class _Numbers:
    """Newest stats and analytics per posting account, plus each account's usual views per platform."""

    def __init__(self, accounts: list[model.Account]) -> None:
        self.stats: dict[tuple[str, str, str], dict] = {}
        self.analytics: dict[tuple[str, str, str], dict] = {}
        self.posts: list[dict] = []
        self.as_of = ""
        for account in accounts:
            for row in sorted(model.read_stats(account), key=lambda r: r.get("fetched_at") or ""):
                pid = post_id(row.get("platform") or "", row.get("url"))
                if pid:
                    self.stats[(account.slug, row["platform"], pid)] = row
            for row in newest(model.read_analytics(account)):
                pid = post_id(str(row.get("platform") or ""), row.get("url"))
                if pid:
                    self.analytics[(account.slug, str(row["platform"]), pid)] = row
            for post in model.read_posts(account):
                post["stat"] = self._stat(account.slug, post)
                post["deep"] = self._deep(account.slug, post)
                self.posts.append(post)
        usual: dict[tuple[str, str], list[float]] = {}
        for post in self.posts:
            views = _number((post["stat"] or {}).get("views"))
            if post.get("status") == "published" and views is not None:
                usual.setdefault((post["account"], post.get("platform") or ""), []).append(views)
        self.median = {key: median(values) for key, values in usual.items()}

    def _key(self, account: str, post: dict) -> tuple[str, str, str] | None:
        pid = post_id(post.get("platform") or "", post.get("url"))
        return (account, post.get("platform") or "", pid) if pid else None

    def _stat(self, account: str, post: dict) -> dict | None:
        key = self._key(account, post)
        row = self.stats.get(key) if key else None
        if row and post.get("status") == "published":
            self.as_of = max(self.as_of, row.get("fetched_at") or "")
        return row

    def _deep(self, account: str, post: dict) -> dict | None:
        key = self._key(account, post)
        return self.analytics.get(key) if key else None


def _item(content: model.Content, posts: list[dict], numbers: _Numbers, record: dict | None) -> dict:
    meta, _ = content.notes()
    published = [p for p in posts if p.get("status") == "published"]
    scheduled = [p for p in posts if p.get("status") in ACTIVE]
    measured = [p["stat"] for p in published if p["stat"] and _number(p["stat"].get("views")) is not None]
    multipliers = []
    for post in published:
        views = _number((post["stat"] or {}).get("views"))
        usual = numbers.median.get((post["account"], post.get("platform") or ""))
        if views is not None and usual and usual > 0:
            multipliers.append(views / usual)
    holds, watched = [], []
    for post in published:
        deep = post["deep"]
        if not deep:
            continue
        if deep.get("retention") and (_number(deep.get("duration_s")) or 0) > 3:
            held = at(deep, 3)
            if held is not None:
                holds.append(held)
        if _number(deep.get("avg_watched")) is not None:
            watched.append(float(deep["avg_watched"]))
    platforms = [PLATFORM_NAMES[name] for name in PLATFORM_NAMES
                 if any(p.get("platform") == name for p in published)]
    return {
        "id": content.id, "account": content.account, "folder": content.folder, "number": content.number,
        "title": meta.get("title") or content.slug, "created_at": meta.get("created_at"),
        "views": _sum([s.get("views") for s in measured]),
        "likes": _sum([s.get("likes") for s in measured]),
        "comments": _sum([s.get("comments") for s in measured]),
        "perf": round(mean(multipliers), 2) if multipliers else None,
        "hold3": round(mean(holds), 3) if holds else None,
        "avg_watched": mean(watched) if watched else None,
        "posts": {"published": len(published), "scheduled": len(scheduled)},
        "platforms": platforms, "duration": None, "versions": len(content.versions()),
        "tag_state": tags.state(content, record),
        "summary": (record or {}).get("summary") or None,
    }


def _tag_values(item: dict, record: dict | None, schema: dict) -> tuple[dict, dict]:
    values, evidence = {}, {}
    stored = (record or {}).get("tags") or {}
    for field in schema["fields"]:
        tag = stored.get(field["id"])
        if isinstance(tag, list) and len(tag) == 3:
            values[field["id"]] = tag[0]
            if tag[1]:
                evidence[field["id"]] = [tag[1], tag[2]]
        else:
            values[field["id"]] = NOT_TAGGED
    return values, evidence


def build(home: Path, durations: dict[str, float | None] | None = None, account: str | None = None) -> dict:
    """The map: `{as_of, schema_version, dims, items, totals}`; `account` keeps one account's videos and the
    videos posted to it."""
    durations = durations or {}
    schema = tags.load_schema()
    everyone = model.all_accounts_with_inbox(home)
    focus = model.get_account(account, home).slug if account else None
    numbers = _Numbers(everyone)
    by_content: dict[str, list[dict]] = {}
    for post in numbers.posts:
        if post.get("content") and post.get("status") != "cancelled":
            by_content.setdefault(post["content"], []).append(post)
    records = {a.slug: tags.read_tags(a.path) for a in everyone}
    items, rendered = [], 0
    for content in model.list_content(home=home):
        posts = by_content.get(content.id, [])
        if focus and content.account != focus and not any(p["account"] == focus for p in posts):
            continue
        record = records.get(content.account, {}).get(content.folder)
        item = _item(content, posts, numbers, record)
        item["duration"] = durations.get(content.id)
        values, evidence = _tag_values(item, record, schema)
        item["t"] = {
            "account": content.account,
            "status": _status(item["posts"]),
            "platform": item["platforms"] or [PLATFORMS[4]],
            "versions": _versions_bucket(item["versions"]),
            "views": _bucket(item["views"], [100, 500, 2000, 10000], VIEWS),
            "perf": _bucket(item["perf"], [0.67, 1.5, 3], PERF),
            "hold": _bucket(item["hold3"], [0.4, 0.6, 0.8], HOLD),
            "length": _bucket(item["duration"], [10, 20, 40, 60], LENGTH),
            **values,
        }
        item["ev"] = evidence
        rendered += content.render_file.is_file()
        items.append(item)
    dims = _dims(items, schema, everyone)
    counted = [i["views"] for i in items if i["views"] is not None]
    return {
        "as_of": numbers.as_of or None,
        "schema_version": schema["version"],
        "dims": dims,
        "items": items,
        "totals": {
            "videos": len(items), "rendered": rendered,
            "tagged": sum(i["tag_state"] == "tagged" for i in items),
            "stale": sum(i["tag_state"] == "stale" for i in items),
            "untagged": sum(i["tag_state"] == "untagged" for i in items),
            "published": sum(i["t"]["status"] == STATUS[0] for i in items),
            "with_numbers": len(counted),
            "median_views": median(counted) if counted else None,
        },
    }


def _dims(items: list[dict], schema: dict, everyone: list[model.Account]) -> list[dict]:
    present = {i["account"] for i in items}
    order = [a.slug for a in everyone if a.slug in present and a.slug != model.INBOX]
    if model.INBOX in present:
        order.append(model.INBOX)
    dims = []
    for dim_id, label, group, multi in _BUILTIN:
        dim = {"id": dim_id, "label": label, "group": group, "multi": multi, "hint": "", "hints": {},
               "kind": "builtin", "values": order if dim_id == "account" else list(_FIXED[dim_id])}
        if dim_id == "account":
            names = {a.slug: a.name for a in everyone}
            dim["labels"] = {slug: ("Inbox" if slug == model.INBOX else names.get(slug, slug)) for slug in order}
        dims.append(dim)
    for field in schema["fields"]:
        dims.append({"id": field["id"], "label": field["label"], "group": field["group"], "multi": False,
                     "values": [*field["values"], field["fallback"], NOT_TAGGED], "hint": field["hint"],
                     "hints": dict(field["hints"]), "kind": "tag"})
    return dims


def cells(m: dict, rows: str, cols: str) -> dict:
    """The matrix of two dims: one cell per row value x column value (empty ones have `videos` 0)."""
    dims = {d["id"]: d for d in m["dims"]}
    for dim_id in (rows, cols):
        if dim_id not in dims:
            raise RalphyError("E_USAGE", f"Unknown dim '{dim_id}'", f"Dims: {', '.join(dims)}.")
    placed: dict[tuple[str, str], list[dict]] = {}
    for item in m["items"]:
        for row in _as_list(item["t"][rows]):
            for col in _as_list(item["t"][cols]):
                placed.setdefault((row, col), []).append(item)
    out = []
    for row in dims[rows]["values"]:
        for col in dims[cols]["values"]:
            found = placed.get((row, col), [])
            perfs = [i["perf"] for i in found if i["perf"] is not None]
            out.append({"row": row, "col": col, "videos": len(found), "ids": [i["id"] for i in found],
                        "views": _sum([i["views"] for i in found]), "perf": median(perfs) if perfs else None})
    return {"rows": rows, "cols": cols, "row_values": dims[rows]["values"], "col_values": dims[cols]["values"],
            "cells": out}


def _as_list(value) -> list:
    return value if isinstance(value, list) else [value]
