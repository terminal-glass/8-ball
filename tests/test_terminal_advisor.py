"""Offline terminal behavior with synthetic hardware and the packaged public catalog."""

import csv
import importlib.util
import json
import sys
from pathlib import Path
from unittest.mock import Mock

import pytest

KIT = Path(__file__).resolve().parents[1] / "install" / "contact-8-ball"
SPEC = importlib.util.spec_from_file_location("terminal_advisor_cli", KIT / "contact8.py")
cli = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(cli)
advisor = cli.advisor
GB = 1_000_000_000
TAG = "qwen3:1.7b"


def machine(**changes):
    return {
        "total": 16 * GB,
        "available": 12 * GB,
        "disk": 80 * GB,
        "cpus": 8,
        "features": ["avx"],
        "vram": None,
        "metal": None,
        "arch": "x86_64",
    } | changes


@pytest.fixture
def run(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(cli, "HOME", tmp_path / "eight ball")
    monkeypatch.setattr(cli.platform, "system", lambda: "Linux")
    monkeypatch.setattr(cli.platform, "machine", lambda: "x86_64")
    monkeypatch.setattr(cli.hardware, "snapshot", lambda _: machine())
    monkeypatch.setattr(cli.http.client, "HTTPConnection", Mock(side_effect=AssertionError))

    def invoke(*args):
        monkeypatch.setattr(sys, "argv", ["contact8.py", *map(str, args)])
        cli.main()
        return capsys.readouterr().out

    return invoke


def test_bundled_scan_is_offline_and_ordered(run):
    run("install", "linux")
    assert "https://colorschat.com" in run()
    report = json.loads(run("scan", "--limit", 3, "--json"))
    assert report["platform"] == "linux"
    assert report["installed_only"] is False
    assert report["matches"] > len(report["results"]) == 3
    assert report["catalog"] == advisor.catalog()["source"]
    assert all(r["estimated"] is True and r["bytes"] > 0 for r in report["results"])
    assert not (cli.HOME / "checks.sqlite3").exists()
    cli.http.client.HTTPConnection.assert_not_called()


def test_search_exact_family_and_empty(run):
    run("install", "linux")
    exact = json.loads(run("scan", "--find", TAG, "--json"))
    assert exact["matches"] == 1
    assert exact["results"][0]["tag"] == TAG
    family = json.loads(run("scan", "--find", "QWEN3:", "--limit", 64, "--json"))
    names = [row["tag"] for row in family["results"]]
    assert len(names) > 1 and all("qwen3:" in name.lower() for name in names)
    levels = [advisor.TIERS.index(r["tier"]) for r in family["results"]]
    assert levels == sorted(levels)
    assert "No matching models" in run("scan", "--find", "absent-model-xyz")
    # The reporting allowlist can contain tags unsuitable for local text generation.
    excluded = json.loads(run("scan", "--find", "nomic-embed-text:v1.5", "--json"))
    assert excluded["results"] == []


def test_installed_scan_excludes_remote_rows_and_skips_download_space(run, monkeypatch):
    run("install", "linux")
    monkeypatch.setattr(cli.hardware, "snapshot", lambda _: machine(disk=0))
    assert json.loads(run("scan", "--find", TAG, "--json"))["results"][0]["tier"] == "Heartbeat"
    rows = [
        {"name": TAG},
        {"name": TAG},
        {"name": "private:local"},
        {"name": "some:cloud"},
        {"name": "proxy:1b", "remote_model": TAG},
        {"name": "proxy:2b", "remote_host": "example.invalid"},
        {"name": "invalid\ntag"},
        None,
    ]
    local = Mock(return_value={"models": rows})
    monkeypatch.setattr(cli, "local", local)
    report = json.loads(run("scan", "--installed", "--json", "--port", 11439))
    local.assert_called_once_with(11439, "tags")
    assert report["installed_only"] is True
    assert [(r["tag"], r["tier"]) for r in report["results"]] == [
        (TAG, "Jets"),
        ("private:local", "Heartbeat"),
    ]
    local.return_value = {"models": []}
    assert not json.loads(run("scan", "--installed", "--json"))["results"]


def test_estimates_at_resource_boundaries():
    row = [GB, 3, 4, 6, 4]  # Synthetic download bytes and decimal GB thresholds.

    def tier(**kwargs):
        return advisor.TIERS[advisor.estimate(TAG, row, machine(**kwargs), "linux")[0]]

    assert tier(available=3 * GB - 1) == "Heartbeat"
    assert tier(available=3 * GB) == "Overnight"
    assert tier(available=4 * GB) == "Compatible"
    assert tier(available=5 * GB, disk=6 * GB) == "Jets"
    assert tier(disk=6 * GB - 1) == "Heartbeat"
    assert tier(available=None) == tier(disk=None) == "Heartbeat"
    assert tier(available=2 * GB, vram=4 * GB - 1) == "Heartbeat"
    assert tier(available=2 * GB, vram=4 * GB) == "Compatible"
    assert tier(available=2 * GB, vram=8 * GB) == "Jets"
    assert tier(available=2 * GB - 1, vram=8 * GB) == "Heartbeat"


def test_apple_specific_format_and_shared_memory():
    arm = machine(arch="arm64", metal=True)
    row = [2 * GB, 4, 6, 8, 6]
    name = "gemma4:12b-mlx"
    assert advisor.estimate(name, row, arm, "macos")[0] == 0
    assert advisor.estimate(name, row, machine(), "macos")[0] == 3
    assert advisor.estimate(name, row, machine(arch="arm64"), "chromebook-arm64")[0] == 3
    assert advisor.estimate(name, row, arm | {"available": 3 * GB}, "macos")[0] == 3


def test_unrated_probe_uses_installed_estimate_and_private_export(run, monkeypatch, tmp_path):
    run("install", "linux")
    monkeypatch.setattr(cli.hardware, "snapshot", lambda _: machine(disk=0, available=4 * GB))
    expected = json.loads(run("scan", "--find", TAG, "--json"))["results"][0]
    assert expected["tier"] == "Heartbeat"
    local = Mock(
        side_effect=[
            {"models": [{"name": TAG}]},
            {"capabilities": ["completion"]},
            {
                "done": True,
                "model": TAG,
                "response": "visible",
                "eval_count": 3,
                "eval_duration": 1,
            },
        ]
    )
    monkeypatch.setattr(cli, "local", local)
    text = run("test", TAG)
    assert "Overnight" in text and "tokens/s" not in text
    assert "Overnight" in run("review")
    run("record", "private:example", "Jets", "failed")
    dest = tmp_path / "results.csv"
    run("export", dest)
    with dest.open(newline="", encoding="utf-8") as handle:
        assert list(csv.reader(handle)) == [
            cli.EXPORT_FIELDS,
            ["linux", TAG, "Overnight", "test", "1", "0"],
        ]


def test_reinstall_preserves_reports_and_replaces_only_program_files(run):
    run("install", "linux")
    run("record", TAG, "Jets", "worked")
    stale = cli.HOME / "hardware.py"
    stale.write_text("# old copy", encoding="utf-8")
    unrelated = cli.HOME / "my notes.txt"
    unrelated.write_bytes(b"keep")
    previous = run("review")
    run("install", "linux", "--check")
    assert stale.read_text() == "# old copy"
    run("install", "linux")
    assert run("review") == previous
    assert unrelated.read_bytes() == b"keep"
    for name in cli.PARTS:
        assert (cli.HOME / name).read_bytes() == (KIT / name).read_bytes()


def test_interrupted_staging_leaves_previous_install_intact(run, monkeypatch):
    run("install", "linux")
    run("record", TAG, "Compatible", "failed")
    old = cli.HOME / "advisor.py"
    old.write_bytes(b"# previous install")
    original = {p.name: p.read_bytes() for p in cli.HOME.iterdir()}
    read = Path.read_bytes

    def interrupted(path):
        if path == KIT / "hardware.py":
            raise OSError("simulated missing source file")
        return read(path)

    monkeypatch.setattr(Path, "read_bytes", interrupted)
    with pytest.raises(OSError, match="simulated"):
        run("install", "linux")
    assert {p.name: p.read_bytes() for p in cli.HOME.iterdir()} == original


def test_invalid_scan_options_fail_before_any_local_request(run):
    run("install", "linux")
    for options in [
        ("--limit", 0),
        ("--limit", 10001),
        ("--port", 11439),
        ("--installed", "--port", 65536),
        ("--installed", "--port", 0),
    ]:
        with pytest.raises(ValueError):
            run("scan", *options)
    cli.http.client.HTTPConnection.assert_not_called()


def test_invalid_catalog_preserves_install(run, tmp_path, monkeypatch):
    import gzip

    run("install", "linux")
    installed = cli.HOME / "catalog.json.gz"
    before = installed.read_bytes()
    monkeypatch.setattr(advisor, "__file__", str(tmp_path / "advisor.py"))
    (tmp_path / "catalog.json.gz").write_bytes(gzip.compress(b"{}"))
    with pytest.raises(ValueError, match="catalog"):
        run("install", "linux")
    assert installed.read_bytes() == before
