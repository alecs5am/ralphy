"""Portable advisory file locks: `fcntl.flock` on POSIX, `msvcrt.locking` on Windows.

Windows byte-range locks are mandatory, so the lock sits on one byte far past any data the lock file holds
(a pid, say): other processes can still read the file while the lock is held. Windows cannot lock a
directory handle, so `dir_lock_path` gives a directory a lock file in the cache instead.
"""

from __future__ import annotations

import hashlib
import os
import sys
import time
from pathlib import Path

WINDOWS = sys.platform == "win32"
_OFFSET = 1 << 30

if WINDOWS:
    import msvcrt

    def lock(fd: int, *, blocking: bool = True) -> None:
        """Take the exclusive lock; with `blocking=False` raise OSError when another process holds it."""
        while True:
            os.lseek(fd, _OFFSET, os.SEEK_SET)
            try:
                msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
                return
            except OSError:
                if not blocking:
                    raise
                time.sleep(0.05)

    def unlock(fd: int) -> None:
        os.lseek(fd, _OFFSET, os.SEEK_SET)
        try:
            msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
        except OSError:
            pass

else:
    import fcntl

    def lock(fd: int, *, blocking: bool = True) -> None:
        fcntl.flock(fd, fcntl.LOCK_EX | (0 if blocking else fcntl.LOCK_NB))

    def unlock(fd: int) -> None:
        fcntl.flock(fd, fcntl.LOCK_UN)


def dir_lock_path(path: Path) -> Path:
    """Where a directory's lock file lives on Windows (outside the directory, so nothing is left in it)."""
    digest = hashlib.sha1(str(Path(path).resolve()).lower().encode("utf-8")).hexdigest()[:16]
    root = Path(os.environ.get("RALPHY_CACHE_DIR", Path.home() / ".cache" / "ralphy")) / "locks"
    root.mkdir(parents=True, exist_ok=True)
    return root / f"{digest}.lock"


def pread(fd: int, n: int, offset: int) -> bytes:
    if hasattr(os, "pread"):
        return os.pread(fd, n, offset)
    os.lseek(fd, offset, os.SEEK_SET)
    return os.read(fd, n)


def pwrite(fd: int, data: bytes, offset: int) -> int:
    if hasattr(os, "pwrite"):
        return os.pwrite(fd, data, offset)
    os.lseek(fd, offset, os.SEEK_SET)
    return os.write(fd, data)
