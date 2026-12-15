"""Small read-only previews. Never load a scene, run a macro, fetch a URL or extract a ZIP to disk."""

from __future__ import annotations

import base64
import posixpath
import re
import struct
import sys
import zipfile
import zlib
from contextlib import contextmanager
from pathlib import Path
from xml.etree import ElementTree as ET

if sys.version_info >= (3, 14):
    from compression import zstd
else:
    from backports import zstd

Image = tuple[bytes, str]
PNG = b"\x89PNG\r\n\x1a\n"
MAX_IMAGE = 2 * 1024 * 1024
MAX_SLIDES = 80
MAX_XML = 256 * 1024
BAD_ARCHIVE = (OSError, ValueError, RuntimeError, EOFError, zipfile.BadZipFile, zlib.error, struct.error)


def _chunk(kind: bytes, data: bytes) -> bytes:
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))


def _blend(path: Path) -> Image | None:
    # The first frame holds the render info (REND) followed by the thumbnail (TEST).
    # Only read the prefix, including for large, compressed productions.
    limit = 512 * 1024
    with path.open("rb") as stream:
        buf = stream.read(limit)
    if buf.startswith(b"\x28\xb5\x2f\xfd"):
        decoder = zstd.ZstdDecompressor(options={zstd.DecompressionParameter.window_log_max: 23})
        buf = decoder.decompress(buf, max_length=limit)
    elif buf.startswith(b"\x1f\x8b"):
        buf = zlib.decompressobj(31).decompress(buf, limit)

    if buf.startswith(b"BLENDER17-01v"):  # Blender 5, 64-bit block lengths
        offset, endian, header = 17, "<", struct.Struct("<4s12xQ8x")
    elif buf.startswith((b"BLENDER-", b"BLENDER_")):
        offset, endian = 12, "<" if buf[8:9] == b"v" else ">"
        header = struct.Struct(endian + ("4sI16x" if buf[7:8] == b"-" else "4sI12x"))
    else:
        return None
    while offset + header.size <= len(buf):
        code, size = header.unpack_from(buf, offset)
        offset += header.size
        if code == b"REND":
            offset += size
            continue
        if code != b"TEST" or size < 8 or offset + size > len(buf):
            return None
        w, h = struct.unpack_from(endian + "II", buf, offset)
        if not (0 < w <= 512 and 0 < h <= 512 and size == 8 + w * h * 4):
            return None
        # Blender stores RGBA rows bottom to top. PNG uses a filter byte before each row.
        pixels = buf[offset + 8:offset + size]
        rows = b"".join(b"\0" + pixels[i:i + w * 4] for i in range(len(pixels) - w * 4, -1, -w * 4))
        info = struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)
        return PNG + _chunk(b"IHDR", info) + _chunk(b"IDAT", zlib.compress(rows)) + _chunk(b"IEND", b""), "image/png"
    return None


@contextmanager
def _archive(path: Path):
    # ZipFile loads the entire central directory at open. Check its size before it does so.
    with path.open("rb") as stream:
        # A 22-byte end record can follow a 20-byte ZIP64 locator and precede a 64 KiB comment.
        tail_size = 22 + 20 + 65535
        length = stream.seek(0, 2)
        stream.seek(max(0, length - tail_size))
        tail = stream.read(tail_size)
        pos = tail.rfind(b"PK\x05\x06")
        if pos < 0 or pos + 22 > len(tail) or tail[pos - 20:pos - 16] == b"PK\x06\x07":
            raise zipfile.BadZipFile("Missing or ZIP64 directory")
        count, size = struct.unpack_from("<HI", tail, pos + 10)
        if count > 16384 or size > 2 * 1024 * 1024:
            raise zipfile.BadZipFile("Directory too large for a preview")
        with zipfile.ZipFile(stream) as archive:
            yield archive


def _member(archive: zipfile.ZipFile, name: str, limit: int) -> bytes:
    try:
        info = archive.getinfo(name)
    except KeyError:
        return b""
    if info.file_size > limit or info.compress_size > limit + 4096:
        return b""
    if info.flag_bits & 1 or info.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
        return b""
    with archive.open(info) as member:
        return member.read(limit)


def _image(archive: zipfile.ZipFile, name: str, limit: int) -> Image | None:
    raw = _member(archive, name, limit)
    if raw.startswith(PNG):
        return raw, "image/png"
    if raw.startswith(b"\xff\xd8\xff"):
        return raw, "image/jpeg"
    return None


def preview_image(path: Path) -> Image | None:
    """Return embedded PNG/JPEG bytes and MIME type, or None for a missing or unusable preview."""
    suffix = path.suffix.lower()
    try:
        if suffix == ".blend":
            return _blend(path)
        if suffix == ".key":
            names = ("preview.jpg", "preview-web.jpg", "preview-micro.jpg", "QuickLook/Thumbnail.jpg",
                     "QuickLook/Thumbnail.png")
        elif suffix in (".pptx", ".ppsx"):
            names = ("docProps/thumbnail.jpeg", "docProps/thumbnail.jpg", "docProps/thumbnail.png")
        else:
            return None
        with _archive(path) as archive:
            for name in names:
                if image := _image(archive, name, MAX_IMAGE):
                    return image
    except (*BAD_ARCHIVE, zstd.ZstdError):
        pass
    return None


def _xml(archive: zipfile.ZipFile, name: str) -> ET.Element:
    raw = _member(archive, name, MAX_XML)
    if raw and b"<!DOCTYPE" not in raw.replace(b"\0", b""):
        try:
            return ET.fromstring(raw)
        except (ET.ParseError, LookupError, ValueError):
            pass
    return ET.Element("empty")


def _links(archive: zipfile.ZipFile, part: str) -> dict[str, str]:
    folder, file = posixpath.split(part)
    rels = _xml(archive, f"{folder}/_rels/{file}.rels")
    return {
        rel.get("Id"): posixpath.normpath(posixpath.join(folder, rel.get("Target"))).lstrip("/")
        for rel in rels if rel.get("Id") and rel.get("Target") and rel.get("TargetMode") != "External"
    }


def _slide_names(archive: zipfile.ZipFile) -> list[str]:
    # PowerPoint can reorder slides without renaming the parts.
    main = "ppt/presentation.xml"
    links = _links(archive, main)
    available = {name: int(match[1]) for name in archive.namelist()
                 if (match := re.fullmatch(r"ppt/slides/slide([0-9]{1,9})\.xml", name))}
    ordered = []
    for slide in _xml(archive, main).findall("./{*}sldIdLst/{*}sldId"):
        link = next((v for k, v in slide.attrib.items() if k.endswith("}id")), "")
        target = links.get(link)
        if target in available:
            ordered.append(target)
    return ordered or sorted(available, key=available.get)


def _paragraphs(slide: ET.Element) -> list[str]:
    # Text can be split into several formatting runs in one paragraph.
    parts = []
    for node in slide.iter():
        tag = node.tag.rsplit("}", 1)[-1]
        if tag in ("p", "br"):
            parts.append("\n")
        elif tag == "t" and node.text:
            parts.append(node.text)
    return [line.strip() for line in "".join(parts)[:4096].splitlines() if line.strip()]


def slides(path: Path) -> list[dict]:
    """Text and one representative embedded image per slide, up to 80 slides and 8 MiB of images."""
    if path.suffix.lower() not in (".pptx", ".ppsx"):
        return []
    result = []
    remaining = 8 * 1024 * 1024
    try:
        with _archive(path) as archive:
            for name in _slide_names(archive)[:MAX_SLIDES]:
                slide = _xml(archive, name)
                links = _links(archive, name)
                images = {links.get(v, "") for b in slide.iterfind(".//{*}blip")
                          for k, v in b.attrib.items() if k.endswith("}embed")}
                limit = min(MAX_IMAGE, remaining)
                candidates = [i for i in images if i.startswith("ppt/media/") and i in archive.NameToInfo
                              and i.lower().endswith((".png", ".jpg", ".jpeg"))
                              and archive.getinfo(i).file_size <= limit]
                url = None
                if candidates:
                    best = max(candidates, key=lambda i: (archive.getinfo(i).file_size, i))
                    if image := _image(archive, best, limit):
                        raw, mime = image
                        remaining -= len(raw)
                        url = f"data:{mime};base64,{base64.b64encode(raw).decode('ascii')}"
                result.append({"text": _paragraphs(slide), "image": url})
    except BAD_ARCHIVE:
        return []
    return result if any(s["text"] or s["image"] for s in result) else []
