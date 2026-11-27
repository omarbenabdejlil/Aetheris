import unittest
import time
from app.detectors import BruteForceDetector, LatencyDriftDetector, ErrorSpikeDetector

class TestAetherisDetectors(unittest.TestCase):

    def test_brute_force_detection(self):
        detector = BruteForceDetector(failure_threshold=3, window_seconds=10)
        attacker_ip = "192.168.1.100"

        # Events 1 & 2: normal threshold not exceeded yet
        for _ in range(2):
            alert = detector.process_event({
                "client_id": "client_alpha",
                "source_ip": attacker_ip,
                "message": "Failed password for invalid user admin",
                "status_code": 401
            })
            self.assertIsNone(alert)

        # Event 3: threshold of 3 reached -> Must trigger alert
        alert = detector.process_event({
            "client_id": "client_alpha",
            "source_ip": attacker_ip,
            "message": "Failed password for invalid user admin",
            "status_code": 401
        })
        self.assertIsNotNone(alert)
        self.assertEqual(alert["severity"], "CRITICAL")
        self.assertIn(attacker_ip, alert["title"])

    def test_latency_drift_detection(self):
        detector = LatencyDriftDetector(baseline_window=20, anomaly_multiplier=2.0, min_threshold_ms=500.0)

        # Establish baseline: 12 requests with ~100ms
        for _ in range(12):
            alert = detector.process_event({
                "client_id": "client_beta",
                "endpoint": "/api/v1/checkout",
                "duration_ms": 100.0
            })
            self.assertIsNone(alert)

        # Inject massive latency spike (1500ms) -> Must trigger alert
        alert = detector.process_event({
            "client_id": "client_beta",
            "endpoint": "/api/v1/checkout",
            "duration_ms": 1500.0
        })
        self.assertIsNotNone(alert)
        self.assertEqual(alert["severity"], "HIGH")
        self.assertIn("Latency Surge", alert["title"])

    def test_error_spike_detection(self):
        detector = ErrorSpikeDetector(error_threshold=3, window_seconds=15)

        for _ in range(2):
            alert = detector.process_event({
                "client_id": "client_gamma",
                "host": "prod-api-01",
                "status_code": 500,
                "message": "Internal server error"
            })
            self.assertIsNone(alert)

        alert = detector.process_event({
            "client_id": "client_gamma",
            "host": "prod-api-01",
            "status_code": 500,
            "message": "Internal server error"
        })
        self.assertIsNotNone(alert)
        self.assertEqual(alert["severity"], "HIGH")

if __name__ == "__main__":
    unittest.main()
