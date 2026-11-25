import unittest

from gazebo_bridge.transfer_authority import TransferAuthority


class Clock:
    def __init__(self):
        self.value=1_000_000_000

    def __call__(self):
        return self.value


class TransferLeaseTests(unittest.TestCase):
    def test_delayed_reordered_or_foreign_packets_cannot_renew_motion(self):
        clock=Clock()
        authority=TransferAuthority(None,"owned","host",wheel_limit_nm=24,clock=clock)
        authority.samples.update({1:clock(),2:clock()+1})
        cmd=dict(run_id="owned",tick=1,phase="carry",reason="clear",lease_ms=60,
                 wheel_torque_nm=-4.,lift_fraction=1.,grip_fraction=.8,
                 axle_goal_m=-.1,axle_reference_velocity_mps=-.2)
        authority.accept(cmd)
        clock.value+=45_000_000
        authority.accept(cmd)
        authority.accept(dict(cmd,run_id="previous",tick=2))
        authority.accept(dict(cmd,wheel_torque_nm=float("nan"),tick=2))
        self.assertEqual(authority.motor(2,24),-4.)
        clock.value+=15_000_000
        authority.accept(dict(cmd,tick=2))
        self.assertTrue(authority.latched)
        self.assertEqual(authority.motor(2,24),-6.)
        self.assertEqual(authority.motor(-20,24),24.)
        self.assertEqual(authority.arm_targets,(1.,.8))
        self.assertEqual(authority.rejected,dict(old_tick=1,unbound_sample=1,invalid_command=1,rearm_required=1))

    def test_late_first_command_and_out_of_range_actuation_are_rejected(self):
        clock=Clock()
        authority=TransferAuthority(None,"current","qnx",wheel_limit_nm=24,clock=clock)
        authority.samples.update({1:clock()-60_000_001,2:clock()})
        command=dict(tick=1,run_id="current",lease_ms=60)
        authority.accept(command)
        authority.accept(dict(command,tick=2,wheel_torque_nm=24.01,lift_fraction=0.,grip_fraction=0.,
                              axle_goal_m=0.,axle_reference_velocity_mps=0.))
        self.assertIsNone(authority.current)
        self.assertEqual(authority.rejected,dict(stale_sample=1,actuator_limit=1))
