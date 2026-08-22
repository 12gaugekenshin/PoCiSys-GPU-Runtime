import pathlib
import unittest

import yaml


ROOT = pathlib.Path(__file__).resolve().parents[1]
APP = ROOT / "pocisys-gpu-runtime"


class PackagingTests(unittest.TestCase):
    def test_openlinkhub_runtime_dependency_is_installed(self) -> None:
        compose_text = (APP / "docker-compose.yml").read_text(encoding="utf-8")
        self.assertIn("libpipewire-0.3-0", compose_text)
        self.assertIn("pocisys-gpu-runtime-deps-v4", compose_text)

    def test_release_versions_are_consistent(self) -> None:
        compose = yaml.safe_load(
            (APP / "docker-compose.yml").read_text(encoding="utf-8")
        )
        manifest = yaml.safe_load(
            (APP / "umbrel-app.yml").read_text(encoding="utf-8")
        )
        source = compose["services"]["runtime"]["environment"]["POCISYS_SOURCE_ZIP"]
        self.assertEqual("0.1.11", manifest["version"])
        self.assertTrue(source.endswith("/v0.1.11"))

    def test_openlinkhub_download_and_api_urls_are_separate(self) -> None:
        compose = yaml.safe_load(
            (APP / "docker-compose.yml").read_text(encoding="utf-8")
        )
        environment = compose["services"]["runtime"]["environment"]
        self.assertIn("github.com", environment["POCISYS_OPENLINKHUB_URL"])
        self.assertEqual(
            "http://127.0.0.1:27003",
            environment["POCISYS_OPENLINKHUB_API_URL"],
        )

    def test_openlinkhub_output_is_visible_in_umbrel_logs(self) -> None:
        bootstrap = (APP / "bootstrap.sh").read_text(encoding="utf-8")
        self.assertIn(
            'exec > >(tee -a "${LOG_DIR}/openlinkhub.log") 2>&1', bootstrap
        )
        self.assertIn(
            'exec > >(tee -a "${LOG_DIR}/fan-controller.log") 2>&1', bootstrap
        )


if __name__ == "__main__":
    unittest.main()
