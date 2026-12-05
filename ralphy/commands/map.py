"""`ralphy map schema|status|prepare|tag|show`: the content map, every video tagged and set against its numbers.

`schema` prints the tag vocabulary (`ralphy/map_schema.yaml`): per field the allowed values and the fallback.
`status [--account a]` counts videos and lists the rendered ones still untagged or stale.
`prepare [--account a] [--all] [--size 12]` makes a contact sheet (JPEG, 8 frames) per video to tag and writes
chunks of video records to `<cache>/map/in/chunk-NN.json`; an agent tags each chunk (one value per field, a
quote, a channel) into the matching `<cache>/map/out/chunk-NN.json`.
`tag <file>...` validates those files and stores the tags in each account's `tags.json`; nothing is written when
any record has a problem.
`show [--account a] [--rows dim --cols dim]` prints the map (dims, items, totals) or the matrix of two dims.
"""

from __future__ import annotations

import html
import json
import re
import shutil
import subprocess
from pathlib import Path

from .. import contentmap, model, paths, tags
from ..errors import RalphyError
from . import Output

SHEET_SECONDS_TIMEOUT = 180
_DROP = re.compile(r"<(script|style|svg)\b.*?</\1\s*>|<!--.*?-->", re.S | re.I)
_TAG = re.compile(r"<[^>]*>")


def _probe_durations(items: list[model.Content]) -> dict[str, float | None]:
    from ..panel.media import Probes

    renders = {c.id: c.render_file for c in items if c.render_file.is_file()}
    probed = Probes(paths.cache_dir()).many(list(renders.values()))
    return {cid: (probed.get(path) or {}).get("duration") for cid, path in renders.items()}


def run_schema(args) -> Output:
    schema = tags.load_schema()
    lines = []
    for field in schema["fields"]:
        lines.append(f"{field['id']} — {field['label']}: {field['hint']}".rstrip(": ").rstrip())
        lines.extend(f"  - {value}: {field['hints'][value]}" for value in field["values"])
        lines.append(f"  - fallback: {field['fallback']}")
    lines.append("channels:")
    lines.extend(f"  - {name}: {hint}" for name, hint in schema["channels"].items())
    return Output(schema, "\n".join(lines))


def run_status(args) -> Output:
    m = contentmap.build(paths.home(), None, args.account)
    rendered = {i["id"] for i in m["items"] if (paths.home() / i["account"] / model.VIDEOS_DIR / i["folder"]
                                                / model.RENDER_FILE).is_file()}
    items = [i for i in m["items"] if i["id"] in rendered]
    data = {
        "videos": m["totals"]["videos"], "rendered": len(rendered),
        "tagged": m["totals"]["tagged"],
        "stale": [i["id"] for i in items if i["tag_state"] == "stale"],
        "untagged": [i["id"] for i in items if i["tag_state"] == "untagged"],
        "published": m["totals"]["published"], "with_numbers": m["totals"]["with_numbers"],
        "as_of": m["as_of"],
    }
    text = (f"{data['videos']} videos, {data['rendered']} rendered, {data['tagged']} tagged, "
            f"{len(data['stale'])} stale, {len(data['untagged'])} untagged; "
            f"{data['published']} published, {data['with_numbers']} with numbers (as of {data['as_of'] or 'never'})")
    return Output(data, text)


def _about(account: model.Account) -> str:
    for line in account.body.splitlines():
        text = line.strip()
        if text and not text.startswith("#"):
            return text[:300]
    return ""


def _composition_text(path: Path) -> str:
    try:
        source = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    text = html.unescape(_TAG.sub(" ", _DROP.sub(" ", source)))
    return " ".join(text.split())[:1200]


def _make_sheet(content: model.Content, sheet: Path, duration: float | None) -> str | None:
    """Make the contact sheet unless a fresh one exists; returns a reason when it cannot be made."""
    render = content.render_file
    if sheet.is_file() and sheet.stat().st_mtime >= render.stat().st_mtime:
        return None
    if not duration or duration <= 0:
        return "the render has no readable duration"
    sheet.parent.mkdir(parents=True, exist_ok=True)
    command = ["ffmpeg", "-v", "error", "-y", "-i", str(render), "-vf",
               f"fps=8/{duration},scale=270:-2,tile=4x2:margin=6:padding=6:color=0x808080",
               "-frames:v", "1", str(sheet)]
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=SHEET_SECONDS_TIMEOUT)
    except (OSError, subprocess.SubprocessError) as exc:
        return f"ffmpeg failed: {exc}"
    if result.returncode != 0 or not sheet.is_file():
        return f"ffmpeg failed: {(result.stderr or '').strip()[-200:]}"
    return None


def run_prepare(args) -> Output:
    if not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
        raise RalphyError("E_FFMPEG_MISSING", "ffmpeg and ffprobe are needed for contact sheets",
                          "Install ffmpeg (brew install ffmpeg).")
    if args.size < 1:
        raise RalphyError("E_USAGE", "--size must be at least 1", "Use e.g. --size 12.")
    home = paths.home()
    m = contentmap.build(home, None, args.account)
    state = {i["id"]: i["tag_state"] for i in m["items"]}
    accounts = {a.slug: a for a in model.all_accounts_with_inbox(home)}
    chosen = [c for c in model.list_content(home=home)
              if c.id in state and c.render_file.is_file() and (args.all or state[c.id] != "tagged")]
    durations = _probe_durations(chosen)
    cache = paths.cache_dir() / "map"
    for folder in ("in", "out"):
        (cache / folder).mkdir(parents=True, exist_ok=True)
        for old in (cache / folder).glob("chunk-*.json"):
            old.unlink()
    records, skipped = [], []
    for content in chosen:
        sheet = cache / "sheets" / content.account / f"{content.folder}.jpg"
        reason = _make_sheet(content, sheet, durations.get(content.id))
        if reason:
            skipped.append({"id": content.id, "reason": reason})
            continue
        meta, body = content.notes()
        composition = content.path / "index.html"
        records.append({
            "id": content.id, "title": meta.get("title") or content.slug, "account": content.account,
            "account_about": _about(accounts[content.account]) if content.account in accounts else "",
            "duration": durations.get(content.id), "caption": str(meta.get("caption") or ""),
            "notes": body.strip()[:2500],
            "composition_text": _composition_text(composition) if composition.is_file() else "",
            "composition": str(composition) if composition.is_file() else None,
            "render": str(content.render_file), "sheet": str(sheet),
        })
    chunks = []
    for index in range(0, len(records), args.size):
        name = f"chunk-{index // args.size + 1:02d}.json"
        part = records[index:index + args.size]
        path = cache / "in" / name
        path.write_text(json.dumps(part, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        chunks.append({"path": str(path), "out": str(cache / "out" / name), "videos": len(part)})
    data = {"chunks": chunks, "videos": len(records), "skipped": skipped, "schema": "ralphy map schema"}
    lines = [f"{c['path']} ({c['videos']} videos) -> {c['out']}" for c in chunks]
    lines += [f"skipped {s['id']}: {s['reason']}" for s in skipped]
    lines.append("Nothing to tag." if not chunks else
                 "Tag each chunk (see `ralphy map schema`), write the result to its out path, "
                 "then `ralphy map tag <out>`.")
    return Output(data, "\n".join(lines))


def run_tag(args) -> Output:
    records: list = []
    for name in args.files:
        path = Path(name).expanduser()
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise RalphyError("E_BAD_TAGS", f"{path} cannot be read as JSON: {exc}",
                              "Each file is a JSON array of {id, summary, tags} records.") from exc
        if not isinstance(data, list):
            raise RalphyError("E_BAD_TAGS", f"{path} is not a JSON array",
                              "Each file is a JSON array of {id, summary, tags} records.")
        records.extend(data)
    if args.check:
        _, problems = tags.validate(records, paths.home())
        if problems:
            raise RalphyError("E_BAD_TAGS", f"{len(problems)} problem(s) in the tags",
                              "\n".join(problems[:tags.MAX_PROBLEMS_SHOWN]))
        return Output({"checked": len(records), "problems": []}, f"OK: {len(records)} record(s), nothing stored")
    data = tags.store(records, paths.home())
    detail = ", ".join(f"{slug} {n}" for slug, n in data["accounts"].items())
    return Output(data, f"Stored tags for {data['stored']} video(s): {detail}")


def _show_map(m: dict) -> str:
    lines = []
    for dim in m["dims"]:
        counts: dict[str, int] = {}
        for item in m["items"]:
            value = item["t"][dim["id"]]
            for v in value if isinstance(value, list) else [value]:
                counts[v] = counts.get(v, 0) + 1
        shown = " · ".join(f"{v} {counts[v]}" for v in dim["values"] if counts.get(v))
        lines.append(f"{dim['id']}: {shown}")
    t = m["totals"]
    lines.append(f"{t['videos']} videos, {t['rendered']} rendered, {t['tagged']} tagged, {t['stale']} stale, "
                 f"{t['untagged']} untagged; {t['published']} published, {t['with_numbers']} with numbers, "
                 f"median views {t['median_views'] if t['median_views'] is not None else '-'}")
    return "\n".join(lines)


def _show_cells(data: dict) -> str:
    by = {(c["row"], c["col"]): c for c in data["cells"]}
    # placeholder values (untagged, no numbers) only show up when some video sits there
    quiet = {contentmap.NOT_TAGGED, "No data", "Not posted"}
    rows = [r for r in data["row_values"] if r not in quiet or any(by[(r, c)]["videos"] for c in data["col_values"])]
    cols = [c for c in data["col_values"] if c not in quiet or any(by[(r, c)]["videos"] for r in data["row_values"])]
    width = max(len(v) for v in rows)
    header = " " * width + "  " + "  ".join(cols)
    lines = [header]
    for row in rows:
        parts = []
        for col in cols:
            cell = by[(row, col)]
            text = "·" if not cell["videos"] else str(cell["videos"])
            if cell["videos"] and cell["perf"] is not None:
                text += f" {cell['perf']:.1f}×"
            parts.append(text.center(len(col)))
        lines.append(f"{row.ljust(width)}  " + "  ".join(parts))
    return "\n".join(lines)


def run_show(args) -> Output:
    if bool(args.rows) != bool(args.cols):
        raise RalphyError("E_USAGE", "--rows and --cols go together", "Pass both, e.g. --rows format --cols hook.")
    home = paths.home()
    durations = _probe_durations(model.list_content(home=home))
    m = contentmap.build(home, durations, args.account)
    if args.rows:
        data = contentmap.cells(m, args.rows, args.cols)
        return Output(data, _show_cells(data))
    return Output(m, _show_map(m))


def register(subparsers) -> None:
    parser = subparsers.add_parser("map", help="the content map: tag videos, set them against their numbers",
                                   description=__doc__)
    sub = parser.add_subparsers(dest="map_command", metavar="<command>")

    schema = sub.add_parser("schema", help="the tag vocabulary: fields, values, fallbacks")
    schema.set_defaults(handler=run_schema)

    status = sub.add_parser("status", help="how many videos are tagged, stale or untagged")
    status.add_argument("--account", help="only this account (and videos posted to it)")
    status.set_defaults(handler=run_status)

    prepare = sub.add_parser("prepare", help="contact sheets and chunk files for the videos to tag")
    prepare.add_argument("--account", help="only this account (and videos posted to it)")
    prepare.add_argument("--all", action="store_true", help="every rendered video, not only untagged and stale")
    prepare.add_argument("--size", type=int, default=12, help="videos per chunk (default 12)")
    prepare.set_defaults(handler=run_prepare)

    tag = sub.add_parser("tag", help="store tags from JSON files (arrays of {id, summary, tags})")
    tag.add_argument("files", nargs="+", metavar="file", help="a JSON file written for a prepared chunk")
    tag.add_argument("--check", action="store_true", help="only validate; print OK or the problems, store nothing")
    tag.set_defaults(handler=run_tag)

    show = sub.add_parser("show", help="the map, or the matrix of two dims")
    show.add_argument("--account", help="only this account (and videos posted to it)")
    show.add_argument("--rows", help="dim id for the rows of a matrix")
    show.add_argument("--cols", help="dim id for the columns of a matrix")
    show.set_defaults(handler=run_show)
