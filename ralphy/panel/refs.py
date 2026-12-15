"""References for the panel's References page: every pulled ref of every account, with the owner's review.

A ref is a folder `<account>/refs/<slug>/` holding `source.mp4` and/or `source.json` (written by `tools/pull.py`).
The owner's review lives beside them in `<account>/refs/review.json`, written only by the panel:

    {"version": 1,
     "refs": {"<slug>": {"status": "pick" | "skip" | null, "rubric": "Specimen" | ... | null,
                          "tags": ["ascii", ...], "comments": [{"at": "<iso>", "text": "..."}],
                          "updated_at": "<iso>"}}}

`status` and `rubric` are the owner's choice, `comments` the owner's words, newest last. `tags` are labels an
agent may set (what kind of reference it is); the page filters by them. Agents read the file to see what the
owner picked and said. A ref with nothing left in its entry drops out of the file.

Deleting a ref erases its folder and its entry. Its source URL is kept in a top-level `"deleted": {"<slug>":
"<url>"}` map, so an agent pulling references again can skip what the owner threw out.
"""

from __future__ import annotations

import json
import os
import re
import secrets
import shutil
import time
from pathlib import Path

from .. import files, model
from ..errors import RalphyError
from .media import file_url, poster_url

REVIEW_FILE = "review.json"
DELETING = ".deleting-"  # a ref folder renamed on its way out; list_refs skips dot folders
STATUSES = ("pick", "skip")
MAX_COMMENT = 2000
MAX_COMMENTS = 200
MAX_TAGS = 12
_SLUG = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,159}$")


def review_path(account: model.Account) -> Path:
    return account.path / model.REFS_DIR / REVIEW_FILE


def read_review(account: model.Account) -> dict[str, dict]:
    """The `refs` map of the account's review file; an unreadable file reads as empty, never raises."""
    path = review_path(account)
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    refs = payload.get("refs") if isinstance(payload, dict) else None
    return refs if isinstance(refs, dict) else {}


def _meta(folder: Path) -> dict:
    try:
        payload = json.loads((folder / "source.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return payload if isinstance(payload, dict) else {}


def _num(value):
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def _clean_review(entry: dict | None) -> dict:
    entry = entry if isinstance(entry, dict) else {}
    comments = [c for c in entry.get("comments") or [] if isinstance(c, dict) and str(c.get("text") or "").strip()]
    return {
        "status": entry.get("status") if entry.get("status") in STATUSES else None,
        "rubric": str(entry["rubric"]) if entry.get("rubric") else None,
        "tags": [str(t) for t in entry.get("tags") or [] if str(t).strip()][:MAX_TAGS],
        "comments": [{"at": c.get("at"), "text": str(c["text"])} for c in comments],
        "updated_at": entry.get("updated_at"),
    }


_VIDEO_BY = re.compile(r"^(?:Video|Reel|Post) by @?([A-Za-z0-9._]{1,40})$")
PROFILE_URLS = {"instagram": "https://www.instagram.com/{}/", "tiktok": "https://www.tiktok.com/@{}"}


def handle_of(meta: dict) -> str | None:
    """The author's handle: yt-dlp gives Instagram's numeric id as `author_id` and the display name as `author`,
    while the title reads "Video by <handle>"; an `author_url` or a non-numeric id names it too."""
    found = _VIDEO_BY.match(str(meta.get("title") or "").strip())
    if found:
        return found.group(1)
    url = str(meta.get("author_url") or "").rstrip("/")
    if url:
        return url.rsplit("/", 1)[-1].lstrip("@") or None
    author_id = str(meta.get("author_id") or "").strip()
    if author_id and not author_id.isdigit():
        return author_id.lstrip("@")
    return None


def ref_entry(account: model.Account, folder: Path, home: Path, review: dict | None) -> dict:
    meta = _meta(folder)
    video = folder / "source.mp4"
    has_video = video.is_file()
    liked = meta.get("liked") if isinstance(meta.get("liked"), dict) else {}
    handle = handle_of(meta)
    platform = str(meta.get("platform") or "")
    profile = meta.get("author_url") or (PROFILE_URLS[platform].format(handle) if handle and platform in PROFILE_URLS
                                         else None)
    return {
        "id": f"{account.slug}/{folder.name}",
        "account": account.slug,
        "slug": folder.name,
        "path": str(folder),
        "video": file_url(video, home) if has_video else None,
        "poster": poster_url(video, home) if has_video else None,
        "url": meta.get("webpage_url") or meta.get("url"),
        "platform": meta.get("platform"),
        "handle": handle,
        "author": meta.get("author") or meta.get("author_id"),
        "author_url": profile,
        "caption": str(meta.get("description") or meta.get("title") or "").strip(),
        "published_at": meta.get("published_at"),
        "duration": _num(meta.get("duration")),
        "views": _num(meta.get("views")),
        "likes": _num(meta.get("likes")),
        "comments": _num(meta.get("comments")),
        "liked_rank": _num(liked.get("rank")),
        "pulled_at": meta.get("pulled_at"),
        "review": _clean_review(review),
    }


def _sort_key(entry: dict):
    rank = entry["liked_rank"]
    return (rank is None, rank if rank is not None else 0, "" if entry["pulled_at"] else "~", entry["id"])


def list_refs(home: Path) -> dict:
    """Every ref folder of every account (liked ones first, in like order), each with its review."""
    out = []
    for account in model.list_accounts(home):
        root = account.path / model.REFS_DIR
        try:
            folders = sorted(p for p in root.iterdir() if p.is_dir() and not p.name.startswith("."))
        except OSError:
            continue
        review = read_review(account)
        for folder in folders:
            if not ((folder / "source.mp4").is_file() or (folder / "source.json").is_file()):
                continue
            out.append(ref_entry(account, folder, home, review.get(folder.name)))
    out.sort(key=_sort_key)
    return {"refs": out, "statuses": list(STATUSES)}


def _text(value, field: str, limit: int) -> str:
    text = str(value or "").strip()
    if len(text) > limit:
        raise RalphyError("E_BAD_REQUEST", f"`{field}` is longer than {limit} characters")
    return text


def _ref_folder(home: Path, account_slug: str, slug: str) -> tuple[model.Account, Path]:
    account = model.get_account(account_slug, home)
    if account.is_inbox or not _SLUG.match(slug or ""):
        raise RalphyError("E_REF_NOT_FOUND", f"No reference {account_slug}/{slug}")
    folder = account.path / model.REFS_DIR / slug
    if not folder.is_dir():
        raise RalphyError("E_REF_NOT_FOUND", f"No reference {account.slug}/{slug}")
    return account, folder


def _read_payload(path: Path) -> dict:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        payload = {}
    if not isinstance(payload, dict) or not isinstance(payload.get("refs"), dict):
        payload = {"version": 1, "refs": {}}
    return payload


def _move(src: Path, dst: Path) -> None:
    """Rename a folder; Windows refuses while a file in it is open (a video still streaming), so retry a little."""
    for attempt in range(15):
        try:
            os.replace(src, dst)
            return
        except PermissionError:
            if attempt == 14:
                raise RalphyError("E_BUSY", f"{src.name} is in use", "Stop the video and try again.") from None
            time.sleep(0.2)


def delete(home: Path, account_slug: str, slug: str) -> dict:
    """Erase a ref's folder and its review entry; its source URL goes to the review file's `deleted` map."""
    account, folder = _ref_folder(home, account_slug, slug)
    root = account.path / model.REFS_DIR
    for leftover in root.glob(f"{DELETING}*"):  # a delete that could not finish erasing before
        shutil.rmtree(leftover, ignore_errors=True)
    meta = _meta(folder)
    going = root / f"{DELETING}{slug}-{secrets.token_hex(3)}"
    path = review_path(account)
    with files.locked(path):
        _move(folder, going)  # one rename: the ref is gone at once, or nothing changed because a file is open
        payload = _read_payload(path)
        payload["refs"].pop(slug, None)
        url = meta.get("webpage_url") or meta.get("url")
        if url:
            deleted = payload.get("deleted") if isinstance(payload.get("deleted"), dict) else {}
            payload["deleted"] = {**deleted, slug: str(url)}
        payload["version"] = 1
        files.atomic_write_text(path, json.dumps(payload, ensure_ascii=False, indent=1) + "\n")
    shutil.rmtree(going, ignore_errors=True)
    return {"id": f"{account.slug}/{slug}", "account": account.slug, "slug": slug}


def update(home: Path, account_slug: str, slug: str, changes: dict) -> dict:
    """Apply the owner's change to one ref's review and return the entry as the page shows it.

    `changes` keys: `status` ("pick", "skip" or null), `rubric` (text or null), `comment` (text to add),
    `delete_comment` (the index of a comment), `tags` (a list of labels). Unknown keys are refused.
    """
    known = {"status", "rubric", "comment", "delete_comment", "tags"}
    unknown = set(changes) - known
    if unknown:
        raise RalphyError("E_BAD_REQUEST", f"Unknown review field(s): {', '.join(sorted(unknown))}")
    account, folder = _ref_folder(home, account_slug, slug)
    if "status" in changes and changes["status"] not in (None, *STATUSES):
        raise RalphyError("E_BAD_REQUEST", "`status` is pick, skip or null")
    rubric = _text(changes.get("rubric"), "rubric", 60) if "rubric" in changes else None
    comment = _text(changes.get("comment"), "comment", MAX_COMMENT) if "comment" in changes else None
    if "comment" in changes and not comment:
        raise RalphyError("E_BAD_REQUEST", "The comment is empty")
    tags = changes.get("tags")
    if tags is not None and (not isinstance(tags, list) or len(tags) > MAX_TAGS):
        raise RalphyError("E_BAD_REQUEST", f"`tags` is a list of at most {MAX_TAGS} labels")

    path = review_path(account)
    with files.locked(path):
        payload = _read_payload(path)
        entry = payload["refs"].get(slug)
        entry = dict(entry) if isinstance(entry, dict) else {}
        if "status" in changes:
            entry["status"] = changes["status"]
        if "rubric" in changes:
            entry["rubric"] = rubric or None
        if tags is not None:
            entry["tags"] = [_text(t, "tag", 30) for t in tags if str(t).strip()]
        comments = [c for c in entry.get("comments") or [] if isinstance(c, dict)]
        if comment:
            if len(comments) >= MAX_COMMENTS:
                raise RalphyError("E_BAD_REQUEST", f"A reference keeps at most {MAX_COMMENTS} comments")
            comments.append({"at": files.utc_now(), "text": comment})
        if "delete_comment" in changes:
            index = changes["delete_comment"]
            if not isinstance(index, int) or isinstance(index, bool) or not 0 <= index < len(comments):
                raise RalphyError("E_BAD_REQUEST", "No comment at that index")
            comments.pop(index)
        entry["comments"] = comments
        entry["updated_at"] = files.utc_now()
        kept = {k: v for k, v in entry.items() if k == "updated_at" or v not in (None, [], "")}
        if set(kept) == {"updated_at"}:
            payload["refs"].pop(slug, None)
        else:
            payload["refs"][slug] = kept
        payload["version"] = 1
        files.atomic_write_text(path, json.dumps(payload, ensure_ascii=False, indent=1) + "\n")
    return ref_entry(account, folder, home, payload["refs"].get(slug))
