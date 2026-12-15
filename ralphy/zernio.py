"""Zernio: the official platform APIs (Instagram, TikTok, YouTube, ...) behind one key, from zernio.com.

Ralphy uses it for three things, all optional (nothing here runs without `ZERNIO_API_KEY` in `keys.env`):

- Numbers: `sync_stats` reads every connected account's post analytics and appends a snapshot to the Ralphy
  account's `stats.csv` (views, likes, comments, shares, saves) and `analytics.jsonl` (watch time, the share that
  stayed past the first seconds, length) for each post it can match by URL. Only changed numbers are written.
- Posting: `schedule_post` uploads a post's render and schedules it on Zernio for its `scheduled_at`. Zernio
  publishes it from its servers, so this machine can be off. The row becomes `uploading` with `zernio:<id>` in
  `error`; `sync_posts` turns it `published` (with the URL) or `failed` when Zernio reports back.
- The comment-to-DM funnel: `funnel` summarises the account's comment automations (keyword comment -> DM).

The API allows 60 requests a minute on the free plan; calls here are paced to stay under it.
"""

from __future__ import annotations

import datetime as dt
import http.client
import json
import mimetypes
import os
import threading
import time
import urllib.parse
from pathlib import Path

from . import covers, files, model, paths
from .errors import RalphyError
from .post.platforms import post_id as platform_post_id

API_HOST = "zernio.com"
API_PATH = "/api/v1"
DASHBOARD = "https://zernio.com/dashboard"
KEY_NAME = "ZERNIO_API_KEY"
MARK = "zernio:"  # the `error` column of a post Zernio publishes: `zernio:<zernio post id>`
FUNNEL_PREFIX = "PROMPT → "  # name prefix of the comment->DM automations Ralphy keeps (automations/ig-keyword-dm)
PLATFORMS = ("instagram", "tiktok", "youtube", "x", "facebook", "threads", "linkedin", "pinterest", "bluesky")


def api_key() -> str | None:
    return os.environ.get(KEY_NAME) or paths.read_keys_env().get(KEY_NAME) or None


def configured() -> bool:
    return bool(api_key())


def _now() -> str:
    return dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


class Client:
    """REST over http.client, paced across threads (free plan: 60 requests a minute)."""

    _lock = threading.Lock()
    _last = 0.0
    GAP = 1.05

    def __init__(self, key: str | None = None, timeout: float = 90) -> None:
        self.key = key or api_key()
        if not self.key:
            raise RalphyError("E_ZERNIO_KEY", f"{KEY_NAME} is not set",
                              f"Add {KEY_NAME}=<key> to {paths.keys_env_path()} (zernio.com, Settings, API keys).")
        self.timeout = timeout

    def _pace(self) -> None:
        with Client._lock:
            wait = Client._last + self.GAP - time.time()
            if wait > 0:
                time.sleep(wait)
            Client._last = time.time()

    def call(self, method: str, path: str, params: dict | None = None, *, body: dict | None = None,
             tries: int = 4) -> dict:
        query = {k: v for k, v in (params or {}).items() if v is not None}
        url = API_PATH + path + ("?" + urllib.parse.urlencode(query) if query else "")
        data = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else None
        headers = {"Authorization": f"Bearer {self.key}", "Accept": "application/json"}
        if data is not None:
            headers["Content-Type"] = "application/json"
        for attempt in range(tries):
            self._pace()
            try:
                conn = http.client.HTTPSConnection(API_HOST, timeout=self.timeout)
                conn.request(method, url, body=data, headers=headers)
                resp = conn.getresponse()
                raw = resp.read()
                retry_after = resp.getheader("Retry-After")
                conn.close()
            except (OSError, http.client.HTTPException) as exc:
                if attempt + 1 < tries:
                    time.sleep(3 * (attempt + 1))
                    continue
                raise RalphyError("E_ZERNIO_UNREACHABLE", f"Zernio did not answer: {exc}") from None
            if 200 <= resp.status < 300:
                return json.loads(raw) if raw else {}
            if resp.status in (429, 502, 503, 504) and attempt + 1 < tries:
                time.sleep(float(retry_after or 3 * (attempt + 1)))
                continue
            text = raw.decode("utf-8", "replace")
            try:
                message = json.loads(text).get("error") or text
            except ValueError:
                message = text
            raise RalphyError("E_ZERNIO", f"Zernio {method} {path}: HTTP {resp.status}: {str(message)[:300]}")
        raise RalphyError("E_ZERNIO", "unreachable")

    def upload(self, path: Path) -> str:
        """Upload a local file through a presigned URL; returns its public URL for `mediaItems`."""
        ctype = mimetypes.guess_type(path.name)[0] or "video/mp4"
        size = path.stat().st_size
        signed = self.call("POST", "/media/presign", body={"filename": path.name, "contentType": ctype, "size": size})
        upload_url, public_url = signed.get("uploadUrl"), signed.get("publicUrl")
        if not upload_url or not public_url:
            raise RalphyError("E_ZERNIO", f"Zernio gave no upload URL: {json.dumps(signed)[:200]}")
        parts = urllib.parse.urlsplit(upload_url)
        target = parts.path + ("?" + parts.query if parts.query else "")
        conn = http.client.HTTPSConnection(parts.netloc, timeout=600)
        try:
            conn.putrequest("PUT", target)
            conn.putheader("Content-Type", ctype)
            conn.putheader("Content-Length", str(size))
            conn.endheaders()
            with open(path, "rb") as handle:
                while chunk := handle.read(1 << 20):
                    conn.send(chunk)
            resp = conn.getresponse()
            body = resp.read()
        finally:
            conn.close()
        if not 200 <= resp.status < 300:
            raise RalphyError("E_ZERNIO", f"Upload of {path.name} failed: HTTP {resp.status} {body[:200]!r}")
        return public_url


# ---------------------------------------------------------------- accounts


def accounts(client: Client) -> list[dict]:
    """Connected platform accounts: {id, platform, username, handle, status, profile_id}."""
    out = []
    for a in client.call("GET", "/accounts").get("accounts", []):
        profile = a.get("profileId")
        out.append({"id": a.get("_id"), "platform": a.get("platform"), "username": a.get("username"),
                    "handle": f"@{a.get('username')}" if a.get("username") else None,
                    "status": a.get("platformStatus") or ("active" if a.get("isActive") else "inactive"),
                    "profile_id": profile.get("_id") if isinstance(profile, dict) else profile,
                    "rate_limited_until": a.get("rateLimitedUntil"),
                    "followers": a.get("followersCount")})
    return out


def _handle(value: str | None) -> str:
    return (value or "").strip().lstrip("@").lower()


def ralphy_account_for(home: Path, platform: str, handle: str | None) -> model.Account | None:
    """The Ralphy account that posts to this platform handle (from posts.csv, else account.md)."""
    want = _handle(handle)
    if not want:
        return None
    for account in model.list_accounts(home):
        if any(r.get("platform") == platform and _handle(r.get("handle")) == want for r in model.read_posts(account)):
            return account
    for account in model.list_accounts(home):
        text = f"{json.dumps(account.meta, ensure_ascii=False, default=str)}\n{account.body}".lower()
        if f"@{want}" in text and platform in text:
            return account
    return None


# ---------------------------------------------------------------- numbers


def _num(value) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if number == number else None


def _int(value) -> int | None:
    number = _num(value)
    return int(number) if number is not None else None


def post_analytics(client: Client, account_id: str) -> list[dict]:
    """Every post of one connected account with its numbers, from Zernio's analytics."""
    out, page = [], 1
    while True:
        body = client.call("GET", "/analytics", {"accountId": account_id, "limit": 100, "page": page})
        for post in body.get("posts", []):
            for entry in post.get("platforms") or [post]:
                if entry.get("accountId") not in (None, account_id):
                    continue
                url = entry.get("platformPostUrl") or post.get("platformPostUrl")
                if url:
                    out.append({"platform": entry.get("platform") or post.get("platform"), "url": url,
                                "published_at": post.get("publishedAt"),
                                "analytics": entry.get("analytics") or post.get("analytics") or {}})
        pages = int((body.get("pagination") or {}).get("pages") or 1)
        if page >= pages:
            return out
        page += 1


def stats_row(a: dict) -> dict:
    """The stats.csv numbers of one Zernio analytics record."""
    return {"views": _int(a.get("views") if a.get("views") is not None else a.get("impressions")),
            "likes": _int(a.get("likes")), "comments": _int(a.get("comments")),
            "shares": _int(a.get("shares")), "saves": _int(a.get("saves"))}


def analytics_row(a: dict) -> dict | None:
    """The analytics.jsonl fields Zernio has: length, views, average watch, watch time, the share that stayed."""
    duration = _num(a.get("videoDurationSeconds"))
    avg_ms = _num(a.get("igReelsAvgWatchTime"))
    total_ms = _num(a.get("igReelsVideoViewTotalTime"))
    skip = _num(a.get("reelsSkipRate"))
    avg_s = round(avg_ms / 1000, 2) if avg_ms is not None else None
    row = {"duration_s": duration, "views": _int(a.get("views")),
           "avg_watch_s": avg_s,
           "avg_watched": round(avg_s / duration, 4) if avg_s is not None and duration else None,
           "watch_time_s": round(total_ms / 1000) if total_ms is not None else None,
           "stayed": round(1 - skip / 100, 4) if skip is not None else None,
           "reach": _int(a.get("reach")), "source": "zernio"}
    row = {k: v for k, v in row.items() if v is not None}
    return row if set(row) - {"duration_s", "source"} else None


def sync_stats(home: Path | None = None, client: Client | None = None) -> dict:
    """Append a snapshot for every post whose numbers changed since the last one. Returns a summary."""
    home = home or paths.home()
    client = client or Client()
    now = _now()
    summary: dict = {"at": now, "accounts": []}
    for z in accounts(client):
        acct = ralphy_account_for(home, z["platform"], z["handle"])
        entry = {"platform": z["platform"], "handle": z["handle"], "account": acct.slug if acct else None,
                 "posts": 0, "written": 0}
        summary["accounts"].append(entry)
        if acct is None:
            continue
        posts = {}
        for row in model.read_posts(acct):
            key = platform_post_id(row.get("platform") or "", row.get("url"))
            if key:
                posts[(row["platform"], key)] = row
        latest = {}
        for row in model.read_stats(acct):
            key = platform_post_id(row.get("platform") or "", row.get("url"))
            if key:
                latest[(row["platform"], key)] = row
        new_stats, new_deep = [], []
        for item in post_analytics(client, z["id"]):
            key = platform_post_id(item["platform"] or "", item["url"])
            if not key:
                continue
            entry["posts"] += 1
            post = posts.get((item["platform"], key))
            numbers = stats_row(item["analytics"])
            if not any(v is not None for v in numbers.values()):
                continue
            before = latest.get((item["platform"], key))
            if before and all(str(before.get(k) if before.get(k) is not None else "") ==
                              str(v if v is not None else "") for k, v in numbers.items()):
                continue
            url = (post or {}).get("url") or item["url"]
            base = {"fetched_at": now, "platform": item["platform"], "handle": z["handle"], "url": url,
                    "content": (post or {}).get("content") or ""}
            new_stats.append({**base, **{k: ("" if v is None else v) for k, v in numbers.items()}})
            deep = analytics_row(item["analytics"])
            if deep:
                new_deep.append({**base, **deep})
        if new_stats:
            files.mutate_csv(acct.stats_path, model.STATS_COLUMNS, lambda rows, add=new_stats: rows + add)
        if new_deep:
            files.append_jsonl(acct.analytics_path, new_deep)
        entry["written"] = len(new_stats)
    return summary


# ---------------------------------------------------------------- posting


def _post_and_account(home: Path, post_id: str) -> tuple[model.Account, dict]:
    for account in model.list_accounts(home):
        for row in model.read_posts(account):
            if row.get("id") == post_id:
                return account, row
    raise RalphyError("E_POST_NOT_FOUND", f"No post {post_id}")


def schedule_post(post_id: str, home: Path | None = None, client: Client | None = None, *,
                  now: bool = False) -> dict:
    """Upload the post's render and schedule it on Zernio for its `scheduled_at` (or publish it now)."""
    home = home or paths.home()
    client = client or Client()
    account, row = _post_and_account(home, post_id)
    if row.get("status") not in ("planned", "approved", "failed", "needs_login"):
        raise RalphyError("E_POST_STATE", f"{post_id} is {row.get('status')}; only planned, approved or failed "
                                          "posts can go to Zernio")
    when = row.get("scheduled_at") or ""
    if not now:
        if not when:
            raise RalphyError("E_POST_STATE", f"{post_id} has no time", "Give it a time, or publish it now.")
        at = dt.datetime.fromisoformat(when.replace("Z", "+00:00"))
        if at <= dt.datetime.now(dt.UTC) + dt.timedelta(minutes=2):
            raise RalphyError("E_POST_STATE", f"{post_id} is due at {when}, which has passed",
                              "Zernio publishes a past time at once: move the time, or publish it now.")
    target = next((z for z in accounts(client) if z["platform"] == row.get("platform")
                   and _handle(z["handle"]) == _handle(row.get("handle"))), None)
    if target is None:
        raise RalphyError("E_ZERNIO_ACCOUNT", f"{row.get('platform')} {row.get('handle')} is not connected in Zernio",
                          f"Connect it at {DASHBOARD}.")
    video = home / (row.get("render") or "")
    if not row.get("render") or not video.is_file():
        raise RalphyError("E_NOT_RENDERED", f"{post_id} has no render at {video}")
    destination = {"platform": target["platform"], "accountId": target["id"]}
    if target["platform"] == "instagram":
        cover = model.cover_file(video.parent)
        offset = None if cover else covers.best_offset(video)
        if cover:
            destination["platformSpecificData"] = {"instagramThumbnail": client.upload(cover)}
        elif offset is not None:
            destination["platformSpecificData"] = {"thumbOffset": offset}
    media_url = client.upload(video)
    body = {"content": row.get("caption") or "", "mediaItems": [{"type": "video", "url": media_url}],
            "platforms": [destination],
            "externalId": post_id, "metadata": {"ralphy_post": post_id, "ralphy_content": row.get("content")}}
    if now:
        body["publishNow"] = True
    else:
        body["scheduledFor"] = when
    created = client.call("POST", "/posts", body=body)
    zpost = created.get("post") or created
    zid = zpost.get("_id") or zpost.get("id")
    changes = {"status": "uploading", "error": f"{MARK}{zid}"}
    if now:
        url = next((p.get("platformPostUrl") for p in zpost.get("platforms") or [] if p.get("platformPostUrl")), None)
        if url:
            changes = {"status": "published", "url": url, "posted_at": _now(), "error": ""}
    files.update_csv(account.posts_path, model.POSTS_COLUMNS, lambda r: r.get("id") == post_id, changes)
    return {"post": post_id, "account": account.slug, "zernio_post": zid, **changes}


def sync_posts(home: Path | None = None, client: Client | None = None) -> list[dict]:
    """Bring back the outcome of every post Zernio holds: published (with URL) or failed."""
    home = home or paths.home()
    client = client or Client()
    changed = []
    for account in model.list_accounts(home):
        for row in model.read_posts(account):
            err = row.get("error") or ""
            if row.get("status") != "uploading" or not err.startswith(MARK):
                continue
            zid = err[len(MARK):].split()[0]
            body = client.call("GET", f"/posts/{zid}")
            zpost = body.get("post") or body
            status = (zpost.get("status") or "").lower()
            entries = zpost.get("platforms") or []
            url = next((p.get("platformPostUrl") for p in entries if p.get("platformPostUrl")), None)
            if status == "published" or url:
                changes = {"status": "published", "url": url or "", "error": "",
                           "posted_at": zpost.get("publishedAt") or _now()}
            elif status in ("failed", "error", "partial"):
                reason = next((p.get("errorMessage") for p in entries if p.get("errorMessage")), status)
                changes = {"status": "failed", "error": f"Zernio: {reason}"[:300]}
            else:
                continue
            files.update_csv(account.posts_path, model.POSTS_COLUMNS, lambda r, pid=row["id"]: r.get("id") == pid,
                             changes)
            changed.append({"post": row["id"], "account": account.slug, **changes})
    return changed


# ---------------------------------------------------------------- the comment -> DM funnel


def funnel(client: Client) -> dict:
    """The keyword comment -> DM automations: counts, totals and per-video numbers."""
    autos = []
    for z in accounts(client):
        if not z["profile_id"]:
            continue
        for a in client.call("GET", "/comment-automations", {"profileId": z["profile_id"]}).get("automations", []):
            if a.get("accountId") == z["id"] and a not in autos:
                autos.append(a)
    ours = [a for a in autos if (a.get("name") or "").startswith(FUNNEL_PREFIX)]
    totals: dict[str, int] = {}
    per_content = {}
    for a in ours:
        stats = a.get("stats") or {}
        for k in ("triggered", "dmsSent", "dmsFailed", "delivered", "read", "linkClicks"):
            totals[k] = totals.get(k, 0) + int(stats.get(k) or 0)
        per_content[a["name"][len(FUNNEL_PREFIX):]] = {
            "active": bool(a.get("isActive")), "triggered": stats.get("triggered") or 0,
            "sent": stats.get("dmsSent") or 0, "failed": stats.get("dmsFailed") or 0}
    return {"automations": len(ours), "active": sum(1 for a in ours if a.get("isActive")),
            "unbound": [a["name"] for a in ours if not (a.get("platformPostId") or a.get("postId"))],
            "other": len(autos) - len(ours), "totals": totals, "by_content": per_content}


def status(home: Path | None = None) -> dict:
    """What the panel shows: whether a key is set, the connected accounts, the funnel."""
    if not configured():
        return {"configured": False, "dashboard": DASHBOARD, "key_file": str(paths.keys_env_path())}
    client = Client()
    found = accounts(client)
    home = home or paths.home()
    for z in found:
        acct = ralphy_account_for(home, z["platform"], z["handle"])
        z["account"] = acct.slug if acct else None
    return {"configured": True, "dashboard": DASHBOARD, "accounts": found, "funnel": funnel(client), "at": _now()}


def main(argv: list[str] | None = None) -> int:
    """`python -m ralphy.zernio sync` (numbers + post outcomes), `status`, `schedule <post> [--now]`."""
    import argparse

    ap = argparse.ArgumentParser(prog="python -m ralphy.zernio")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status")
    sub.add_parser("sync")
    p = sub.add_parser("schedule")
    p.add_argument("post")
    p.add_argument("--now", action="store_true")
    args = ap.parse_args(argv)
    if args.cmd == "status":
        out = status()
    elif args.cmd == "sync":
        client = Client()
        out = {"stats": sync_stats(client=client), "posts": sync_posts(client=client)}
    else:
        out = schedule_post(args.post, now=args.now)
    print(json.dumps(out, ensure_ascii=False, indent=1, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
