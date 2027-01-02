"""Make the small offline lookup table from the public catalog. No network access."""

import argparse
import gzip
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "install/contact-8-ball/catalog.json.gz"


def snapshot():
    def read(path):
        return json.loads((ROOT / path).read_bytes())

    policy = read("config/ratings.json")
    tags = {r["ollama_identifier"]: r for r in read("data/normalized/tags.json")}
    meta = read("data/normalized/catalog-meta.json")
    rows = {}
    for path in sorted((ROOT / "profiles").glob("*/sizes/*.json")):
        model = read(path)
        name = model["ollama_ref"]
        tag = tags[name]
        if name in rows or tag.get("download_size_bytes") != model.get("download_size_bytes"):
            raise ValueError(f"Catalog conflict for {name}")
        if (
            policy["catalog_overrides"].get(name, "active") != "active"
            or tag.get("availability") not in {"local", "both"}
            or tag.get("capabilities", {}).get("embeddings") == "true"
            or tag.get("capabilities", {}).get("text_generation") != "true"
            or "rerank" in name.lower()
            or "cloud" in name.lower()
        ):
            # Retain exact names for the existing report allowlist only.
            rows[name] = None
            continue
        e = model["estimated"]
        floor = policy["reviewed_minima"].get(name, {})
        ram = e["min_system_ram_gb"]
        rec = e["recommended_system_ram_gb"]
        rows[name] = [
            tag["download_size_bytes"],
            max(ram, floor.get("minimum_gb", 0)) if ram else None,
            max(rec, floor.get("recommended_gb", 0)) if rec else None,
            e["min_disk_gb"],
            e["recommended_vram_gb"],
        ]
    if rows.keys() != tags.keys():
        raise ValueError("Profile coverage changed")
    return {"source": meta["catalog_version"], "tags": rows}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    data = snapshot()
    if parser.parse_args().check:
        if json.loads(gzip.decompress(OUT.read_bytes())) != data:
            raise SystemExit("Rebuild the terminal catalog from the public profiles")
    else:
        content = json.dumps(data, separators=(",", ":"), sort_keys=True).encode()
        OUT.write_bytes(gzip.compress(content, compresslevel=9, mtime=0))
    print(
        len(data["tags"]),
        "exact tags,",
        sum(bool(v) for v in data["tags"].values()),
        "local text candidates,",
        OUT.stat().st_size,
        "bytes",
    )
