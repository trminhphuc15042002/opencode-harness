"""Hindsight must install, start and export on a machine without Hermes."""
import argparse
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "hermes" / "hindsight_setup.py"
spec = importlib.util.spec_from_file_location("hindsight_setup", SCRIPT)
setup = importlib.util.module_from_spec(spec)
spec.loader.exec_module(setup)


class PluginPythonTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.python = root / "runtime" / "Scripts" / "python.exe"
        self.site = root / "runtime" / "Lib" / "site-packages"
        for name, value in (("RUNTIME_PYTHON", self.python), ("RUNTIME_SITE", self.site),
                            ("HERMES_ROOT", root / "no-hermes")):
            patcher = mock.patch.object(setup, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_uses_the_daemon_install_when_hermes_is_absent(self):
        for name in ("hindsight_client", "hindsight_embed"):
            (self.site / name).mkdir(parents=True)
        self.assertEqual(setup.plugin_python(), str(self.python))

    def test_ignores_a_half_finished_install(self):
        (self.site / "hindsight_client").mkdir(parents=True)
        self.assertIsNone(setup.plugin_python())

    def test_returns_none_when_nothing_is_installed(self):
        self.assertIsNone(setup.plugin_python())


class NewMachineTest(unittest.TestCase):
    def test_configure_creates_the_daemon_profile_in_an_empty_home(self):
        with tempfile.TemporaryDirectory() as home:
            env = {**os.environ, "USERPROFILE": home, "HOME": home, "LOCALAPPDATA": home}
            subprocess.run([sys.executable, str(SCRIPT), "configure"], env=env, check=True,
                           capture_output=True, timeout=60)
            cfg = json.loads(setup.CONFIG_SRC.read_text(encoding="utf-8"))
            created = Path(home) / setup.daemon_env_path(cfg).relative_to(Path.home())
            self.assertTrue(setup.read_env(created).get("HINDSIGHT_API_LLM_PROVIDER"))

    def test_first_configure_does_not_stop_a_running_daemon(self):
        with tempfile.TemporaryDirectory() as home:
            profile = Path(home) / "profiles" / "hermes"
            with mock.patch.object(setup, "SHARED_CONFIG", Path(home) / "config.json"), \
                    mock.patch.object(setup, "daemon_env_path", return_value=profile), \
                    mock.patch.object(setup, "llm_key", return_value=""), \
                    mock.patch.object(setup, "say"), \
                    mock.patch.object(setup.subprocess, "call") as call:
                cfg = {"bank_id": "b", "mode": "local_embedded", "llm_provider": "claude-code", "llm_model": "one"}
                setup.write_daemon_config(cfg)
                call.assert_not_called()
                setup.write_daemon_config({**cfg, "llm_model": "two"})
                call.assert_called_once()


class ExportTargetTest(unittest.TestCase):
    def test_refuses_a_folder_that_holds_something_else(self):
        with tempfile.TemporaryDirectory() as out:
            keep = Path(out) / "keep.txt"
            keep.write_text("mine", encoding="utf-8")
            with mock.patch.object(setup, "client", side_effect=AssertionError("must stop before the daemon")):
                with self.assertRaises(SystemExit):
                    setup.cmd_export(argparse.Namespace(out=out))
            self.assertTrue(keep.is_file())


class RuntimePinsTest(unittest.TestCase):
    def test_pins_cover_every_package_the_scripts_import_at_one_version(self):
        pins = dict(line.split("==") for line in
                    (ROOT / "hermes" / "hindsight" / "runtime-requirements.txt").read_text(encoding="utf-8").splitlines()
                    if "==" in line)
        versions = {pins.get(f"hindsight-{part}") for part in ("api", "embed", "client")}
        self.assertEqual(len(versions), 1, versions)
        self.assertNotIn(None, versions)

    def test_watchdog_does_not_launch_through_uvx(self):
        text = (ROOT / "hermes" / "hindsight" / "watchdog.ps1").read_text(encoding="utf-8")
        launches = [line for line in text.splitlines() if "Start-Process" in line]
        self.assertTrue(launches)
        self.assertFalse([line for line in launches if "uvx" in line])


if __name__ == "__main__":
    unittest.main()
