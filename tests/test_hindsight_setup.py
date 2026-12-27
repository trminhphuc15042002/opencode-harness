"""The export/import commands must find their Python packages without Hermes installed."""
import importlib.util
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("hindsight_setup", ROOT / "hermes" / "hindsight_setup.py")
setup = importlib.util.module_from_spec(spec)
spec.loader.exec_module(setup)


class PluginPythonTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.python = self.root / "runtime" / "Scripts" / "python.exe"
        for name, value in (("RUNTIME_PYTHON", self.python), ("HERMES_ROOT", self.root / "no-hermes")):
            patcher = mock.patch.object(setup, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_uses_the_daemon_install_when_hermes_is_absent(self):
        (self.root / "runtime" / "Lib" / "site-packages" / "hindsight_client").mkdir(parents=True)
        self.assertEqual(setup.plugin_python(), str(self.python))

    def test_returns_none_when_nothing_is_installed(self):
        self.assertIsNone(setup.plugin_python())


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
