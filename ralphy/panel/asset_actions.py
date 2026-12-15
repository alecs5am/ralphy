"""Explicit local panel actions. Never launch a file through its registered application."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

from ..errors import RalphyError
from .media import safe_join
from .projects import INDEX


def _target(home: Path, rel: str) -> Path:
    if not isinstance(rel, str) or not rel or len(rel) > 8192 or re.search(r"[\x00-\x1f\x7f\ud800-\udfff]", rel):
        raise RalphyError("E_BAD_REQUEST", "Choose a local file or folder.")
    root = home.resolve()
    target = None if rel.startswith("/") or ":" in rel else safe_join(root, rel)
    if (target in (None, root, root / INDEX, root / (INDEX + ".lock"))
            or any(part.startswith(".") for part in target.relative_to(root).parts)):
        raise RalphyError("E_FORBIDDEN", "Choose a visible file or folder inside the Ralphy home.")
    if not (target.is_file() or target.is_dir()):
        raise RalphyError("E_NOT_FOUND", "This item has moved or is unavailable.", "Check the path and refresh.")
    return target


def _start(command: list[str], app: str) -> None:
    try:
        subprocess.Popen(command, shell=False, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL)
    except OSError:
        raise RalphyError("E_APP_START", f"Could not start {app}.", "Copy the path and open it manually.") from None


def reveal(home: Path, rel: str) -> None:
    """Select an item in the file manager, or show its containing folder on Linux."""
    target = _target(home, rel)
    if sys.platform == "win32":
        explorer = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "explorer.exe"
        command = [str(explorer), "/select,", str(target)]
    elif sys.platform == "darwin":
        command = ["/usr/bin/open", "-R", str(target)]
    else:
        command = ["xdg-open", str(target.parent)]
    _start(command, "the file manager")


def _blender(home: Path) -> Path:
    found = shutil.which("blender")
    if not found and sys.platform == "darwin":
        found = "/Applications/Blender.app/Contents/MacOS/Blender"
    missing = RalphyError("E_BLENDER_NOT_FOUND", "Could not find Blender.",
                          "Install Blender, add its executable to PATH and restart the panel.")
    if not found:
        raise missing
    root = home.resolve()
    executable = Path(found)
    try:
        if not executable.is_absolute() or executable.resolve().is_relative_to(root):
            raise missing
        if sys.platform == "win32":
            # Some PATH installations use a one-line .cmd forwarder. Never invoke a command interpreter.
            if executable.name.lower() == "blender.cmd":
                with executable.open(encoding="utf-8-sig") as stream:
                    match = re.fullmatch(r'@"([^"%\r\n\x00]+)" %\*\n?', stream.read(8193))
                if not match or len(match[0]) > 8192:
                    raise missing
                executable = Path(match[1])
            if (not executable.is_absolute() or executable.drive.startswith("\\\\")
                    or executable.name.lower() != "blender.exe"):
                raise missing
            executable = executable.resolve()
            if executable.name.lower() != "blender.exe" or executable.is_relative_to(root):
                raise missing
        if executable.is_file():
            return executable
    except (OSError, RuntimeError, ValueError):
        pass
    raise missing


def open_blender(home: Path, rel: str) -> None:
    """Open only a Blender scene, with automatic execution of embedded Python disabled."""
    target = _target(home, rel)
    if Path(rel).suffix.lower() != ".blend" or target.suffix.lower() != ".blend" or not target.is_file():
        raise RalphyError("E_BAD_REQUEST", "Choose a .blend file to open in Blender.")
    _start([str(_blender(home)), "--disable-autoexec", str(target)], "Blender")
