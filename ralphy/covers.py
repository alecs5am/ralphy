"""Choose an informative frame for a video without an authored cover."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

from .errors import RalphyError
from .post.checks import probe

SAMPLE_WIDTH = 72
SAMPLE_HEIGHT = 96
POSITIONS = (0.38, 0.5, 0.62, 0.24, 0.75, 0.14, 0.86)


def _detail(frame: bytes) -> int:
    """Measure contrast within the frame so flat opening cards and fades rank low."""
    horizontal = sum(abs(a - b) for a, b in zip(frame, frame[1:], strict=False))
    vertical = sum(abs(a - b) for a, b in zip(frame, frame[SAMPLE_WIDTH:], strict=False))
    return horizontal + vertical


def best_offset(video: Path, duration: float | None = None) -> int | None:
    """Milliseconds from the start, using a middle frame if samples cannot be decoded."""
    if duration is None:
        try:
            duration = probe(video)["duration"]
        except RalphyError:
            return None
    if not duration or duration <= 0:
        return None
    ffmpeg = shutil.which("ffmpeg")
    best = round(duration * 380)
    if ffmpeg is None:
        return best
    score = -1
    for position in POSITIONS:
        seconds = duration * position
        command = [
            ffmpeg, "-v", "error", "-threads", "1", "-filter_threads", "1",
            "-ss", f"{seconds:.3f}", "-i", str(video), "-map", "0:v:0", "-frames:v", "1",
            "-vf", f"crop=iw*0.88:ih*0.8,scale={SAMPLE_WIDTH}:{SAMPLE_HEIGHT},format=gray",
            "-c:v", "rawvideo", "-threads", "1", "-f", "rawvideo", "pipe:1",
        ]
        try:
            result = subprocess.run(command, capture_output=True, timeout=5, check=False)
        except OSError:
            break
        except subprocess.TimeoutExpired:
            continue
        if result.returncode or len(result.stdout) != SAMPLE_WIDTH * SAMPLE_HEIGHT:
            continue
        detail = _detail(result.stdout)
        if detail > score:
            best, score = round(seconds * 1000), detail
    return best
