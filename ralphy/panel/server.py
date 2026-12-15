"""The panel's HTTP server: stdlib `ThreadingHTTPServer` on 127.0.0.1, JSON reads, two writes, files, SSE.

Routes (GET and HEAD unless noted):

- `/` the page, `/static/<path>` its assets.
- `/api/health`, `/api/accounts`, `/api/accounts/<slug>`, `/api/content`, `/api/content/<account>/<folder>`,
  `/api/trends`, `/api/trends/<niche>`: JSON, `{"ok": true, ...}` or `{"ok": false, "error": {...}}`.
- `/api/events`: Server-Sent Events, one `change` event per Account or Content that changed on disk.
- '/api/series' reads the account series. POST saves a selection without changing any source files.
- '/api/assets' reads one series, video or folder. '/stage/' isolates local HTML previews.
- `/files/<path>`: any file under `RALPHY_HOME`, with byte ranges.
- `/poster/<path>`: a JPEG frame of a video under `RALPHY_HOME`.
- `/preview/<account>/<folder>/<vN|work>/<path>`: a saved version (or the working tree) as static files for
  the HyperFrames player. A version has no `media/` and no mp4 files, so `media/` falls back to the Content's
  `media/` and a missing mp4 to the working tree's file; the root `index.html` gets the HyperFrames runtime.
- POST `/api/posts/<id>/approve|cancel`: approve or cancel a planned post.
- POST `/api/content/<account>/<folder>/review`: set or clear a personal like or dislike.
- `/api/refs`: every pulled reference of every account with the owner's review (`refs.py`).
- POST `/api/refs/<account>/<slug>/review`: the owner's pick, rubric or comment on one reference, kept in
  `<account>/refs/review.json` for agents to read.
- POST `/api/refs/<account>/<slug>/delete`: erase a reference: its folder and its review entry.
- `/api/zernio`: Zernio (zernio.com) status: connected accounts and the comment->DM funnel (cached a minute).
- POST `/api/zernio/sync` (numbers and post outcomes from Zernio), `/api/zernio/audit` (answer PROMPT comments
  the funnel missed), `/api/zernio/posts/<id>/schedule` (upload the render, schedule it on Zernio; `{"now": true}`
  publishes at once).

Requests must name this server in `Host` (no DNS rebinding). Writes need the page's launch token in
`X-Ralphy-Token` and, when the browser sends one, a matching `Origin`. The token is made per server process
and reaches the page only inside the HTML the server renders.

`serve` runs the server until Ctrl+C or SIGTERM. While it runs, `RALPHY_CACHE_DIR/panel/server.json` names its
pid, port and URL, so `ralphy panel` finds it (see `launch.py`).
"""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import queue
import re
import secrets
import signal
import socket
import socketserver
import subprocess
import sys
import threading
import time
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

from .. import __version__, files, model, paths, zernio
from ..commands import trends as trends_cmd
from ..errors import RalphyError
from . import actions, asset_actions, asset_preview, data, launch, manage, model_preview, projects, refs, series
from .media import CHUNK, Posters, Probes, content_type, etag, is_video, parse_range, safe_join, within
from .watch import Watcher

STATIC = Path(__file__).resolve().parent / "static"
RUNTIME_URL = "/static/vendor/hyperframe.runtime.iife.js"
DEFAULT_PORT = 4777
PORT_TRIES = 20
FUNNEL_SCRIPT = "~/github/ralphy/automations/ig-keyword-dm/zernio_dm.py"  # the PROMPT comment->DM funnel
MAX_BODY = 64 * 1024
MAX_COVER_BODY = 8 * 1024 * 1024
GONE = (BrokenPipeError, ConnectionResetError, ConnectionAbortedError)  # the browser hung up (Windows: aborted)

_STATUS = {
    "E_ACCOUNT_EXISTS": 409, "E_ACCOUNT_RESERVED": 400,
    "E_USAGE": 400, "E_BAD_VERSION": 400, "E_BAD_REQUEST": 400, "E_FORBIDDEN": 403, "E_TOKEN": 403,
    "E_NOT_RENDERED": 409, "E_POST_STATE": 409, "E_EXISTS": 409, "E_BUSY": 409,
    "E_TRENDS_UNREACHABLE": 502, "E_BAD_RESPONSE": 502, "E_PREVIEW": 422,
}


def _status_for(code: str) -> int:
    if code in _STATUS:
        return _STATUS[code]
    if code.endswith("NOT_FOUND"):
        return 404
    return 500


class PanelServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True
    block_on_close = False

    def __init__(self, port: int = DEFAULT_PORT, *, home: Path | None = None, poll: float = 1.5) -> None:
        self.home = home or paths.home()
        self.token = secrets.token_urlsafe(24)
        self.probes = Probes(paths.cache_dir())
        self.posters = Posters(paths.cache_dir())
        self.model_files: dict[str, Path] = {}
        self.watcher = Watcher(self.home, interval=poll)
        self.zernio_cache: dict = {}
        try:
            super().__init__(("127.0.0.1", port), Handler)
        except OSError as exc:
            raise RalphyError("E_PORT_IN_USE", f"Cannot listen on 127.0.0.1:{port}: {exc.strerror or exc}",
                              "Another panel may be running; pass `--port <n>` or stop the other one.") from None
        self.watcher.start()

    @classmethod
    def bind(cls, port: int = DEFAULT_PORT, *, home: Path | None = None, poll: float = 1.5,
             tries: int = PORT_TRIES) -> PanelServer:
        """A server on `port`, or on the next free port when it is busy (`port` 0: any free port)."""
        last: RalphyError | None = None
        for candidate in [0] if port == 0 else range(port, min(port + tries, 65536)):
            try:
                return cls(candidate, home=home, poll=poll)
            except RalphyError as exc:
                last = exc
        assert last is not None
        last.message = f"No free port in {port}-{port + tries - 1} on 127.0.0.1"
        raise last

    def server_bind(self) -> None:
        """Bind without `HTTPServer.server_bind`'s reverse DNS lookup (`socket.getfqdn`), which can hang on macOS."""
        socketserver.TCPServer.server_bind(self)
        host, port = self.server_address[:2]
        self.server_name = host
        self.server_port = port

    @property
    def port(self) -> int:
        return self.server_address[1]

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}"

    def hosts(self) -> set[str]:
        return {f"127.0.0.1:{self.port}", f"localhost:{self.port}"}

    def server_close(self) -> None:
        self.watcher.stop()
        super().server_close()

    def handle_error(self, request, client_address) -> None:
        """A browser closing a kept-alive or ranged connection is normal; report anything else."""
        error = sys.exc_info()[1]
        if isinstance(error, (*GONE, TimeoutError)):
            return
        super().handle_error(request, client_address)


class Handler(BaseHTTPRequestHandler):
    server: PanelServer
    protocol_version = "HTTP/1.1"
    server_version = f"ralphy-panel/{__version__}"

    GET_ROUTES = (
        (re.compile(r"^/$"), "page"),
        (re.compile(r"^/static/(?P<path>.+)$"), "static"),
        (re.compile(r"^/api/health$"), "health"),
        (re.compile(r"^/api/accounts$"), "accounts"),
        (re.compile(r"^/api/accounts/(?P<slug>[^/]+)$"), "account"),
        (re.compile(r"^/api/content$"), "content_list"),
        (re.compile(r"^/api/content/(?P<account>[^/]+)/(?P<folder>[^/]+)$"), "content"),
        (re.compile(r"^/api/trends$"), "trends"),
        (re.compile(r"^/api/trends/(?P<niche>[^/]+)$"), "trend_niche"),
        (re.compile(r"^/api/refs$"), "refs"),
        (re.compile(r"^/api/series$"), "series"),
        (re.compile(r"^/api/assets$"), "assets"),
        (re.compile(r"^/api/asset-preview$"), "asset_preview"),
        (re.compile(r"^/api/model-file/(?P<key>[a-f0-9]{64})$"), "model_file"),
        (re.compile(r"^/api/slides$"), "slides"),
        (re.compile(r"^/stage/(?P<signature>[0-9a-f]{32})/(?P<encoded>[\w~-]+)/(?P<path>.*)$"), "stage"),
        (re.compile(r"^/api/events$"), "events"),
        (re.compile(r"^/api/zernio$"), "zernio"),
        (re.compile(r"^/files/(?P<path>.+)$"), "file"),
        (re.compile(r"^/poster/(?P<path>.+)$"), "poster"),
        (re.compile(r"^/preview/(?P<account>[^/]+)/(?P<folder>[^/]+)/(?P<version>v[1-9]\d*|work)/(?P<path>.*)$"),
         "preview"),
    )
    POST_ROUTES = (
        (re.compile(r"^/api/series$"), "change_series"),
        (re.compile(r"^/api/model-preview$"), "model_preview"),
        (re.compile(r"^/api/manage$"), "manage"),
        (re.compile(r"^/api/assets/(?P<action>reveal|blender)$"), "asset_action"),
        (re.compile(r"^/api/content/(?P<account>[^/]+)/(?P<folder>[^/]+)/review$"), "content_review"),
        (re.compile(r"^/api/content/(?P<account>[^/]+)/(?P<folder>[^/]+)/cover$"), "content_cover"),
        (re.compile(r"^/api/posts/(?P<post>[^/]+)/(?P<action>approve|cancel)$"), "post_action"),
        (re.compile(r"^/api/refs/(?P<account>[^/]+)/(?P<slug>[^/]+)/review$"), "ref_review"),
        (re.compile(r"^/api/refs/(?P<account>[^/]+)/(?P<slug>[^/]+)/delete$"), "ref_delete"),
        (re.compile(r"^/api/zernio/sync$"), "zernio_sync"),
        (re.compile(r"^/api/zernio/audit$"), "zernio_audit"),
        (re.compile(r"^/api/zernio/posts/(?P<post>[^/]+)/schedule$"), "zernio_schedule"),
    )

    # ------------------------------------------------------------ plumbing

    def log_message(self, format, *args) -> None:  # noqa: A002 - the stdlib signature
        pass

    def _route(self, routes) -> tuple[str, dict] | None:
        path = unquote(urlsplit(self.path).path)
        for pattern, name in routes:
            match = pattern.match(path)
            if match:
                return name, match.groupdict()
        return None

    @property
    def query(self) -> dict[str, list[str]]:
        return parse_qs(urlsplit(self.path).query, keep_blank_values=True)

    def _host_ok(self) -> bool:
        return (self.headers.get("Host") or "").lower() in self.server.hosts()

    def _send(self, status: int, body: bytes, ctype: str, extra: dict | None = None) -> None:
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        for key, value in (extra or {}).items():
            self.send_header(key, value)
        self.end_headers()
        if self.command != "HEAD":
            with contextlib.suppress(*GONE):
                self.wfile.write(body)

    def _json(self, payload: dict, status: int = 200) -> None:
        body = json.dumps(payload, ensure_ascii=False, default=str).encode("utf-8")
        self._send(status, body, "application/json; charset=utf-8", {"Cache-Control": "no-store"})

    def _error(self, error: RalphyError) -> None:
        self._json({"ok": False, "error": error.to_dict()}, _status_for(error.code))

    def _not_found(self) -> None:
        self._error(RalphyError("E_NOT_FOUND", f"Nothing at {urlsplit(self.path).path}"))

    def _dispatch(self, routes) -> None:
        if not self._host_ok():
            self._error(RalphyError("E_FORBIDDEN", "Unexpected Host header", "Open the panel at 127.0.0.1."))
            return
        found = self._route(routes)
        if not found:
            self._not_found()
            return
        name, params = found
        try:
            getattr(self, f"route_{name}")(**params)
        except RalphyError as error:
            self._error(error)
        except GONE:
            pass
        except Exception as exc:  # noqa: BLE001 - the page gets the error shape, the console a traceback
            traceback.print_exc(file=sys.stderr)
            self._error(RalphyError("E_INTERNAL", f"{type(exc).__name__}: {exc}"))

    def do_GET(self) -> None:  # noqa: N802 - the stdlib name
        self._dispatch(self.GET_ROUTES)

    def do_HEAD(self) -> None:  # noqa: N802
        self._dispatch(self.GET_ROUTES)

    def do_POST(self) -> None:  # noqa: N802
        # Read the whole body first: on a kept-alive connection unread bytes would prefix the next request line.
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = 0
        route = self._route(self.POST_ROUTES)
        limit = MAX_COVER_BODY if route and route[0] == "content_cover" else MAX_BODY
        if length > limit:
            self.close_connection = True
            self._error(RalphyError("E_BAD_REQUEST", "The request body is too large"))
            return
        self._raw = self.rfile.read(length) if length > 0 else b""
        if not self._host_ok():
            self._error(RalphyError("E_FORBIDDEN", "Unexpected Host header"))
            return
        origin = self.headers.get("Origin")
        if origin and origin.lower() not in {f"http://{h}" for h in self.server.hosts()}:
            self._error(RalphyError("E_FORBIDDEN", "Writes are accepted from the panel page only"))
            return
        if not secrets.compare_digest(self.headers.get("X-Ralphy-Token") or "", self.server.token):
            self._error(RalphyError("E_TOKEN", "Missing or wrong panel token", "Reload the panel page."))
            return
        self._dispatch(self.POST_ROUTES)

    def _method_not_allowed(self) -> None:
        self._send(405, b"", "text/plain", {"Allow": "GET, HEAD, POST"})

    do_PUT = do_DELETE = do_PATCH = _method_not_allowed  # noqa: N815

    def _body(self) -> dict:
        raw = getattr(self, "_raw", b"")
        if not raw:
            return {}
        try:
            payload = json.loads(raw)
        except ValueError:
            raise RalphyError("E_BAD_REQUEST", "The request body is not JSON") from None
        if not isinstance(payload, dict):
            raise RalphyError("E_BAD_REQUEST", "The request body is not a JSON object")
        return payload

    def _file(self, path: Path, *, cache: str = "no-cache", ctype: str | None = None,
              extra: dict | None = None) -> None:
        """Send a file with ETag, `Accept-Ranges` and one byte range when asked."""
        try:
            size = path.stat().st_size
        except OSError:
            self._not_found()
            return
        tag = etag(path)
        ranged = parse_range(self.headers.get("Range"), size)
        headers = {"Accept-Ranges": "bytes", "ETag": tag, "Cache-Control": cache}
        headers.update(extra or {})
        if ranged is None and self.headers.get("If-None-Match") == tag:
            self.send_response(304)
            for key, value in headers.items():
                self.send_header(key, value)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        if ranged is False:
            self._send(416, b"", "text/plain", {"Content-Range": f"bytes */{size}", "Accept-Ranges": "bytes"})
            return
        start, end = ranged if ranged else (0, size - 1)
        length = max(0, end - start + 1) if size else 0
        self.send_response(206 if ranged else 200)
        self.send_header("Content-Type", ctype or content_type(path))
        self.send_header("Content-Length", str(length))
        if ranged:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        for key, value in headers.items():
            self.send_header(key, value)
        self.end_headers()
        if self.command == "HEAD" or not length:
            return
        with open(path, "rb") as handle:
            handle.seek(start)
            remaining = length
            try:
                while remaining > 0:
                    chunk = handle.read(min(CHUNK, remaining))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    remaining -= len(chunk)
            except GONE:
                self.close_connection = True

    def _home_file(self, rel: str) -> Path:
        target = safe_join(self.server.home, rel)
        if target is None:
            raise RalphyError("E_FORBIDDEN", "That path is outside the Ralphy home")
        if not target.is_file():
            raise RalphyError("E_NOT_FOUND", f"No file at {rel}")
        return target

    # ------------------------------------------------------------ pages and JSON

    def route_page(self) -> None:
        html = (STATIC / "index.html").read_text(encoding="utf-8")
        boot = json.dumps({"token": self.server.token, "home": str(self.server.home), "version": __version__})
        boot = boot.replace("</", "<\\/")
        html = html.replace("<!--ralphy-boot-->", f"<script>window.RALPHY = {boot};</script>", 1)
        self._send(200, html.encode("utf-8"), "text/html; charset=utf-8",
                   {"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"})

    def route_static(self, path: str) -> None:
        target = safe_join(STATIC, path)
        if target is None or not target.is_file():
            self._not_found()
            return
        self._file(target, cache="no-cache")

    def route_health(self) -> None:
        self._json({"ok": True, "version": __version__, "home": str(self.server.home), "pid": os.getpid(),
                    "writes": ["post-approve", "post-cancel", "content-cover", "content-review", "ref-review",
                               "ref-delete", "zernio-sync", "zernio-audit", "zernio-schedule", "series",
                               "asset-reveal", "asset-blender", "manage", "model-preview"]})

    def route_accounts(self) -> None:
        self._json({"ok": True, **data.accounts(self.server.home)})

    def route_account(self, slug: str) -> None:
        self._json({"ok": True, **data.account(self.server.home, slug)})

    def route_content_list(self) -> None:
        self._json({"ok": True, **data.content_list(self.server.home, self.server.probes, self.server.watcher.state)})

    def route_content(self, account: str, folder: str) -> None:
        self._json({"ok": True, **data.content(self.server.home, self.server.probes, account, folder)})

    def _writable_content(self, account: str, folder: str) -> model.Content:
        item = model.resolve_content(f"{account}/{folder}", self.server.home)
        if item.account != account or item.folder != folder:
            raise RalphyError("E_CONTENT_NOT_FOUND", f"No content {account}/{folder}")
        if not within(item.path.resolve(), self.server.home.resolve()):
            raise RalphyError("E_FORBIDDEN", "The content folder leaves the Ralphy home.")
        return item

    def route_content_review(self, account: str, folder: str) -> None:
        item = self._writable_content(account, folder)
        body = self._body()
        field = next(iter(body), None)
        if len(body) != 1 or field not in model.REVIEW_FILES or not isinstance(body[field], bool):
            raise RalphyError("E_BAD_REQUEST", "Set exactly one of liked or disliked to true or false.")
        marker = item.path / model.REVIEW_FILES[field]
        with files.locked_dir(item.path):
            if body[field]:
                with contextlib.suppress(FileExistsError):
                    marker.open("xb").close()
                for other, name in model.REVIEW_FILES.items():
                    if other != field:
                        (item.path / name).unlink(missing_ok=True)
            else:
                marker.unlink(missing_ok=True)
            review = item.review()
        self._json({"ok": True, **review})

    def route_content_cover(self, account: str, folder: str) -> None:
        item = self._writable_content(account, folder)
        if (self.headers.get_content_type() != "image/jpeg"
                or not self._raw.startswith(b"\xff\xd8\xff") or not self._raw.endswith(b"\xff\xd9")):
            raise RalphyError("E_BAD_REQUEST", "Upload a JPEG cover.")
        files.atomic_write_bytes(item.path / "cover.jpg", self._raw)
        self._json({"ok": True})

    def route_trends(self) -> None:
        refresh = self.query.get("refresh", ["0"])[0] == "1"
        output = trends_cmd.run_list(argparse.Namespace(refresh=refresh))
        self._json({"ok": True, **output.data})

    def route_trend_niche(self, niche: str) -> None:
        refresh = self.query.get("refresh", ["0"])[0] == "1"
        output = trends_cmd.run_niche(argparse.Namespace(niche=niche, limit=0, refresh=refresh))
        self._json({"ok": True, **output.data})

    def route_refs(self) -> None:
        self._json({"ok": True, **refs.list_refs(self.server.home)})

    def route_series(self) -> None:
        self._json({"ok": True, "series": series.catalog(self.server.home),
                    "formats": projects.list_formats(self.server.home)})

    def route_manage(self) -> None:
        result = manage.change(self.server.home, self._body())
        self.server.watcher.publish([{"type": "library"}])
        self._json({"ok": True, **result})

    def route_change_series(self) -> None:
        project = projects.change(self.server.home, self._body())
        self.server.watcher.publish([{"type": "series"}])
        self._json({"ok": True, "project": project})

    def route_assets(self) -> None:
        q, home, token = self.query, self.server.home, self.server.token
        if "folder" in q:
            self._json({"ok": True, "assets": series.browse(home, q["folder"][0], token)})
            return
        result = series.assets(home, q.get("account", [""])[0], q.get("key", [""])[0], token)
        self._json({"ok": True, **result})

    def route_stage(self, signature: str, encoded: str, path: str) -> None:
        target = series.stage_file(self.server.home, self.server.token, signature, encoded, path)
        self._file(target, extra={"Content-Security-Policy": "sandbox allow-scripts",
                                  "Access-Control-Allow-Origin": "null", "Referrer-Policy": "no-referrer",
                                  "X-Content-Type-Options": "nosniff"})

    def route_asset_preview(self) -> None:
        target = series.visible(self.server.home, self.query.get("path", [""])[0])
        if not target.is_file() or series.BY_EXT.get(target.suffix.lower()) not in ("model", "deck", "web"):
            self._not_found()
            return
        image = series.companion(self.server.home, target)
        if image and is_video(image):
            image = self.server.posters.get(image)
        if image:
            self._file(image, extra={"Content-Security-Policy": "sandbox"})
        elif preview := asset_preview.preview_image(target):
            self._send(200, *preview, {"Cache-Control": "private, max-age=3600"})
        else:
            self._send(204, b"", "text/plain")

    def route_model_preview(self) -> None:
        cache = paths.cache_dir() / "panel" / "models"
        target = model_preview.prepare(self.server.home, self._body().get("path"), cache)
        self.server.model_files[target.stem] = target
        self._json({"ok": True, "url": f"/api/model-file/{target.stem}"})

    def route_model_file(self, key: str) -> None:
        target = self.server.model_files.get(key)
        if target is None or target.is_symlink():
            return self._not_found()
        self._file(target, ctype="model/gltf-binary", cache="private, max-age=3600")

    def route_slides(self) -> None:
        path = series.visible(self.server.home, self.query.get("path", [""])[0])
        if not path.is_file() or path.suffix.lower() not in (".pptx", ".ppsx"):
            raise RalphyError("E_BAD_REQUEST", "Select a PowerPoint presentation.")
        self._json({"ok": True, "slides": asset_preview.slides(path)})

    def route_asset_action(self, action: str) -> None:
        run = asset_actions.reveal if action == "reveal" else asset_actions.open_blender
        run(self.server.home, self._body().get("path"))
        self._json({"ok": True})

    # ------------------------------------------------------------ files

    def route_file(self, path: str) -> None:
        self._file(self._home_file(path))

    def route_poster(self, path: str) -> None:
        video = self._home_file(path)
        if not is_video(video):
            raise RalphyError("E_NOT_FOUND", f"{path} is not a video")
        poster = self.server.posters.get(video)
        if poster is None:
            raise RalphyError("E_NOT_FOUND", f"No poster for {path}", "Install ffmpeg to see posters.")
        self._file(poster, cache="max-age=86400", ctype="image/jpeg")

    def route_preview(self, account: str, folder: str, version: str, path: str) -> None:
        item = model.resolve_content(f"{account}/{folder}", self.server.home)
        if item.account != account or item.folder != folder:
            raise RalphyError("E_CONTENT_NOT_FOUND", f"No content {account}/{folder}")
        base = item.path if version == "work" else item.versions_dir / version
        rel = path or "index.html"
        top = rel.split("/", 1)[0]
        if version == "work" and top in (model.VERSIONS_DIR, model.RENDER_FILE):
            raise RalphyError("E_NOT_FOUND", "The working tree preview does not serve versions or the render")
        if version != "work" and not (item.versions_dir / version).is_dir():
            raise RalphyError("E_VERSION_NOT_FOUND", f"{item.id} has no {version}")
        target = safe_join(base, rel)
        if (target is None or not target.is_file()) and top == model.MEDIA_DIR:
            target = safe_join(item.media_dir, rel.removeprefix(f"{model.MEDIA_DIR}/"))
        elif (version != "work" and (target is None or not target.is_file()) and rel.lower().endswith(".mp4")
              and top != model.RENDER_FILE):
            target = safe_join(item.path, rel)  # versions hold no mp4: the working tree's file stands in
        if target is None:
            raise RalphyError("E_FORBIDDEN", "That path leaves the content folder")
        inside = all(within(target, Path(os.path.realpath(root))) for root in (item.path, self.server.home))
        if not target.is_file() or not inside:
            raise RalphyError("E_NOT_FOUND", f"No file {rel} in {item.id} {version}")
        if rel == "index.html":
            html = target.read_text(encoding="utf-8", errors="replace")
            if "hyperframe.runtime" not in html and "hyperframes-preview-runtime" not in html:
                tag = f'<script data-hyperframes-preview-runtime="1" src="{RUNTIME_URL}"></script>'
                at = html.lower().rfind("</body>")
                html = f"{html[:at]}{tag}\n{html[at:]}" if at >= 0 else f"{html}\n{tag}"
            self._send(200, html.encode("utf-8"), "text/html; charset=utf-8", {"Cache-Control": "no-store"})
            return
        self._file(target, cache="no-store")

    # ------------------------------------------------------------ live updates

    def route_events(self) -> None:
        if self.command == "HEAD":
            self._send(200, b"", "text/event-stream")
            return
        watcher = self.server.watcher
        subscriber = watcher.subscribe()
        self.close_connection = True
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "close")
        self.end_headers()
        try:
            self.wfile.write(b"retry: 2000\n: ready\n\n")
            self.wfile.flush()
            while True:
                try:
                    event = subscriber.get(timeout=15)
                except queue.Empty:
                    self.wfile.write(b": ping\n\n")
                    self.wfile.flush()
                    continue
                if event is None:
                    break
                payload = json.dumps(event, ensure_ascii=False)
                self.wfile.write(f"event: change\ndata: {payload}\n\n".encode())
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, socket.timeout, OSError):
            pass
        finally:
            watcher.unsubscribe(subscriber)

    # ------------------------------------------------------------ writes

    def route_post_action(self, post: str, action: str) -> None:
        result = actions.change_post(self.server.home, post, action)
        account = result["post"].get("account")
        self.server.watcher.publish([{"type": "account", "account": account, "what": ["posts"]}])
        self._json({"ok": True, **result})

    def route_ref_review(self, account: str, slug: str) -> None:
        self._json({"ok": True, "ref": refs.update(self.server.home, account, slug, self._body())})

    def route_ref_delete(self, account: str, slug: str) -> None:
        self._json({"ok": True, **refs.delete(self.server.home, account, slug)})

    # ------------------------------------------------------------ Zernio

    def route_zernio(self) -> None:
        cache = self.server.zernio_cache
        fresh = self.query.get("refresh", ["0"])[0] == "1"
        if fresh or cache.get("at", 0) < time.time() - 60:
            cache.update(at=time.time(), body=zernio.status(self.server.home))
        self._json({"ok": True, **cache["body"]})

    def route_zernio_sync(self) -> None:
        client = zernio.Client()
        posts = zernio.sync_posts(self.server.home, client)
        stats = zernio.sync_stats(self.server.home, client)
        result = {"stats": stats, "posts": posts}
        touched = {a["account"] for a in stats["accounts"] if a.get("account") and a.get("written")}
        touched |= {p["account"] for p in result["posts"]}
        self.server.watcher.publish([{"type": "account", "account": a, "what": ["stats", "posts"]} for a in touched])
        self.server.zernio_cache.clear()
        self._json({"ok": True, **result})

    def route_zernio_audit(self) -> None:
        script = Path(os.environ.get("RALPHY_ZERNIO_FUNNEL") or
                      paths.read_settings().get("zernio_funnel") or FUNNEL_SCRIPT).expanduser()
        if not script.is_file():
            raise RalphyError("E_NOT_FOUND", f"No funnel script at {script}",
                              "Set zernio_funnel in settings.json to the zernio_dm.py path.")
        env = {**paths.subprocess_env(), "PYTHONUTF8": "1"}
        done = subprocess.run([sys.executable, str(script), "audit", "--fix"], capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=600, env=env, check=False)
        lines = [ln for ln in (done.stdout + done.stderr).splitlines() if ln.strip()]
        if done.returncode != 0:
            raise RalphyError("E_ZERNIO", f"The comment check stopped: {(lines or ['no output'])[-1][:300]}")
        self.server.zernio_cache.clear()
        self._json({"ok": True, "lines": lines})

    def route_zernio_schedule(self, post: str) -> None:
        result = zernio.schedule_post(post, self.server.home, now=bool(self._body().get("now")))
        self.server.watcher.publish([{"type": "account", "account": result["account"], "what": ["posts"]}])
        self._json({"ok": True, **result})


def _stop_on_sigterm() -> None:
    """SIGTERM (`ralphy panel stop`) ends `serve_forever` like Ctrl+C, so the state file is removed."""
    def handler(_signum, _frame):
        raise KeyboardInterrupt

    with contextlib.suppress(ValueError):  # not the main thread (tests): keep the default
        signal.signal(signal.SIGTERM, handler)


def _stage_note(message: str) -> None:
    """One progress line in the background server's log, so a stuck start shows where it stopped."""
    sys.stderr.write(f"{files.utc_now()} {message}\n")
    sys.stderr.flush()


def serve(port: int = DEFAULT_PORT, *, open_browser: bool = False, as_json: bool = False,
          mode: str = "foreground") -> int:
    """Run the panel until Ctrl+C or SIGTERM. `mode` is `foreground` (a terminal) or `background` (detached)."""
    note = _stage_note if mode == "background" else (lambda message: None)
    note(f"pid {os.getpid()}: binding 127.0.0.1:{port}")
    server = PanelServer.bind(port)
    url = server.url
    note(f"pid {os.getpid()}: listening on {url}")
    state = {"pid": os.getpid(), "port": server.port, "url": url, "home": str(server.home), "version": __version__,
             "mode": mode, "started_at": files.utc_now()}
    if os.environ.get(launch.LAUNCH_ENV):  # set by `ralphy panel` for the background child it waits for
        state["launch_id"] = os.environ[launch.LAUNCH_ENV]
    launch.write_state(state)
    note(f"pid {os.getpid()}: wrote {launch.state_path()}")
    _stop_on_sigterm()
    if as_json:
        sys.stdout.write(json.dumps({"ok": True, "url": url, "port": server.port, "pid": os.getpid(),
                                     "home": str(server.home)}) + "\n")
    else:
        sys.stdout.write(f"Ralphy panel: {url}\n{server.home}\nCtrl+C stops it.\n")
    sys.stdout.flush()
    if open_browser:
        import webbrowser

        threading.Thread(target=webbrowser.open, args=(url,), daemon=True).start()
    try:
        server.serve_forever(poll_interval=0.5)
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        launch.clear_state(os.getpid())
    return 0
