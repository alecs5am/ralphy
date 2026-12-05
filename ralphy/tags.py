"""The content map's tag vocabulary (`map_schema.yaml`) and the per-account tag store (`<account>/tags.json`).

Agents tag a video with one value per schema field, a quote that proves it and the channel the quote came from.
`validate` checks a batch against the schema, `store` writes it atomically per account, and `state` says whether
a video's stored tags are current, outdated (the render or the schema changed since) or missing.
"""

from __future__ import annotations

import json
from functools import cache
from pathlib import Path

import yaml

from . import files, model
from .errors import RalphyError

SCHEMA_PATH = Path(__file__).with_name("map_schema.yaml")
MAX_QUOTE = 240
MAX_SUMMARY_WORDS = 30
MAX_PROBLEMS_SHOWN = 25
RENDER_TOLERANCE = 1.0  # seconds a render may be newer than the tags before they count as stale


def _bad(message: str) -> RalphyError:
    return RalphyError("E_BAD_SCHEMA", f"{SCHEMA_PATH.name}: {message}", f"Fix {SCHEMA_PATH}.")


def _value(entry, field_id: str) -> tuple[str, str]:
    """`[value, hint]` from the schema (hints are quoted in the YAML, so their commas stay inside)."""
    if not isinstance(entry, list) or len(entry) != 2 or not all(isinstance(x, str) for x in entry):
        raise _bad(f"field '{field_id}' has a value that is not [value, \"hint\"]: {entry!r}")
    return entry[0].strip(), entry[1].strip()


@cache
def load_schema() -> dict:
    """`{"version", "channels", "fields": [{id, label, group, hint, values, hints, fallback}]}`."""
    try:
        raw = yaml.safe_load(SCHEMA_PATH.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        raise _bad(f"cannot be read: {exc}") from exc
    if not isinstance(raw, dict) or not isinstance(raw.get("version"), int):
        raise _bad("needs an integer `version`")
    channels = raw.get("channels")
    if not isinstance(channels, dict) or not channels:
        raise _bad("needs `channels`")
    fields, seen = [], set()
    for item in raw.get("fields") or []:
        fid = str(item.get("id") or "")
        if not fid or fid in seen:
            raise _bad(f"missing or duplicate field id '{fid}'")
        seen.add(fid)
        values, hints = [], {}
        for entry in item.get("values") or []:
            value, hint = _value(entry, fid)
            if value in hints:
                raise _bad(f"field '{fid}' repeats the value '{value}'")
            values.append(value)
            hints[value] = hint
        fallback = str(item.get("fallback") or "")
        if not values or not fallback:
            raise _bad(f"field '{fid}' needs values and a fallback")
        if fallback in hints:
            raise _bad(f"field '{fid}': the fallback '{fallback}' is also a value")
        fields.append({"id": fid, "label": str(item.get("label") or fid), "group": str(item.get("group") or ""),
                       "hint": str(item.get("hint") or ""), "values": values, "hints": hints,
                       "fallback": fallback})
    if not fields:
        raise _bad("needs `fields`")
    return {"version": raw["version"], "channels": {str(k): str(v) for k, v in channels.items()}, "fields": fields}


def read_tags(account_path: Path) -> dict[str, dict]:
    """Folder name -> stored record from `<account>/tags.json`; a missing file is `{}`."""
    path = account_path / model.TAGS_FILE
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as exc:
        raise RalphyError("E_BAD_TAGS_FILE", f"{path} is not valid JSON: {exc}",
                          f"Fix or delete {path}, then run `ralphy map prepare --all` and tag again.") from exc
    videos = data.get("videos") if isinstance(data, dict) else None
    if not isinstance(videos, dict):
        raise RalphyError("E_BAD_TAGS_FILE", f"{path} has no `videos` object",
                          f"Fix or delete {path}, then run `ralphy map prepare --all` and tag again.")
    return {str(k): v for k, v in videos.items() if isinstance(v, dict)}


def _check_tag(fid: str, tag, field: dict, channels: dict) -> list[str]:
    if not isinstance(tag, list) or len(tag) != 3 or not all(isinstance(x, str) for x in tag):
        return [f"{fid}: must be [value, quote, channel] (three strings)"]
    value, quote, channel = tag
    if value == field["fallback"]:
        return []
    if value not in field["values"]:
        return [f"{fid}: '{value}' is not one of {field['values']} or the fallback '{field['fallback']}'"]
    problems = []
    if not quote.strip():
        problems.append(f"{fid}: the quote is empty")
    elif len(quote) > MAX_QUOTE:
        problems.append(f"{fid}: the quote is {len(quote)} characters, the limit is {MAX_QUOTE}")
    if channel not in channels:
        problems.append(f"{fid}: channel '{channel}' is not one of {sorted(channels)}")
    return problems


def validate(records: list, home: Path) -> tuple[list[tuple[model.Content, dict]], list[str]]:
    """`(valid (content, record) pairs, problems)`; a record with any problem is left out of the pairs."""
    schema = load_schema()
    fields = {f["id"]: f for f in schema["fields"]}
    good: list[tuple[model.Content, dict]] = []
    problems: list[str] = []
    seen: set[str] = set()
    for index, record in enumerate(records):
        if not isinstance(record, dict):
            problems.append(f"record {index}: not an object")
            continue
        rid = record.get("id")
        if not isinstance(rid, str) or not rid.strip():
            problems.append(f"record {index}: `id` is missing")
            continue
        found: list[str] = []
        try:
            content = model.resolve_content(rid, home)
        except RalphyError as exc:
            problems.append(f"{rid}: {exc.message}")
            continue
        if content.id in seen:
            problems.append(f"{rid}: appears twice in the batch")
            continue
        seen.add(content.id)
        summary = record.get("summary")
        if not isinstance(summary, str) or not summary.strip():
            found.append("summary is missing or empty")
        elif len(summary.split()) > MAX_SUMMARY_WORDS:
            found.append(f"summary has {len(summary.split())} words, the limit is {MAX_SUMMARY_WORDS}")
        tags = record.get("tags")
        if not isinstance(tags, dict):
            found.append("`tags` must be an object of field id -> [value, quote, channel]")
            tags = {}
        for fid in fields:
            if fid not in tags:
                found.append(f"{fid}: missing")
        for fid, tag in tags.items():
            if fid not in fields:
                found.append(f"{fid}: unknown field")
            else:
                found.extend(_check_tag(fid, tag, fields[fid], schema["channels"]))
        problems.extend(f"{rid}: {text}" for text in found)
        if not found:
            good.append((content, record))
    return good, problems


def _render_time(content: model.Content) -> float | None:
    try:
        return content.render_file.stat().st_mtime
    except OSError:
        return None


def store(records: list, home: Path) -> dict:
    """Validate, then write every record into its account's `tags.json`. Nothing is written on any problem."""
    good, problems = validate(records, home)
    if problems:
        raise RalphyError("E_BAD_TAGS", f"{len(problems)} problem(s) in the tags",
                          "\n".join(problems[:MAX_PROBLEMS_SHOWN]))
    version = load_schema()["version"]
    by_account: dict[Path, list[tuple[model.Content, dict]]] = {}
    for content, record in good:
        by_account.setdefault(content.account_path, []).append((content, record))
    counts: dict[str, int] = {}
    for account_path, pairs in by_account.items():
        target = account_path / model.TAGS_FILE
        with files.locked(target):
            current = read_tags(account_path)
            for content, record in pairs:
                mtime = _render_time(content)
                current[content.folder] = {
                    "tagged_at": files.utc_now(),
                    "render_at": files.iso_time(mtime) if mtime is not None else None,
                    "schema": version,
                    "summary": record["summary"].strip(),
                    "tags": {fid: list(record["tags"][fid]) for fid in record["tags"]},
                }
            payload = {"schema": version, "videos": dict(sorted(current.items()))}
            files.atomic_write_text(target, json.dumps(payload, ensure_ascii=False, indent=1) + "\n")
        counts[pairs[0][0].account] = len(pairs)
    return {"stored": len(good), "accounts": counts}


def _parse_time(value) -> float | None:
    from datetime import datetime

    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def state(content: model.Content, record: dict | None) -> str:
    """`untagged`, `stale` (the schema or the render changed since tagging) or `tagged`."""
    if record is None:
        return "untagged"
    if record.get("schema") != load_schema()["version"]:
        return "stale"
    mtime = _render_time(content)
    if mtime is None:
        return "tagged"
    tagged = _parse_time(record.get("render_at"))
    if tagged is None or mtime - tagged > RENDER_TOLERANCE:
        return "stale"
    return "tagged"
