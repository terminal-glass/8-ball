"""Local, read-only observations for 8-Ball. Sizes are bytes, unknown values are None."""

import ctypes
import os
import platform
import re
import shutil
import subprocess
from pathlib import Path


def _read(path):
    try:
        return Path(path).read_text(encoding="ascii", errors="replace").strip()
    except OSError:
        return ""


def _run(*args):
    try:
        return subprocess.run(
            args,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=3,
            check=True,
            text=True,
            errors="replace",
            env=dict(os.environ, LC_ALL="C"),
        ).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def _number(s):
    return int(s) if s.isascii() and s.isdecimal() and len(s) <= 20 else None


def _nvidia(target):
    # Do not count hidden GPUs, shared graphics RAM, or add VRAM across cards.
    if "CUDA_VISIBLE_DEVICES" in os.environ:
        return None
    if target == "windows":
        paths = [
            Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32/nvidia-smi.exe",
            Path(os.environ.get("ProgramFiles", r"C:\Program Files"))
            / "NVIDIA Corporation/NVSMI/nvidia-smi.exe",
        ]
    else:
        paths = [Path("/usr/bin/nvidia-smi"), Path("/usr/lib/wsl/lib/nvidia-smi")]
    for path in paths:
        if path.is_absolute() and path.is_file():
            raw = _run(str(path), "--query-gpu=memory.free", "--format=csv,noheader,nounits")
            sizes = [_number(row.strip()) for row in raw.splitlines()]
            return max((n * 1048576 for n in sizes if n is not None), default=None)
    return None


def _groups():
    """Walk the process and ancestor limits, including namespace mount roots."""
    root = Path("/sys/fs/cgroup")
    paths = {"": root, "memory": root / "memory", "cpu": root / "cpu"}
    for key, base in paths.items():
        yield key, base
    for row in _read("/proc/self/cgroup").splitlines():
        fields = row.split(":", 2)
        if len(fields) != 3 or not fields[2].startswith("/"):
            continue
        parts = Path(fields[2].lstrip("/")).parts
        if ".." in parts:
            continue
        for key in fields[1].split(","):
            if key in paths:
                base = paths[key]
                for part in parts:
                    base = base / part
                    yield key, base


def _linux(info):
    mem = dict(
        re.findall(r"^(MemTotal|MemAvailable):\s+(\d+) kB", _read("/proc/meminfo"), re.MULTILINE)
    )
    total = int(mem["MemTotal"]) * 1024 if "MemTotal" in mem else None
    available = int(mem["MemAvailable"]) * 1024 if "MemAvailable" in mem else None
    try:
        info["cpus"] = len(os.sched_getaffinity(0)) or info["cpus"]
    except (AttributeError, OSError):
        pass
    for kind, base in _groups():
        if kind in ("", "memory"):
            cap = _number(_read(base / ("memory.limit_in_bytes" if kind else "memory.max")))
            if cap is not None and cap < 2**60:  # cgroup v1 uses a huge unlimited sentinel.
                usage = _number(
                    _read(base / ("memory.usage_in_bytes" if kind else "memory.current"))
                )
                total = min(total, cap) if total is not None else None
                if usage is None:
                    available = None
                elif available is not None:
                    available = min(available, max(0, cap - usage))
        if kind in ("", "cpu"):
            limits = (
                [_read(base / "cpu.cfs_quota_us"), _read(base / "cpu.cfs_period_us")]
                if kind
                else _read(base / "cpu.max").split()
            )
            if len(limits) == 2:
                quota, period = map(_number, limits)
                if quota and period and info["cpus"]:
                    info["cpus"] = min(info["cpus"], max(1, quota // period))
    flags = re.findall(
        r"^(?:flags|features)\s*:[ \t]*(.*)$", _read("/proc/cpuinfo").lower(), re.MULTILINE
    )
    if flags:
        common = set.intersection(*(set(line.split()) for line in flags))
        info["features"] = sorted(common & {"avx", "avx2", "avx512f", "neon", "asimd"})
    info.update(total=total, available=available)


def _windows(info):
    if not hasattr(ctypes, "windll"):
        return
    kernel = ctypes.windll.kernel32
    # MEMORYSTATUSEX starts with two DWORDs, followed by seven 64-bit counts.
    status = (ctypes.c_uint64 * 8)(64)
    if kernel.GlobalMemoryStatusEx(ctypes.byref(status)):
        info.update(total=status[1], available=status[2])
    features = {19: "neon", 39: "avx", 40: "avx2", 41: "avx512f"}
    info["features"] = [
        name for code, name in features.items() if kernel.IsProcessorFeaturePresent(code)
    ]
    mask, system = ctypes.c_size_t(), ctypes.c_size_t()
    if kernel.GetProcessAffinityMask(ctypes.c_void_p(-1), ctypes.byref(mask), ctypes.byref(system)):
        info["cpus"] = mask.value.bit_count() or info["cpus"]


def _mac(info):
    def sysctl(key):
        return _number(_run("/usr/sbin/sysctl", "-n", key))

    info["total"] = sysctl("hw.memsize")
    vm = _run("/usr/bin/vm_stat")
    page = re.search(r"page size of (\d+) bytes", vm)
    pages = dict(re.findall(r"^Pages (free|inactive):\s*(\d+)", vm, re.MULTILINE))
    if page and "free" in pages:
        # Approximate reclaimable memory. Under pressure count only free pages.
        count = int(pages["free"])
        if sysctl("kern.memorystatus_vm_pressure_level") not in (2, 4):
            count += int(pages.get("inactive", 0))
        info["available"] = int(page[1]) * count
    keys = {"neon": "neon"} if info["arch"] == "arm64" else {"avx": "avx1_0", "avx2": "avx2_0"}
    flags = {name: sysctl("hw.optional." + key) for name, key in keys.items()}
    if any(v is not None for v in flags.values()):
        info["features"] = [name for name, enabled in flags.items() if enabled == 1]
    report = _run("/usr/sbin/system_profiler", "SPDisplaysDataType")
    if re.search(
        r"^\s*Metal(?: Support)?:\s*(?:Supported|Metal \d)", report, re.IGNORECASE | re.MULTILINE
    ):
        info["metal"] = True
    elif re.search(
        r"^\s*Metal(?: Support)?:\s*Not Supported", report, re.IGNORECASE | re.MULTILINE
    ):
        info["metal"] = False


def snapshot(target):
    """Inspect the selected local runtime environment without collecting device identifiers."""
    arch = platform.machine().lower()
    arch = {"amd64": "x86_64", "aarch64": "arm64"}.get(arch, arch) or None
    info = {
        "total": None,
        "available": None,
        "disk": None,
        "cpus": os.cpu_count(),
        "features": None,
        "vram": None,
        "arch": arch,
        "metal": None,
    }
    try:
        info["disk"] = shutil.disk_usage(Path.home()).free
    except (OSError, RuntimeError):
        pass
    if target == "macos":
        _mac(info)
    elif target in ("windows", "linux", "chromebook-amd64", "chromebook-arm64"):
        if target == "windows":
            _windows(info)
        else:
            _linux(info)
        info["vram"] = _nvidia(target)
    else:
        raise ValueError("Unknown 8-Ball platform.")
    if info["total"] is not None and info["available"] is not None:
        info["available"] = min(info["total"], info["available"])
    return info
