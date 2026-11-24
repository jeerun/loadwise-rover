import hashlib
import json
from pathlib import Path
import unittest

from operator_ui.export_master_gallery import recorded_instruments

ROOT = Path(__file__).resolve().parents[1]


class MasterInstrumentsTest(unittest.TestCase):
    def setUp(self):
        folder = ROOT / "results/platform-lift/qnx-high"
        mission = json.loads((folder / "mission.json").read_bytes())
        self.camera = dict(run_id=mission["run"], pose_sha256=mission["artifacts"]["poses.json.gz"],
                           native_receipt_sha256=hashlib.sha256((folder / "native-session/native.json").read_bytes()).hexdigest(),
                           first_sim_time_s=8.52, fps=25,
                           sequence=[dict(source_tick=425, sim_time_s=8.52), dict(source_tick=427, sim_time_s=8.56)])

    def test_exposures_straddle_turn_sample(self):
        mission = recorded_instruments(self.camera, "high")
        self.assertAlmostEqual(mission["turn"], 8.54)
        self.assertEqual([row[:2] for row in mission["readings"]], [[425, 8.52], [427, 8.56]])

    def test_adjacent_or_other_runs_sample_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "session differ"):
            recorded_instruments(self.camera, "low")
        self.camera["sequence"][0]["source_tick"] += 1
        with self.assertRaisesRegex(ValueError, "time differs"):
            recorded_instruments(self.camera, "high")


if __name__ == "__main__":
    unittest.main()
