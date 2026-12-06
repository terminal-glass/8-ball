"""The macOS 8-BALL installer menu (install/mac/8ball.sh), run on Linux.

EIGHTBALL_MENU_UNAME=Darwin stands in for macOS. A stub curl copies local
fixture files and the installers the menu launches are stubs that record
their arguments. The menu refuses root, so most tests need a normal user.
"""

from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import tarfile
from pathlib import Path

import pytest
from test_install_menu import RECORDER, STUB_CURL, _key

REPO = Path(__file__).resolve().parents[1]
MENU = REPO / "install/mac/8ball.sh"
NINEBALL_MAC = "https://codeload.github.com/terminal-glass/9-ball/tar.gz/main"

needs_user = pytest.mark.skipif(os.geteuid() == 0, reason="the Mac menu refuses root")


@pytest.fixture()
def env(tmp_path: Path) -> dict[str, str]:
    files = tmp_path / "files"
    files.mkdir()
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    curl = bin_dir / "curl"
    curl.write_text(STUB_CURL)
    curl.chmod(0o755)
    e = {
        k: v
        for k, v in os.environ.items()
        if not k.startswith(("EIGHTBALL_", "COLORSCHAT_", "NINEBALL_", "GLASS_"))
    }
    e.update(
        PATH=f"{bin_dir}:{e['PATH']}",
        STUB_FILES=str(files),
        NO_COLOR="1",
        EIGHTBALL_MENU_UNAME="Darwin",
    )
    return e


def _run(env: dict[str, str], *args: str, menu: Path = MENU) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["bash", str(menu), *args],
        check=False,
        capture_output=True,
        text=True,
        env=env,
        stdin=subprocess.DEVNULL,
    )


def _ran(env: dict[str, str]) -> str:
    log = Path(env["STUB_FILES"]) / "ran.log"
    return log.read_text() if log.exists() else ""


def _put(env: dict[str, str], url: str, data: bytes) -> str:
    (Path(env["STUB_FILES"]) / _key(url)).write_bytes(data)
    return hashlib.sha256(data).hexdigest()


def test_menu_parses() -> None:
    subprocess.run(["bash", "-n", str(MENU)], check=True)


def test_no_bash4_only_syntax() -> None:
    text = MENU.read_text()
    for bad in (",,}", "^^}", "mapfile", "readarray", "declare -A", '"${PASS_ARGS[@]}" '):
        assert bad not in text, bad


def test_refuses_linux(env: dict[str, str]) -> None:
    env["EIGHTBALL_MENU_UNAME"] = "Linux"
    r = _run(env, "--option", "1")
    assert r.returncode != 0
    assert "install/ubuntu/8ball.sh" in r.stderr


@pytest.mark.skipif(os.geteuid() != 0, reason="checks the root refusal")
def test_refuses_root(env: dict[str, str]) -> None:
    r = _run(env, "--option", "1")
    assert r.returncode != 0
    assert "not with sudo" in r.stderr


@needs_user
def test_help_lists_four_options(env: dict[str, str]) -> None:
    r = _run(env, "--help")
    assert r.returncode == 0
    assert "(macOS)" in r.stdout
    for label in (
        "Hardware test and free trial",
        "ColorsChat AI",
        "Terminal Glass agent",
        "9-Ball",
    ):
        assert label in r.stdout


@needs_user
@pytest.mark.parametrize(
    "args,expected",
    [
        ((), "trial args:[]\n"),
        (("--", "--model", "qwen3:0.6b"), "trial args:[--model qwen3:0.6b]\n"),
    ],
)
def test_option1_runs_sibling_trial(
    env: dict[str, str], tmp_path: Path, args: tuple[str, ...], expected: str
) -> None:
    d = tmp_path / "mac"
    d.mkdir()
    shutil.copy(MENU, d / "8ball.sh")
    (d / "trial-install.sh").write_text(RECORDER.format(name="trial"))
    r = _run(env, "--option", "1", *args, menu=d / "8ball.sh")
    assert r.returncode == 0, r.stderr
    assert _ran(env) == expected


@needs_user
def test_option1_streamed_downloads_mac_trial(env: dict[str, str]) -> None:
    url = (
        "https://raw.githubusercontent.com/terminal-glass/8-ball/main/install/mac/trial-install.sh"
    )
    _put(env, url, RECORDER.format(name="trial").encode())
    menu = subprocess.run(
        ["bash", "-c", f'cat "{MENU}" | bash -s -- --option 1'],
        check=False,
        capture_output=True,
        text=True,
        env=env,
        stdin=subprocess.DEVNULL,
    )
    assert (Path(env["STUB_FILES"]) / "curl.log").read_text() == url + "\n"
    r = menu
    assert r.returncode == 0, r.stderr
    assert _ran(env) == "trial args:[]\n"


@needs_user
def test_option2_without_link_explains_without_sudo(env: dict[str, str]) -> None:
    r = _run(env, "--option", "2")
    assert r.returncode == 0
    assert "colors.chat" in r.stdout
    assert "sudo" not in r.stdout
    assert _ran(env) == ""


@needs_user
def test_option2_verified_runs(env: dict[str, str]) -> None:
    url = "https://example.invalid/colorschat-mac.sh"
    sha = _put(env, url, RECORDER.format(name="paid").encode())
    env.update(COLORSCHAT_INSTALLER_URL=url, COLORSCHAT_INSTALLER_SHA256=sha.upper())
    r = _run(env, "--option", "2")
    assert r.returncode == 0, r.stderr
    assert _ran(env) == "paid args:[]\n"


@needs_user
def test_option2_bad_checksum_not_run(env: dict[str, str]) -> None:
    url = "https://example.invalid/colorschat-mac.sh"
    _put(env, url, RECORDER.format(name="paid").encode())
    env.update(COLORSCHAT_INSTALLER_URL=url, COLORSCHAT_INSTALLER_SHA256="0" * 64)
    r = _run(env, "--option", "2")
    assert r.returncode != 0
    assert _ran(env) == ""


@needs_user
def test_option3_bundle_dir_runs_mac_installer(env: dict[str, str], tmp_path: Path) -> None:
    d = tmp_path / "glass"
    d.mkdir()
    (d / "install.sh").write_text(RECORDER.format(name="linux"))
    (d / "install-mac.sh").write_text(RECORDER.format(name="glass-mac"))
    env["GLASS_BUNDLE_DIR"] = str(d)
    r = _run(env, "--option", "3", "--", "--jets")
    assert r.returncode == 0, r.stderr
    assert _ran(env) == "glass-mac args:[--jets]\n"


@needs_user
def test_option3_verified_bundle_runs_mac_installer(env: dict[str, str], tmp_path: Path) -> None:
    src = tmp_path / "src" / "terminal-glass-option3"
    src.mkdir(parents=True)
    (src / "install-mac.sh").write_text(RECORDER.format(name="glass-mac"))
    out = tmp_path / "b.tar.gz"
    with tarfile.open(out, "w:gz") as tar:
        tar.add(src, arcname=src.name)
    url = "https://example.invalid/terminal-glass-option3.tar.gz"
    env.update(GLASS_BUNDLE_URL=url, GLASS_BUNDLE_SHA256=_put(env, url, out.read_bytes()))
    r = _run(env, "--option", "3")
    assert r.returncode == 0, r.stderr
    assert _ran(env) == "glass-mac args:[]\n"


@needs_user
def test_option3_without_bundle_is_coming_soon(env: dict[str, str]) -> None:
    r = _run(env, "--option", "3")
    assert r.returncode == 0
    assert "coming soon" in r.stdout


def _nineball_mac_bundle(tmp_path: Path, installer: str = "OpenClaw-Installer-Mac", controller: str = "49-mac.sh") -> bytes:
    src = tmp_path / "nb-src" / "9-ball-main"
    src.mkdir(parents=True)
    if installer:
        (src / installer).write_text('#!/bin/sh\ncd "$(dirname "$0")"\nexec bash ./%s "$@"\n' % controller)
    if controller:
        (src / controller).write_text('#!/usr/bin/env bash\necho "nine args:[$*] sub:$(ls 49-1-mac.sh)" >> "$STUB_FILES/ran.log"\n')
        (src / "49-1-mac.sh").write_text("#!/usr/bin/env bash\n")
    out = tmp_path / "nb.tar.gz"
    with tarfile.open(out, "w:gz") as tar:
        tar.add(src, arcname="9-ball-main")
    return out.read_bytes()


@needs_user
def test_option4_empty_mac_installer_not_released(env: dict[str, str], tmp_path: Path) -> None:
    _put(env, NINEBALL_MAC, _nineball_mac_bundle(tmp_path, installer="", controller=""))
    r = _run(env, "--option", "4")
    assert r.returncode == 0
    assert "9-Ball for Mac is not released yet" in r.stdout


@needs_user
def test_option4_runs_mac_controller_with_substages(env: dict[str, str], tmp_path: Path) -> None:
    _put(env, NINEBALL_MAC, _nineball_mac_bundle(tmp_path))
    r = _run(env, "--option", "4")
    assert r.returncode == 0, r.stderr
    assert _ran(env) == "nine args:[] sub:49-1-mac.sh\n"


@needs_user
def test_option4_mac_missing_controller_is_an_error(env: dict[str, str], tmp_path: Path) -> None:
    _put(env, NINEBALL_MAC, _nineball_mac_bundle(tmp_path, controller=""))
    r = _run(env, "--option", "4")
    assert r.returncode != 0
    assert "no 49-mac.sh controller" in r.stderr
