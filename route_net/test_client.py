"""Regression checks for the host actuator's route-specific last command lease."""
import unittest

from route_net.client import RouteActuator


class HostLeaseTests(unittest.TestCase):
    def setUp(self):
        self.actuator = RouteActuator("adaptive")
        self.actuator.sent[7] = (10., 11, 1, 1.2)
        self.actuator.requests[7] = -.8
        self.packet = "LW2 C t 14 7 11 860 100 0.95 TURN 0 -0.6 2.5 3.1 0.7 STEER_LIMIT adaptive".split()

    def test_hold_expires_from_original_host_state(self):
        self.assertEqual(self.actuator.ingest(self.packet, 10.04), "APPLIED")
        self.packet[3] = "15"
        self.assertEqual(self.actuator.ingest(self.packet, 10.099), "APPLIED")
        self.actuator.expire(10.10001)
        self.assertEqual((self.actuator.target, self.actuator.curvature, self.actuator.accel,
                          self.actuator.reason), (0, 0, -2, "HOST_EXPIRED"))
        self.packet[3] = "16"
        self.assertEqual(self.actuator.ingest(self.packet, 10.101), "EXPIRED_SOURCE")

    def test_saturation_and_correlation(self):
        for index, value in ((5, "12"), (11, "0.6"), (11, "-0.81"), (13, "8"),
                             (14, "3"), (8, "nan"), (16, "nominal")):
            bad = self.packet.copy()
            bad[index] = value
            self.assertEqual(self.actuator.ingest(bad, 10.05), "FORMAT")
        self.assertEqual(self.actuator.command_seq, 0)

    def test_invalid_nominal_still_accepts_stop(self):
        self.actuator.sent[7] = (10., 11, 1, -1.)
        self.packet[8:16] = ["0", "INVALID", "0", "0", "0", "2", "-2", "STOP"]
        self.assertEqual(self.actuator.ingest(self.packet, 10.05), "APPLIED")
        self.assertEqual((self.actuator.reason, self.actuator.accel), ("INVALID", -2))


if __name__ == "__main__":
    unittest.main()
