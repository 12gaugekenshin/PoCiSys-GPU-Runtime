import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock


APP_DIR = Path(__file__).resolve().parents[1] / "pocisys-gpu-runtime"
sys.path.insert(0, str(APP_DIR))

import fan_controller  # noqa: E402


class FakeClock:
    def __init__(self) -> None:
        self.value = 100.0

    def __call__(self) -> float:
        return self.value

    def advance(self, seconds: float) -> None:
        self.value += seconds


class FakeGpu:
    def __init__(self, temperature: float = 45, utilization: float = 0) -> None:
        self.temperature = temperature
        self.utilization = utilization

    def sample(self):
        return {
            "name": "Tesla P100-PCIE-16GB",
            "uuid": "GPU-P100",
            "pci_bus_id": "00000000:03:00.0",
            "temperature_c": self.temperature,
            "utilization_percent": self.utilization,
            "observed_at": 1,
        }


class FakeHub:
    def __init__(self, rpm: int = 2200) -> None:
        self.rpm = rpm
        self.commands = []

    def discover(self, _serial="", _channel=None):
        return fan_controller.FanTarget(
            serial="DUO-SERIAL",
            product="iCUE COMMANDER DUO",
            channel_id=0,
            physical_port=1,
            name="Fan Channel 1",
            rpm=self.rpm,
        )

    def set_speed(self, _target, duty):
        self.commands.append(duty)
        return {"status": 1}


class TemperatureCurveTests(unittest.TestCase):
    def test_exact_curve_points_and_bounds(self):
        expected = {30: 40, 45: 40, 50: 50, 55: 60, 60: 75, 65: 90, 70: 100, 90: 100}
        for temperature, duty in expected.items():
            with self.subTest(temperature=temperature):
                self.assertEqual(fan_controller.temperature_duty(temperature), duty)

    def test_curve_interpolates_between_points(self):
        self.assertEqual(fan_controller.temperature_duty(57.5), 68)
        self.assertEqual(fan_controller.temperature_duty(62.5), 82)


class NvidiaReaderTests(unittest.TestCase):
    @mock.patch("fan_controller.subprocess.run")
    def test_configured_uuid_selects_one_specific_p100(self, run):
        run.return_value = subprocess.CompletedProcess(
            [],
            0,
            stdout=(
                "Tesla P100-PCIE-16GB, GPU-A, 00000000:03:00.0, 41, 0\n"
                "Tesla P100-PCIE-16GB, GPU-B, 00000000:04:00.0, 44, 2\n"
            ),
            stderr="",
        )
        selected = fan_controller.NvidiaSmiReader("GPU-B").discover()
        self.assertEqual(selected["uuid"], "GPU-B")
        self.assertEqual(selected["pci_bus_id"], "00000000:04:00.0")


class OpenLinkHubTests(unittest.TestCase):
    def test_discovers_spinning_physical_port_one(self):
        client = fan_controller.OpenLinkHubClient()
        client._json = mock.Mock(
            return_value={
                "code": 200,
                "devices": {
                    "DUO-SERIAL": {
                        "Product": "iCUE COMMANDER DUO",
                        "Serial": "DUO-SERIAL",
                        "GetDevice": {
                            "devices": {
                                "0": {"HasSpeed": True, "channelId": 0, "name": "Fan Channel 1", "rpm": 2140},
                                "1": {"HasSpeed": True, "channelId": 1, "name": "Fan Channel 2", "rpm": 0},
                                "2": {"IsTemperatureProbe": True, "channelId": 2, "name": "Temperature Probe 1", "temperature": 38.4},
                                "3": {"IsTemperatureProbe": True, "channelId": 3, "name": "Temperature Probe 2", "temperature": 42.1},
                            }
                        },
                    }
                },
            }
        )
        target = client.discover()
        self.assertEqual(target.serial, "DUO-SERIAL")
        self.assertEqual(target.channel_id, 0)
        self.assertEqual(target.physical_port, 1)
        self.assertEqual(len(target.temperature_probes), 2)
        self.assertEqual(target.temperature_probes[0]["temperature_c"], 38.4)

    def test_discovers_live_commander_duo_product_name(self):
        client = fan_controller.OpenLinkHubClient()
        client._json = mock.Mock(
            return_value={
                "code": 200,
                "devices": {
                    "LIVE-SERIAL": {
                        "Product": "COMMANDER DUO",
                        "Serial": "LIVE-SERIAL",
                        "GetDevice": {
                            "product": "COMMANDER DUO",
                            "devices": {
                                "0": {
                                    "HasSpeed": True,
                                    "channelId": 0,
                                    "name": "Fan Channel 1",
                                    "rpm": 3200,
                                }
                            },
                        },
                    }
                },
            }
        )
        target = client.discover()
        self.assertEqual(target.product, "COMMANDER DUO")
        self.assertEqual(target.serial, "LIVE-SERIAL")
        self.assertEqual(target.physical_port, 1)

    def test_controller_api_url_does_not_reuse_download_url(self):
        self.assertEqual(
            fan_controller.OPENLINKHUB_URL,
            "http://127.0.0.1:27003",
        )

    def test_manual_command_requires_status_one(self):
        client = fan_controller.OpenLinkHubClient()
        client._json = mock.Mock(return_value={"status": 0, "message": "rejected"})
        target = fan_controller.FanTarget("S", "iCUE COMMANDER DUO", 0, 1, "Fan", 1)
        with self.assertRaisesRegex(RuntimeError, "rejected"):
            client.set_speed(target, 70)

    def test_discovery_error_lists_observed_products(self):
        client = fan_controller.OpenLinkHubClient()
        client._json = mock.Mock(
            return_value={
                "code": 200,
                "devices": {
                    "OTHER": {
                        "Product": "Different Corsair Device",
                        "Serial": "OTHER",
                        "GetDevice": {},
                    }
                },
            }
        )
        with self.assertRaisesRegex(RuntimeError, "Different Corsair Device"):
            client.discover()

    def test_channel_error_lists_reported_rpm_and_type(self):
        client = fan_controller.OpenLinkHubClient()
        client._json = mock.Mock(
            return_value={
                "code": 200,
                "devices": {
                    "DUO-SERIAL": {
                        "Product": "iCUE COMMANDER DUO",
                        "Serial": "DUO-SERIAL",
                        "GetDevice": {
                            "devices": {
                                "0": {
                                    "HasSpeed": False,
                                    "channelId": 0,
                                    "description": "Fan",
                                    "rpm": 0,
                                }
                            }
                        },
                    }
                },
            }
        )
        with self.assertRaisesRegex(RuntimeError, "channel=0 speed=False rpm=0 type=Fan"):
            client.discover()


class ControllerPolicyTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        root = Path(self.temp.name)
        self.clock = FakeClock()
        self.gpu = FakeGpu()
        self.hub = FakeHub()
        self.controller = fan_controller.FanController(
            self.gpu,
            self.hub,
            status_file=root / "status.json",
            command_file=root / "command.json",
            settings_file=root / "settings.json",
            calibration_file=root / "calibration.json",
            clock=self.clock,
            wall_clock=lambda: 1234,
        )
        self.usb = mock.patch(
            "fan_controller.corsair_usb_status",
            return_value={"detected": True, "vendor_id": "1b1c", "product_id": "0c56"},
        )
        self.usb.start()

    def tearDown(self):
        self.usb.stop()
        self.temp.cleanup()

    def test_startup_and_reconnect_command_full_speed(self):
        status = self.controller.tick()
        self.assertEqual(self.hub.commands, [100])
        self.assertEqual(status["target_percent"], 100)
        self.assertEqual(status["mode"], "controller_reconnect")

    def test_busy_gpu_forces_100_and_holds_for_60_seconds(self):
        self.controller.tick()
        self.clock.advance(11)
        self.gpu.utilization = 10
        status = self.controller.tick()
        self.assertEqual(status["mode"], "gpu_busy")
        self.gpu.utilization = 0
        self.clock.advance(59)
        self.assertEqual(self.controller.tick()["mode"], "gpu_cooldown")
        self.clock.advance(2)
        self.assertNotEqual(self.controller.tick()["mode"], "gpu_cooldown")

    def test_automatic_curve_requires_completed_calibration(self):
        self.controller.calibration = {
            str(duty): {"success": True} for duty in fan_controller.CALIBRATION_DUTIES
        }
        self.controller.settings["automatic_enabled"] = True
        self.controller.tick()
        self.clock.advance(11)
        self.gpu.temperature = 60
        status = self.controller.tick()
        self.assertEqual(status["target_percent"], 75)
        self.assertEqual(status["mode"], "automatic_temperature_curve")

    def test_invalid_gpu_data_never_reduces_speed(self):
        self.gpu.sample = mock.Mock(side_effect=RuntimeError("stale"))
        status = self.controller.tick()
        self.assertEqual(status["target_percent"], 100)
        self.assertEqual(status["mode"], "invalid_gpu_telemetry")

    def test_manual_calibration_is_rejected_out_of_order(self):
        command = {
            "id": "test",
            "action": "manual",
            "duty": 40,
            "duration_seconds": 25,
        }
        self.controller.command_file.write_text(json.dumps(command), encoding="utf-8")
        self.controller.tick()
        self.assertIsNone(self.controller.manual)

    def test_full_speed_calibration_records_live_rpm(self):
        command = {
            "id": "full",
            "action": "manual",
            "duty": 100,
            "duration_seconds": 25,
        }
        self.controller.command_file.write_text(json.dumps(command), encoding="utf-8")
        self.controller.tick()
        self.clock.advance(6)
        self.controller.tick()
        self.clock.advance(20)
        status = self.controller.tick()
        self.assertTrue(status["calibrated_duties"]["100"])
        self.assertEqual(status["calibration"]["100"]["min_rpm"], 2200)

    def test_reduced_calibration_requires_bounded_stable_samples(self):
        self.controller.calibration = {"100": {"success": True}}
        self.controller.tick()
        for _ in range(3):
            self.clock.advance(2)
            self.controller.tick()
        command = {
            "id": "seventy",
            "action": "manual",
            "duty": 70,
            "duration_seconds": 25,
        }
        self.controller.command_file.write_text(json.dumps(command), encoding="utf-8")
        status = self.controller.tick()
        self.assertTrue(status["gpu_stable"])
        self.assertEqual(self.controller.manual["duty"], 70)

    def test_force_full_speed_does_not_fake_calibration(self):
        command = {"id": "force", "action": "force_100"}
        self.controller.command_file.write_text(json.dumps(command), encoding="utf-8")
        self.controller.tick()
        self.clock.advance(31)
        status = self.controller.tick()
        self.assertFalse(status["calibrated_duties"]["100"])

    def test_zero_rpm_forces_full_speed(self):
        self.controller.tick()
        self.hub.rpm = 0
        self.clock.advance(6)
        status = self.controller.tick()
        self.assertEqual(status["target_percent"], 100)
        self.assertEqual(status["mode"], "rpm_failsafe")


if __name__ == "__main__":
    unittest.main()
