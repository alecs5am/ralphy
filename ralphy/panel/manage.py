"""Small, reversible library edits. Stable folders keep paths, media and publishing untouched."""

from __future__ import annotations

import re
from pathlib import Path

from .. import files, model
from ..errors import RalphyError
from . import projects
from .series import visible


def _direct(home: Path, rel: str) -> Path:
    path = visible(home, rel)
    if path != home.resolve() / rel:
        raise RalphyError("E_FORBIDDEN", "Edit the original library entry, not a linked folder.")
    return path


def _text(payload: dict, key: str, required: bool = False) -> str:
    value = payload.get(key, "")
    if (not isinstance(value, str) or re.search(r"[\x00-\x1f\x7f\ud800-\udfff]", value)
            or len(value) > 250 or (required and not value.strip())):
        raise RalphyError("E_BAD_REQUEST", f"Use a single line of up to 250 characters for {key}.")
    return value.strip()


def change(home: Path, payload: dict) -> dict:
    kind = payload.get("kind")
    action = payload.get("action")
    if kind not in ("account", "video") or action not in ("create", "edit", "archive", "restore"):
        raise RalphyError("E_BAD_REQUEST", "Choose a library action.")
    if action in ("archive", "restore"):
        updates = {"panel_archived": action == "archive"}
    elif kind == "account":
        updates = {"name": _text(payload, "name", True)}
        for key in ("niche", "schedule"):
            if key in payload:
                updates[key] = _text(payload, key) or None
        if action == "create":
            account = model.create_account(**updates, home=home)
            return {"account": account.slug}
    else:
        updates = {"title": _text(payload, "title", True)}

    slug = _text(payload, "account", True)
    if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", slug) or (kind == "account" and slug == model.INBOX):
        raise RalphyError("E_BAD_REQUEST", "Choose a valid account.")
    path = _direct(home, f"{slug}/account.md")
    if (slug != model.INBOX and not path.is_file()) or model.get_account(slug, home).slug != slug:
        raise RalphyError("E_ACCOUNT_NOT_FOUND", "This account is unavailable.")
    result = {"account": slug}
    if kind == "video":
        _direct(home, f"{slug}/videos")
        if action == "create":
            series_id = _text(payload, "series")
            if series_id and not any(p["id"] == series_id and p["account"] == slug
                                     for p in projects.list_projects(home)):
                raise RalphyError("E_NOT_FOUND", "Choose a series in this account.")
            item, _ = model.create_content(slug, updates["title"], home=home)
            if series_id:
                files.update_frontmatter(item.notes_path, {"series": series_id})
            return {**result, "id": item.id}
        folder = _text(payload, "folder", True)
        if not re.fullmatch(r"\d{3,}-[a-z0-9]+(?:-[a-z0-9]+)*", folder):
            raise RalphyError("E_BAD_REQUEST", "Choose a video.")
        path = _direct(home, f"{slug}/videos/{folder}/notes.md")
        if not path.parent.is_dir():
            raise RalphyError("E_NOT_FOUND", "This video is unavailable.")
        result["id"] = f"{slug}/{folder}"
    with files.locked_dir(path.parent):
        if not path.exists():
            files.write_frontmatter(path, updates, "")
        else:
            files.update_frontmatter(path, updates)
    return result
