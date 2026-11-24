"""CUDA-only Warp planner. Imported inside the optional Isaac Sim workflow."""
import math
import warp as wp

from isaac_bridge.gpu_proposal import CANDIDATES, LIMIT


@wp.kernel
def arc_cost(forward: wp.float64, left: wp.float64, length: wp.float64, limit: wp.float64,
             count: int, costs: wp.array(dtype=wp.float64)):
    i = wp.tid()
    k = limit * (wp.float64(2.0)*wp.float64(i)/wp.float64(count-1) - wp.float64(1.0))
    x = length
    y = wp.float64(0.0)
    if wp.abs(k) > wp.float64(1e-10):
        x = wp.sin(k*length)/k
        y = (wp.float64(1.0)-wp.cos(k*length))/k
    costs[i] = (x-forward)*(x-forward)+(y-left)*(y-left)


@wp.kernel
def best_arc(costs: wp.array(dtype=wp.float64), count: int, winner: wp.array(dtype=wp.float64)):
    best = int(0)
    for j in range(1, count):
        if costs[j] < costs[best]:
            best = j
    winner[0] = wp.float64(best)
    winner[1] = costs[best]


class CudaArcs:
    def __init__(self):
        wp.init()
        if wp.get_cuda_device_count() < 1:
            raise RuntimeError("An actual CUDA device is required for the GPU proposal mode")
        self.device = wp.get_device("cuda:0")
        if not self.device.is_cuda:
            raise RuntimeError("Warp selected a non-CUDA device")
        self.costs = wp.empty(CANDIDATES, dtype=wp.float64, device=self.device)
        self.result = wp.empty(2, dtype=wp.float64, device=self.device)
        # Warm up before the timed trial and the target process's lifetime.
        if self.solve(0.5,0.0,0.5)[0] != CANDIDATES//2:
            raise RuntimeError("CUDA straight-ahead calibration failed")

    def solve(self, forward, left, length):
        wp.launch(arc_cost, dim=CANDIDATES, inputs=[forward,left,length,LIMIT,CANDIDATES,self.costs],
                  device=self.device)
        wp.launch(best_arc, dim=1, inputs=[self.costs,CANDIDATES,self.result], device=self.device)
        output = self.result.numpy()
        if not 0 <= output[0] < CANDIDATES or not math.isfinite(output[1]):
            raise ValueError("Invalid result from CUDA candidate search")
        return int(output[0]), float(output[1])
