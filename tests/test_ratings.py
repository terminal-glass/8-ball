import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def load(script):
    spec = importlib.util.spec_from_file_location(script, ROOT / "scripts" / (script + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


ratings = load("ratings")
common = load("c10_common")
mac = {"lane_path": "mac/apple-silicon", "gpu_lane": True}
hw = {"usable_model_ram_gb": 10, "system_ram_gb": 16, "minimum_free_disk_gb": 30}
size = {"ollama_ref": "llama3.1:8b", "estimated": {"min_system_ram_gb": 9.66,
        "recommended_system_ram_gb": 11.59, "min_vram_gb": 5.63, "min_disk_gb": 10.88}}


def test_apple_only_one_pool():
    assert common.evaluate_lane_fit(size, mac, hw).fit_status == "fit"
    for field in ("usable_model_ram_gb", "minimum_free_disk_gb"):
        assert common.evaluate_lane_fit(size, mac, dict(hw, **{field: None})).fit_status == "unknown"
        assert common.evaluate_lane_fit(size, mac, dict(hw, total_vram_gb=80, **{field: 9})).fit_status == "no_fit"
    assert common.evaluate_lane_fit(size, {"lane_path": "windows/cuda", "gpu_lane": True}, hw).fit_status == "unknown"


def test_nine_and_boundaries():
    for lane in ratings.LANES[:2]:
        assert [ratings.rate(size, lane, i)["hardware"] for i in range(1, 10)] == ["insufficient"]*3+["recommended"]*6
    assert ratings.rate(size, ratings.LANES[2], 2)["hardware"] == "constrained"
    assert ratings.memory(size["estimated"], 9.66) == "constrained"
    assert ratings.memory(size["estimated"], 11.59) == "recommended"
    assert ratings.memory({}, 16) == "unknown"
    assert ratings.rate(dict(size, ollama_ref="gemma4:e2b"), ratings.LANES[2], 2)["hardware"] == "insufficient"
    with pytest.raises(ValueError):
        ratings.rate(size, "windows/cpu", 0)


def test_independent_and_scoped():
    tag = size["ollama_ref"]
    obs = {
        "tag": tag, "lane": "windows/cpu", "profile": 4, "status": "failed",
        "digest": "fixture", "os_build": "test", "runtime": "test",
        "machine": "test", "date": "test", "report": "test",
    }
    policy = dict(ratings.POLICY, catalog_overrides={tag: "deprecated"}, evidence=[obs])
    r = ratings.rate(size, "windows/cpu", 4, policy)
    assert r == {
        "catalog": "deprecated", "estimated": True,
        "hardware": "recommended", "runtime": "failed",
    }
    assert ratings.rate(size, "ubuntu/cpu", 4, policy)["runtime"] == "untested"
    assert ratings.rate(size, "windows/cpu", 5, policy)["runtime"] == "untested"
    assert ratings.rate(dict(size, ollama_ref="test:cloud"), "windows/cpu", 5)["hardware"] == "not_applicable"


def test_generated():
    source = ROOT / "profiles/ratings.jsonl"
    if not source.exists():
        pytest.skip("Run profile generator for generated data checks")
    seen = set()
    with source.open() as f:
        for line in f:
            row = json.loads(line)
            assert row["tag"] not in seen
            seen.add(row["tag"])
            for lane in ratings.LANES:
                assert len(row[lane]["runtime"]) == len(row[lane]["hardware"]) == 9
    assert len(seen) == json.loads((ROOT / "profiles/manifest.json").read_text())["counts"]["distinct_model_sizes"]
