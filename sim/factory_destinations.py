"""Versioned receiving-station geometry on the recorded compact factory route."""
import hashlib
import json
import math
from pathlib import Path

SOURCE=Path(__file__).with_name("factory_destinations.json")


def station(station_id):
    spec=json.loads(SOURCE.read_bytes())
    item=spec["stations"][station_id]
    turn=spec["turn"]
    start=turn["entry_x_m"]
    radius=turn["radius_m"]
    angle=turn["angle_rad"]
    exit_leg=item["exit_leg_m"]
    x=start+radius*math.sin(angle)+exit_leg*math.cos(angle)
    y=radius*(1-math.cos(angle))+exit_leg*math.sin(angle)
    if max(abs(a-b) for a,b in zip([x,y],item["stop_line_midpoint_xy_m"]))>1e-9:
        raise ValueError("Stop station disagrees with the declared tangent")
    canonical=json.dumps({"vehicle_id":spec["vehicle_id"],"origin":spec["origin_m"],"turn":turn,
                          "station_id":station_id,"station":item},sort_keys=True,separators=(",",":"),allow_nan=False)
    return {**item,"route_id":station_id,"route_sha256":hashlib.sha256(canonical.encode("utf8")).hexdigest(),
            "end_s_m":start+radius*angle+exit_leg,"origin_m":spec["origin_m"],"turn":turn}
