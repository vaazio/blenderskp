"""Exercise the batch runner with a Python stand-in for Blender."""

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import tomllib
import unittest

from scripts import run_batch


FAKE_BLENDER = """
import json
import os
from pathlib import Path
import subprocess
import sys
import time

mode = os.environ["FAKE_BLENDER_MODE"]
if "--version" in sys.argv:
    if mode == "wrong-version":
        print("Blender 5.30.0 test-build")
    elif mode != "missing-version":
        print("Blender 5.3.42 test-build")
    if mode == "failed-version":
        sys.exit(3)
    sys.exit(0)

source = Path(sys.argv[sys.argv.index("--python") + 1])
test = profiles[source.name]
config = Path(os.environ["BLENDER_USER_CONFIG"])
assert config.is_dir()
assert not (config / "seen").exists()
assert not os.environ.get("BLENDER_USER_SCRIPTS")
assert "--factory-startup" in sys.argv
assert ("--background" in sys.argv) is test["background"]
assert ("--enable-event-simulate" in sys.argv) is not test["background"]
assert source.is_file()
(config / "seen").touch()
print(json.dumps({"pid": os.getpid(), "config": str(config)}), flush=True)
print("diagnóstico completo", file=sys.stderr, flush=True)

if source.stem in {"test_command_state", "test_command_search"}:
    if mode == "no-marker":
        print(f"prefix {test['marker']}")
        sys.exit(0)
    if mode == "exception":
        raise RuntimeError("exception during test")
    if mode == "nonzero":
        print(test["marker"])
        sys.exit(5)
    if mode == "timeout":
        child = subprocess.Popen([sys.executable, "-c",
            "import time; from pathlib import Path; time.sleep(2); Path("
            + repr(os.environ["FAKE_BLENDER_SENTINEL"]) + ").touch()"])
        print(f"child {child.pid}", flush=True)
        time.sleep(20)

print(test["marker"])
"""


@unittest.skipUnless(os.name == "posix", "o runner requer grupos de processo POSIX")
class BatchRunnerTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.fake = self.base / "fake blender.py"
        self.output = self.base / "reports"
        profiles = json.loads(run_batch.PROFILES.read_text(encoding="utf-8"))
        tests = {
            Path(test["script"]).name: {**test, "background": profile["background"]}
            for profile in profiles.values()
            for test in profile["tests"]
        }
        self.fake.write_text(f"profiles = {tests!r}\n{FAKE_BLENDER}", encoding="utf-8")
        self.sentinel = self.base / "child-survived"

    def run_batch(self, mode="pass", profile="ui-core", timeout=5, *options):
        return subprocess.run(
            [
                sys.executable, str(run_batch.ROOT / "scripts/run_batch.py"),
                "--profile", profile, "--blender-json", json.dumps([sys.executable, str(self.fake)]),
                "--output", str(self.output), "--timeout", str(timeout), *options,
            ],
            cwd=self.base,
            env={
                **os.environ,
                "BLENDER_USER_CONFIG": "/must-not-reuse",
                "BLENDER_USER_SCRIPTS": "/must-not-reuse",
                "FAKE_BLENDER_MODE": mode,
                "FAKE_BLENDER_SENTINEL": str(self.sentinel),
            },
            capture_output=True,
            text=True,
            timeout=15,
        )

    def read_summary(self):
        run_dir, = self.output.iterdir()
        return run_dir, json.loads((run_dir / "summary.json").read_text(encoding="utf-8"))

    def test_success_records_sources_and_keeps_config_and_logs_isolated(self):
        first = self.run_batch()
        self.assertEqual(first.returncode, 0, first.stderr)
        run_dir, summary = self.read_summary()
        self.assertTrue(summary["passed"])
        self.assertEqual(summary["blender_version"], "5.3.42 test-build")
        with (run_batch.ROOT / run_batch.MANIFEST).open("rb") as manifest:
            self.assertEqual(summary["extension_version"], tomllib.load(manifest)["version"])
        expected_count = len(json.loads(run_batch.PROFILES.read_text(encoding="utf-8"))["ui-core"]["tests"])
        self.assertEqual(len(summary["tests"]), expected_count)
        configs = set()
        pids = set()
        for result in summary["tests"]:
            log_path = run_dir / result["log"]
            log = log_path.read_text(encoding="utf-8")
            process = json.loads(log.splitlines()[0])
            configs.add(process["config"])
            pids.add(process["pid"])
            self.assertFalse(Path(process["config"]).exists())
            self.assertIn("diagnóstico completo", log)
            self.assertTrue(result["passed"])
            self.assertEqual(result["argv"][:2], [sys.executable, str(self.fake)])
        self.assertEqual(len(configs), expected_count)
        self.assertEqual(len(pids), expected_count)
        for path in (
            run_batch.MANIFEST, "app_template/startup.blend", "tests/test_command_state.py",
            "scripts/run_batch.py", "scripts/test_profiles.json",
        ):
            self.assertEqual(summary["sha256"][path], hashlib.sha256((run_batch.ROOT / path).read_bytes()).hexdigest())
        self.assertIn("Blender 5.3.42 test-build", (run_dir / "resumo.md").read_text(encoding="utf-8"))
        original = (run_dir / "summary.json").read_bytes()
        second = self.run_batch()
        self.assertEqual(second.returncode, 0, second.stderr)
        self.assertEqual(len(list(self.output.iterdir())), 2)
        self.assertEqual((run_dir / "summary.json").read_bytes(), original)

    def test_gui_rejects_zero_exit_with_only_a_partial_marker_match(self):
        completed = self.run_batch("no-marker", "ui-gui")
        self.assertEqual(completed.returncode, 1, completed.stderr)
        _, summary = self.read_summary()
        failed, passed = summary["tests"]
        self.assertEqual(failed["exit_code"], 0)
        self.assertFalse(failed["marker_found"])
        self.assertEqual(failed["error"], "marcador final ausente")
        self.assertTrue(passed["passed"])

    def test_python_exception_preserves_traceback_and_fails_batch(self):
        completed = self.run_batch("exception")
        self.assertEqual(completed.returncode, 1, completed.stderr)
        run_dir, summary = self.read_summary()
        failed = summary["tests"][0]
        self.assertNotEqual(failed["exit_code"], 0)
        self.assertIn("RuntimeError: exception during test", (run_dir / failed["log"]).read_text(encoding="utf-8"))

    def test_marker_cannot_override_nonzero_exit(self):
        completed = self.run_batch("nonzero")
        self.assertEqual(completed.returncode, 1, completed.stderr)
        _, summary = self.read_summary()
        failed = summary["tests"][0]
        self.assertEqual(failed["exit_code"], 5)
        self.assertTrue(failed["marker_found"])
        self.assertFalse(failed["passed"])

    def test_timeout_kills_children_and_runs_remaining_tests(self):
        completed = self.run_batch("timeout", "ui-core", 0.75)
        self.assertEqual(completed.returncode, 1, completed.stderr)
        run_dir, summary = self.read_summary()
        failed, *remaining = summary["tests"]
        self.assertEqual(failed["error"], "timeout (0.75 s)")
        self.assertIn("child ", (run_dir / failed["log"]).read_text(encoding="utf-8"))
        self.assertTrue(all(result["passed"] for result in remaining))
        time.sleep(2)
        self.assertFalse(self.sentinel.exists())

    def test_dry_run_leaves_no_logs_and_reports_gui_arguments(self):
        completed = self.run_batch("pass", "ui-gui", 5, "--dry-run")
        self.assertEqual(completed.returncode, 0, completed.stderr)
        version, *tests = map(json.loads, completed.stdout.splitlines())
        self.assertEqual(version[-1], "--version")
        self.assertEqual(len(tests), 2)
        self.assertTrue(all("--enable-event-simulate" in argv for argv in tests))
        self.assertFalse(self.output.exists())

    def test_filter_runs_each_selected_test_once_in_profile_order(self):
        completed = self.run_batch(
            "exception", "ui-core", 5,
            "--test", "test_hide_selection", "--test", "test_geometry_clipboard.py",
            "--test", "test_hide_selection.py",
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        _, summary = self.read_summary()
        expected = ["tests/test_geometry_clipboard.py", "tests/test_hide_selection.py"]
        self.assertEqual(summary["selected_tests"], expected)
        self.assertEqual([test["script"] for test in summary["tests"]], expected)
        self.assertNotIn("tests/test_command_state.py", summary["sha256"])

    def test_filter_rejects_tests_outside_profile_before_launch(self):
        completed = self.run_batch(
            "pass", "ui-core", 5,
            "--test", "test_geometry_clipboard", "--test", "test_command_search.py",
        )
        self.assertEqual(completed.returncode, 2)
        self.assertIn("testes desconhecidos no perfil ui-core: test_command_search.py", completed.stderr)
        self.assertFalse(self.output.exists())

    def test_version_probe_failure_blocks_every_test_and_writes_report(self):
        cases = {
            "wrong-version": "Blender 5.3 exigido, encontrado 5.30.0 test-build",
            "missing-version": "versão do Blender ausente",
            "failed-version": "código de saída 3",
        }
        for mode, expected_error in cases.items():
            with self.subTest(mode=mode):
                self.output = self.base / mode
                completed = self.run_batch(mode, "ui-core", 5, "--test", "test_geometry_clipboard")
                self.assertEqual(completed.returncode, 1, completed.stderr)
                self.assertIn("FALHA · ui-core · 0/1", completed.stdout)
                run_dir, summary = self.read_summary()
                self.assertFalse(summary["passed"])
                self.assertEqual(summary["version_probe"]["error"], expected_error)
                self.assertEqual(summary["tests"], [])
                self.assertIn(expected_error, (run_dir / "resumo.md").read_text(encoding="utf-8"))
                self.assertEqual(sorted(path.name for path in run_dir.glob("*.log")), ["blender-version.log"])

    def test_dry_run_uses_flatpak_by_default_with_filtered_commands(self):
        completed = subprocess.run(
            [
                sys.executable, str(run_batch.ROOT / "scripts/run_batch.py"),
                "--profile", "ui-core", "--test", "test_geometry_clipboard", "--dry-run",
                "--output", str(self.output),
            ],
            cwd=self.base, capture_output=True, text=True, timeout=15,
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        version, test = map(json.loads, completed.stdout.splitlines())
        self.assertEqual(version[:2], ["flatpak", "run"])
        self.assertEqual(version[-2:], ["org.blender.Blender", "--version"])
        self.assertTrue(test[-1].endswith("/tests/test_geometry_clipboard.py"))
        self.assertFalse(self.output.exists())

    def test_flatpak_receives_explicit_environment_and_parent_cleanup(self):
        temp = self.base / "runtime with spaces"
        user_dir = temp / "case"
        launcher = ["flatpak", "run", "--branch=stable", "org.blender.Blender"]
        command, env = run_batch.isolated_command(launcher, ["--version"], temp, user_dir)
        self.assertEqual(command[-2:], ["org.blender.Blender", "--version"])
        self.assertIn("--die-with-parent", command)
        self.assertIn(f"--filesystem={temp}", command)
        self.assertIn(f"--env=BLENDER_USER_CONFIG={user_dir / 'config'}", command)
        self.assertEqual(env["BLENDER_USER_RESOURCES"], str(user_dir))


if __name__ == "__main__":
    unittest.main()
