"""The panel queues safe local Blender conversions and publishes only complete GLBs."""

import json
import os
import struct
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from ralphy.errors import RalphyError
from ralphy.panel import export_model
from ralphy.panel import model_preview as preview

SCENE = "Studio/A & B (final).BLEND"


def _glb(**extra):
    data = {"asset": {"version": "2.0"}, "meshes": [{}], "buffers": [{"byteLength": 4}], **extra}
    payload = json.dumps(data).encode()
    payload += b" " * (-len(payload) % 4)
    return (struct.pack("<4sIII4s", b"glTF", 2, 32 + len(payload), len(payload), b"JSON")
            + payload + struct.pack("<I4s4s", 4, b"BIN\0", b"data"))


@pytest.fixture
def library(ralphy_env, monkeypatch):
    home = ralphy_env["home"]
    source = home / SCENE
    source.parent.mkdir(parents=True)
    source.write_bytes(b"scene")
    cache = ralphy_env["cache"] / "models"
    monkeypatch.setattr(preview.asset_actions, "_blender", lambda _: home.parent / "blender.exe")

    def convert(command, **kwargs):
        Path(command[-1]).write_bytes(_glb())
        return subprocess.CompletedProcess(command, 0)

    run = Mock(side_effect=convert)
    monkeypatch.setattr(preview.subprocess, "run", run)
    return home, cache, run


def test_safe_background_command_and_cached_result(library):
    home, cache, run = library
    result = preview.prepare(home, SCENE, cache)
    assert result.parent == cache and result.suffix == ".glb" and result.read_bytes() == _glb()
    assert preview.prepare(home, SCENE, cache) == result
    run.assert_called_once()
    args, kwargs = run.call_args.args[0], run.call_args.kwargs
    assert {"--background", "--factory-startup", "--disable-autoexec", "--offline-mode"} <= set(args)
    assert Path(args[args.index("--python") + 1]).name == "export_model.py"
    assert args[-3:-1] == ["--", str((home / SCENE).resolve())]
    assert kwargs["shell"] is False and kwargs["timeout"] == preview.TIMEOUT
    assert kwargs["cwd"] == Path(args[-1]).parent and kwargs["cwd"].parent == cache
    assert not kwargs["cwd"].exists() and (home / SCENE).read_bytes() == b"scene"


def test_rebuild_on_cache_corruption_source_path_size_or_mtime_change(library):
    home, cache, run = library
    source = home / SCENE
    first = preview.prepare(home, SCENE, cache)
    first.write_bytes(b"bad")
    assert preview.prepare(home, SCENE, cache).read_bytes() == _glb()
    stamp = source.stat().st_mtime_ns
    os.utime(source, ns=(stamp, stamp + 10_000_000))
    second = preview.prepare(home, SCENE, cache)
    source.write_bytes(b"another scene")
    os.utime(source, ns=(stamp, stamp + 10_000_000))
    third = preview.prepare(home, SCENE, cache)
    other = home / "other.blend"
    other.write_bytes(source.read_bytes())
    os.utime(other, ns=(stamp, stamp + 10_000_000))
    fourth = preview.prepare(home, other.name, cache)
    assert len({first, second, third, fourth}) == 4 and run.call_count == 5


def test_no_export_for_paths_outside_the_library_wrong_formats_or_large_inputs(library, monkeypatch):
    home, cache, run = library
    for path in (home / "file.py", home / ".hidden.blend", home.parent / "outside.blend"):
        path.write_bytes(b"data")
    (home / "empty.obj").touch()
    (home / "folder.fbx").mkdir()
    for path in ("../outside.blend", ".hidden.blend", "file.py", "empty.obj", "folder.fbx", "missing.stl"):
        with pytest.raises(RalphyError):
            preview.prepare(home, path, cache)
    monkeypatch.setattr(preview, "MAX_SOURCE", 2)
    with pytest.raises(RalphyError):
        preview.prepare(home, SCENE, cache)
    run.assert_not_called()


@pytest.mark.parametrize("failure", ["timeout", "exit", "startup", "corrupt", "oversize", "external", "empty", "edit"])
def test_no_partial_exports_survive_failure(library, monkeypatch, failure):
    home, cache, run = library
    if failure == "oversize":
        monkeypatch.setattr(preview, "MAX_GLB", 2)

    def fail(command, **kwargs):
        if failure == "startup":
            raise OSError("no Blender")
        output = {"corrupt": b"junk", "external": _glb(images=[{"uri": "image.png"}]), "empty": _glb(meshes=[])}
        Path(command[-1]).write_bytes(output.get(failure, _glb()))
        if failure == "timeout":
            raise subprocess.TimeoutExpired(command, timeout=1)
        if failure == "edit":
            (home / SCENE).write_bytes(b"saved while exporting")
        return subprocess.CompletedProcess(command, 1 if failure == "exit" else 0)

    run.side_effect = fail
    with pytest.raises(RalphyError) as err:
        preview.prepare(home, SCENE, cache)
    assert err.value.code == ("E_BUSY" if failure == "edit" else "E_PREVIEW")
    assert not list(cache.rglob("*.glb"))


def test_parallel_requests_share_conversions_and_run_one_at_a_time(library):
    home, cache, run = library
    (home / "other.obj").write_bytes(b"second")
    convert = run.side_effect
    active = 0

    def slow(*args, **kwargs):
        nonlocal active
        active += 1
        assert active == 1
        time.sleep(0.03)
        active -= 1
        return convert(*args, **kwargs)

    run.side_effect = slow
    with ThreadPoolExecutor(max_workers=4) as pool:
        paths = list(pool.map(lambda p: preview.prepare(home, p, cache), [SCENE, "other.obj"] * 2))
    assert paths[0:2] == paths[2:4] and run.call_count == 2


def test_fog_boxes_are_hidden_without_removing_surface_materials():
    def material(volume, surface, shader="BSDF_PRINCIPLED"):
        links = [SimpleNamespace(from_node=SimpleNamespace(type=shader))] if surface else []
        inputs = {"Volume": SimpleNamespace(is_linked=volume),
                  "Surface": SimpleNamespace(is_linked=surface, links=links)}
        node = SimpleNamespace(type="OUTPUT_MATERIAL", is_active_output=True, inputs=inputs)
        return SimpleNamespace(material=SimpleNamespace(node_tree=SimpleNamespace(nodes=[node])))

    def mesh(*slots):
        return SimpleNamespace(type="MESH", material_slots=slots, hide_set=Mock())

    fog = material(True, False)
    container = mesh(fog)
    shadow = mesh(material(False, True, "BSDF_TRANSPARENT"))
    retain = [mesh(fog, material(False, True)), mesh(material(True, True)), mesh(material(False, False)),
              mesh(SimpleNamespace(material=None)), mesh()]
    bpy = Mock()
    bpy.context.visible_objects = [container, shadow, *retain]
    assert export_model._prepare_scene(bpy, include_camera=False) is False
    container.hide_set.assert_called_once_with(True)
    shadow.hide_set.assert_called_once_with(True)
    for obj in retain:
        obj.hide_set.assert_not_called()
    bpy.data.objects.new.assert_not_called()


@pytest.mark.parametrize("kind", ["PERSP", "ORTHO"])
def test_camera_preset_is_a_single_copy_of_the_saved_evaluated_shot(kind):
    bpy = Mock()
    scene = bpy.context.scene
    original = scene.camera
    original.type, original.data.type = "CAMERA", kind
    other = Mock(type="CAMERA")
    bpy.context.visible_objects = [original, other]
    shot = original.evaluated_get.return_value
    assert export_model._prepare_scene(bpy, include_camera=True)
    camera = bpy.data.objects.new.return_value
    assert scene.camera is camera and camera.matrix_world is shot.matrix_world.copy.return_value
    copied = shot.data.copy.return_value
    assert copied.name == "RalphyActiveCamera"
    bpy.data.objects.new.assert_called_once_with("RalphyActiveCamera", copied)
    scene.collection.objects.link.assert_called_once_with(camera)
    for old in (other, original):
        old.hide_set.assert_called_once_with(True)
