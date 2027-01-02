"""Build or verify the five offline ColorsChat 8-Ball terminal kits."""

import argparse
import hashlib
import io
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
KIT = ROOT / "install" / "contact-8-ball"
TARGETS = {
    "linux": ("Linux", "install-linux.sh"),
    "windows": ("Windows", "install-windows.cmd"),
    "macos": ("macOS", "install-macos.command"),
    "chromebook-amd64": (
        "Chromebook Linux on Intel or AMD (x86_64)",
        "install-chromebook-amd64.sh",
    ),
    "chromebook-arm64": ("Chromebook Linux on ARM64 (aarch64)", "install-chromebook-arm64.sh"),
}
COMMON = ("contact8.py", "hardware.py", "advisor.py", "catalog.json.gz", "README.md")
LEGAL = ("LICENSE", "NOTICE", "LEGAL-AGREEMENT-v1.0.md")


def guide(target, label, wrapper):
    windows = target == "windows"
    terminal = "PowerShell" if windows else "a terminal"
    install = f".\\{wrapper}" if windows else f"sh {wrapper}"
    run = r"py -3 -I -B .\contact8.py" if windows else "python3 -I -B contact8.py"
    extra = ""
    if windows:
        extra = "If you use python.exe instead of the py launcher, replace py -3 with python.\n"
    elif target.startswith("chromebook"):
        extra = "Use the Linux terminal. Run uname -m to confirm the architecture shown above.\n"
    return f"""ColorsChat 8-Ball for {label}

Extract the entire ZIP. Open {terminal} inside the extracted 8-Ball-{target} folder.
You need Python 3.10 or newer with SQLite. No administrator access is needed.
{extra}
1. Install for your account. Add --check to check compatibility without installing.
   {install}

2. Run a hardware scan from this folder whenever you like.
   {run} scan

3. Already have local models? Start Ollama or ColorsChat. Use a tag from list.
   {run} list
   {run} test MODEL:TAG --runs 3
   {run} scan --installed

4. Explore the other commands.
   {run} --help

Your results stay on this device. 8-Ball does not upload them.
See README.md for details. Visit https://colorschat.com for ColorsChat.
""".encode()


def pack(target, label, wrapper):
    folder = f"8-Ball-{target}"
    files = {name: (KIT / name).read_bytes() for name in (*COMMON, wrapper)}
    files.update({name: (ROOT / name).read_bytes() for name in LEGAL})
    files["START-HERE.txt"] = guide(target, label, wrapper)
    output = io.BytesIO()
    # The catalog is already compressed. Stored entries avoid zlib version differences.
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_STORED) as archive:
        for name, data in sorted(files.items()):
            if name != "catalog.json.gz":
                data = data.replace(b"\r\n", b"\n")
                if name.endswith(".cmd") or (target == "windows" and name == "START-HERE.txt"):
                    data = data.replace(b"\n", b"\r\n")
            entry = zipfile.ZipInfo(f"{folder}/{name}", date_time=(2027, 1, 1, 0, 0, 0))
            entry.create_system = 3
            executable = name == wrapper and target != "windows"
            entry.external_attr = (0o100755 if executable else 0o100644) << 16
            archive.writestr(entry, data)
    return output.getvalue()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=KIT / "downloads", help="Output folder")
    parser.add_argument(
        "--check", action="store_true", help="Verify existing files without writing"
    )
    args = parser.parse_args()
    files = {f"8-Ball-{t}.zip": pack(t, *TARGETS[t]) for t in sorted(TARGETS)}
    files["SHA256SUMS"] = "".join(
        f"{hashlib.sha256(data).hexdigest()}  {name}\n" for name, data in files.items()
    ).encode("ascii")
    if args.check:
        for name, data in files.items():
            path = args.output / name
            if not path.is_file() or path.read_bytes() != data:
                raise SystemExit(f"Missing or outdated file: {path}")
        print(f"Verified five 8-Ball ZIPs and SHA256SUMS in {args.output}")
    else:
        args.output.mkdir(parents=True, exist_ok=True)
        for name, data in files.items():
            (args.output / name).write_bytes(data)
        print(f"Wrote five 8-Ball ZIPs and SHA256SUMS to {args.output}")


if __name__ == "__main__":
    main()
