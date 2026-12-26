import hashlib
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from package_release import FILES, build, runtime_path


class ReleaseTests(unittest.TestCase):
    def git(self, *args):
        return subprocess.check_output(["git", *args], cwd=self.root).decode().strip()

    def commit(self):
        self.git("commit", "-qm", "fixture", "--no-gpg-sign")

    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.git("init", "-q")
        self.git("config", "user.name", "Fixture")
        self.git("config", "user.email", "fixture@example.invalid")
        self.runtime = (
            *FILES,
            "apps/api/app/main.py",
            "apps/api/migrations/versions/0001.py",
            "apps/web/app/page.tsx",
            "apps/web/public/icon.svg",
        )
        for path in (
            *self.runtime,
            ".env",
            "AGENTS.md",
            "apps/api/tests/test_api.py",
            "scripts/local.py",
            "prototypes/demo.html",
            "apps/web/tests/demo.py",
        ):
            target = self.root / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(b"committed")
        self.git("add", "-f", ".")
        self.commit()

    def test_only_committed_runtime_and_matching_checksum(self):
        (self.root / "launch.py").write_bytes(b"staged")
        self.git("add", "launch.py")
        (self.root / "apps/api/app/local.py").write_bytes(b"untracked")
        archive = build(self.root)
        self.assertEqual(archive, self.root / "artifacts/understood-local.zip")
        with ZipFile(archive) as zipped:
            self.assertCountEqual(
                [name for name in zipped.namelist() if not name.endswith("/")],
                ["understood/" + path for path in self.runtime],
            )
            self.assertEqual(zipped.read("understood/launch.py"), b"committed")
        digest = hashlib.sha256(archive.read_bytes()).hexdigest()
        self.assertEqual(
            archive.with_suffix(".zip.sha256").read_text(),
            f"{digest}  understood-local.zip\n",
        )

    def test_cli_help_and_invalid_arguments_preserve_existing_release(self):
        script = self.root / "scripts/package_release.py"
        script.parent.mkdir(exist_ok=True)
        script.write_bytes(Path(__file__).with_name(script.name).read_bytes())
        archive = self.root / "artifacts/understood-local.zip"
        archive.parent.mkdir()
        archive.write_bytes(b"verified release")
        for argument, status in (("--help", 0), ("--unknown", 2)):
            with self.subTest(argument=argument):
                result = subprocess.run(
                    [sys.executable, "-I", script, argument],
                    cwd=self.root,
                    check=False,
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(result.returncode, status, result.stderr)
                self.assertIn("usage:", result.stdout + result.stderr)
                self.assertEqual(archive.read_bytes(), b"verified release")
                self.assertFalse(archive.with_suffix(".zip.sha256").exists())

    def test_extracted_launcher_runs_outside_checkout(self):
        launcher = Path(__file__).resolve().parents[1] / "launch.py"
        (self.root / "launch.py").write_bytes(launcher.read_bytes())
        self.git("add", "launch.py")
        self.commit()
        with TemporaryDirectory() as destination:
            with ZipFile(build(self.root)) as archive:
                archive.extractall(destination)
            help_text = subprocess.check_output(
                [sys.executable, "-I", "understood/launch.py", "--help"],
                cwd=destination,
                text=True,
            )
            self.assertIn("--external-db", help_text)

    def test_missing_required_guide(self):
        self.git("rm", "--cached", "docs/QUICKSTART.md")
        self.commit()
        with self.assertRaisesRegex(ValueError, "QUICKSTART"):
            build(self.root)

    def test_rejects_symlink_even_on_windows(self):
        blob = self.git("rev-parse", "HEAD:launch.py")
        self.git(
            "update-index",
            "--add",
            "--cacheinfo",
            f"120000,{blob},apps/api/app/link.py",
        )
        self.commit()
        with self.assertRaisesRegex(ValueError, "link.py"):
            build(self.root)

    def test_rejects_unsafe_nested_entries(self):
        for name in (
            ".env",
            ".env.local",
            ".git/config.py",
            "AGENTS.md",
            "test_app.py",
            "tests/demo.py",
            "scripts/local.py",
            "../other.py",
            r"..\other.py",
        ):
            with self.subTest(name=name):
                self.assertFalse(runtime_path("apps/api/app/" + name))
