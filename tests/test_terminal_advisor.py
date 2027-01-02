"""Offline terminal behavior with synthetic hardware and the packaged public catalog."""

import csv
import importlib.util
import json
import sqlite3
import sys
from contextlib import closing
from pathlib import Path
from unittest.mock import Mock, call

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


def test_default_list_retries_only_after_connection_refused(run, monkeypatch):
    run("install", "linux")
    tags = {"models": [{"name": TAG}]}
    local = Mock(side_effect=[ConnectionRefusedError(), tags])
    monkeypatch.setattr(cli, "local", local)
    assert TAG in run("list")
    assert local.call_args_list == [call(11434, "tags"), call(11439, "tags")]


@pytest.mark.parametrize(
    ("options", "error"),
    [(("--port", 11434), ConnectionRefusedError), ((), TimeoutError), ((), ValueError)],
)
def test_list_does_not_switch_explicit_ports_or_mask_other_errors(run, monkeypatch, options, error):
    run("install", "linux")
    local = Mock(side_effect=error)
    monkeypatch.setattr(cli, "local", local)
    with pytest.raises(error):
        run("list", *options)
    local.assert_called_once_with(11434, "tags")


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
        (TAG, "Overnight"),
        ("private:local", "Heartbeat"),
    ]
    local.return_value = {"models": []}
    assert not json.loads(run("scan", "--installed", "--json"))["results"]


def test_estimates_at_resource_boundaries():
    row = [GB, 3, 4, 6, 4]  # Synthetic download bytes and decimal GB thresholds.

    def tier(**kwargs):
        return advisor.TIERS[
            advisor.estimate(TAG, row, machine(features=["avx2"], **kwargs), "linux")[0]
        ]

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


@pytest.mark.parametrize("features", [[], ["avx"]])
@pytest.mark.parametrize("size", [1_300_000_000, 1_400_000_000])
def test_four_core_cpu_without_avx2_is_cautious_despite_free_ram(features, size):
    hw = machine(cpus=4, features=features)
    row = [size, 3, 4, 6, 4]
    index, _ = advisor.estimate(TAG, row, hw, "linux")
    assert advisor.TIERS[index] == "Overnight"


def test_windows_avx_only_tinyllama_uses_cpu_caution():
    hw = machine(cpus=8, features=["avx"], total=10 * GB, available=7 * GB)
    name = "tinyllama:1.1b"
    result = advisor.scan("windows", hw, query=name)["results"][0]
    assert result["tier"] == "Overnight"
    assert "AVX2" in result["reason"]
    assert advisor.scan("windows", hw | {"vram": 8 * GB}, name)["results"][0]["tier"] == "Jets"
    assert (
        advisor.scan("windows", hw | {"features": ["avx2"]}, name)["results"][0]["tier"] == "Jets"
    )


def test_avx2_qwen_estimate_does_not_promise_jets_before_measurement():
    hw = machine(cpus=8, features=["avx", "avx2"])
    result = advisor.scan("linux", hw, query=TAG)["results"][0]
    assert result["tier"] == "Compatible"
    assert result["estimated"] is True


@pytest.mark.parametrize(
    ("rate", "tier"),
    [
        (40, "Jets"),
        (28, "Jets"),
        (27.99, "Compatible"),
        (10, "Compatible"),
        (9.99, "Overnight"),
        (0.01, "Overnight"),
        (0, "Heartbeat"),
        (-1, "Heartbeat"),
        (None, "Heartbeat"),
        (float("nan"), "Heartbeat"),
        (float("inf"), "Heartbeat"),
    ],
)
def test_measured_speed_tier_boundaries(rate, tier):
    assert advisor.speed_tier(rate) == tier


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
    assert [c.args[1] for c in local.call_args_list] == ["tags", "show", "generate"]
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


@pytest.fixture
def benchmark(run, monkeypatch):
    monkeypatch.setattr(cli.hardware, "snapshot", lambda _: machine(cpus=4))
    run("install", "linux")
    # 40, 16, 4 tokens/s. The median differs from the first and last samples and the mean.
    durations = iter([500_000_000, 1_250_000_000, 5_000_000_000])
    model = {"name": TAG, "digest": "a" * 64}

    def respond(port, route, body=None):
        if route == "tags":
            return {"models": [model.copy()]}
        assert body["model"] == TAG
        if route == "show":
            return {"capabilities": ["completion"]}
        assert route == "generate"
        return {
            "done": True,
            "model": TAG,
            "response": "visible",
            "eval_count": 20,
            "eval_duration": next(durations),
            "load_duration": 90_000_000_000,
        }

    local = Mock(side_effect=respond)
    monkeypatch.setattr(cli, "local", local)
    text = run("test", TAG, "Overnight", "--runs", 3)
    return text, local, model


def test_three_runs_save_one_median_against_the_original_prediction(benchmark):
    text, local, _ = benchmark
    assert sum(c.args[1] == "generate" for c in local.call_args_list) == 3
    assert "median" in text.lower() and "Compatible" in text
    with closing(sqlite3.connect(cli.HOME / "checks.sqlite3")) as db:
        assert db.execute(
            "SELECT model, tier, source, worked, tokens_per_second FROM checks"
        ).fetchall() == [(TAG, "Overnight", "test", 1, 16.0)]


def test_cached_speed_requires_installed_scan_same_port_and_same_digest(run, benchmark):
    _, local, model = benchmark
    local.reset_mock()
    offline = json.loads(run("scan", "--find", TAG, "--json"))["results"][0]
    local.assert_not_called()
    assert offline["tier"] == "Overnight" and offline["estimated"] is True
    measured = json.loads(run("scan", "--installed", "--json"))["results"][0]
    assert measured["prediction"] == "Overnight"
    assert measured["tier"] == "Compatible" and measured["estimated"] is False
    assert measured["measured_tps"] == 16
    other = json.loads(run("scan", "--installed", "--port", 11439, "--json"))["results"][0]
    assert other["tier"] == "Overnight" and "measured_tps" not in other
    model["digest"] = "b" * 64
    changed = json.loads(run("scan", "--installed", "--json"))["results"][0]
    assert changed["tier"] == "Overnight" and "measured_tps" not in changed


@pytest.mark.parametrize(("free", "tier"), [(4 * GB, "Overnight"), (2 * GB, "Heartbeat")])
def test_saved_speed_cannot_override_current_ram_warning(run, benchmark, monkeypatch, free, tier):
    monkeypatch.setattr(cli.hardware, "snapshot", lambda _: machine(cpus=4, available=free))
    result = json.loads(run("scan", "--installed", "--json"))["results"][0]
    assert result["measured_tier"] == "Compatible"
    assert result["tier"] == tier and result["estimated"] is True
    assert "RAM" in result["reason"]
    assert result["prediction"] == "Overnight"
    assert result["current_estimate"] == tier
    output = run("scan", "--installed")
    assert "Prediction at test Overnight" in output and "Measured Compatible" in output
    assert f"Current estimate for a new load {tier}" in output
    assert "already occupy RAM" in output and "No clear fit" not in output


def test_changed_digest_between_runs_aborts_without_saving_a_vote(run, monkeypatch):
    run("install", "linux")
    local = Mock(
        side_effect=[
            {"models": [{"name": TAG, "digest": "a" * 64}]},
            {"capabilities": ["completion"]},
            {
                "done": True,
                "model": TAG,
                "response": "visible",
                "eval_count": 20,
                "eval_duration": 1_000_000_000,
            },
            {"models": [{"name": TAG, "digest": "b" * 64}]},
        ]
    )
    monkeypatch.setattr(cli, "local", local)
    with pytest.raises(ValueError, match="changed between samples"):
        run("test", TAG, "--runs", 3)
    assert [c.args[1] for c in local.call_args_list] == ["tags", "show", "generate", "tags"]
    assert not (cli.HOME / "checks.sqlite3").exists()


def test_two_runs_rejected_before_contacting_runtime(run):
    run("install", "linux")
    with pytest.raises(SystemExit) as exc:
        run("test", TAG, "--runs", 2)
    assert exc.value.code == 2
    cli.http.client.HTTPConnection.assert_not_called()
    assert not (cli.HOME / "checks.sqlite3").exists()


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


def test_benchmark_without_previous_prediction_is_readable(run, benchmark):
    with closing(sqlite3.connect(cli.HOME / "checks.sqlite3")) as db:
        db.execute("ALTER TABLE benchmarks RENAME TO original")
        db.execute(
            "CREATE TABLE benchmarks AS SELECT target, model, profile, digest, port, rate, day FROM original"
        )
        db.commit()
    assert "Prediction at test unrecorded" in run("scan", "--installed")
    run("record", TAG, "Compatible", "worked")
    with closing(sqlite3.connect(cli.HOME / "checks.sqlite3")) as db:
        assert db.execute("SELECT predicted, rate FROM benchmarks").fetchall() == [(None, 16.0)]
