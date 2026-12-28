import os
import plistlib
import tempfile
import unittest
from unittest.mock import patch

import bqmac


class MacHelperTests(unittest.TestCase):
    def test_gpu_value_is_read_from_ioreg_output(self):
        text = '"PerformanceStatistics" = {"Device Utilization %"=37,"x"=1}'
        self.assertEqual(bqmac.parse_gpu(text), 37.0)
        self.assertIsNone(bqmac.parse_gpu("nothing"))

    def test_keycodes_cover_f13_to_f20(self):
        self.assertEqual(sorted(bqmac.MAC_KEYCODES), list(range(183, 191)))

    def test_launch_agent_starts_daemon_with_config(self):
        data = plistlib.loads(bqmac.agent_plist(
            "/v/bin/python", "/p/bqkeyd.py", "/c/config.toml"))
        self.assertEqual(data["ProgramArguments"],
                         ["/v/bin/python", "/p/bqkeyd.py", "-c",
                          "/c/config.toml"])
        self.assertTrue(data["RunAtLoad"])

    def test_app_bundles_become_open_commands(self):
        with tempfile.TemporaryDirectory() as root:
            contents = os.path.join(root, "My App.app", "Contents")
            os.makedirs(contents)
            with open(os.path.join(contents, "Info.plist"), "wb") as handle:
                plistlib.dump({"CFBundleIconFile": "icon"}, handle)
            app = bqmac.load_apps([root])[0]
        self.assertEqual(app["name"], "My App")
        self.assertTrue(app["command"].startswith("open -a '"))
        self.assertTrue(app["icon"].endswith("icon.icns"))

    def test_failed_bootstrap_is_reported(self):
        class Result:
            returncode, stderr, stdout = 5, "boom", ""

        with tempfile.TemporaryDirectory() as home, \
                patch.dict(os.environ, {"HOME": home}), \
                patch.object(bqmac.os, "getuid", return_value=501), \
                patch.object(bqmac, "_launchctl", return_value=Result()):
            with self.assertRaisesRegex(OSError, "boom"):
                bqmac.install_agent("py", "/p/bqkeyd.py", "c")


if __name__ == "__main__":
    unittest.main()
