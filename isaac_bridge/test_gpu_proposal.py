"""Portable guards and measured-fixture checks for the CUDA proposal mode."""
import math
import csv
import gzip
import shutil
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from isaac_bridge.gpu_proposal import CANDIDATES, Planner, Sample, curvature, preview, reference
from isaac_bridge.gpu_proposal_audit import evaluate
from isaac_bridge.audit import rows


class DelayedBackend:
    def __init__(self):
        self.started = threading.Event()
        self.release = threading.Event()

    def solve(self, forward, left, length):
        self.started.set()
        self.release.wait(1)
        winner, scores = reference(forward, left, length)
        return winner, scores[winner]


class ProposalTests(unittest.TestCase):
    def test_arc_reference_has_correct_signed_turn_and_straight(self):
        for signed in (-0.9, 0., 0.9):
            distance=0.55
            x=math.sin(distance*signed)/signed if signed else distance
            y=(1-math.cos(distance*signed))/signed if signed else 0.
            winner,_=reference(x,y,distance)
            self.assertAlmostEqual(curvature(winner), signed, places=6)
        self.assertEqual(CANDIDATES,65)

    def test_invalid_pose_and_corridor(self):
        for x,y,yaw,v in [(math.inf,0,0,0), (5,5,0,0), (0,0,math.pi,0), (0,0,0,3.5)]:
            with self.assertRaises(ValueError):
                preview(Sample(1,0.,x,y,yaw,v))

    def test_stalled_worker_preserves_nonblocking_stop(self):
        backend=DelayedBackend()
        planner=Planner(backend)
        try:
            last=time.monotonic()
            self.assertIsNone(planner.submit(Sample(1,last,0,0,0,0)))
            self.assertTrue(backend.started.wait(1))
            self.assertIsNone(planner.submit(Sample(2,last,0,0,0,0)))
            with planner.condition:
                planner.latest={"source_wall":last}
            with patch("isaac_bridge.gpu_proposal.time.monotonic",return_value=last+1):
                self.assertIsNone(planner.submit(Sample(3,last+1,0,0,0,0)))
            self.assertIsNone(planner.submit(Sample(4,last,math.nan,0,0,0)))
        finally:
            backend.release.set()
            planner.close()

    def test_corrupt_recorded_gpu_winner(self):
        original=Path(__file__).resolve().parents[1]/"results/gpu-proposal/native-2ms"
        with tempfile.TemporaryDirectory() as work:
            copy=Path(work)/"trial"
            shutil.copytree(original,copy)
            records=rows(copy/"proposals.csv")
            records[0]["winner"]="0"
            with gzip.open(copy/"proposals.csv.gz","wt",newline="") as stream:
                writer=csv.DictWriter(stream,fieldnames=records[0])
                writer.writeheader()
                writer.writerows(records)
            with self.assertRaisesRegex(ValueError,"winner"):
                evaluate(copy)


if __name__ == "__main__":
    unittest.main()
