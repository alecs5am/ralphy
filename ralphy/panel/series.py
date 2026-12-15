"""Account series and their working files. The panel joins notes and saved selections on demand."""

from __future__ import annotations

import base64
import hashlib
import hmac
import os
import re
from collections import deque
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit

from .. import model
from ..errors import RalphyError
from . import projects
from .media import VIDEO_SUFFIXES, safe_join, within

KINDS = {
    "image": ".png .apng .jpg .jpeg .webp .avif .gif .svg .bmp",
    "video": " ".join(VIDEO_SUFFIXES),
    "audio": ".wav .mp3 .m4a .ogg .opus .flac .aac .weba",
    "model": ".blend .glb .gltf .fbx .obj .stl .ply .usdz .usd .usda .usdc .abc .dae .3ds",
    "web": ".html .htm",
    "deck": ".pdf .ppt .pptx .ppsx .key .odp",
    "document": ".md .txt .docx .rtf .srt .vtt .csv .xlsx",
    "source": ".zip .7z .rar .psd .ai .afdesign .fig .aep .prproj .flp .als .kra .tif .tiff .exr .hdr",
}
BY_EXT = {ext: group for group, extensions in KINDS.items() for ext in extensions.split()}
IGNORE = {"node_modules", "__pycache__", "venv", "site-packages", "bower_components"}
SKIP_SCAN = {"versions", "tmp", "temp", "cache"}
SCAN_LIMIT = 50000
VALID_URL = ("https://", "http://")


def _pretty(key: str) -> str:
    if re.fullmatch(r"[a-z0-9_-]+", key):
        return key.replace("-", " ").replace("_", " ").title()
    return key


def catalog(home: Path, account: str | None = None) -> list[dict]:
    """A saved edit extends a format, so new episodes continue to appear automatically."""
    groups = {}
    for p in projects.list_projects(home):
        if account and p["account"] != account:
            continue
        key = "tag-" + p["format"] if p["format"] else p["id"]
        groups[p["account"], key] = {**p, "key": key, "auto": []}

    named = {(p["account"], name.casefold()): p for p in groups.values() for name in (p["name"], p["id"])}
    assigned = {(p["account"], folder) for p in groups.values() for folder in p["videos"]}
    archived = set()
    for item in model.list_content(account, home=home):
        if not within(item.notes_path.resolve(), home.resolve()):
            continue
        meta, _ = item.notes()
        if meta.get("panel_archived"):
            archived.add((item.account, item.folder))
            continue
        if (item.account, item.folder) in assigned:
            continue
        tag = meta.get("series") or (meta.get("format") if item.account != model.INBOX else None)
        if not isinstance(tag, str) or not tag.strip() or len(tag) > 160:
            continue
        tag = tag.strip()
        key = "tag-" + tag
        group = groups.get((item.account, key)) or named.get((item.account, tag.casefold()))
        if group is None:
            if re.fullmatch(r"[0-9a-f]{16}", tag):
                continue  # a manually created series that has since been removed
            group = {"account": item.account, "id": None, "key": key, "format": tag, "name": _pretty(tag),
                     "items": [], "videos": [], "auto": [], "excluded": []}
            groups[item.account, key] = group
        group["auto"].append(item.folder)

    for p in groups.values():
        members = set(p["videos"]) | (set(p["auto"]) - set(p["excluded"]))
        hidden = [v for v in p["videos"] if (p["account"], v) in archived]
        if hidden:
            p["archived_videos"] = hidden
        p["videos"] = sorted((v for v in members if (p["account"], v) not in archived), reverse=True)
    return list(groups.values())


def visible(home: Path, rel: str) -> Path:
    if not isinstance(rel, str) or ":" in rel or rel.startswith("/") or "\\" in rel:
        raise RalphyError("E_FORBIDDEN", "Choose a path inside the Ralphy home.")
    target = safe_join(home, rel) if rel else home.resolve()
    if target is None or any(p.startswith(".") for p in target.relative_to(home.resolve()).parts):
        raise RalphyError("E_FORBIDDEN", "This path leaves the visible Ralphy home.")
    return target


def stage_url(token: str, rel: str) -> str:
    """An opaque-origin page can load its own local modules, but gets no CORS access to the panel."""
    parent, _, name = rel.rpartition("/")
    encoded = base64.urlsafe_b64encode(parent.encode()).decode().strip("=") or "~"
    signature = hmac.new(token.encode(), encoded.encode(), hashlib.sha256).hexdigest()[:32]
    return f"/stage/{signature}/{encoded}/{quote(name)}"


def stage_file(home: Path, token: str, signature: str, encoded: str, path: str) -> Path:
    expected = hmac.new(token.encode(), encoded.encode(), hashlib.sha256).hexdigest()[:32]
    if not hmac.compare_digest(signature, expected):
        raise RalphyError("E_FORBIDDEN", "Reopen this preview from the panel.")
    parent = "" if encoded == "~" else base64.urlsafe_b64decode(encoded + "==").decode()
    base = visible(home, parent)
    target = visible(base, path)
    if target.is_dir():
        target = visible(target, "index.html")
    if not target.is_file() or target.name == projects.INDEX:
        raise RalphyError("E_NOT_FOUND", "This preview file is missing.")
    return target


def _asset(rel: str, stat: os.stat_result, folder: bool, token: str) -> dict:
    name = rel.rsplit("/", 1)[-1]
    ext = os.path.splitext(name)[1].lower()
    kind = "folder" if folder else BY_EXT.get(ext, "source")
    record = {"path": rel, "name": name, "kind": kind, "size": None if folder else stat.st_size,
              "modified": int(stat.st_mtime * 1000)}
    if kind == "web":
        record["preview"] = stage_url(token, rel)
    return record


def _linked(home: Path, ref: dict, token: str) -> dict:
    rel = ref["path"]
    if rel.startswith(VALID_URL):
        return {**ref, "name": urlsplit(rel).netloc, "kind": "link"}
    try:
        target = visible(home, rel)
        return {**ref, **_asset(rel, target.stat(), target.is_dir(), token)}
    except (OSError, RalphyError):
        return {**ref, "name": rel.rsplit("/", 1)[-1], "kind": "missing"}


def _scan(home: Path, roots: list[str], token: str, *, recursive: bool,
          models_only: bool = False) -> tuple[list[dict], bool]:
    """Breadth first across episodes. No probing, thumbnail reads or version trees during the scan."""
    queue = deque(roots)
    result = []
    visited = 0
    while queue:
        rel = queue.popleft()
        try:
            path = visible(home, rel)
            with os.scandir(path) as entries:
                for entry in entries:
                    visited += 1
                    if recursive and visited > SCAN_LIMIT:
                        return result, True
                    name = entry.name
                    if name.startswith(".") or name in IGNORE or name.endswith(".lock"):
                        continue
                    if not rel and name == projects.INDEX:
                        continue
                    if entry.is_symlink() or getattr(os.path, "isjunction", lambda _: False)(entry.path):
                        continue
                    child = f"{rel}/{name}" if rel else name
                    try:
                        folder = entry.is_dir(follow_symlinks=False)
                        if recursive:
                            if folder:
                                if name.lower() not in SKIP_SCAN:
                                    queue.append(child)
                                continue
                            if rel in roots and name in (model.NOTES_FILE, model.RENDER_FILE, "index.html"):
                                continue
                            kind = BY_EXT.get(os.path.splitext(name)[1].lower())
                            if not kind or (models_only and kind != "model"):
                                continue
                        if folder or entry.is_file(follow_symlinks=False):
                            result.append(_asset(child, entry.stat(follow_symlinks=False), folder, token))
                    except OSError:
                        continue
        except (OSError, RalphyError):
            if not recursive:
                raise RalphyError("E_NOT_FOUND", "This folder is unavailable.") from None
    return result, False


def browse(home: Path, rel: str, token: str) -> list[dict]:
    visible(home, rel)
    rows, _ = _scan(home, [rel], token, recursive=False)
    return sorted(rows, key=lambda a: (a["kind"] != "folder", a["name"].casefold()))


def assets(home: Path, account: str, key: str, token: str) -> dict:
    if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", account) or not key:
        raise RalphyError("E_BAD_REQUEST", "Choose an account and series.")
    if account != model.INBOX and not visible(home, f"{account}/account.md").is_file():
        raise RalphyError("E_ACCOUNT_NOT_FOUND", "This account is unavailable.")
    if key == "models":
        return _models(home, account, token)
    if key.startswith("video-"):
        folder = key.removeprefix("video-")
        if not any(item.folder == folder for item in model.list_content(account, home)):
            raise RalphyError("E_NOT_FOUND", "This video is no longer available.")
        group = {"items": [], "videos": [folder]}
    else:
        group = next((p for p in catalog(home, account) if p["key"] == key), None)
        if group is None:
            raise RalphyError("E_NOT_FOUND", "This series no longer exists.")
    roots = [f"{account}/videos/{folder}" for folder in group["videos"]]
    result = {}
    for i, ref in enumerate(group["items"]):
        result[ref["path"]] = {**_linked(home, ref, token), "pin": i}
    for root in roots:
        try:
            path = visible(home, f"{root}/notes.md")
            if not path.is_file():
                continue
            meta, _ = model.Content(account, root.rsplit("/", 1)[-1], path.parent).notes()
        except (OSError, RalphyError):
            continue
        extra = meta.get("artifacts")
        for path in extra if isinstance(extra, list) else []:
            if isinstance(path, str) and path not in result and not path.startswith(VALID_URL):
                row = _linked(home, {"path": path}, token)
                if row["kind"] != "missing":
                    result[path] = {**row, "episode": root.rsplit("/", 1)[-1]}
    rows, truncated = _scan(home, roots, token, recursive=True)
    for row in rows:
        path = row["path"]
        result.setdefault(path, row)["episode"] = path.split("/")[2]
    folders = [row["path"] for row in result.values() if row["kind"] == "folder"]
    if folders:
        nested, limited = _scan(home, folders, token, recursive=True, models_only=True)
        truncated |= limited
        for row in nested:
            result.setdefault(row["path"], row)
    return {"assets": list(result.values()), "truncated": truncated}


def _models(home: Path, account: str, token: str) -> dict:
    """Scan once for the account gallery, including loose videos and explicitly linked locations."""
    roots: dict[str, set[str]] = {}
    models: dict[str, dict] = {}
    members: dict[str, set[str]] = {}

    def include(row: dict, groups: set[str]) -> None:
        rel = row["path"]
        if row["kind"] == "folder":
            roots.setdefault(rel, set()).update(groups)
        elif row["kind"] == "model":
            item = models.setdefault(rel, {**row, "series": []})
            item["series"] = sorted(set(item["series"]) | groups)

    for group in catalog(home, account):
        for folder in group["videos"]:
            members.setdefault(folder, set()).add(group["key"])
        for ref in group["items"]:
            include(_linked(home, ref, token), {group["key"]})
    for video in model.list_content(account, home=home):
        if not within(video.notes_path.resolve(), home.resolve()):
            continue
        meta, _ = video.notes()
        if meta.get("panel_archived"):
            continue
        groups = members.get(video.folder, set())
        roots.setdefault(f"{account}/videos/{video.folder}", set()).update(groups)
        extra = meta.get("artifacts")
        for path in extra if isinstance(extra, list) else []:
            if isinstance(path, str) and not path.startswith(VALID_URL):
                include(_linked(home, {"path": path}, token), groups)
    rows, truncated = _scan(home, list(roots), token, recursive=True, models_only=True)
    for row in rows:
        parent = row["path"].rpartition("/")[0]
        while parent:
            if parent in roots:
                include(row, roots[parent])
            parent = parent.rpartition("/")[0]
    return {"assets": list(models.values()), "truncated": truncated}


def companion(home: Path, path: Path) -> Path | None:
    """Prefer a sibling render to a generic Blender startup thumbnail."""
    stem = path.stem
    options = [path.with_name(f"{stem}{suffix}") for suffix in
               (".jpg", ".png", ".webp", "-preview.jpg", "-preview.png", "0.png", ".mp4", "-preview.mp4")]
    if path.suffix.lower() in (".html", ".htm"):
        with path.open("rb") as handle:
            first = handle.read(65536).decode("utf-8", errors="ignore")
        for src in re.findall(r"""<img\b[^>]*?\bsrc=["']([^"']{1,512})["']""", first, re.I)[:5]:
            if not re.match(r"[a-z]+:|[/\\]", src, re.I):
                options.append(path.parent / unquote(src.split("?")[0]))
    elif BY_EXT.get(path.suffix.lower()) == "model":
        # A collection can mirror its model subfolders under Renders.
        options += [path.parent.parent / "Renders" / f"{stem}.png",
                    path.parent.parent.parent / "Renders" / path.parent.name / f"{stem}.png",
                    path.parent / "models.jpg"]
    if path.suffix.lower() in (".html", ".htm", ".blend"):
        options += [path.parent / "cover.jpg", path.parent / "preview.jpg"]
    for candidate in options:
        if BY_EXT.get(candidate.suffix.lower()) not in ("image", "video") or not within(candidate, home):
            continue
        try:
            target = visible(home, candidate.relative_to(home).as_posix())
            if target.is_file():
                return target
        except (OSError, RalphyError):
            continue
    return None
