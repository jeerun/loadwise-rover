import math
import unittest

from isaac_bridge.uhd_wheel_arch import guard_mesh


class WheelArchTest(unittest.TestCase):
    def test_outward_normals_and_recorded_envelope_on_both_sides(self):
        for side in (-1, 1):
            with self.subTest(side=side):
                points, normals, faces = guard_mesh(side)
                self.assertEqual(len(normals), len(points))
                for (x,y,z), normal in zip(points,normals):
                    self.assertGreaterEqual(math.hypot(x,z), .090-1e-10)
                    self.assertLessEqual(math.hypot(x,z), .093+1e-10)
                    self.assertLessEqual(-.024-1e-10, side*y)
                    self.assertLessEqual(side*y, .025+1e-10)
                    self.assertAlmostEqual(math.hypot(*normal), 1.)
                for face in faces:
                    a,b,c = [points[idx] for idx in face[:3]]
                    u = [bv-av for av,bv in zip(a,b)]
                    v = [cv-av for av,cv in zip(a,c)]
                    cross = [u[1]*v[2]-u[2]*v[1], u[2]*v[0]-u[0]*v[2], u[0]*v[1]-u[1]*v[0]]
                    self.assertGreater(sum(x*y for x,y in zip(cross,normals[face[0]])), 0.)
