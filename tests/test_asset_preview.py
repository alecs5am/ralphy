"""Embedded previews and bounded, offline slide reading."""

import base64
import gzip
import struct
import zipfile
import zlib

import pytest

from ralphy.panel import asset_preview as previews


@pytest.mark.parametrize(("magic", "header", "compress"), [
    (b"BLENDER17-01v0502", "<4s12xQ8x", previews.zstd.compress),
    (b"BLENDER-v403", "<4sI16x", gzip.compress),
    (b"BLENDER_V279", ">4sI12x", bytes),
])
def test_blend_flips_rows_and_respects_block_layout(tmp_path, magic, header, compress):
    scene = tmp_path / "Scene.blend"
    pixels = struct.pack(header[0] + "II", 1, 2) + b"bluepink"
    buf = magic + struct.pack(header, b"REND", 4) + b"info" + struct.pack(header, b"TEST", len(pixels)) + pixels
    scene.write_bytes(compress(buf))
    png, mime = previews.preview_image(scene)
    assert mime == "image/png" and png.startswith(previews.PNG)
    assert struct.unpack_from(">II", png, 16) == (1, 2)
    assert zlib.decompress(png[png.index(b"IDAT") + 4:]) == b"\0pink\0blue"
    scene.write_bytes(compress(buf[:-1]))
    assert previews.preview_image(scene) is None


@pytest.mark.parametrize("suffix", [".blend", ".key", ".pptx", ".txt"])
def test_no_preview_for_missing_or_malformed_files(tmp_path, suffix):
    path = tmp_path / ("broken" + suffix)
    assert previews.preview_image(path) is None and previews.slides(path) == []
    path.write_bytes(b"\x28\xb5\x2f\xfd\x00\x01broken")
    assert previews.preview_image(path) is None and previews.slides(path) == []


def test_keynote_thumbnail_checks_size_and_type(tmp_path):
    path = tmp_path / "Pitch.key"
    jpeg = b"\xff\xd8\xffimage"
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("preview.jpg", jpeg + bytes(previews.MAX_IMAGE))
        z.writestr("preview-web.jpg", b"<svg/>")
        z.writestr("preview-micro.jpg", jpeg)
    assert previews.preview_image(path) == (jpeg, "image/jpeg")
    assert previews.slides(path) == []


def test_presentation_order_text_and_image_references(tmp_path):
    deck = tmp_path / "Pitch.PPTX"
    image = previews.PNG + b"test"
    with zipfile.ZipFile(deck, "w") as z:
        z.writestr("docProps/thumbnail.png", image)
        z.writestr("ppt/presentation.xml", """
            <p:presentation xmlns:p="test" xmlns:r="rels">
              <p:sldIdLst><p:sldId id="200" r:id="last"/><p:sldId id="100" r:id="first"/></p:sldIdLst>
            </p:presentation>""")
        z.writestr("ppt/_rels/presentation.xml.rels", """
            <Relationships>
              <Relationship Id="first" Target="slides/slide1.xml"/>
              <Relationship Id="last" Target="/ppt/slides/slide2.xml"/>
            </Relationships>""")
        z.writestr("ppt/slides/slide1.xml", '<p xmlns:r="rels"><t>End</t><blip r:embed="pic"/></p>')
        z.writestr("ppt/slides/_rels/slide1.xml.rels", """
            <Relationships><Relationship Id="pic" Target="../media/test.png" TargetMode="External"/></Relationships>""")
        z.writestr("ppt/slides/slide2.xml", """
            <sld xmlns:a="drawing" xmlns:r="rels">
              <a:p><a:r><a:t>A </a:t></a:r><a:r><a:t>title</a:t></a:r></a:p>
              <a:p><a:t>Another line</a:t></a:p><a:blip r:embed="pic"/>
            </sld>""")
        z.writestr("ppt/slides/_rels/slide2.xml.rels", """
            <Relationships><Relationship Id="pic" Target="../media/test.png"/></Relationships>""")
        z.writestr("ppt/media/test.png", image)
    assert previews.preview_image(deck) == (image, "image/png")
    assert previews.slides(deck) == [
        {"text": ["A title", "Another line"], "image": "data:image/png;base64," + base64.b64encode(image).decode()},
        {"text": ["End"], "image": None},
    ]


def test_slide_limits_fallback_order_and_no_entities(tmp_path):
    deck = tmp_path / "Brief.pptx"
    with zipfile.ZipFile(deck, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("ppt/slides/slide1.xml", b'<!DOCTYPE t [<!ENTITY x "test">]><t>&x;</t>')
        z.writestr("ppt/slides/slide2.xml", "<p><t>" + "x" * previews.MAX_XML + "</t></p>")
        for i in range(90, 2, -1):
            z.writestr(f"ppt/slides/slide{i}.xml", f"<p><t>{i}</t></p>")
    slides = previews.slides(deck)
    assert len(slides) == previews.MAX_SLIDES
    assert not slides[0]["text"] and not slides[1]["text"]
    assert slides[2]["text"] == ["3"] and slides[-1]["text"] == [str(previews.MAX_SLIDES)]
