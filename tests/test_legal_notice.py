"""The free trial installers show the legal agreement notice (no acceptance)."""

from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
AGREEMENT_URL = "https://github.com/terminal-glass/8-ball/blob/main/LEGAL-AGREEMENT-v1.0.md"

BASH_ENTRY_SCRIPTS = sorted(
    p for p in (REPO / "install").rglob("trial-install.sh") if p != REPO / "install/mac/trial-install.sh"
)
PS_LANE_SCRIPTS = [
    REPO / "install/windows/cpu/trial-install.ps1",
    REPO / "install/windows/cuda/trial-install.ps1",
]


def test_agreement_file_is_in_repo_root() -> None:
    assert (REPO / "LEGAL-AGREEMENT-v1.0.md").is_file()


def test_every_bash_entry_script_is_covered() -> None:
    assert len(BASH_ENTRY_SCRIPTS) == 9


@pytest.mark.parametrize("script", BASH_ENTRY_SCRIPTS, ids=lambda p: str(p.relative_to(REPO)))
def test_bash_entry_script_shows_notice_after_parse_args(script: Path) -> None:
    text = script.read_text(encoding="utf-8")
    assert AGREEMENT_URL in text
    main = text[text.index("\nmain() {\n") :]
    parse = main.index('  parse_args "$@"\n')
    notice = main.index("  eightball_legal_notice\n")
    assert parse < notice, "notice must come after parse_args so --help stays quiet"
    assert "read " not in re.sub(r"#.*", "", text[text.index("eightball_legal_notice() {") : text.index("\nmain() {\n")])


@pytest.mark.parametrize("script", BASH_ENTRY_SCRIPTS[:1], ids=lambda p: str(p.relative_to(REPO)))
def test_bash_notice_prints_once_to_stderr(script: Path) -> None:
    text = script.read_text(encoding="utf-8")
    func = text[text.index("eightball_legal_notice() {") : text.index("\nmain() {\n")]
    env = {k: v for k, v in os.environ.items() if k != "EIGHTBALL_LEGAL_NOTICE_SHOWN"}
    result = subprocess.run(
        ["bash", "-c", func + "\neightball_legal_notice\neightball_legal_notice\n"],
        capture_output=True, text=True, env=env, check=True,
    )
    assert result.stdout == ""
    assert result.stderr.count("Notice: This free 8-BALL trial") == 1
    assert AGREEMENT_URL in result.stderr


@pytest.mark.parametrize("script", PS_LANE_SCRIPTS, ids=lambda p: str(p.relative_to(REPO)))
def test_windows_lane_shows_notice(script: Path) -> None:
    text = script.read_text(encoding="utf-8")
    assert AGREEMENT_URL in text
    assert text.index("EIGHTBALL_LEGAL_NOTICE_SHOWN") < text.index("Assert-NonElevated\n    Assert-NativeWindows")
