"""Three-pallet freight alignment and rigid-deck registration on two swivelling bogies."""

import argparse
import functools
import json
import math

from sim.square_rail import ROOT, SURVEY, SITE, read, signature, require

CURVE = ROOT/"sim/square_rail_curve.json"
OUT = ROOT/"results/endurance-review/factory-square/rail-curve-survey.json"


def length(segment):
    if segment["kind"] == "line":
        return math.dist(segment["start_xy_m"],segment["end_xy_m"])
    return segment["radius_m"]*abs(segment["sweep_rad"])


def track_point(spec, station):
    """XY & tangent of the reference track. The two tangent ends extend for bogies."""
    segments=spec["segments"]
    s=station
    for i,seg in enumerate(segments):
        distance=length(seg)
        if s <= distance or i==len(segments)-1:
            if seg["kind"]=="line":
                x,y=seg["start_xy_m"]
                dx=seg["end_xy_m"][0]-x
                dy=seg["end_xy_m"][1]-y
                return (x+dx*s/distance,y+dy*s/distance,math.atan2(dy,dx))
            direction=math.copysign(1,seg["sweep_rad"])
            angle=seg["start_bearing_rad"]+direction*s/seg["radius_m"]
            cx,cy=seg["center_xy_m"]
            return (cx+seg["radius_m"]*math.cos(angle),cy+seg["radius_m"]*math.sin(angle),
                    angle+direction*math.pi/2)
        s-=distance


@functools.lru_cache(maxsize=1)
def parent():
    return read(SURVEY)


def pose(spec,s):
    """Deck midpoint and tangent-aligned bogies. All coordinates are absolute metres."""
    car=parent()["car"]
    span=car["bogie_center_offsets_x_m"][-1]-car["bogie_center_offsets_x_m"][0]
    high=span*.525
    low=span*.5
    center=track_point(spec,s)
    # If both bogies are on a tangent the lower bracket is already exact.
    # Otherwise find the symmetric path stations whose physical chord is 3 m.
    for k in range(34):
        u=low if k==0 else (low+high)*.5
        rear,front=(track_point(spec,s+direction*u) for direction in (-1,1))
        chord=math.dist(rear[:2],front[:2])
        if abs(chord-span)<1e-11:break
        if chord>span:high=u
        else:low=u
    yaw=math.atan2(front[1]-rear[1],front[0]-rear[0])
    return {"x_m":(front[0]+rear[0])*.5,"y_m":(front[1]+rear[1])*.5,
            "yaw_rad":yaw,"path_x_m":center[0],"path_y_m":center[1],
            "bogies":[{"x_m":p[0],"y_m":p[1],"yaw_rad":p[2],"s_m":s+direction*u}
                      for p,direction in [(rear,-1),(front,1)]]}


def plan(spec):
    rail=parent();control=spec["control"];car=rail["car"]
    segments=spec["segments"];stations=spec["stations"];end=stations[-1]["s_m"]
    assert spec["parent_rail_sha256_lf"]==signature(SURVEY)
    require([i["kind"] for i in segments]==["line","arc","line"],"Unsupported alignment")
    s0=length(segments[0]);s1=s0+length(segments[1])
    require(abs(s0-control["curve_entry_s_m"])<1e-9 and abs(s1-control["curve_exit_s_m"])<1e-9
            and abs(sum(map(length,segments))-end)<1e-9,"Stationing does not match surveyed geometry")
    for s in [s0,s1]:
        before,after=track_point(spec,s-1e-7),track_point(spec,s+1e-7)
        require(math.dist(before[:2],after[:2])<3e-7 and abs(before[2]-after[2])<1e-6,"Non-tangent join")
    for st in stations:
        p=pose(spec,st["s_m"])
        require(math.dist((p["x_m"],p["y_m"]),st["xy_m"])<1e-8,"Train does not register to berth")
    count=math.ceil(end/spec["mesh_check"]["station_step_m"])
    car_radius=math.hypot(car["length_m"],car["width_m"])*.5
    r=segments[1]["radius_m"];gauge=rail["track"]["gauge_m"]
    bogie_half=(car["bogie_center_offsets_x_m"][-1]-car["bogie_center_offsets_x_m"][0])*.5
    u_max=r*math.asin(bogie_half/r)
    # With monotone heading and curvature ≤1/R, endpoint tangents make at most
    # 2*u_max/R with the chord. The end-speed ratio is bounded by its secant.
    # Direction change of the chord is bounded by max tangent separation over
    # the fixed chord, weighted by the endpoint station speeds.
    cos_bound=math.cos(2*u_max/r)
    end_rate=2/(1+cos_bound)
    omega_bound=math.sin(2*u_max/r)/bogie_half*end_rate
    displacement_bound=(end_rate+omega_bound*car_radius)*end/count/2
    padding=spec["mesh_check"]["swept_padding_m"]
    require(padding>=displacement_bound,"Inter-sample sweep allowance too small")
    rows=[]
    inner_distance=float("inf");max_inset=max_swivel=max_chord_error=0
    bounds=read(SITE)["bounds_xy_m"]
    for i in range(count+1):
        s=end*i/count;p=pose(spec,s);theta=p["yaw_rad"]
        max_inset=max(max_inset,math.dist((p["x_m"],p["y_m"]),(p["path_x_m"],p["path_y_m"])))
        back,front=p["bogies"]
        max_chord_error=max(max_chord_error,abs(math.hypot(front["x_m"]-back["x_m"],front["y_m"]-back["y_m"])-2*bogie_half))
        max_swivel=max(max_swivel,*(abs(math.degrees(b["yaw_rad"]-theta)) for b in p["bogies"]))
        for sx in (-1,1):
            for sy in (-1,1):
                dx=sx*car["length_m"]/2;dy=sy*car["width_m"]/2
                x=p["x_m"]+dx*math.cos(theta)-dy*math.sin(theta)
                y=p["y_m"]+dx*math.sin(theta)+dy*math.cos(theta)
                inner_distance=min(inner_distance,x-bounds[0],bounds[1]-x,y-bounds[2],bounds[3]-y)
        rows.append([p["x_m"],p["y_m"],theta])
    require(max_chord_error<1e-8 and inner_distance>padding,"Deck leaves its accepted geometry")
    wheel_sag=r-math.sqrt(r*r-max(car["axle_offsets_x_m"])**2)
    tread=car["wheel_width_m"]
    tread_margin=rail["track"]["beam_width_m"]/2-car["wheel_offset_outboard_m"]-tread/2
    require(wheel_sag<tread_margin and u_max+max(car["axle_offsets_x_m"])<control["protection_margin_m"],
            "Wheel support or finite approach boundary")
    limit=math.floor(1000*min(control["curve_speed_mps"],math.sqrt(control["max_lateral_acceleration_mps2"]*r)))/1000
    report={"schema":"loadwise-square-rail-curve-survey/1","route_id":spec["id"],"source_sha256_lf":signature(CURVE),
            "parent_sha256_lf":signature(SURVEY),"site_sha256_lf":signature(SITE),"stroke_m":round(end,8),
            "radius_m":r,"inner_rail_radius_m":r-gauge/2,"outer_rail_radius_m":r+gauge/2,
            "curve_velocity_mps":limit,"lateral_acceleration_mps2":round(limit**2/r,6),
            "max_bogie_swivel_deg":round(max_swivel,5),"max_deck_center_inset_m":round(max_inset,5),
            "max_bogie_chord_error_m":round(max_chord_error,12),"tandem_axle_centerline_sag_m":round(wheel_sag,6),
            "min_remaining_tread_margin_m":round(tread_margin-wheel_sag,6),"sampled_poses":len(rows),
            "certified_interpolation_pad_m":padding,"computed_corner_displacement_bound_m":round(displacement_bound,6),
            "minimum_plan_boundary_clearance_after_pad_m":round(inner_distance-padding,6)}
    require(report["lateral_acceleration_mps2"]<=control["max_lateral_acceleration_mps2"],"Declared curve speed exceeds lateral bound")
    return rows,report


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    mode=cli.add_mutually_exclusive_group()
    for flag in ["--write","--check","--poses"]:mode.add_argument(flag,action="store_true")
    args=cli.parse_args()
    rows,report=plan(read(CURVE))
    if args.write:OUT.write_bytes((json.dumps(report,indent=2)+"\n").encode())
    if args.check:require(report==read(OUT),"Archived curve survey differs")
    print(json.dumps(rows if args.poses else report,indent=None if args.poses else 2))
