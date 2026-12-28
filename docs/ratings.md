# Local hardware ratings

Run `python3 scripts/generate-profiles-from-agents.py` followed by `python3 scripts/validate-profiles-from-agents.py` and `pytest -q tests/test_ratings.py`. The sidecar profiles/ratings.jsonl has one row per exact catalog tag. Its three arrays of nine hardware ratings and nine runtime observations are ordered by profile number starting at 1. Match by exact tag and lane.

- Catalog describes listing status at the snapshot. Listed tags default to active. Explicit overrides can mark deprecated, retired or unknown independently of capacity. A missing tag has no row. Never infer retirement from an absent hardware value.
- Hardware is an estimate. Compare usable GB against the minimum, then the recommended threshold. The numbered Windows and Ubuntu CPU examples use no VRAM. Apple silicon counts unified memory once. Disk, drivers and actual speed remain separate checks. Legacy fit_status includes assumed disk. The Apple lane never requires a second pool or a CUDA check. An unknown Metal observation stays unknown.
- Runtime starts untested. Include a unique dated evidence record with tag, lane, profile, machine, os_build, digest, runtime, status (passed or failed) and report in config/ratings.json. A result describes only that recorded setup. Missing or ambiguous evidence cannot promote a tag. Cloud and Apple-only formats do not give a local PC memory recommendation.

Config values are model allowances, in GB. Windows 8/16/32 GB CPU classes use 4/9/20 GB from TG-8Ball-Client-Hardware-Assumptions.csv. Ubuntu uses the same proxy. Larger PCs scale at 62.5%. Apple 8/16/24/32/64 use 4.5/10/12/22/44 GB under the same table's classes. Other Macs scale at 68.75%. Available memory varies. Check the active model and other workloads.

For six reviewed tags, the December 25 model listings have a higher estimated minimum than the older normalized snapshot. Apply those floors to memory estimates only. The calculation uses the high end of file ranges, 0.25 GB per billion parameters, 1.5 GB runtime allowance and a 1.15 multiplier. Recommended memory adds 20% before rounding. Preserve the original observations and review the floors on refresh.
