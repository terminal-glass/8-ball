"""Offline, synthetic observations for all five 8-Ball terminal targets."""

import importlib.util
import os
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

source = Path(__file__).resolve().with_name("hardware.py")
if not source.is_file():
    source = source.parent.parent / "install/contact-8-ball/hardware.py"
spec = importlib.util.spec_from_file_location("hardware", source)
hw = importlib.util.module_from_spec(spec)
spec.loader.exec_module(hw)
GIB = 1024**3


class TestHardware(unittest.TestCase):
    def setUp(self):
        self.files = {
            "/proc/meminfo": "MemTotal: 8388608 kB\nMemAvailable: 6291456 kB",
            "/proc/cpuinfo": "flags : avx avx2 aes\nflags : avx aes",
        }
        self.machine = "AMD64"
        self.commands = {}
        for ctx in (
            patch.object(hw, "_read", side_effect=lambda p: self.files.get(Path(p).as_posix(), "")),
            patch.object(hw, "_run", side_effect=lambda *a: self.commands.get(a[-1], "")),
            patch.object(hw.platform, "machine", side_effect=lambda: self.machine),
            patch.object(hw.shutil, "disk_usage", return_value=SimpleNamespace(free=5 * GIB)),
            patch.object(os, "sched_getaffinity", return_value={1, 3, 5}, create=True),
            patch.object(os, "cpu_count", return_value=8),
            patch.object(Path, "is_file", return_value=False),
        ):
            ctx.start()
            self.addCleanup(ctx.stop)

    def test_linux(self):
        s = hw.snapshot("linux")
        self.assertEqual(
            s,
            {
                "total": 8 * GIB,
                "available": 6 * GIB,
                "disk": 5 * GIB,
                "cpus": 3,
                "features": ["avx"],
                "vram": None,
                "arch": "x86_64",
                "metal": None,
            },
        )

    def test_chromebook_v2_ancestors(self):
        self.files.update(
            {
                "/proc/self/cgroup": "0::/guest/work",
                "/sys/fs/cgroup/cpu.max": "200000 100000",
                "/sys/fs/cgroup/guest/memory.max": str(3 * GIB),
                "/sys/fs/cgroup/guest/memory.current": str(2 * GIB),
                "/sys/fs/cgroup/guest/work/memory.max": str(2 * GIB),
                "/sys/fs/cgroup/guest/work/memory.current": "0",
            }
        )
        for self.machine, target in [
            ("x86_64", "chromebook-amd64"),
            ("aarch64", "chromebook-arm64"),
        ]:
            with self.subTest(target=target):
                self.files["/proc/cpuinfo"] = (
                    "Features: asimd fp" if target.endswith("arm64") else "flags: avx2"
                )
                s = hw.snapshot(target)
                self.assertEqual((s["total"], s["available"], s["cpus"]), (2 * GIB, GIB, 2))
                self.assertEqual(s["arch"], "arm64" if target.endswith("arm64") else "x86_64")
                self.assertEqual(s["features"], ["asimd"] if target.endswith("arm64") else ["avx2"])

    def test_v1_full(self):
        self.files.update(
            {
                "/proc/self/cgroup": "1:memory:/group\n2:cpu,cpuacct:/group",
                "/sys/fs/cgroup/memory/memory.limit_in_bytes": str(2**63 - 4096),
                "/sys/fs/cgroup/memory/group/memory.limit_in_bytes": str(GIB),
                "/sys/fs/cgroup/memory/group/memory.usage_in_bytes": str(GIB + 1),
                "/sys/fs/cgroup/cpu/group/cpu.cfs_quota_us": "50000",
                "/sys/fs/cgroup/cpu/group/cpu.cfs_period_us": "100000",
            }
        )
        s = hw.snapshot("linux")
        self.assertEqual((s["total"], s["available"], s["cpus"]), (GIB, 0, 1))

    def test_unknown(self):
        self.files.clear()
        with patch.object(hw.shutil, "disk_usage", side_effect=OSError):
            for target in ("macos", "linux"):
                s = hw.snapshot(target)
                for k in ("total", "available", "features", "metal", "vram", "disk"):
                    self.assertIsNone(s[k])

    def test_mac_memory_pressure_and_metal(self):
        self.machine = "arm64"
        self.commands.update(
            {
                "hw.memsize": str(8 * GIB),
                "/usr/bin/vm_stat": "Mach Virtual Memory Statistics: (page size of 16384 bytes)\n"
                "Pages free: 32768.\nPages inactive: 65536.",
                "SPDisplaysDataType": "Metal Support: Metal 3",
                "hw.optional.neon": "1",
            }
        )
        for pressure, expected in [("1", 3 * GIB // 2), ("2", GIB // 2), ("4", GIB // 2)]:
            self.commands["kern.memorystatus_vm_pressure_level"] = pressure
            s = hw.snapshot("macos")
            self.assertEqual(s["available"], expected)
            self.assertTrue(s["metal"])
            self.assertEqual(s["features"], ["neon"])
            self.assertIsNone(s["vram"])

    def test_windows(self):
        def memory(p):
            p._obj[1], p._obj[2] = 16 * GIB, 7 * GIB
            return True

        def affinity(process, p, system):
            p._obj.value = 0b1010
            return True

        kernel = SimpleNamespace(
            GlobalMemoryStatusEx=memory,
            GetProcessAffinityMask=affinity,
            IsProcessorFeaturePresent=lambda n: n in (39, 40),
        )
        with patch.object(hw.ctypes, "windll", SimpleNamespace(kernel32=kernel), create=True):
            s = hw.snapshot("windows")
        self.assertEqual((s["total"], s["available"], s["cpus"]), (16 * GIB, 7 * GIB, 2))
        self.assertEqual(s["features"], ["avx", "avx2"])

    def test_nvidia_single_largest_card(self):
        self.commands["--format=csv,noheader,nounits"] = "1024\n8192\nN/A"
        with (
            patch.dict(os.environ, {}, clear=True),
            patch.object(Path, "is_file", return_value=True),
        ):
            self.assertEqual(hw.snapshot("linux")["vram"], 8 * GIB)
            os.environ["CUDA_VISIBLE_DEVICES"] = ""
            self.assertIsNone(hw.snapshot("linux")["vram"])


if __name__ == "__main__":
    unittest.main()
