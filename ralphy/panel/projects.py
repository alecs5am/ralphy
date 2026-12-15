"""Account formats and series with ordered links to local assets and websites.

Only the index at RALPHY_HOME/projects.json changes. Local targets must be present when
added, but a moved or offline target stays listed and can still be renamed or removed.
The stable format_id links a series to its parent. The older format field is a notes tag,
so changing the parent does not change automatic episode membership.
"""

from __future__ import annotations

import json
import os
import re
import secrets
from pathlib import Path
from urllib.parse import urlsplit

from .. import files, model
from ..errors import RalphyError
from .media import safe_join

INDEX = "projects.json"
_ACTIONS = ("create", "edit", "rename", "videos", "add", "remove", "label", "move", "delete",
            "create-format", "edit-format", "delete-format", "move-video")


def _text(value: object, field: str, limit: int = 160) -> str:
    if not isinstance(value, str) or re.search(r"[\x00-\x1f\x7f\ud800-\udfff]", value):
        raise RalphyError("E_BAD_REQUEST", f"Use plain text for the {field}.")
    value = value.strip()
    if not value and field not in ("label", "format", "format ID"):
        raise RalphyError("E_BAD_REQUEST", f"Enter a {field}.")
    if len(value) > limit:
        raise RalphyError("E_BAD_REQUEST", f"Keep the {field} to {limit} characters or fewer.")
    return value


def _description(value: object) -> str:
    if not isinstance(value, str) or re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\ud800-\udfff]", value):
        raise RalphyError("E_BAD_REQUEST", "Use plain text for the description.")
    if len(value) > 4000:
        raise RalphyError("E_BAD_REQUEST", "Keep the description to 4,000 characters or fewer.")
    return value.strip()


def _path(value: object, home: Path | None = None) -> str:
    """Normalize a reference without resolving it. A stored path is always relative or HTTP(S)."""
    raw = _text(value, "path", 8192)
    if raw.lower().startswith(("https://", "http://")):
        try:
            url = urlsplit(raw)
            if (not url.hostname or url.username is not None or url.port == 0
                    or re.search(r'[\s\\<>"\x60]', raw)):
                raise ValueError
        except ValueError:
            raise RalphyError("E_BAD_REQUEST", "Enter a valid website URL without credentials.") from None
        return url._replace(netloc=url.netloc.lower()).geturl()

    # Explorer's Copy as path includes quotes and backslashes.
    local = Path(raw.strip('"').replace("\\", "/"))
    if local.is_absolute() and home is not None and local.is_relative_to(home.absolute()):
        local = local.relative_to(home.absolute())
    if (local.anchor or not local.parts or ":" in str(local) or any(p.startswith(".") for p in local.parts)
            or local in (Path(INDEX), Path(INDEX + ".lock"))):
        raise RalphyError("E_FORBIDDEN", "Choose a file or folder inside the Ralphy home, or an HTTP(S) link.")
    return local.as_posix()


def _key(path: str) -> str:
    return path if path.startswith(("http://", "https://")) else os.path.normcase(path)


def _cover(path: str, home: Path | None = None) -> str:
    rel = _path(path, home)
    if rel.startswith(("http://", "https://")) or Path(rel).suffix.lower() not in (
        ".jpg", ".jpeg", ".png", ".webp", ".avif", ".gif",
    ):
        raise RalphyError("E_BAD_REQUEST", "Use a local JPG, PNG, GIF, AVIF or WebP preview.")
    if home is not None:
        target = safe_join(home, rel)
        if (not target or not target.is_file()
                or any(p.startswith(".") for p in target.relative_to(home.resolve()).parts)):
            raise RalphyError("E_NOT_FOUND", "Choose a preview image in the library.")
    return rel


def _account(value: object) -> str:
    if not isinstance(value, str) or not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", value):
        raise RalphyError("E_BAD_REQUEST", "Choose an account.")
    return value


def _require_account(home: Path, slug: str) -> Path:
    root = safe_join(home, slug)
    if root and root != home.resolve():
        if slug == model.INBOX:
            videos = safe_join(root, model.VIDEOS_DIR)
            if videos and videos.is_dir():
                return root
        else:
            info = safe_join(root, model.ACCOUNT_FILE)
            if info and info.is_file() and model.get_account(slug, home).slug == slug:
                return root
    raise RalphyError("E_ACCOUNT_NOT_FOUND", f"No account {slug} in the Ralphy home.")


def _folders(value: object) -> list[str]:
    if not isinstance(value, list) or any(
        not isinstance(v, str) or not re.fullmatch(r"\d{3,}-[a-z0-9]+(?:-[a-z0-9]+)*", v) for v in value
    ):
        raise RalphyError("E_BAD_REQUEST", "Supply a list of video folder names.")
    return list(dict.fromkeys(value))


def _set_videos(home: Path, account: Path, project: dict, payload: dict) -> None:
    """Keep manual additions and exclusions separate from automatic format membership."""
    slug = project["account"]
    defaults = {} if payload["action"] == "videos" else project
    videos = _folders(payload.get("videos", defaults.get("videos")))
    excluded = _folders(payload.get("excluded", defaults.get("excluded")))
    if set(videos).intersection(excluded):
        raise RalphyError("E_BAD_REQUEST", "A video cannot be both included and excluded.")
    if videos or excluded:
        root = safe_join(account, model.VIDEOS_DIR)
        if root is None:
            raise RalphyError("E_FORBIDDEN", "The videos folder leaves the account.")
        available = {item.folder for item in model.list_content(slug, home)}
        for folder in videos + excluded:
            if folder not in available or safe_join(root, folder) is None:
                raise RalphyError("E_CONTENT_NOT_FOUND", f"No video {folder} in {slug}.")
    project.update(videos=videos, excluded=excluded)


def _parent(value: object, account: str, formats: list[dict]) -> str:
    key = _text("" if value is None else value, "format ID")
    if key and not any(f["id"] == key and f["account"] == account for f in formats):
        raise RalphyError("E_BAD_REQUEST", "Choose a format from this account.")
    return key


def _read(home: Path) -> dict:
    """Read the index without scanning the referenced folders. Refuse to overwrite a broken index."""
    path = home / INDEX
    if path.is_symlink():
        raise RalphyError("E_FORBIDDEN", "The project index cannot be a symbolic link.")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        projects = data["projects"]
        formats = data.setdefault("formats", [])
        if data["version"] != 1 or not isinstance(projects, list) or not isinstance(formats, list):
            raise ValueError
        ids = set()
        for entry in formats + projects:
            identifier = _text(entry["id"], "ID")
            if identifier in ids:
                raise ValueError
            ids.add(identifier)
            _account(entry["account"])
            _text(entry["name"], "name")
            entry["description"] = _description(entry.get("description", ""))
        for project in projects:
            if not isinstance(project["items"], list):
                raise ValueError
            _text(project["updated_at"], "timestamp")
            _text(project["format"], "format")
            project["format_id"] = _parent(project.get("format_id"), project["account"], formats)
            _folders(project["videos"])
            _folders(project["excluded"])
            for item in project["items"]:
                item["path"] = _path(item["path"])
                item["label"] = _text(item.get("label", ""), "label")
                if "cover" in item:
                    item["cover"] = _cover(item["cover"])
        projects.sort(key=lambda project: project["updated_at"], reverse=True)
        return data
    except FileNotFoundError:
        return {"version": 1, "projects": [], "formats": []}
    except (ValueError, KeyError, TypeError, RalphyError):
        raise RalphyError("E_PROJECTS", f"Check the format of {path}. No changes were saved.") from None


def list_projects(home: Path) -> list[dict]:
    return _read(home)["projects"]


def list_formats(home: Path) -> list[dict]:
    return _read(home)["formats"]


def _add(home: Path, items: list[dict], incoming: object, *, previous: list[dict] | None = None) -> None:
    if not isinstance(incoming, list):
        raise RalphyError("E_BAD_REQUEST", "Supply a list of series items.")
    root = home.resolve()
    seen = {_key(item["path"]) for item in items}
    existing = {_key(item["path"]) for item in previous or []}
    for item in incoming:
        if not isinstance(item, dict):
            raise RalphyError("E_BAD_REQUEST", "Each item needs a path and an optional label.")
        path = _path(item.get("path"), home)
        label = _text(item.get("label", ""), "label")
        key = _key(path)
        if key in seen:
            continue
        if not path.startswith(("http://", "https://")):
            target = safe_join(root, path)
            if (target in (None, root, root / INDEX, root / (INDEX + ".lock"))
                    or any(p.startswith(".") for p in target.relative_to(root).parts)):
                raise RalphyError("E_FORBIDDEN", "That path leaves the visible Ralphy home.")
            if key not in existing and not (target.is_file() or target.is_dir()):
                raise RalphyError("E_NOT_FOUND", f"No file or folder at {path}.")
        items.append({"path": path, "label": label,
                      **({"cover": _cover(item["cover"], home)} if item.get("cover") else {})})
        seen.add(key)


def _edit_item(home: Path, items: list[dict], payload: dict) -> None:
    key = _key(_path(payload.get("path"), home))
    item = next((i for i in items if _key(i["path"]) == key), None)
    if item is None:
        raise RalphyError("E_NOT_FOUND", "This item is no longer in the series.")
    if payload["action"] == "label":
        item["label"] = _text(payload.get("label"), "label")
        if "cover" in payload:
            if payload["cover"]:
                item["cover"] = _cover(payload["cover"], home)
            else:
                item.pop("cover", None)
    elif payload["action"] == "remove":
        items.remove(item)
    else:
        index = payload.get("index")
        if type(index) is not int or not 0 <= index < len(items):
            raise RalphyError("E_BAD_REQUEST", "Choose a position within the series.")
        items.remove(item)
        items.insert(index, item)


def _update(home: Path, data: dict, payload: dict) -> dict | None:
    is_format = payload["action"].endswith("-format")
    action = payload["action"].removesuffix("-format")
    kind = "format" if is_format else "series"
    records = data["formats"] if is_format else data["projects"]
    if action == "create":
        entry = {"id": secrets.token_hex(8), "account": _account(payload.get("account"))}
        if not is_format:
            tag = _text(payload.get("format", ""), "format")
            if tag and any(p["account"] == entry["account"] and p["format"] == tag for p in records):
                raise RalphyError("E_EXISTS", "This account already has a series for that tag.")
            entry.update(format=tag, items=[], videos=[], excluded=[])
    else:
        entry = next((record for record in records if record["id"] == payload.get("id")), None)
        if entry is None or payload.get("account", entry["account"]) != entry["account"]:
            raise RalphyError("E_NOT_FOUND", f"This {kind} no longer exists.")
        records.remove(entry)

    if action == "delete":
        if is_format:
            for project in data["projects"]:
                if project["format_id"] == entry["id"]:
                    project.update(format_id="", updated_at=files.utc_now())
        return None

    slug = entry["account"]
    account = _require_account(home, slug)
    if action == "move-video":
        folder = _folders([payload.get("folder")])[0]
        _set_videos(home, account, entry, {"action": "videos", "videos": [*entry["videos"], folder],
                                           "excluded": [v for v in entry["excluded"] if v != folder]})
        for other in records:
            if other["account"] == slug and folder in other["videos"]:
                other["videos"].remove(folder)
    if action in ("create", "edit", "rename"):
        name = _text(payload.get("name", entry.get("name") if action == "edit" else None), f"{kind} name")
        if any(r["account"] == slug and r["name"].casefold() == name.casefold() for r in records):
            raise RalphyError("E_EXISTS", f"This account already has a {kind} named {name}.")
        entry["name"] = name
        if action != "rename":
            entry["description"] = _description(payload.get("description", entry.get("description", "")))

    if not is_format:
        if action in ("create", "edit"):
            entry["format_id"] = _parent(payload.get("format_id", entry.get("format_id")), slug, data["formats"])
            if "items" in payload:
                previous = entry["items"]
                entry["items"] = []
                _add(home, entry["items"], payload["items"], previous=previous)
        if action == "videos" or (action in ("create", "edit") and ("videos" in payload or "excluded" in payload)):
            _set_videos(home, account, entry, payload)
        elif action == "add":
            _add(home, entry["items"], payload.get("items"))
        elif action in ("label", "remove", "move"):
            _edit_item(home, entry["items"], payload)
        entry["updated_at"] = files.utc_now()
    records.insert(0, entry)
    return entry


def change(home: Path, payload: dict) -> dict | None:
    """Apply one mutation under the index lock. Return the series or format, or None on deletion."""
    action = payload.get("action")
    if action not in _ACTIONS:
        raise RalphyError("E_BAD_REQUEST", "Unknown project action.")
    path = home / INDEX
    if (home / (INDEX + ".lock")).is_symlink():
        raise RalphyError("E_FORBIDDEN", "The project lock cannot be a symbolic link.")
    with files.locked(path):
        data = _read(home)
        result = _update(home, data, payload)
        files.atomic_write_text(path, json.dumps(data, ensure_ascii=False, indent=2) + "\n")
        return result
