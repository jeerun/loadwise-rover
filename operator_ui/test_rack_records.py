"""Run real-archive and negative controls for the matched policy replay."""
import csv
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from operator_ui.rack_records import COLUMNS, rack_data, read_json, read_run, read_samples, sha256

RESULTS = ROOT/'results'
ARCHIVE = RESULTS/'qnx_curved_replicates'


class RackEvidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = rack_data(RESULTS)

    def test_matched_trials_and_nominal_are_independent(self):
        expected = {'low_centered': ([-1.68, -1.62, -1.66], 'adaptive-faster', 'docked'),
                    'raised_centered': ([-.62, -.58, -.62], 'adaptive-faster', 'rollover'),
                    'raised_offset': ([-.06, -.06, .08], 'mixed', 'rollover')}
        identifiers = []
        for profile, (deltas, direction, ablation) in expected.items():
            item = self.data['profiles'][profile]
            self.assertEqual([p['delta_s'] for p in item['pairs']], deltas)
            self.assertEqual(item['direction'], direction)
            self.assertEqual(item['nominal']['outcome'], ablation)
            identifiers.append(item['nominal']['run_id'])
            for pair in item['pairs']:
                for policy in ('conservative', 'adaptive'):
                    run = pair[policy]
                    self.assertEqual(run['outcome'], 'docked')
                    self.assertGreater(run['clearance_m'], 0)
                    self.assertLessEqual(run['clearance_m'], .25)
                    identifiers.append(run['run_id'])
        self.assertEqual(len(set(identifiers)), 21)

    def test_turn_and_rack_geometry_have_physical_sources(self):
        self.assertAlmostEqual(self.data['route']['radius_m'], .95)
        self.assertAlmostEqual(self.data['route']['turn_start_m'], 4.5)
        self.assertEqual(self.data['geometry']['wheel_radius_m'], .08)
        self.assertEqual(self.data['profiles']['raised_offset']['payload_center_m'], [0, -.13, .96])
        self.assertAlmostEqual(self.data['profiles']['raised_offset']['com_m'][1], -.08125)
        self.assertEqual(self.data['provenance']['guest_identity']['system'], 'QNX')

    def test_complete_sample_projection_of_original_trace(self):
        item = self.data['profiles']['raised_centered']['pairs'][1]['adaptive']
        with (ROOT/item['source_dir']/'trace.csv').open(newline='') as stream:
            raw = list(csv.DictReader(stream))
        self.assertEqual(len(raw), len(item['samples']))
        for panel_row, row in zip(item['samples'], raw):
            for name, value in zip(COLUMNS, panel_row):
                self.assertEqual(value, row[name] if isinstance(value, str) else float(row[name]))

    def test_changed_qnx_reason_is_detected_even_with_original_pose(self):
        source = RESULTS/'qnx_curved/raised_centered_adaptive_mission'
        with tempfile.TemporaryDirectory() as name:
            folder = Path(name)
            shutil.copy(source/'packets.csv.gz', folder)
            with (source/'trace.csv').open(newline='') as inp, (folder/'trace.csv').open('w', newline='') as out:
                reader = csv.DictReader(inp)
                writer = csv.DictWriter(out, fieldnames=reader.fieldnames)
                writer.writeheader()
                changed = False
                for row in reader:
                    if not changed and row['reason'] == 'TURN':
                        row['reason'] = 'DOCK'
                        changed = True
                    writer.writerow(row)
            self.assertTrue(changed)
            with self.assertRaisesRegex(ValueError, 'differs from the received QNX packet'):
                read_samples(folder, read_json(source/'mission.json'))

    def test_block_cannot_be_relabelled_using_valid_evidence(self):
        with tempfile.TemporaryDirectory() as name:
            results = Path(name)
            archive = results/ARCHIVE.name
            archive.mkdir()
            plan, comparison = read_json(ARCHIVE/'plan.json'), read_json(ARCHIVE/'comparison.json')
            original = (ARCHIVE/plan['order'][0]['directory']).resolve()
            copy = results/original.relative_to(RESULTS)
            copy.mkdir(parents=True)
            shutil.copy(original/'mission.json', copy)
            # Both index files agree on the false block, but the native trial path still belongs to block one.
            plan['order'][0]['block'] = comparison['outcomes'][0]['block'] = 2
            (archive/'plan.json').write_text(json.dumps(plan), encoding='utf-8')
            comparison['plan_sha256'] = sha256(archive/'plan.json')
            (archive/'comparison.json').write_text(json.dumps(comparison), encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'Mispaired block'):
                rack_data(results)

    def test_physical_trace_must_match_native_receipt_bytes(self):
        with tempfile.TemporaryDirectory() as name:
            results = Path(name)
            plan, comparison = read_json(ARCHIVE/'plan.json'), read_json(ARCHIVE/'comparison.json')
            entry, reported = plan['order'][0], comparison['outcomes'][0]
            original = (ARCHIVE/entry['directory']).resolve()
            folder = results/original.relative_to(RESULTS)
            shutil.copytree(original, folder)
            proof = ROOT/self.data['provenance']['proof_path']
            copied_proof = results/proof.relative_to(RESULTS)
            copied_proof.parent.mkdir(parents=True)
            shutil.copy(proof, copied_proof)
            read_run(results, folder, entry, reported, plan['proof'], self.data['geometry'])
            with (folder/'trace.csv').open('ab') as f:
                f.write(b'\n')
            with self.assertRaisesRegex(ValueError, 'mismatched native receipt'):
                read_run(results, folder, entry, reported, plan['proof'], self.data['geometry'])


if __name__ == '__main__':
    unittest.main()
