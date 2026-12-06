"""Offline checks for the native Mac app payload (install/mac/app) and its scripts."""

from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
MAC = ROOT / "install" / "mac"
APP = MAC / "app"

pytestmark = pytest.mark.skipif(os.name != "posix", reason="bash scripts")


def _bash(*args: str, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    full = {**os.environ, **(env or {})}
    return subprocess.run(["bash", *args], capture_output=True, text=True, env=full, timeout=60, check=False)


def test_mac_lane_never_calls_bare_python3() -> None:
    """A new Mac has no usable python3; every call must go through EIGHTBALL_PYTHON."""
    files = [*MAC.glob("*/*.sh"), MAC / "lib" / "macos-common.sh", ROOT / "scripts" / "macos-observe-host.sh"]
    bare = re.compile(r'(^|[\s|(])python3(\s|$)')
    for path in files:
        for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            code = line.split("#", 1)[0]
            assert not bare.search(code.replace('"${EIGHTBALL_PYTHON:-python3}"', "PY")), f"{path}:{n}: {line}"


def test_payload_has_no_homebrew() -> None:
    for path in [*MAC.rglob("*.sh"), *APP.rglob("*.swift")]:
        text = path.read_text(encoding="utf-8")
        assert not re.search(r"\bbrew (install|list|--prefix|shellenv)", text), path


def test_all_mac_scripts_parse() -> None:
    for path in [*MAC.rglob("*.sh")]:
        result = _bash("-n", str(path))
        assert result.returncode == 0, f"{path}: {result.stderr}"


def test_ollama_download_is_opt_in_https_and_signature_checked() -> None:
    common = (MAC / "lib" / "macos-common.sh").read_text(encoding="utf-8")
    assert "codesign --verify --deep --strict" in common
    assert "spctl --assess --type execute" in common
    assert 'OLLAMA_TEAM_ID:-3MU9H2V9Y9' in common
    for lane in ("apple-silicon", "intel"):
        text = (MAC / lane / "8.1.sh").read_text(encoding="utf-8")
        assert 'EIGHTBALL_INSTALL_OLLAMA:-0}" == "1"' in text


def test_uninstall_dry_run_changes_nothing(tmp_path: Path) -> None:
    root = tmp_path / "state"
    root.mkdir()
    (root / "8ball-result.txt").write_text("model: qwen3:4b\n", encoding="utf-8")
    result = _bash(str(MAC / "uninstall.sh"), "--dry-run", env={"EIGHTBALL_ROOT": str(root), "HOME": str(tmp_path)})
    if os.geteuid() == 0:
        assert result.returncode != 0
        return
    assert result.returncode == 0, result.stderr
    assert "would remove" in result.stdout
    assert root.is_dir()


def test_uninstall_keeps_user_installed_ollama(tmp_path: Path) -> None:
    if os.geteuid() == 0:
        pytest.skip("uninstall refuses root")
    root = tmp_path / "state"
    root.mkdir()
    result = _bash(str(MAC / "uninstall.sh"), "--remove-ollama", "--dry-run",
                   env={"EIGHTBALL_ROOT": str(root), "HOME": str(tmp_path)})
    assert result.returncode == 0, result.stderr
    assert "was not installed by 8-BALL" in result.stdout


def test_menu_nineball_bundle_requires_checksum() -> None:
    result = _bash(str(MAC / "8ball.sh"), "--option", "4",
                   env={"EIGHTBALL_MENU_UNAME": "Darwin", "NINEBALL_BUNDLE_URL": "https://example.invalid/9.tar.gz",
                        "NINEBALL_BUNDLE_SHA256": "nope"})
    if os.geteuid() == 0:
        assert "not with sudo" in result.stderr
        return
    assert result.returncode != 0
    assert "SHA-256" in result.stderr


def test_build_script_pins_runtimes_and_checks_publisher_checksums() -> None:
    lock = (APP / "runtime.lock").read_text(encoding="utf-8")
    assert re.search(r"^NODE_VERSION=24\.\d+\.\d+$", lock, re.MULTILINE), "OpenClaw needs Node 24.16+"
    assert re.search(r"^PYTHON_VERSION=3\.\d+\.\d+$", lock, re.MULTILINE)
    build = (APP / "build.sh").read_text(encoding="utf-8")
    assert "SHASUMS256.txt" in build and "SHA256SUMS" in build
    assert "--options runtime" in build and "notarytool" in build
    assert "BundleIsRelocatable" in build
    assert 'codesign --verify --strict "$f"' in build


def test_app_never_handles_license_keys() -> None:
    """Option 2 is a verified hand-off; license logic stays in the private paid installer."""
    swift = "\n".join(p.read_text(encoding="utf-8") for p in APP.glob("Sources/*.swift")).lower()
    for word in ("license_key", "licensekey", "beanstock", "passport", "stripe", "shopify"):
        assert word not in swift, word
    assert "pkgutil" in swift and "spctl" in swift and "sha256" in swift


def test_trial_install_guards_empty_model_args_for_bash32() -> None:
    """macOS bash 3.2 treats an empty array as unset under set -u (seen in CI)."""
    for lane in ("apple-silicon", "intel"):
        text = (MAC / lane / "trial-install.sh").read_text(encoding="utf-8")
        assert '${model_args[@]+"${model_args[@]}"}' in text, lane
        assert ' "${model_args[@]}"' not in text.replace('+"${model_args[@]}"', ""), lane


def test_uninstall_baseline_is_first_run_only() -> None:
    """A repeat install must not mark 8-BALL's own model as the user's (seen in CI)."""
    common = (MAC / "lib" / "macos-common.sh").read_text(encoding="utf-8")
    assert '[[ ! -f "${EIGHTBALL_ROOT}/.models-before-8ball" ]]' in common
    assert ".models-before-8ball" in (MAC / "uninstall.sh").read_text(encoding="utf-8")
