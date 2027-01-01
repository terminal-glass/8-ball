"""Free 8-Ball terminal checks. No package installs, telemetry or model downloads."""

import argparse
import csv
import http.client
import json
import platform
import re
import shutil
import sqlite3
import sys
from collections import Counter
from contextlib import closing
from pathlib import Path

TARGETS = ("linux", "macos", "windows", "chromebook-amd64", "chromebook-arm64")
TIERS = ("Jets", "Compatible", "Overnight", "Heartbeat")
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
    print(f"8-Ball terminal checks | {target} | {cpu} | Python {sys.version.split()[0]}")
    if check:
        return
    HOME.mkdir(mode=0o700, parents=True, exist_ok=True)
    program = HOME / "contact8.py"
    if Path(__file__).resolve() != program.resolve():
        shutil.copyfile(__file__, program)
    (HOME / "target").write_text(target, encoding="ascii")
    command = f'"{sys.executable}" "{program}"'
    if target == "windows":
        print("In PowerShell use & before the command.")
    print("List available local tags:", command, "list")
    print("Review local results:", command, "review")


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
        and not tag.lower().endswith((":cloud", "-cloud"))
    )


def available(port):
    rows = local(port, "tags").get("models")
    if not isinstance(rows, list):
        raise TypeError("Expected an Ollama-compatible local service.")
    return sorted({r["name"] for r in rows if isinstance(r, dict) and local_tag(r)})


def trial(port, tag):
    if tag not in available(port):
        raise ValueError("Choose an installed local chat tag from list. No model was downloaded.")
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
            "prompt": "Reply with OK.",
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
    if type(count) is int and type(duration) is int and count > 0 and duration > 0:
        return count * 1e9 / duration
    return None


def database():
    db = sqlite3.connect(HOME / "checks.sqlite3")
    db.execute("""CREATE TABLE IF NOT EXISTS checks (
        target TEXT, model TEXT, tier TEXT, source TEXT, worked INTEGER, tokens_per_second REAL
    )""")
    return db


def save(target, args):
    if not TAG.fullmatch(args.tag) or not local_tag({"name": args.tag}):
        raise ValueError("Use an exact local model:tag.")
    rate = None
    if args.action == "test":
        rate = trial(args.port, args.tag)
        worked = True
    else:
        worked = args.outcome == "worked"
    with closing(database()) as db:
        db.execute(
            "INSERT INTO checks VALUES (?,?,?,?,?,?)",
            (target, args.tag, args.tier, args.action, int(worked), rate),
        )
        db.commit()
    print(args.tag, "|", args.tier, "|", "Worked" if worked else "Didn't work")
    if rate is not None:
        print(f"{rate:.2f} generated tokens/s on this short sample, excluding load time.")
    print("Saved locally. No upload.")


def interpret(tier, yes, no):
    if tier in TIERS[:2]:
        return f"{no} unexpected failures to investigate"
    return f"{yes} replies despite caution. Check speed before changing the rating"


def show(rows):
    totals = {}
    for source, target, model, tier, yes, no in rows:
        result = f"{yes} confirmed replies" if source == "test" else f"worked {yes}/{yes + no}"
        print(f"{source} | {target} | {model} | {tier} | {result} | " + interpret(tier, yes, no))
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
        lines[2] = "Terminal reports with a user-supplied tier. Groups need at least 10 reports."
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
    sub = parser.add_subparsers(dest="action", required=True)
    add = sub.add_parser("install")
    add.add_argument("target", choices=TARGETS)
    add.add_argument("--check", action="store_true")
    for name in ("list", "test", "record", "review", "summary", "export", "combine"):
        p = sub.add_parser(name)
        if name in ("list", "test"):
            p.add_argument("--port", type=int, default=11434)
        if name in ("test", "record"):
            p.add_argument("tag")
            p.add_argument("tier", choices=TIERS)
        if name == "record":
            p.add_argument("outcome", choices=("worked", "failed"))
        if name == "summary":
            p.add_argument("csv", type=Path)
        if name in ("summary", "export", "combine"):
            p.add_argument("catalog", type=Path)
            p.add_argument("output", type=Path)
        if name == "combine":
            p.add_argument("exports", nargs="+", type=Path)
    a = parser.parse_args()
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
    if not 1 <= getattr(a, "port", 11434) <= 65535:
        raise ValueError("Invalid port.")
    if a.action == "export":
        return export(a.catalog, a.output)
    if a.action == "list":
        for tag in available(a.port):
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
        ValueError,
        KeyError,
        TypeError,
        sqlite3.Error,
        http.client.HTTPException,
    ) as exc:
        sys.exit(f"8-Ball: {exc}")
