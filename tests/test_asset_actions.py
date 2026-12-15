"""Local actions launch only known programs with validated arguments. No desktop app runs in these tests."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import Mock

import pytest

from ralphy.errors import RalphyError
from ralphy.panel import asset_actions as actions

SCENE = "Studio/A & B (final).BLEND"


@pytest.fixture
def home(ralphy_env):
    root = ralphy_env["home"]
    (root / SCENE).parent.mkdir(parents=True)
    (root / SCENE).touch()
    return root


@pytest.fixture(autouse=True)
def launch(monkeypatch):
    start = Mock()
    monkeypatch.setattr(actions.subprocess, "Popen", start)
    monkeypatch.setattr(actions.shutil, "which", lambda name: None)
    return start


@pytest.mark.parametrize("platform", ["win32", "darwin", "linux"])
def test_reveal_selects_file_or_shows_parent(home, monkeypatch, launch, platform):
    monkeypatch.setattr(actions.sys, "platform", platform)
    actions.reveal(home, SCENE)
    launch.assert_called_once()
    assert launch.call_args.kwargs["shell"] is False
    command = launch.call_args.args[0]
    target = (home / SCENE).resolve()
    if platform == "win32":
        assert Path(command[0]).name == "explorer.exe"
        assert command[1:] == ["/select,", str(target)]
    elif platform == "darwin":
        assert command == ["/usr/bin/open", "-R", str(target)]
    else:
        assert command == ["xdg-open", str(target.parent)]


@pytest.mark.parametrize("action", [actions.reveal, actions.open_blender])
@pytest.mark.parametrize("path", [None, "", "/Studio", "../away.blend", ".private/file", "file:stream",
                                  "Studio\\x.blend", "projects.json", "bad\x00.blend", "missing.blend"])
def test_unsafe_or_missing_target_never_launches(home, launch, action, path):
    with pytest.raises(RalphyError) as err:
        action(home, path)
    assert err.value.code in {"E_FORBIDDEN", "E_BAD_REQUEST", "E_NOT_FOUND"}
    launch.assert_not_called()


def test_hidden_or_external_symlink_never_launches(home, launch):
    for folder in (home / ".hidden", home.parent):
        target = folder / "test.blend"
        folder.mkdir(exist_ok=True)
        target.touch()
        alias = home / (folder.name.strip(".") + ".blend")
        try:
            alias.symlink_to(target)
        except OSError:
            pytest.skip("Symlink creation unavailable")
        with pytest.raises(RalphyError) as err:
            actions.reveal(home, alias.name)
        assert err.value.code == "E_FORBIDDEN"
    launch.assert_not_called()


@pytest.mark.parametrize("platform, binary", [("linux", "blender"), ("win32", "blender.exe"), ("win32", "blender.CMD")])
def test_blender_uses_executable_without_autoexec(home, launch, monkeypatch, platform, binary):
    monkeypatch.setattr(actions.sys, "platform", platform)
    executable = home.parent / "Program Files" / ("blender.exe" if platform == "win32" else "blender")
    executable.parent.mkdir()
    executable.touch()
    launcher = executable.parent / binary
    if binary.endswith(".CMD"):
        launcher.write_bytes(f'@"{executable}" %*\r\n'.encode())
    monkeypatch.setattr(actions.shutil, "which", lambda name: str(launcher))
    actions.open_blender(home, SCENE)
    launch.assert_called_once()
    assert launch.call_args.args[0] == [str(executable.resolve()), "--disable-autoexec", str((home / SCENE).resolve())]
    assert launch.call_args.kwargs["shell"] is False


@pytest.mark.parametrize("script", ['@"blender.exe" %*', '@"{exe}" %* & echo extra', '@"{exe}" %*\nother',
                                    '@"{exe}" --flag %*', '@"{other}" %*', '@"{local}" %*'])
def test_rejects_untrusted_windows_forwarder(home, launch, monkeypatch, script):
    monkeypatch.setattr(actions.sys, "platform", "win32")
    shim = home.parent / "blender.cmd"
    files = {"exe": home.parent / "blender.exe", "other": home.parent / "other.exe", "local": home / "blender.exe"}
    for file in files.values():
        file.touch()
    shim.write_text(script.format(**files), encoding="utf-8")
    monkeypatch.setattr(actions.shutil, "which", lambda name: str(shim))
    with pytest.raises(RalphyError) as err:
        actions.open_blender(home, SCENE)
    assert err.value.code == "E_BLENDER_NOT_FOUND"
    launch.assert_not_called()


def test_blender_rejects_other_files_and_directories(home, launch):
    (home / "file.blend1").touch()
    (home / "folder.blend").mkdir()
    for path in ("file.blend1", "folder.blend"):
        with pytest.raises(RalphyError) as err:
            actions.open_blender(home, path)
        assert err.value.code == "E_BAD_REQUEST"
    launch.assert_not_called()


def test_missing_blender_and_file_manager_errors(home, launch, monkeypatch):
    monkeypatch.setattr(actions.sys, "platform", "linux")
    with pytest.raises(RalphyError) as err:
        actions.open_blender(home, SCENE)
    assert err.value.code == "E_BLENDER_NOT_FOUND"
    launch.assert_not_called()
    launch.side_effect = FileNotFoundError
    with pytest.raises(RalphyError) as err:
        actions.reveal(home, SCENE)
    assert err.value.code == "E_APP_START"
