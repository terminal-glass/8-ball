"""The Ubuntu 8-BALL installer menu (install/ubuntu/8ball.sh).

Offline: a stub curl copies local fixture files, and the installers the menu
launches are stubs that record their arguments. Nothing is installed.
"""

from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import tarfile
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
MENU = REPO / "install/ubuntu/8ball.sh"

STUB_CURL = r"""#!/usr/bin/env bash
# Stub curl: maps the URL to a file in $STUB_FILES, writes it to -o DEST.
out=""; url=""
while [[ $# -gt 0 ]]; do
  case "$1" in
    -o) out="$2"; shift 2 ;;
    --proto|--retry) shift 2 ;;
    -*) shift ;;
    *) url="$1"; shift ;;
  esac
done
echo "$url" >> "$STUB_FILES/curl.log"
src="$STUB_FILES/$(printf '%s' "$url" | sed 's#^https://##; s#/#_#g')"
[[ -f "$src" ]] || exit 22
cp "$src" "$out"
"""

RECORDER = """#!/usr/bin/env bash
echo "{name} args:[$*]" >> "$STUB_FILES/ran.log"
"""


def _key(url: str) -> str:
    return url.removeprefix("https://").replace("/", "_")


@pytest.fixture()
def env(tmp_path: Path) -> dict[str, str]:
    if shutil.which("bash") is None or not Path("/etc/os-release").is_file():
        pytest.skip("needs bash and /etc/os-release")
    os_id = subprocess.run(
        ["bash", "-c", ". /etc/os-release && printf %s \"$ID\""], check=False, capture_output=True, text=True
    ).stdout
    if os_id not in {"ubuntu", "debian"}:
        pytest.skip("menu only runs on Ubuntu/Debian")
    files = tmp_path / "files"
    files.mkdir()
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    curl = bin_dir / "curl"
    curl.write_text(STUB_CURL)
    curl.chmod(0o755)
    e = {k: v for k, v in os.environ.items() if not k.startswith(("EIGHTBALL_", "COLORSCHAT_", "NINEBALL_", "GLASS_"))}
    e.update(PATH=f"{bin_dir}:{e['PATH']}", STUB_FILES=str(files), NO_COLOR="1")
    return e


def _serve(env: dict[str, str], url: str, body: str) -> None:
    (Path(env["STUB_FILES"]) / _key(url)).write_text(body)


def _run(env: dict[str, str], *args: str, menu: Path = MENU) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["bash", str(menu), *args], check=False, capture_output=True, text=True, env=env, stdin=subprocess.DEVNULL
    )


def _ran(env: dict[str, str]) -> str:
    log = Path(env["STUB_FILES"]) / "ran.log"
    return log.read_text() if log.exists() else ""


def test_menu_parses() -> None:
    subprocess.run(["bash", "-n", str(MENU)], check=True)


def test_help_lists_four_options(env: dict[str, str]) -> None:
    r = _run(env, "--help")
    assert r.returncode == 0
    for label in ("Hardware test and free trial", "ColorsChat AI", "Terminal Glass agent", "9-Ball"):
        assert label in r.stdout


def test_no_terminal_and_no_option_fails_cleanly(env: dict[str, str]) -> None:
    r = subprocess.run(
        ["setsid", "bash", str(MENU)], check=False, capture_output=True, text=True, env=env, stdin=subprocess.DEVNULL
    )
    assert r.returncode != 0
    assert "--option" in r.stderr


def test_bad_option_rejected(env: dict[str, str]) -> None:
    r = _run(env, "--option", "7")
    assert r.returncode != 0
    assert "1, 2, 3 or 4" in r.stderr


def test_option1_runs_sibling_trial_with_passthrough(env: dict[str, str], tmp_path: Path) -> None:
    d = tmp_path / "ubuntu"
    d.mkdir()
    shutil.copy(MENU, d / "8ball.sh")
    (d / "trial-install.sh").write_text(RECORDER.format(name="trial"))
    r = _run(env, "--option", "1", "--", "--model", "qwen3:0.6b", menu=d / "8ball.sh")
    assert r.returncode == 0, r.stderr
    assert _ran(env) == "trial args:[--model qwen3:0.6b]\n"


def test_option1_streamed_downloads_trial(env: dict[str, str]) -> None:
    url = "https://raw.githubusercontent.com/terminal-glass/8-ball/main/install/ubuntu/trial-install.sh"
    _serve(env, url, RECORDER.format(name="trial"))
    menu_text = MENU.read_text()
    r = subprocess.run(
        ["bash", "-s", "--", "--option", "1"], check=False, input=menu_text, capture_output=True, text=True, env=env
    )
    assert r.returncode == 0, r.stderr
    assert url in (Path(env["STUB_FILES"]) / "curl.log").read_text()
    assert _ran(env) == "trial args:[]\n"


def test_option2_without_link_points_to_store(env: dict[str, str]) -> None:
    r = _run(env, "--option", "2")
    assert r.returncode == 0
    assert "https://colors.chat" in r.stdout
    assert _ran(env) == ""


def test_option2_runs_paid_installer_and_checks_sha(env: dict[str, str]) -> None:
    url = "https://example.invalid/paid-install.sh"
    body = RECORDER.format(name="paid")
    _serve(env, url, body)
    env["COLORSCHAT_INSTALLER_URL"] = url
    env["COLORSCHAT_INSTALLER_SHA256"] = hashlib.sha256(body.encode()).hexdigest()
    r = _run(env, "--option", "2", "--", "--license-key-file", "/root/k")
    assert r.returncode == 0, r.stderr
    assert _ran(env) == "paid args:[--license-key-file /root/k]\n"


def test_option2_bad_sha_installs_nothing(env: dict[str, str]) -> None:
    url = "https://example.invalid/paid-install.sh"
    _serve(env, url, RECORDER.format(name="paid"))
    env["COLORSCHAT_INSTALLER_URL"] = url
    env["COLORSCHAT_INSTALLER_SHA256"] = "0" * 64
    r = _run(env, "--option", "2")
    assert r.returncode != 0
    assert "checksum" in r.stderr
    assert _ran(env) == ""


def test_option2_refuses_plain_http(env: dict[str, str]) -> None:
    env["COLORSCHAT_INSTALLER_URL"] = "http://example.invalid/paid-install.sh"
    env["COLORSCHAT_INSTALLER_SHA256"] = "a" * 64
    r = _run(env, "--option", "2")
    assert r.returncode != 0
    assert "non-HTTPS" in r.stderr


def test_option2_link_without_sha_is_refused_before_download(env: dict[str, str]) -> None:
    url = "https://example.invalid/paid-install.sh"
    _serve(env, url, RECORDER.format(name="paid"))
    env["COLORSCHAT_INSTALLER_URL"] = url
    env.pop("COLORSCHAT_INSTALLER_SHA256", None)
    r = _run(env, "--option", "2")
    assert r.returncode != 0
    assert "COLORSCHAT_INSTALLER_SHA256 is required" in r.stderr
    curl_log = Path(env["STUB_FILES"]) / "curl.log"
    assert not curl_log.exists() or url not in curl_log.read_text()
    assert _ran(env) == ""


def test_option2_malformed_sha_is_refused_before_download(env: dict[str, str]) -> None:
    url = "https://example.invalid/paid-install.sh"
    _serve(env, url, RECORDER.format(name="paid"))
    env["COLORSCHAT_INSTALLER_URL"] = url
    env["COLORSCHAT_INSTALLER_SHA256"] = "not-a-checksum"
    r = _run(env, "--option", "2")
    assert r.returncode != 0
    assert "64-character SHA-256" in r.stderr
    curl_log = Path(env["STUB_FILES"]) / "curl.log"
    assert not curl_log.exists() or url not in curl_log.read_text()
    assert _ran(env) == ""


def test_option3_is_coming_soon(env: dict[str, str]) -> None:
    r = _run(env, "--option", "3")
    assert r.returncode == 0
    assert "coming soon" in r.stdout


NINEBALL_BUNDLE = "https://codeload.github.com/terminal-glass/9-ball/tar.gz/main"


def _nineball_bundle(tmp_path: Path, installer: str = "OpenClaw-Installer-Linux", controller: str = "49.sh") -> bytes:
    """A 9-Ball tree: the pointer, the controller and one substage, under a top folder like codeload's."""
    src = tmp_path / "nb-src" / "9-ball-main"
    src.mkdir(parents=True)
    if installer:
        (src / installer).write_text('#!/bin/sh\ncd "$(dirname "$0")"\nexec bash ./%s "$@"\n' % controller)
    if controller:
        (src / controller).write_text('#!/usr/bin/env bash\necho "nine args:[$*] sub:$(ls 49-1.sh)" >> "$STUB_FILES/ran.log"\n')
        (src / "49-1.sh").write_text("#!/usr/bin/env bash\n")
    out = tmp_path / "nb.tar.gz"
    with tarfile.open(out, "w:gz") as tar:
        tar.add(src, arcname="9-ball-main")
    return out.read_bytes()


def test_option4_empty_installer_says_not_released(env: dict[str, str], tmp_path: Path) -> None:
    (Path(env["STUB_FILES"]) / _key(NINEBALL_BUNDLE)).write_bytes(_nineball_bundle(tmp_path, installer="", controller=""))
    r = _run(env, "--option", "4")
    assert r.returncode == 0
    assert "not released yet" in r.stdout


def test_option4_runs_nineball_controller_with_substages(env: dict[str, str], tmp_path: Path) -> None:
    (Path(env["STUB_FILES"]) / _key(NINEBALL_BUNDLE)).write_bytes(_nineball_bundle(tmp_path))
    r = _run(env, "--option=4")
    assert r.returncode == 0, r.stderr
    assert _ran(env) == "nine args:[] sub:49-1.sh\n"


def test_option4_missing_controller_is_an_error(env: dict[str, str], tmp_path: Path) -> None:
    (Path(env["STUB_FILES"]) / _key(NINEBALL_BUNDLE)).write_bytes(_nineball_bundle(tmp_path, controller=""))
    r = _run(env, "--option", "4")
    assert r.returncode != 0
    assert "no 49.sh controller" in r.stderr
    assert _ran(env) == ""


def test_option4_bundle_checksum(env: dict[str, str], tmp_path: Path) -> None:
    data = _nineball_bundle(tmp_path)
    (Path(env["STUB_FILES"]) / _key(NINEBALL_BUNDLE)).write_bytes(data)
    env["NINEBALL_BUNDLE_SHA256"] = "0" * 64
    r = _run(env, "--option", "4")
    assert r.returncode != 0 and "failed its checksum" in r.stderr
    assert _ran(env) == ""
    env["NINEBALL_BUNDLE_SHA256"] = hashlib.sha256(data).hexdigest().upper()
    assert _run(env, "--option", "4").returncode == 0


def test_option4_download_failure_is_an_error(env: dict[str, str]) -> None:
    r = _run(env, "--option", "4")
    assert r.returncode != 0
    assert "Couldn't download the 9-Ball installer" in r.stderr


def _glass_bundle(tmp_path: Path, name: str = "terminal-glass-option3") -> bytes:
    src = tmp_path / "bundle-src" / name
    src.mkdir(parents=True)
    (src / "install.sh").write_text(RECORDER.format(name="glass"))
    out = tmp_path / "bundle.tar.gz"
    with tarfile.open(out, "w:gz") as tar:
        tar.add(src, arcname=name)
    return out.read_bytes()


def test_option3_runs_local_bundle_with_passthrough(env: dict[str, str], tmp_path: Path) -> None:
    d = tmp_path / "glass"
    d.mkdir()
    (d / "install.sh").write_text(RECORDER.format(name="glass"))
    env["GLASS_BUNDLE_DIR"] = str(d)
    r = _run(env, "--option", "3", "--", "--jets")
    assert r.returncode == 0, r.stderr
    assert _ran(env) == "glass args:[--jets]\n"


def test_option3_runs_verified_bundle(env: dict[str, str], tmp_path: Path) -> None:
    url = "https://example.invalid/terminal-glass-option3.tar.gz"
    data = _glass_bundle(tmp_path)
    (Path(env["STUB_FILES"]) / _key(url)).write_bytes(data)
    env.update(GLASS_BUNDLE_URL=url, GLASS_BUNDLE_SHA256=hashlib.sha256(data).hexdigest().upper())
    r = _run(env, "--option", "3")
    assert r.returncode == 0, r.stderr
    assert _ran(env) == "glass args:[]\n"


def test_option3_bundle_bad_checksum_not_run(env: dict[str, str], tmp_path: Path) -> None:
    url = "https://example.invalid/terminal-glass-option3.tar.gz"
    (Path(env["STUB_FILES"]) / _key(url)).write_bytes(_glass_bundle(tmp_path))
    env.update(GLASS_BUNDLE_URL=url, GLASS_BUNDLE_SHA256="0" * 64)
    r = _run(env, "--option", "3")
    assert r.returncode != 0
    assert "checksum" in r.stderr
    assert _ran(env) == ""


def test_option3_bundle_needs_checksum(env: dict[str, str]) -> None:
    env["GLASS_BUNDLE_URL"] = "https://example.invalid/terminal-glass-option3.tar.gz"
    r = _run(env, "--option", "3")
    assert r.returncode != 0
    assert "GLASS_BUNDLE_SHA256" in r.stderr
    assert not (Path(env["STUB_FILES"]) / "curl.log").exists()


def test_option3_bundle_rejects_unsafe_paths(env: dict[str, str], tmp_path: Path) -> None:
    url = "https://example.invalid/evil.tar.gz"
    out = tmp_path / "evil.tar.gz"
    payload = tmp_path / "x.sh"
    payload.write_text("echo pwned")
    with tarfile.open(out, "w:gz") as tar:
        tar.add(payload, arcname="../install.sh")
    data = out.read_bytes()
    (Path(env["STUB_FILES"]) / _key(url)).write_bytes(data)
    env.update(GLASS_BUNDLE_URL=url, GLASS_BUNDLE_SHA256=hashlib.sha256(data).hexdigest())
    r = _run(env, "--option", "3")
    assert r.returncode != 0
    assert "unsafe paths" in r.stderr
