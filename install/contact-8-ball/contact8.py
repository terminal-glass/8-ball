"""Free 8-Ball terminal checks. No package installs, telemetry or model downloads."""

import argparse
import csv
import http.client
import importlib.util
import json
import os
import platform
import re
import shlex
import sqlite3
import sys
import tempfile
from collections import Counter
from contextlib import closing
from datetime import date
from pathlib import Path
from statistics import median
from time import perf_counter

TARGETS = ("linux", "macos", "windows", "chromebook-amd64", "chromebook-arm64")
HERE = Path(__file__).resolve().parent
PARTS = ("advisor.py", "hardware.py", "catalog.json.gz", "contact8.py")


def companion(name):
    # Load only the files shipped beside this script, including under Python -I.
    spec = importlib.util.spec_from_file_location(name, HERE / (name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


if __name__ == "__main__" and any(not (HERE / name).is_file() for name in PARTS):
    sys.exit("8-Ball: Extract the complete ZIP and keep all files together.")

advisor = companion("advisor")
hardware = companion("hardware")
TIERS = advisor.TIERS
TAG = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9._/-]{0,119}:[A-Za-z0-9_][A-Za-z0-9_.-]{0,79}")
HOME = Path.home() / ".colorschat" / "contact-8-ball"
VERSIONS = {"2.0.109": "linux", "2.1.109": "macos", "2.2.109": "windows", "2.5.109": "chromebook"}
MIN_REPORTS = 10


def check_platform(target):
    os_name = {"windows": "Windows", "macos": "Darwin"}.get(target, "Linux")
    if platform.system() != os_name:
        raise ValueError("Use the installer for this operating system.")
    cpu = platform.machine().lower()
    if target.startswith("chromebook-"):
        allowed = {
            "chromebook-amd64": ("amd64", "x86_64"),
            "chromebook-arm64": ("arm64", "aarch64"),
        }
        if cpu not in allowed[target]:
            raise ValueError("Wrong Chromebook architecture. Check uname -m in Linux.")
    return cpu


def install(target, check):
    cpu = check_platform(target)
    print(f"ColorsChat 8-Ball | {target} | {cpu} | Python {sys.version.split()[0]}")
    advisor.catalog()
    if check:
        print("Platform and catalog OK. No files installed.")
        return
    HOME.mkdir(mode=0o700, parents=True, exist_ok=True)
    if HOME.is_symlink():
        raise ValueError("Use a regular directory for 8-Ball.")
    with tempfile.TemporaryDirectory(dir=HOME) as tmp:
        for name in PARTS:
            (Path(tmp) / name).write_bytes((HERE / name).read_bytes())
        (Path(tmp) / "target").write_text(target, encoding="ascii")
        for name in (*PARTS, "target"):
            os.replace(Path(tmp) / name, HOME / name)
    print("Installed for your account. Existing local results are preserved.")
    command = shlex.join([sys.executable, "-I", "-B", str(HOME / "contact8.py")])
    if target == "windows":
        exe = sys.executable.replace("'", "''")
        command = f"& '{exe}' -I -B " + '"$HOME/.colorschat/contact-8-ball/contact8.py"'
    advisor.display(advisor.scan(target, hardware.snapshot(target)))
    print("\nScan again:", command, "scan")
    print("More options:", command, "--help")


def local(port, route, body=None):
    """No redirects, proxies, auth, cookies, configurable hosts or arbitrary URLs."""
    with closing(http.client.HTTPConnection("127.0.0.1", port, timeout=120)) as conn:
        payload = None if body is None else json.dumps(body)
        conn.request(
            "GET" if payload is None else "POST",
            "/api/" + route,
            payload,
            {"Content-Type": "application/json"},
        )
        response = conn.getresponse()
        if response.status != 200:
            raise ValueError(f"Local runtime returned HTTP {response.status}. No vote recorded.")
        data = response.read(4_194_305)
        if len(data) > 4_194_304:
            raise ValueError("Unexpected response size.")
        value = json.loads(data)
        if not isinstance(value, dict) or value.get("error"):
            raise ValueError("Invalid local response.")
        return value


def local_tag(row):
    tag = row.get("name")
    return (
        isinstance(tag, str)
        and TAG.fullmatch(tag)
        and not row.get("remote_host")
        and not row.get("remote_model")
        and "cloud" not in tag.lower()
    )


def available(port):
    """An explicit port is binding. Fail over only when the default refuses a connection."""
    for candidate in (11434, 11439) if port is None else (port,):
        try:
            rows = local(candidate, "tags").get("models")
        except ConnectionRefusedError:
            if port is not None:
                raise
            continue
        if not isinstance(rows, list):
            raise TypeError("Expected an Ollama-compatible local service.")
        return candidate, {
            r["name"]: r.get("digest") for r in rows if isinstance(r, dict) and local_tag(r)
        }
    raise ValueError(
        "No local runtime on 11434 or 11439. Start Ollama or ColorsChat, "
        "or use scan for offline suggestions."
    )


def trial(port, tag):
    info = local(port, "show", {"model": tag})
    if (
        info.get("remote_host")
        or info.get("remote_model")
        or "completion" not in info.get("capabilities", [])
    ):
        raise ValueError("Local text generation support could not be confirmed.")
    result = local(
        port,
        "generate",
        {
            "model": tag,
            "prompt": "Count from 1 to 30, separated by spaces. Output only the numbers.",
            "think": False,
            "stream": False,
            "options": {"num_predict": 32, "num_ctx": 2048, "temperature": 0},
        },
    )
    if (
        result.get("done") is not True
        or result.get("model") != tag
        or not isinstance(result.get("response"), str)
    ):
        raise ValueError("Incomplete or mismatched reply. No vote recorded.")
    if not result["response"].strip():
        raise ValueError(
            "No visible reply within 32 tokens. Inconclusive. Use record after checking."
        )
    count, duration = result.get("eval_count"), result.get("eval_duration")
    if (
        type(count) is int
        and type(duration) is int
        and 16 <= count <= 2**31
        and 0 < duration < 2**63
    ):
        return count * 1e9 / duration
    return None


def database():
    db = sqlite3.connect(HOME / "checks.sqlite3")
    db.execute("""CREATE TABLE IF NOT EXISTS checks (
        target TEXT, model TEXT, tier TEXT, source TEXT, worked INTEGER, tokens_per_second REAL
    )""")
    db.execute("""CREATE TABLE IF NOT EXISTS benchmarks (
        target TEXT, model TEXT, profile TEXT, digest TEXT, port INTEGER, rate REAL, day TEXT, predicted TEXT,
        PRIMARY KEY(target,model,profile,digest,port)
    )""")
    if "predicted" not in {r[1] for r in db.execute("PRAGMA table_info(benchmarks)")}:
        db.execute("ALTER TABLE benchmarks ADD COLUMN predicted TEXT")
    return db


def profile(hw):
    # Local, non-identifying performance context. Exclude transient free memory.
    return json.dumps(
        [
            hw["arch"],
            hw["cpus"],
            sorted(hw["features"] or []),
            hw["total"],
            hw["metal"],
            hw["vram"] is not None,
        ]
    )


def known_digest(digest):
    return isinstance(digest, str) and re.fullmatch(r"(?:sha256:)?[0-9a-fA-F]{64}", digest)


def previous(target, hw, port, tags):
    """Do not create a database on the first scan or assume an old table exists."""
    path = HOME / "checks.sqlite3"
    if not path.is_file():
        return {}
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        if not db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='benchmarks'"
        ).fetchone():
            return {}
        fields = {r[1] for r in db.execute("PRAGMA table_info(benchmarks)")}
        prediction = "predicted" if "predicted" in fields else "NULL"
        rows = db.execute(
            f"SELECT model,digest,rate,day,{prediction} FROM benchmarks WHERE target=? AND profile=? AND port=?",
            (target, profile(hw), port),
        )
        return {
            tag: (rate, day, predicted if predicted in TIERS else None)
            for tag, digest, rate, day, predicted in rows
            if known_digest(digest) and tags.get(tag) == digest
        }


def save(target, args):
    if not TAG.fullmatch(args.tag) or not local_tag({"name": args.tag}):
        raise ValueError("Use an exact local model:tag.")
    rate = None
    cached = None
    if args.action == "test":
        hw = hardware.snapshot(target)
        if args.tier is None:
            row = advisor.catalog()["tags"].get(args.tag)
            index, _ = advisor.estimate(args.tag, row, hw, target, True)
            args.tier = TIERS[index]
            print("8-Ball estimate for this installed model:", args.tier)
        samples = []
        port = args.port
        digest = None
        for i in range(args.runs):
            port, tags = available(port)
            if args.tag not in tags:
                raise ValueError(
                    "Choose an installed local chat tag from list. "
                    "For ColorsChat try list --port 11439. No model was downloaded."
                )
            if i == 0:
                digest = tags[args.tag]
                print(f"Local port {port}", flush=True)
            elif tags[args.tag] != digest:
                raise ValueError("Model changed between samples. No vote recorded.")
            start = perf_counter()
            sample = trial(port, args.tag)
            elapsed = perf_counter() - start
            if args.runs == 3:
                if sample is None:
                    raise ValueError("Insufficient timing data for three runs. No vote recorded.")
                print(f"Run {i + 1}  |  {sample:.2f} tokens/s  |  {elapsed:.2f}s to complete")
            samples.append(sample)
        rate = median(samples)
        if args.runs == 3 and known_digest(digest):
            cached = (
                target,
                args.tag,
                profile(hw),
                digest,
                port,
                rate,
                date.today().isoformat(),
                args.tier,
            )
        worked = True
    else:
        worked = args.outcome == "worked"
    with closing(database()) as db:
        db.execute(
            "INSERT INTO checks VALUES (?,?,?,?,?,?)",
            (target, args.tag, args.tier, args.action, int(worked), rate),
        )
        if cached is not None:
            db.execute("INSERT OR REPLACE INTO benchmarks VALUES (?,?,?,?,?,?,?,?)", cached)
        db.commit()
    print(args.tag, "|", args.tier, "|", "Worked" if worked else "Didn't work")
    if rate is not None:
        prefix = "Median of 3" if args.runs == 3 else "Single sample"
        print(f"{prefix}  |  {rate:.2f} generated tokens/s, excluding load time.")
        print(f"Prediction {args.tier}  |  Measured speed {advisor.speed_tier(rate)}")
        if cached:
            print(f"Use scan --installed --port {port} to see the measured result.")
        elif args.runs == 3:
            print("Model digest unavailable. Future scans will keep the estimate.")
        else:
            print("Use --runs 3 to compare the median with this prediction.")
    elif args.action == "test":
        print("Reply confirmed. Too few tokens or timing unavailable for a speed estimate.")
    print("Saved locally. No upload.")


def interpret(tier, yes, no):
    if tier in TIERS[:2]:
        return f"{no} unexpected failures to investigate"
    return f"{yes} replies despite caution. Check speed before changing the rating"


def show(rows):
    totals = {}
    for source, target, model, tier, yes, no in rows:
        if source == "test":
            noun = "check" if yes == 1 else "checks"
            result = f"{yes} confirmed {noun}"
        else:
            result = f"worked {yes}/{yes + no} | " + interpret(tier, yes, no)
        print(f"{source} | {target} | {model} | {tier} | {result}")
        c = totals.setdefault((source, target), Counter())
        c["tp" if tier in TIERS[:2] else "fn"] += yes
        c["fp" if tier in TIERS[:2] else "tn"] += no
    if not totals:
        print("No results yet.")
    for (source, target), c in totals.items():
        if source == "test":
            print("Confirmed replies only. Inconclusive probes are excluded from accuracy metrics.")
            continue

        def ratio(denominator, successes=c["tp"]):
            return f"{100 * successes / denominator:.1f}%" if denominator else "n/a"

        p = ratio(c["tp"] + c["fp"])
        r = ratio(c["tp"] + c["fn"])
        print(f"{source} | {target} | sample precision {p} | sample recall {r}")
    print("Jets and Compatible count as positive here. A reply alone cannot verify speed.")
    print("These are selected observations. Results may differ across devices and workloads.")


def review():
    with closing(database()) as db:
        show(
            db.execute("""SELECT source,target,model,tier,SUM(worked),COUNT(*)-SUM(worked)
            FROM checks GROUP BY source,target,model,tier ORDER BY source,target,model,tier""")
        )


def public_tags(catalog):
    if catalog is None:
        return set(advisor.catalog()["tags"])
    with catalog.open(encoding="utf-8") as handle:
        return {json.loads(line)["tag"] for line in handle if line.strip()}


EXPORT_FIELDS = ["platform", "model", "tier", "method", "worked", "failed"]


def export(catalog, dest):
    """Produce a private review file of grouped counts for recognized public tags."""
    known = public_tags(catalog)
    with closing(database()) as db, dest.open("x", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(EXPORT_FIELDS)
        for target, tag, tier, method, yes, no in db.execute("""
            SELECT target,model,tier,source,SUM(worked),COUNT(*)-SUM(worked)
            FROM checks GROUP BY target,model,tier,source ORDER BY target,model,tier,source"""):
            if (
                target in TARGETS
                and tag in known
                and TAG.fullmatch(tag)
                and tier in TIERS
                and method in ("test", "record")
            ):
                writer.writerow([target, tag, tier, method, yes, no])
    print("Private grouped CSV written. Review before sharing. No upload.")


def community(paths, catalog):
    known = public_tags(catalog)
    totals = {}
    if len({path.resolve() for path in paths}) != len(paths):
        raise ValueError("Pass each export once.")
    for path in paths:
        seen = set()
        with path.open(encoding="utf-8-sig", newline="") as stream:
            reader = csv.reader(stream)
            if next(reader, None) != EXPORT_FIELDS:
                raise ValueError("Expected a terminal export.")
            for target, tag, tier, method, positive, negative in reader:
                yes, no = int(positive), int(negative)
                key = (method, target, tag, tier)
                if (
                    target not in TARGETS
                    or tier not in TIERS
                    or method not in ("test", "record")
                    or tag not in known
                    or not TAG.fullmatch(tag)
                    or min(yes, no) < 0
                    or key in seen
                    or (method == "test" and no)
                ):
                    raise ValueError("Unexpected terminal summary group.")
                seen.add(key)
                pair = totals.setdefault(key, [0, 0])
                pair[0] += yes
                pair[1] += no
    for key, (yes, no) in sorted(totals.items()):
        if yes + no >= MIN_REPORTS:
            yield (*key, yes, no)


def grouped(path, catalog):
    """Read only a grouped contact_review export. Reject arbitrary columns and private tags."""
    known = public_tags(catalog)
    counts = {}
    required = {
        "version",
        "model",
        "ram",
        "basis",
        "tier",
        "reports",
        "worked",
        "failed",
        "reported_success_pct",
    }
    seen = set()
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if set(reader.fieldnames or []) != required or len(reader.fieldnames) != len(required):
            raise ValueError("Expected the grouped contact_review columns only.")
        for row in reader:
            if None in row or None in row.values():
                raise ValueError("Malformed CSV.")
            version, tag, tier = row["version"], row["model"], row["tier"]
            signature = (version, tag, tier, row["ram"], row["basis"])
            if (
                signature in seen
                or version not in VERSIONS
                or tier not in TIERS
                or row["basis"] not in ("choice", "display")
                or row["ram"] not in ("unknown", "4", "8", "16", "32", "64", "64+")
            ):
                raise ValueError("Unexpected or repeated summary group.")
            seen.add(signature)
            yes, no = int(row["worked"]), int(row["failed"])
            if min(yes, no) < 0 or yes + no != int(row["reports"]):
                raise ValueError("Inconsistent report counts.")
            if row["basis"] != "choice" or tag not in known or not TAG.fullmatch(tag):
                continue
            pair = counts.setdefault((version, tag, tier), [0, 0])
            pair[0] += yes
            pair[1] += no
    for (version, tag, tier), (yes, no) in sorted(counts.items()):
        if yes + no >= MIN_REPORTS:
            yield version, VERSIONS[version], tag, tier, yes, no


def render(rows, dest, terminal=False):
    lines = [
        "# Contact 8-Ball community results",
        "",
        "Voluntary reports with a saved prediction. Groups need at least 10 reports.",
        "Counts describe replies, including slow ones. Reports can include repeat attempts.",
        "Individual submissions, identifiers and RAM ranges are excluded.",
        "",
    ]
    if terminal:
        lines[2] = (
            "Terminal reports with a saved estimate or user-supplied tier. Groups need at least 10 reports."
        )
        lines += [
            "Only confirmed probe replies are recorded automatically. A dash means no rate can be computed.",
            "",
        ]
    if rows:
        heading = "Method" if terminal else "Version"
        lines += [
            f"| {heading} | Platform | Model | Prediction | Worked | Failed | Reply rate |",
            "|---|---|---|---|---:|---:|---:|",
        ]
        for version, target, tag, tier, yes, no in rows:
            result = "— | —" if terminal and version == "test" else f"{no} | {yes / (yes + no):.1%}"
            lines.append(f"| {version} | {target} | {tag} | {tier} | {yes} | {result} |")
    else:
        lines += ["No eligible groups yet."]
    lines += [
        "",
        "Check failures under Jets and Compatible first. A successful Overnight report",
        "may still mean a long wait. Heartbeat includes uncertain cases. Voluntary reports",
        "cannot establish overall accuracy or validate speed.",
        "",
    ]
    with dest.open("x", encoding="utf-8") as handle:
        handle.write("\n".join(lines))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action")
    scan = sub.add_parser("scan", help="recommend local models using this machine's resources")
    scan.add_argument("--find", help="exact tag or search term, e.g. llama3.2")
    scan.add_argument("--limit", type=int, default=8)
    scan.add_argument("--json", action="store_true", help="machine-readable estimates")
    scan.add_argument("--installed", action="store_true", help="check only installed Ollama tags")
    scan.add_argument("--port", type=int, help="loopback port for --installed")
    add = sub.add_parser("install")
    add.add_argument("target", choices=TARGETS)
    add.add_argument("--check", action="store_true")
    for name in ("list", "test", "record", "review", "summary", "export", "combine"):
        help_for = {
            "list": "list installed local Ollama tags",
            "test": "try one local model and measure its reply",
            "record": "record an observed outcome manually",
            "review": "interpret your saved results",
            "summary": "review grouped app data",
            "export": "write private counts for known tags",
            "combine": "prepare a grouped community report",
        }
        p = sub.add_parser(name, help=help_for[name])
        if name in ("list", "test"):
            p.add_argument(
                "--port", type=int, help="local port, default 11434 then 11439 if refused"
            )
        if name == "test":
            p.add_argument(
                "--runs",
                type=int,
                choices=(1, 3),
                default=1,
                help="three runs compare median speed",
            )
        if name in ("test", "record"):
            p.add_argument("tag")
            p.add_argument("tier", choices=TIERS, **({"nargs": "?"} if name == "test" else {}))
        if name == "record":
            p.add_argument("outcome", choices=("worked", "failed"))
        if name == "summary":
            p.add_argument("csv", type=Path)
        if name in ("summary", "export", "combine"):
            p.add_argument("catalog", type=Path, **({"nargs": "?"} if name == "export" else {}))
            p.add_argument("output", type=Path)
        if name == "combine":
            p.add_argument("exports", nargs="+", type=Path)
    a = parser.parse_args(sys.argv[1:] or ["scan"])
    if a.action == "combine":
        rows = list(community(a.exports, a.catalog))
        render(rows, a.output, terminal=True)
        show(rows)
        return
    if a.action == "install":
        return install(a.target, a.check)
    if a.action == "summary":
        rows = list(grouped(a.csv, a.catalog))
        render(rows, a.output)
        show(rows)
        return
    if not (HOME / "target").is_file():
        raise ValueError("Run the platform installer first.")
    target = (HOME / "target").read_text(encoding="ascii")
    if target not in TARGETS:
        raise ValueError("Reinstall for this device.")
    check_platform(target)
    if getattr(a, "port", None) is not None and not 1 <= a.port <= 65535:
        raise ValueError("Invalid port.")
    if a.action == "scan":
        if not 1 <= a.limit <= 10000:
            raise ValueError("Use a limit from 1 to 10000.")
        if a.port is not None and not a.installed:
            raise ValueError("Use --installed with --port to inspect a running service.")
        hw = hardware.snapshot(target)
        if a.installed:
            port, tags = available(a.port)
            report = advisor.scan(
                target, hw, a.find, a.limit, sorted(tags), previous(target, hw, port, tags)
            )
            report["port"] = port
        else:
            report = advisor.scan(target, hw, a.find, a.limit)
        if a.json:
            print(json.dumps(report, indent=2))
        else:
            advisor.display(report)
        return
    if a.action == "export":
        return export(a.catalog, a.output)
    if a.action == "list":
        port, tags = available(a.port)
        print(f"Local port {port}", file=sys.stderr)
        if not tags:
            print("No local models found. Use scan to explore the offline catalog.")
        for tag in sorted(tags):
            print(tag)
    elif a.action == "review":
        review()
    else:
        save(target, a)


if __name__ == "__main__":
    if sys.version_info < (3, 10):  # noqa: UP036 - also runs outside the package
        sys.exit("Use Python 3.10 or newer.")
    try:
        main()
    except (
        OSError,
        EOFError,
        ValueError,
        KeyError,
        TypeError,
        sqlite3.Error,
        http.client.HTTPException,
    ) as exc:
        sys.exit(f"8-Ball: {exc}")
