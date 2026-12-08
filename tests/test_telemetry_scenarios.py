import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.simulate_telemetry import TelemetrySimulator


class TelemetryScenarioTests(unittest.TestCase):
    def test_cable_disconnection_emits_offline_telemetry_and_log(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            log_path = Path(temp_dir) / "network.log"
            simulator = TelemetrySimulator()
            simulator.router_id = "RT000002"

            with patch("scripts.simulate_telemetry.NETWORK_LOG", log_path):
                with patch.object(simulator, "log_telemetry") as log_telemetry:
                    latency = simulator.emit_cable_disconnected_scenario()
            log_contents = log_path.read_text(encoding="utf-8")

            log_telemetry.assert_called_once_with(latency)
            self.assertGreaterEqual(latency, 2500.0)
            self.assertLessEqual(latency, 4000.0)
            self.assertIn("router=RT000002", log_contents)
            self.assertIn("interface_status=down", log_contents)
            self.assertIn("packet_loss=100", log_contents)
            self.assertIn(
                "scenario=cable_disconnected_simulated_timeout",
                log_contents,
            )


if __name__ == "__main__":
    unittest.main()
