"""Offline fixtures. Never connect to Ollama or any other service."""

import importlib.util
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
FOLDER = ROOT / "install" / "contact-8-ball"
spec = importlib.util.spec_from_file_location("contact8", FOLDER / "contact8.py")
cli = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cli)
TAG = "qwen3:1.7b"


class TestContact(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.catalog = self.root / "ratings.jsonl"
        self.catalog.write_text(json.dumps({"tag": TAG}) + "\n")
        self.home = self.root / "private"
        for ctx in (
            patch.object(cli, "HOME", self.home),
            patch.object(cli.platform, "system", return_value="Linux"),
            patch.object(cli.platform, "machine", return_value="x86_64"),
            patch.object(cli.http.client, "HTTPConnection", side_effect=AssertionError),
        ):
            ctx.start()
            self.addCleanup(ctx.stop)

    def call(self, *args):
        out = io.StringIO()
        with patch("sys.argv", ["contact8.py", *map(str, args)]), redirect_stdout(out):
            cli.main()
        return out.getvalue()

    def test_five_targets(self):
        for target, system, cpu in [
            ("linux", "Linux", "x86_64"),
            ("windows", "Windows", "AMD64"),
            ("macos", "Darwin", "arm64"),
            ("chromebook-amd64", "Linux", "x86_64"),
            ("chromebook-arm64", "Linux", "aarch64"),
        ]:
            with (
                patch.object(cli.platform, "system", return_value=system),
                patch.object(cli.platform, "machine", return_value=cpu),
            ):
                self.call("install", target, "--check")
                self.assertFalse((self.home / "target").exists())
                self.call("install", target)
                self.assertEqual((self.home / "target").read_text(), target)
                self.assertEqual(
                    (self.home / "contact8.py").read_bytes(), (FOLDER / "contact8.py").read_bytes()
                )
                (self.home / "target").unlink()
        with self.assertRaises(ValueError):
            self.call("install", "chromebook-arm64")
        with self.assertRaises(ValueError):
            self.call("install", "windows")

    def test_local_probe(self):
        self.call("install", "linux")
        result = {
            "done": True,
            "response": "TEXT TO DISCARD",
            "model": TAG,
            "eval_count": 16,
            "eval_duration": 2_000_000_000,
            "load_duration": 90_000_000_000,
        }
        with patch.object(
            cli,
            "local",
            side_effect=[{"models": [{"name": TAG}]}, {"capabilities": ["completion"]}, result],
        ) as client:
            message = self.call("test", TAG, "Overnight", "--port", "11439")
            self.assertIn("8.00 generated", message)
            self.assertEqual(
                [c.args[1] for c in client.call_args_list], ["tags", "show", "generate"]
            )
        self.assertNotIn(b"TEXT TO DISCARD", (self.home / "checks.sqlite3").read_bytes())
        self.assertIn("Confirmed replies only", self.call("review"))

    def test_no_false_failures_or_remote_calls(self):
        self.call("install", "linux")
        tags = {"models": [{"name": TAG}]}
        info = {"capabilities": ["completion"]}
        for replies in [
            [{"models": []}],
            [tags, {"remote_host": "example.invalid"}],
            [tags, info, TimeoutError()],
            [tags, info, {"done": False}],
            [tags, info, {"done": True, "response": "", "model": TAG}],
        ]:
            with (
                patch.object(cli, "local", side_effect=replies),
                self.assertRaises((ValueError, TimeoutError)),
            ):
                self.call("test", TAG, "Compatible")
        self.assertIn("No results", self.call("review"))
        with self.assertRaises(ValueError):
            self.call("test", "example:cloud", "Heartbeat")

    def test_interpretation_and_private_export(self):
        self.call("install", "linux")
        for tier, result in zip(cli.TIERS, ["worked", "failed", "worked", "failed"]):
            self.call("record", TAG, tier, result)
        report = self.call("review")
        self.assertIn("precision 50.0% | sample recall 50.0%", report)
        self.call("record", "personal:private", "Jets", "worked")
        out = self.root / "private.csv"
        self.call("export", self.catalog, out)
        self.assertNotIn("personal", out.read_text())
        with self.assertRaises(FileExistsError):
            self.call("export", self.catalog, out)
        summary = self.root / "public.md"
        self.call("combine", self.catalog, summary, out)
        self.assertNotIn(TAG, summary.read_text())
        second = self.root / "other.csv"
        second.write_text(",".join(cli.EXPORT_FIELDS) + f"\nlinux,{TAG},Jets,record,8,1\n")
        self.call("combine", self.catalog, self.root / "second.md", out, second)
        self.assertIn("90.0%", (self.root / "second.md").read_text())
        with self.assertRaises(ValueError):
            list(cli.community([out, out], self.catalog))

    def test_grouped_app_reports(self):
        data = self.root / "grouped.csv"
        header = "version,model,ram,basis,tier,reports,worked,failed,reported_success_pct\n"
        data.write_text(
            header + f"2.5.109,{TAG},8,choice,Compatible,6,5,1,83.3\n"
            f"2.5.109,{TAG},16,choice,Compatible,4,3,1,75\n"
            f"2.5.109,{TAG},8,display,Jets,12,12,0,100\n"
            "2.5.109,private:tag,8,choice,Jets,11,11,0,100\n"
        )
        dest = self.root / "report.md"
        self.call("summary", data, self.catalog, dest)
        report = dest.read_text()
        self.assertIn("chromebook | " + TAG + " | Compatible | 8 | 2 | 80.0%", report)
        self.assertNotIn("private:tag", report)
        self.assertNotIn("amd64", report)
        data.write_text(header.strip() + ",email\n")
        with self.assertRaises(ValueError):
            list(cli.grouped(data, self.catalog))
