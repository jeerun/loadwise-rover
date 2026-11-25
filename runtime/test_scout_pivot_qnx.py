"""Cross-check physical balance motion and reject altered Scout states, commands and geometry."""
import gzip
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import unittest

from runtime.scout_pivot_qnx import ROOT, read, rows, sha, store, verify


class PivotReplayTests(unittest.TestCase):
    def test_wheels_move_forward_and_back(self):
        motion = ROOT / "results/scout-pivot-grip/native/motion"
        poses = {round(f["time_s"],2):f for f in rows(motion/"frames.ndjson.gz")}
        control = {round(r["time_s"],2):r for r in rows(motion/"control.ndjson.gz")}
        def axle_x(time):
            pose=poses[time]
            return sum(pose["poses"][pose["links"].index(name)][0] for name in ("left","right"))/2
        for start,end,sign in ((2.16,2.20,1),(8.36,8.44,-1)):
            velocity=(axle_x(end)-axle_x(start))/(end-start)
            observed=control[round((start+end)/2,2)]["axle_vx_mps"]
            with self.subTest(t=(start,end)):
                self.assertGreater(sign*velocity,.025)
                self.assertAlmostEqual(velocity,observed,delta=.001)

    def altered(self, change, field=None):
        source = ROOT / "results/scout-pivot-grip/native"
        with TemporaryDirectory() as temp:
            trial = Path(temp) / "native"
            shutil.copytree(source,trial)
            motion = trial / "motion"
            receipt = read(motion / "receipt.json")
            native = read(trial / "native.json")
            if field:
                path = motion / "control.ndjson.gz"
                samples = [json.loads(line) for line in gzip.decompress(path.read_bytes()).splitlines()]
                samples[210][field] += .001
                payload = "".join(json.dumps(row)+"\n" for row in samples).encode("ascii")
                path.write_bytes(gzip.compress(payload))
            else:
                path = motion / "world.sdf"
                with path.open("ab") as f:
                    f.write(b"\n")
            receipt["recorded_sha256"][path.name] = sha(path)
            store(motion / "receipt.json", receipt)
            native["artifact_sha256"]["motion/"+path.name] = sha(path)
            native["artifact_sha256"]["motion/receipt.json"] = sha(motion / "receipt.json")
            store(trial / "native.json",native)
            with self.assertRaisesRegex(ValueError,change):
                verify(trial)

    def test_changed_model(self):
        self.altered("Physical world differs")

    def test_changed_command_with_original_order(self):
        self.altered("Applied wheel torque differs", "wheel_torque_nm")

    def test_changed_measured_pitch_rate(self):
        self.altered("Wrong state/tick", "pitch_rate_radps")


if __name__=="__main__":
    unittest.main()
