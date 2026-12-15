"""Generate a local GLB of the visible scene on demand. Only the preview cache is written."""

from __future__ import annotations

import hashlib
import json
import os
import struct
import subprocess
import tempfile
import threading
from pathlib import Path

from .. import files
from ..errors import RalphyError
from . import asset_actions

SUPPORTED = frozenset({".blend", ".fbx", ".obj", ".stl", ".ply", ".usd", ".usda", ".usdc", ".usdz", ".abc"})
MAX_SOURCE = 512 * 1024 * 1024
MAX_GLB = 128 * 1024 * 1024
TIMEOUT = 120
_SCRIPT = Path(__file__).with_name("export_model.py")
_EXPORT = threading.Lock()


def _key(source: Path) -> str:
    stat = source.stat()
    if not stat.st_size or stat.st_size > MAX_SOURCE:
        raise RalphyError("E_BAD_REQUEST", "Choose a nonempty model up to 512 MiB.")
    digest = hashlib.sha256(_SCRIPT.read_bytes())
    digest.update(os.fsencode(source))
    digest.update(f":{stat.st_size}:{stat.st_mtime_ns}".encode())
    return digest.hexdigest()


def _valid(path: Path) -> bool:
    """Reject failed, empty or non-self-contained exports before handing them to the viewer."""
    try:
        if path.is_symlink() or not path.is_file() or path.stat().st_size > MAX_GLB:
            return False
        with path.open("rb") as stream:
            magic, version, total, size, kind = struct.unpack("<4sIII4s", stream.read(20))
            if (magic != b"glTF" or version != 2 or total != path.stat().st_size
                    or kind != b"JSON" or size > min(total - 28, 16 * 1024 * 1024)):
                return False
            data = json.loads(stream.read(size))
            length, kind = struct.unpack("<I4s", stream.read(8))
            return (kind == b"BIN\0" and length > 0 and length + stream.tell() == total
                    and bool(data.get("meshes")) and bool(data.get("buffers"))
                    and not any("uri" in entry for key in ("buffers", "images") for entry in data.get(key, [])))
    except (OSError, struct.error, ValueError, TypeError, AttributeError, RecursionError):
        return False


def _export(home: Path, source: Path, output: Path) -> None:
    executable = asset_actions._blender(home)
    command = [
        str(executable), "--background", "--factory-startup", "--disable-autoexec", "--offline-mode",
        "--threads", "4", "--python-exit-code", "1", "--python", str(_SCRIPT),
        "--", str(source), str(output),
    ]
    # Keep preferences, recovery and temporary data out of both the user's Blender profile and the source.
    env = {k: v for k, v in os.environ.items() if not k.startswith(("BLENDER_", "PYTHON"))}
    for key in ("BLENDER_USER_RESOURCES", "BLENDER_USER_CONFIG", "BLENDER_USER_SCRIPTS", "TEMP", "TMP", "TMPDIR"):
        env[key] = str(output.parent)
    try:
        done = subprocess.run(
            command, cwd=output.parent, env=env, shell=False, stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False, timeout=TIMEOUT,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except subprocess.TimeoutExpired:
        raise RalphyError("E_PREVIEW", "This model took too long to convert. Try a smaller scene.") from None
    except OSError:
        raise RalphyError("E_PREVIEW", "Blender could not start. Check the local installation.") from None
    if done.returncode:
        raise RalphyError("E_PREVIEW", "Blender could not export this model. Check its format and linked files.")
    if output.is_file() and output.stat().st_size > MAX_GLB:
        raise RalphyError("E_PREVIEW", "The 3D preview exceeds 128 MiB. Try a smaller scene.")
    if not _valid(output):
        raise RalphyError("E_PREVIEW", "No usable 3D geometry was exported. Check the visible objects in Blender.")


def prepare(home: Path, rel: str, cache: Path) -> Path:
    """Return a cached GLB path or build it once under the panel and cross-process locks."""
    source = asset_actions._target(home, rel)
    ext = source.suffix.lower()
    if not source.is_file() or ext not in SUPPORTED or Path(rel).suffix.lower() != ext:
        raise RalphyError("E_BAD_REQUEST", "Choose a supported local 3D file.")
    try:
        key = _key(source)
        # A concurrent mkdir can give realpath a transient extended-length prefix on Windows.
        cache.mkdir(parents=True, exist_ok=True)
        cache = cache.resolve(strict=True)
        destination = cache / f"{key}.glb"
        if _valid(destination):
            return destination
        with _EXPORT, files.locked(cache / "export"):
            if source != asset_actions._target(home, rel) or key != _key(source):
                raise RalphyError("E_BUSY", "The model changed while waiting. Reopen it to try again.")
            if _valid(destination):
                return destination
            with tempfile.TemporaryDirectory(prefix="model-", dir=cache, ignore_cleanup_errors=True) as work:
                output = Path(work) / "preview.glb"
                _export(home, source, output)
                if source != asset_actions._target(home, rel) or key != _key(source):
                    raise RalphyError("E_BUSY", "The model changed during export. Reopen it to try again.")
                os.replace(output, destination)
        return destination
    except OSError:
        raise RalphyError("E_PREVIEW", "Cannot read the model or write its preview cache.") from None
