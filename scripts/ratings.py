"""One catalog status, independent memory estimates and scoped runtime observations."""
import json
import math
from pathlib import Path

POLICY = json.loads((Path(__file__).resolve().parents[1] / "config/ratings.json").read_text())
LANES = ("windows/cpu", "ubuntu/cpu", "mac/apple-silicon")


def valid(x):
    return type(x) in (int, float) and math.isfinite(x) and x >= 0


def apply_floor(tag, estimate):
    reviewed = POLICY["reviewed_minima"].get(tag)
    if reviewed:
        for key, floor in (("min_system_ram_gb", "minimum_gb"), ("recommended_system_ram_gb", "recommended_gb")):
            if valid(estimate.get(key)):
                estimate[key] = max(estimate[key], reviewed[floor])
    return estimate


def memory(estimate, available):
    lo, rec = estimate.get("min_system_ram_gb"), estimate.get("recommended_system_ram_gb")
    if not valid(available) or not valid(lo) or not lo:
        return "unknown"
    if available < lo:
        return "insufficient"
    if not valid(rec) or rec < lo:
        return "unknown"
    return "recommended" if available >= rec else "constrained"


def rate(size, lane, profile, policy=POLICY):
    if lane not in LANES or type(profile) is not int or not 1 <= profile <= 9:
        raise ValueError("Expected a numbered PC CPU or Apple silicon profile")
    tag = size["ollama_ref"]
    mac = lane == "mac/apple-silicon"
    cloud = tag.endswith((":cloud", "-cloud"))
    catalog = policy["catalog_overrides"].get(tag, "active")
    if catalog not in ("active", "deprecated", "retired", "unknown"):
        raise ValueError("Invalid catalog status")
    budget = policy["profiles"]["mac_budget_gb" if mac else "pc_budget_gb"][profile - 1]
    estimate = apply_floor(tag, dict(size.get("estimated") or {}))
    hardware = memory(estimate, budget)
    if cloud or (not mac and "mlx" in tag.split(":")[-1].split("-")):
        hardware = "not_applicable"
    evidence = [r for r in policy["evidence"] if
                (r.get("tag"), r.get("lane"), r.get("profile")) == (tag, lane, profile)
                and r.get("status") in ("passed", "failed")
                and all(r.get(k) for k in ("digest", "os_build", "runtime", "machine", "date", "report"))]
    return {"catalog": catalog, "hardware": hardware, "estimated": True,
            "runtime": evidence[0]["status"] if len(evidence) == 1 else "untested"}


def write_ratings(pages, destination):
    with destination.open("w", encoding="utf-8") as handle:
        for _, page in sorted(pages.items()):
            for size in page["sizes"]:
                record = {"tag": size["ollama_ref"]}
                for lane in LANES:
                    ratings = [rate(size, lane, n) for n in range(1, 10)]
                    record["catalog"] = ratings[0]["catalog"]
                    record[lane] = {key: [r[key] for r in ratings] for key in ("hardware", "runtime")}
                handle.write(json.dumps(record, separators=(",", ":")) + "\n")
