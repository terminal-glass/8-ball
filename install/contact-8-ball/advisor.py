"""Offline terminal recommendations using public ColorsChat catalog estimates."""

import gzip
import json
import math
from pathlib import Path

GB = 1_000_000_000
TIERS = ("Jets", "Compatible", "Overnight", "Heartbeat")
STARTERS = (
    "qwen3:1.7b",
    "smollm2:135m-instruct-q4_K_M",
    "llama3.2:1b",
    "tinyllama:1.1b",
    "qwen2.5:0.5b",
    "qwen3:4b-instruct",
    "llama3.2:3b",
    "llama3.1:8b",
    "phi4:14b",
    "gpt-oss:20b",
    "qwen3-coder:30b",
    "llama3.3:70b",
)


def catalog():
    with gzip.open(Path(__file__).with_name("catalog.json.gz"), "rt", encoding="utf-8") as f:
        data = json.load(f)
    if (
        not isinstance(data, dict)
        or not isinstance(data.get("source"), str)
        or not isinstance(data.get("tags"), dict)
        or not data["tags"]
        or not any(data["tags"].values())
    ):
        raise ValueError("Invalid catalog. Extract the full 8-Ball ZIP again.")
    for row in data["tags"].values():
        if row is None:
            continue
        if (
            not isinstance(row, list)
            or len(row) != 5
            or any(
                x is not None and (type(x) not in (int, float) or not 0 <= x < 1e18) for x in row
            )
        ):
            raise ValueError("Invalid model data. Extract the full 8-Ball ZIP again.")
    return data


def speed_tier(rate):
    """The same generation-rate boundaries used by ColorsChat Jets on Mac."""
    if type(rate) not in (float, int) or not math.isfinite(rate) or rate <= 0:
        return "Heartbeat"
    return "Jets" if rate >= 28 else "Compatible" if rate >= 10 else "Overnight"


def estimate(name, row, hw, target, installed=False):
    """Return a guidance tier and the limiting observation. No measured scores here."""
    if not row:
        return 3, "no eligible local text profile"
    if "mlx" in name.lower().split(":")[-1].split("-") and not (
        target == "macos" and hw["arch"] == "arm64"
    ):
        return 3, "Apple silicon format"
    if "nvfp4" in name.lower().split(":")[-1].split("-"):
        return 3, "NVFP4 runtime support unverified"
    size, minimum, recommended, disk, gpu = row
    if not size or not minimum or not recommended:
        return 3, "missing catalog measurements"
    if not installed:
        if hw["disk"] is None or not disk:
            return 3, "disk space unknown"
        if hw["disk"] < disk * GB:
            return 3, f"needs about {disk:g} GB of free disk"
    free = hw["available"]
    if free is None or not hw["total"]:
        return 3, "available RAM unknown"
    # Use one device at a time. Never add shared graphics memory to system RAM.
    if gpu and hw["vram"] and hw["vram"] >= gpu * GB and free >= 2 * GB:
        if gpu * GB <= 0.75 * hw["vram"] and size <= 12 * GB:
            return 0, "room on one NVIDIA GPU"
        return 1, "estimated GPU fit"
    if free < minimum * GB:
        return 3, f"needs about {minimum:g} GB of available RAM"
    if free < recommended * GB:
        return 2, "limited RAM headroom"
    if hw["metal"] and hw["arch"] == "arm64":
        if size <= 3.5 * GB and free >= 1.25 * recommended * GB:
            return 0, "small model with Metal headroom"
        return 1, "fits shared memory"
    n = hw["cpus"] or 0
    features = hw.get("features")
    pc = hw.get("arch") in {"x86_64", "x86", "i686"}
    # Logical CPU count alone overstated speed on CPU-only x86 guests.
    # Treat unknown instruction support separately from confirmed absence.
    if size >= 0.5 * GB and n <= 8 and pc and features is not None and "avx2" not in features:
        return 2, "CPU without AVX2 on up to eight threads"
    if n >= 4 and size <= GB and free >= 1.25 * recommended * GB:
        return 0, "light CPU workload"
    if n >= 2 and size <= 5 * GB:
        return 1, "fits available CPU memory"
    return 2, "heavy or uncertain CPU workload"


def scan(target, hw, query=None, limit=8, installed=None, measurements=None):
    data = catalog()
    tags = data["tags"]
    if installed is not None:
        names = list(installed)
    elif query:
        names = [k for k, v in tags.items() if v]
    else:
        names = [k for k in STARTERS if tags.get(k)]
    if query:
        term = query.casefold()
        exact = [n for n in names if n == query]
        family = [n for n in names if n.partition(":")[0].casefold() == term]
        names = exact or family or [n for n in names if term in n.casefold()]
    rows = []
    for name in names:
        row = tags.get(name)
        tier, reason = estimate(name, row, hw, target, installed is not None)
        item = {
            "tag": name,
            "tier": TIERS[tier],
            "reason": reason,
            "bytes": row[0] if row else None,
            "estimated": True,
        }
        if installed is not None and measurements and name in measurements:
            rate, date, predicted = measurements[name]
            measured = speed_tier(rate)
            item.update(
                prediction=predicted,
                current_estimate=TIERS[tier],
                measured_tier=measured,
                measured_tps=rate,
                measured_on=date,
            )
            # Earlier speed cannot override today's capacity or format warnings.
            if tier != 3 and reason != "limited RAM headroom" and measured != "Heartbeat":
                item.update(tier=measured, estimated=False)
        rows.append(item)
    rows.sort(key=lambda r: TIERS.index(r["tier"]))
    return {
        "platform": target,
        "hardware": hw,
        "catalog": data["source"],
        "matches": len(rows),
        "results": rows[:limit],
        "installed_only": installed is not None,
    }


def display(report):
    def gb(value):
        return "unknown" if value is None else f"{value / GB:.1f} GB"

    hw = report["hardware"]
    print(f"8-Ball by ColorsChat  |  {report['platform']}  |  {hw['arch'] or 'unknown CPU'}")
    cpu = f"{hw['cpus'] or '?'} logical CPUs"
    if hw["features"]:
        cpu += "  " + " ".join(hw["features"]).upper()
    print(f"{cpu}  |  RAM {gb(hw['available'])} available of {gb(hw['total'])}")
    extra = "  |  Metal detected" if hw["metal"] else ""
    if hw["vram"]:
        extra += "  |  Largest free NVIDIA memory " + gb(hw["vram"])
    print(f"Disk {gb(hw['disk'])} free{extra}")
    if report["platform"].startswith("chromebook"):
        print("Memory reflects the Linux environment inside ChromeOS.")
    if "port" in report:
        print(f"Installed models on local port {report['port']}")
    print(f"\nModel guidance  |  Catalog {report['catalog']}  |  Download sizes in GB")
    for r in report["results"]:
        print(f"{r['tier']:<11} {r['tag']:<23}  {gb(r['bytes']):>9}  {r['reason']}")
        if "measured_tps" in r:
            before = r["prediction"] or "unrecorded"
            print(
                f"  {r['measured_on']}  |  Prediction at test {before}"
                f"  |  Measured {r['measured_tier']} ({r['measured_tps']:.2f} tokens/s)"
            )
            print(f"  Current estimate for a new load {r['current_estimate']}")
            if r["estimated"] and "RAM" in r["reason"]:
                print("  A loaded model may already occupy RAM. The saved speed is unchanged.")
    if not report["matches"]:
        print("No matching models. Try scan without a filter.")
    elif report["matches"] > len(report["results"]):
        print(f"Showing {len(report['results'])} of {report['matches']}. Use --find or --limit.")
    if report["results"] and all(
        r["tier"] == "Heartbeat" and "measured_tps" not in r for r in report["results"]
    ):
        print("No clear fit in this selection. Check the reasons above or try another model.")
    print("\nJets = likely fast. Compatible = likely usable.")
    print("Overnight = may be very slow. Heartbeat = unknown or short on resources.")
    print("Ratings are estimates unless marked measured. Use test MODEL:TAG --runs 3 to compare.")
    print("Explore independent AI with ColorsChat  https://colorschat.com")
