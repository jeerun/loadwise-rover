from collections import Counter
import unittest

from isaac_bridge.stockroom_finish import rounded_box


class StockroomFinishTest(unittest.TestCase):
    def test_rounded_stock_preserves_closed_bounds_and_uv_seams(self):
        for radius in (.004,.008,.012,.014,.016,.03):
            with self.subTest(radius=radius):
                points,normals,indices,uv = rounded_box(radius)
                self.assertEqual(len(points),len(normals))
                self.assertEqual(len(indices),len(uv))
                self.assertTrue(all(0<=u<=1 and 0<=v<=1 for u,v in uv))
                for axis in zip(*points):
                    self.assertEqual((min(axis),max(axis)),(-.5,.5))
                edges = Counter()
                for start in range(0,len(indices),4):
                    face = indices[start:start+4]
                    self.assertEqual(len(set(face)),4)
                    edges.update(zip(face,face[1:]+face[:1]))
                self.assertTrue(all(n==1 and edges[b,a]==1 for (a,b),n in edges.items()))


if __name__ == "__main__":
    unittest.main()
