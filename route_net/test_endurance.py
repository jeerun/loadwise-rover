"""Model identity is part of authorization, including before host lease renewal."""
import unittest
from route_net.client import EnduranceActuator
from sim.parameters import parameters


class EnduranceWire(unittest.TestCase):
    def test_stale_model_even_with_matching_run_and_profile(self):
        params = parameters("raised_offset", model_id="endurance-v2")
        actuator = EnduranceActuator("adaptive", params)
        actuator.sent[21] = (1.0, 81, 1, 3.15)
        actuator.requests[21] = 1.0
        packet = "LW3 C test 51 21 81 2000 100 1.1 TURN 0 0.8 1 3 0.2 CLEAR adaptive".split()
        right = [params["model_id"], params["model_sha256"]]
        for identity in ([], ["endurance-v2", "0"*64], ["legacy", right[1]]):
            self.assertEqual(actuator.ingest(packet + identity, 1.02), "MODEL_MISMATCH")
            self.assertEqual(actuator.command_seq, 0)
            self.assertEqual(actuator.deadline, 0)
        self.assertEqual(actuator.ingest(packet + right, 1.02), "APPLIED")
        deadline = actuator.deadline
        packet[3] = "52"
        self.assertEqual(actuator.ingest(packet + ["endurance-v2", "0"*64], 1.085), "MODEL_MISMATCH")
        self.assertEqual(actuator.command_seq, 51)
        self.assertEqual(actuator.deadline, deadline)
        self.assertEqual(actuator.ingest(packet + right, 1.105), "EXPIRED_SOURCE")

    def test_command_cannot_exceed_vehicle_drive_limit(self):
        params = parameters("low_centered", model_id="endurance-v2")
        actuator = EnduranceActuator("nominal", params)
        actuator.sent[1] = (3.0, 1, 1, 3.15)
        actuator.requests[1] = 1.0
        packet = "LW3 C test 1 1 1 1 100 3.15 NOMINAL 0 1 2.5 3 2.3 NOMINAL nominal".split()
        self.assertEqual(actuator.ingest(packet + actuator.identity, 3.02), "FORMAT")
        self.assertEqual(actuator.target, 0)


if __name__ == "__main__":
    unittest.main()
