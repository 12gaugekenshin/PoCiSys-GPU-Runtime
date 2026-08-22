import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock


APP_DIR = Path(__file__).resolve().parents[1] / "pocisys-gpu-runtime"
sys.path.insert(0, str(APP_DIR))

import status_server  # noqa: E402


class FanCommandTests(unittest.TestCase):
    def test_command_file_is_bounded_and_replaced(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "command.json"
            with mock.patch.object(status_server, "FAN_COMMAND_FILE", target):
                first = status_server.write_fan_command("force_100")
                second = status_server.write_fan_command(
                    "manual", duty=70, duration_seconds=25
                )
            payload = json.loads(target.read_text(encoding="utf-8"))
            self.assertNotEqual(first["id"], second["id"])
            self.assertEqual(payload["action"], "manual")
            self.assertEqual(payload["duty"], 70)
            self.assertLess(target.stat().st_size, 4096)

    def test_safe_preflight_requires_full_speed_and_nonzero_rpm(self):
        with tempfile.TemporaryDirectory() as directory:
            status = Path(directory) / "status.json"
            status.write_text(
                json.dumps({"healthy": True, "target_percent": 100, "reported_rpm": 2222, "updated_at": 200}),
                encoding="utf-8",
            )
            with (
                mock.patch.object(status_server, "FAN_STATUS_FILE", status),
                mock.patch.object(
                    status_server,
                    "write_fan_command",
                    return_value={"requested_at": 100},
                ) as write,
            ):
                result = status_server.wait_for_fan_100(0.1)
            write.assert_called_once_with("force_100")
            self.assertEqual(result["reported_rpm"], 2222)

    def test_safe_preflight_refuses_zero_rpm(self):
        with tempfile.TemporaryDirectory() as directory:
            status = Path(directory) / "status.json"
            status.write_text(
                json.dumps({"healthy": False, "target_percent": 100, "reported_rpm": 0}),
                encoding="utf-8",
            )
            with (
                mock.patch.object(status_server, "FAN_STATUS_FILE", status),
                mock.patch.object(
                    status_server,
                    "write_fan_command",
                    return_value={"requested_at": 100},
                ),
                mock.patch.object(status_server.time, "sleep", return_value=None),
            ):
                with self.assertRaisesRegex(RuntimeError, "did not confirm"):
                    status_server.wait_for_fan_100(0.001)


if __name__ == "__main__":
    unittest.main()
