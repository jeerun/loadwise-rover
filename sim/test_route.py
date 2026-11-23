"""Regression tests for the route CLI bounds absent from the historical braking interface."""
import subprocess
import unittest

from parameters import PROFILES, parameters
from run_route import BINARY, govern_curvature


def ask(p, *, mode="adaptive", v=1.0, distance=30.0, ahead=0.0, k=1.0):
    cx, cy, h = p["com_m"]
    records = [parameters(name) for name in PROFILES]
    if mode == "conservative":
        cy = min(row["com_m"][1] for row in records)
    fields = [v, 5, distance, ahead, k, p["mass_kg"], cx, cy, h, *p["support_half_m"],
              p["friction_mu"], p["drive_force_n"], p["brake_force_n"], 0.1,
              max(row["com_m"][2] for row in records)]
    result = subprocess.run([BINARY], input="LWROUTE1 "+mode+" "+" ".join(map(str,fields))+"\n",
                            capture_output=True, text=True,check=True).stdout.split()
    return float(result[0]),float(result[1]),float(result[2]),result[3],bool(int(result[4]))


class RouteControlTests(unittest.TestCase):
    def test_fixed_envelope_and_unequal_adaptive_limit(self):
        profiles=[parameters(name) for name in PROFILES]
        self.assertEqual({p["mass_kg"] for p in profiles}, {48.0})
        fixed=[ask(p,mode="conservative")[0] for p in profiles]
        caps=[ask(p)[0] for p in profiles]
        self.assertEqual(min(fixed),max(fixed))
        self.assertGreater(caps[0],caps[1])
        self.assertGreater(caps[1],caps[2])
        self.assertAlmostEqual(fixed[0],min(caps))

    def test_finite_delayed_distance(self):
        p=parameters("raised_offset")
        target,_,brake,reason,_=ask(p,distance=1,k=0)
        self.assertEqual(reason,"DOCK")
        # Integrate independently under the previous positive command; check the docking buffer.
        v, x, dt=target,0.,0.0001
        for i in range(10000):
            a=p["drive_force_n"]/p["mass_kg"] if i<1000 else -brake
            nxt=max(0.,v+a*dt)
            x+=(v+nxt)*dt/2
            v=nxt
            if v==0: break
        self.assertAlmostEqual(x,0.88,places=5)
        self.assertEqual(v,0.)

    def test_current_and_approach_turn_infeasibility(self):
        for ahead in (0.0, 0.15):
            cmd=ask(parameters("raised_offset"),v=4,distance=30.,ahead=ahead,k=1.)
            self.assertEqual(cmd[0],0.)
            self.assertGreater(cmd[2],0.)
            self.assertEqual(cmd[3:4],("INFEASIBLE",))
            self.assertTrue(cmd[4])

    def test_steering_limits_direction_and_prior_acceleration(self):
        profiles=[parameters(name) for name in PROFILES]
        with subprocess.Popen([BINARY],text=True,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
            for k in (-2.,2.):
                fixed=[abs(govern_curvature(proc,"conservative",p,2,k,0)[0]) for p in profiles]
                adaptive=[abs(govern_curvature(proc,"adaptive",p,2,k,0)[0]) for p in profiles]
                self.assertAlmostEqual(min(fixed),max(fixed))
                self.assertAlmostEqual(fixed[0],min(adaptive))
                self.assertEqual(govern_curvature(proc,"nominal",profiles[-1],2,k,0)[0],k)
            p=profiles[-1]
            with_drive,_=govern_curvature(proc,"adaptive",p,2,2,0,previous_ax=2.5)
            coast,reason=govern_curvature(proc,"adaptive",p,2,2,0)
            self.assertLess(with_drive,coast)
            self.assertEqual(reason,"STEER_REQUEST_INFEASIBLE")
            self.assertGreater(abs(govern_curvature(proc,"adaptive",p,2,-2,0)[0]),coast)
            proc.stdin.close()

    def test_invalid_packet_recovery_preserves_process(self):
        valid="LWSTEER1 nominal 1 0.5 0 0 2 0.1 0 0 0.6 0.34 0.22 0.9"
        p=subprocess.run([BINARY],input="NaN\nLWROUTE1 surprise\n"+valid+"\n",text=True,capture_output=True,check=True)
        lines=p.stdout.splitlines()
        self.assertEqual(lines[-1],"0.5 NOMINAL")
        for line in lines[:-1]:
            fields=line.split()
            self.assertEqual(fields[3:5],["INVALID","1"])
            self.assertEqual(fields[0],"0")
            self.assertGreater(float(fields[2]),0.)


if __name__ == "__main__":
    unittest.main()

