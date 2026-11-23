"""Summarize the two relative encoders independently of the measured world-frame axle motion."""
import math


def multiply(a, b):
    x, y, z, w = a
    i, j, k, s = b
    return (w*i+x*s+y*k-z*j, w*j-x*k+y*s+z*i, w*k+x*j-y*i+z*s, w*s-x*i-y*j-z*k)


def inverse_unit(q):
    return (-q[0], -q[1], -q[2], q[3])


def wheel_rotation(body, wheel):
    return multiply(inverse_unit(body[3:]), wheel[3:])


def signed_rotation(start, end):
    dq = multiply(inverse_unit(start), end)
    return math.remainder(2*math.atan2(dq[1], dq[3]), 2*math.pi)


def motion_phases(rows, frames, order):
    """Sum measured rotation over adjacent physical samples belonging to the same phase."""
    phases = {}
    bi = order.index("body")
    for phase in dict.fromkeys(r["phase"] for r in rows):
        indices = [i for i,row in enumerate(rows) if row["phase"]==phase]
        points = [rows[i] for i in indices]
        xs = [p["axle_x_m"] for p in points]
        speeds = [p["axle_vx_mps"] for p in points]
        source_gap = [p["obj_low_m"]-p["source_top_m"] for p in points]
        summary = dict(begin_s=points[0]["time_s"],end_s=points[-1]["time_s"],
                       axle_displacement_mm=1000*(xs[-1]-xs[0]),peak_forward_mps=max(0.,max(speeds)),
                       peak_reverse_mps=min(0.,min(speeds)),target_vx_range_mps=[min(p["target_vx_mps"] for p in points),max(p["target_vx_mps"] for p in points)],
                       pitch_range_deg=[min(p["pitch_deg"] for p in points),max(p["pitch_deg"] for p in points)],
                       peak_source_gap_m=max(source_gap),wheels={})
        for side in ("left","right"):
            wi = order.index(side)
            encoder = [p[side+"_omega_radps"] for p in points]
            torque = [p[side+"_torque_nm"] for p in points]
            prev = None
            forward = reverse = trapezoid = 0.
            for j,i in enumerate(indices):
                poses=frames[i]["poses"]
                current = wheel_rotation(poses[bi],poses[wi])
                if prev is not None:
                    da = signed_rotation(prev,current)
                    forward += max(0.,da)
                    reverse += max(0.,-da)
                    dt=points[j]["time_s"]-points[j-1]["time_s"]
                    trapezoid += .5*dt*(encoder[j]+encoder[j-1])
                prev=current
            summary["wheels"][side] = dict(forward_rad=forward,reverse_rad=reverse,
                net_rad=forward-reverse,encoder_integral_rad=trapezoid,
                rate_range_radps=[min(encoder),max(encoder)],torque_range_nm=[min(torque),max(torque)])
        phases[phase]=summary
    return phases
