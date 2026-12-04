"""8-BALL Jets offer in 8.2 (install/shared/8ball-jets-offer.sh).

Offline: `ollama` and `curl` are stubs that record their arguments. Nothing is
pulled, run or installed.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
HELPER = REPO / "install/shared/8ball-jets-offer.sh"
UBUNTU_82 = REPO / "install/ubuntu/8.2.sh"

STUB_OLLAMA = """#!/usr/bin/env bash
echo "ollama $*" >> "$STUB_LOG"
[[ "$1" == "run" && -n "${JETS_FAIL:-}" ]] && exit 1
exit 0
"""
STUB_CURL = """#!/usr/bin/env bash
echo "curl $*" >> "$STUB_LOG"
echo '{"models":[]}'
"""


@pytest.fixture()
def env(tmp_path: Path) -> dict[str, str]:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    for name, body in (("ollama", STUB_OLLAMA), ("curl", STUB_CURL)):
        f = bin_dir / name
        f.write_text(body)
        f.chmod(0o755)
    e = {k: v for k, v in os.environ.items() if not k.startswith(("EIGHTBALL_", "JETS_"))}
    e.update(PATH=f"{bin_dir}:{e['PATH']}", STUB_LOG=str(tmp_path / "stub.log"),
             EIGHTBALL_JETS_TTY=str(tmp_path / "no-tty"), EIGHTBALL_JETS_TTY_OUT=os.devnull)
    return e


def _offer(env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    script = f'source "{HELPER}"; eightball_offer_jets "test reason"; rc=$?; echo "model=$EIGHTBALL_JETS_MODEL"; exit $rc'
    return subprocess.run(["bash", "-c", script], capture_output=True, text=True, env=env, check=False)


def _log(env: dict[str, str]) -> str:
    p = Path(env["STUB_LOG"])
    return p.read_text() if p.exists() else ""


def test_jets_no_never_offers(env: dict[str, str]) -> None:
    env["EIGHTBALL_JETS"] = "no"
    r = _offer(env)
    assert r.returncode == 1
    assert "ollama" not in _log(env)


def test_jets_yes_signs_in_and_tests(env: dict[str, str]) -> None:
    env["EIGHTBALL_JETS"] = "yes"
    r = _offer(env)
    assert r.returncode == 0, r.stderr
    assert "model=gemma4:31b-cloud" in r.stdout
    log = _log(env)
    assert "ollama signin" in log
    assert "ollama run gemma4:31b-cloud" in log


def test_jets_not_answering_fails(env: dict[str, str]) -> None:
    env.update(EIGHTBALL_JETS="yes", JETS_FAIL="1")
    r = _offer(env)
    assert r.returncode == 1
    assert "model=\n" in r.stdout


def test_no_terminal_means_no(env: dict[str, str]) -> None:
    r = _offer(env)
    assert r.returncode == 1
    assert "ollama" not in _log(env)


def test_terminal_yes_accepts(env: dict[str, str], tmp_path: Path) -> None:
    answer = tmp_path / "answer"
    answer.write_text("y\n")
    env["EIGHTBALL_JETS_TTY"] = str(answer)
    r = _offer(env)
    assert r.returncode == 0, r.stderr


def test_terminal_no_declines(env: dict[str, str], tmp_path: Path) -> None:
    answer = tmp_path / "answer"
    answer.write_text("n\n")
    env["EIGHTBALL_JETS_TTY"] = str(answer)
    assert _offer(env).returncode == 1


def _run_82(env: dict[str, str], tmp_path: Path) -> subprocess.CompletedProcess[str]:
    env.update(
        EIGHTBALL_REPO_ROOT=str(REPO), EIGHTBALL_USE_MEASURED_HARDWARE_ENV="1",
        EIGHTBALL_SYSTEM_RAM_GB="2", EIGHTBALL_FREE_DISK_GB="100",
        PHILOSOPHER_ROOT=str(tmp_path / "philo"), EIGHTBALL_BIN_DIR=str(tmp_path / "bin2"),
    )
    return subprocess.run(["bash", str(UBUNTU_82), "--model-slug", "llama3.2"],
                          capture_output=True, text=True, env=env, check=False)


def test_ubuntu_82_no_fit_offers_jets(env: dict[str, str], tmp_path: Path) -> None:
    env["EIGHTBALL_JETS"] = "yes"
    r = _run_82(env, tmp_path)
    assert r.returncode == 0, r.stderr
    result = (tmp_path / "philo/8ball-result.txt").read_text()
    assert "Model: gemma4:31b-cloud" in result
    assert "Jets status: ACTIVE" in result
    assert (tmp_path / "bin2/8balljets").exists()


def test_ubuntu_82_no_fit_without_jets_fails(env: dict[str, str], tmp_path: Path) -> None:
    env["EIGHTBALL_JETS"] = "no"
    r = _run_82(env, tmp_path)
    assert r.returncode == 1
    assert "ollama signin" not in _log(env)


@pytest.mark.parametrize("path", sorted(str(p.relative_to(REPO)) for p in REPO.glob("install/**/8.2.sh")))
def test_every_bash_82_parses(path: str) -> None:
    subprocess.run(["bash", "-n", str(REPO / path)], check=True)
