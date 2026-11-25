"""Run two loaded factory carriers through a passing bay with a native traffic arbiter."""
import argparse
import copy
import csv
import gzip
import hashlib
import json
import math
import os
from pathlib import Path
import secrets
import xml.etree.ElementTree as ET

os.environ.setdefault("GZ_IP", "127.0.0.1")
os.environ.setdefault("GZ_PARTITION", "loadwise-traffic-" + secrets.token_hex(6))
from gz import sim8 as gz

from gazebo_bridge.endurance_plant import EnduranceRover
from gazebo_bridge.pose_capture import LINK_ORDER
from sim.endurance import MODEL_ID, SPEC, model_sha256, parts
from sim.gazebo_world import world_sdf

START = 5.2
BAY = 1.15
PROFILE = "low_centered"
DT = .001
CONTROL = .020
ROOT = Path(__file__).resolve().parents[1]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_json(path, value):
    path.write_text(json.dumps(value, allow_nan=False, indent=2) + "\n", encoding="utf8", newline="\n")


def footprint():
    # Chassis components are axis-aligned in this profile except the X-braces.
    # Use the enclosing circle of the tire cross-section at every steer angle.
    items = parts(PROFILE)
    x_bounds = [p["center_m"][0] + s*p["dimensions_m"][0]/2 for p in items
                if p["name"] in ("crash_nose", "rear_crush") for s in (-1, 1)]
    tire_arm = math.hypot(SPEC["wheel_radius_m"], SPEC["wheel_width_m"]/2)
    return min(x_bounds), max(x_bounds), SPEC["contact_half_width_m"] + tire_arm


REAR, NOSE, HALF_WIDTH = footprint()


def polygon(x, y, yaw, back=REAR, nose=NOSE, half_width=HALF_WIDTH):
    c, s = math.cos(yaw), math.sin(yaw)
    return [(x+c*u-s*v, y+s*u+c*v) for u,v in
            ((back,-half_width),(nose,-half_width),(nose,half_width),(back,half_width))]


def edge_distance(p, a, b):
    dx, dy = b[0]-a[0], b[1]-a[1]
    t = max(0., min(1., ((p[0]-a[0])*dx + (p[1]-a[1])*dy)/(dx*dx+dy*dy)))
    return math.hypot(p[0]-a[0]-t*dx, p[1]-a[1]-t*dy)


def clearance(a, b):
    # SAT handles intersection and contained rectangles. Otherwise the shortest
    # 2D distance is from a vertex of either convex polygon to an opposite edge.
    separate = False
    for shape in (a,b):
        for p,q in zip(shape,shape[1:]+shape[:1]):
            nx, ny = p[1]-q[1], q[0]-p[0]
            pa, pb = ([x*nx+y*ny for x,y in v] for v in (a,b))
            if max(pa)<min(pb) or max(pb)<min(pa):
                separate = True
                break
        if separate:
            break
    if not separate:
        return 0.
    return min(edge_distance(p,c,d) for a1,b1 in ((a,b),(b,a)) for p in a1
               for c,d in zip(b1,b1[1:]+b1[:1]))


def path_y(x, lane):
    if lane == "main":
        return 0.
    u = max(0., min(1., (3.80-abs(x))/3.20))
    return -BAY * u**3 * (10.-15.*u+6.*u*u)


def prediction():
    # Synchronous encounter for the symmetrical opposed starts. Compute full
    # oriented footprints at the two desired lane centers and along both tapers.
    best = math.inf
    for i in range(-380,381):
        a_x = i/100.
        b_x = -a_x
        dy = (path_y(b_x+.005,"bay")-path_y(b_x-.005,"bay"))/.01
        best = min(best,clearance(polygon(a_x,0.,0.),polygon(b_x,path_y(b_x,"bay"),math.atan(dy)+math.pi)))
    return best


def boundaries(blocked):
    # (x, y, full length, full width), world metres. North/south barriers
    # physically delimit both single-lane entries and the recessed passing bay.
    b = [("north",0.,.79,13.,.12),("south_bay",0.,-1.98,7.8,.12)]
    for sign in (-1.,1.):
        tail = "east" if sign>0 else "west"
        b.extend([("south_"+tail,sign*5.2,-.79,2.6,.12),
                  ("shoulder_"+tail,sign*3.97,-1.38,.12,1.18)])
    if blocked:
        b.append(("blocked_load",0.,-BAY,.70,.62))
    return b


def sdf(blocked,dt):
    root = ET.fromstring(world_sdf(PROFILE,dt,model_id=MODEL_ID))
    scene = root.find("world")
    template = scene.find("model[@name='rover']")
    scene.remove(template)
    for label,sign in (("a",1),("b",-1)):
        vehicle = copy.deepcopy(template)
        vehicle.set("name","carrier_"+label)
        vehicle.find("pose").text = f"{-sign*START} 0 0 0 0 {0 if sign==1 else math.pi}"
        scene.append(vehicle)
    for name,x,y,l,w in boundaries(blocked):
        model = ET.SubElement(scene,"model",name=name)
        ET.SubElement(model,"static").text = "true"
        ET.SubElement(model,"pose").text = f"{x} {y} 0.25 0 0 0"
        link = ET.SubElement(model,"link",name="barrier")
        for role in ("collision","visual"):
            shape = ET.SubElement(link,role,name="body")
            ET.SubElement(ET.SubElement(ET.SubElement(shape,"geometry"),"box"),"size").text=f"{l} {w} 0.5"
    return ET.tostring(root,encoding="unicode")


class Carrier(EnduranceRover):
    def __init__(self,ecm,name):
        world = gz.World(gz.world_entity(ecm))
        model = gz.Model(world.model_by_name(ecm,name))
        self.links = [gz.Link(model.link_by_name(ecm,n)) for n in LINK_ORDER]
        self.base = self.links[0]
        self.base.enable_velocity_checks(ecm)
        self.wheels = []
        for i,tag in enumerate(("fl","fr","rl","rr")):
            steer = gz.Joint(model.joint_by_name(ecm,"steer_"+tag))
            spin = gz.Joint(model.joint_by_name(ecm,"spin_"+tag))
            steer.enable_position_check(ecm)
            steer.enable_velocity_check(ecm)
            wheel = self.links[2+2*i]
            wheel.enable_velocity_checks(ecm)
            self.wheels.append((tag,steer,spin,wheel))

    def sample(self,ecm):
        pose = self.base.world_pose(ecm)
        velocity = self.base.world_linear_velocity(ecm)
        q = pose.rot()
        return dict(x_m=pose.pos().x(),y_m=pose.pos().y(),yaw_rad=q.yaw(),
                    speed_mps=q.rotate_vector_reverse(velocity).x(),roll_rad=q.roll(),pitch_rad=q.pitch())

    def pose_array(self,ecm):
        result = []
        for link in self.links:
            pose = link.world_pose(ecm)
            p,q = pose.pos(),pose.rot()
            result.append([round(v,9) for v in (p.x(),p.y(),p.z(),q.x(),q.y(),q.z(),q.w())])
        return result


def drive(sample,direction,lane,cap):
    x,y,yaw,v = (sample[k] for k in ("x_m","y_m","yaw_rad","speed_mps"))
    look_x = x+direction*.78
    dx, dy = look_x-x, path_y(look_x,lane)-y
    lateral = -math.sin(yaw)*dx + math.cos(yaw)*dy
    curvature = min(1.35,max(-1.35,2*lateral/(dx*dx+dy*dy)))
    target = max(0., min(cap,1.55*(START-direction*x)))
    force = max(-SPEC["brake_force_n"],min(SPEC["drive_force_n"],(target-v)*250.))
    return curvature,force,target


def run(args):
    from runtime.factory_traffic import TRAFFIC_BUILD, TrafficArbiter
    out = args.out.resolve()
    if out.exists() and any(out.iterdir()):
        raise ValueError("Choose an unused run directory to preserve previous trials")
    out.mkdir(exist_ok=True,parents=True)
    binary = args.host_binary.resolve() if args.host_binary else None
    blocked,mode,dt = args.blocked,args.mode,args.dt
    source = out/"world.sdf"
    source.write_text(sdf(blocked,dt),encoding="utf8",newline="\n")
    fixture = gz.TestFixture(str(source))
    prediction_gap = prediction()
    obs = []
    frames = []
    carriers = []
    force = [(0.,0.)]*2
    error = None
    done = False
    arrivals = [None,None]
    corridor = [polygon(x,y,0.,-length/2,length/2,width/2) for _,x,y,length,width in boundaries(blocked)]
    with TrafficArbiter(owner_config=args.owner_config,deployment=args.deployment,proof=args.proof,
                       output=out,mode=mode,priority=args.priority,host_binary=binary,
                       traffic_build=args.traffic_build or TRAFFIC_BUILD) as arbiter:
        def update(info,ecm):
            nonlocal force,error,done
            if error is not None or done:
                return
            try:
                if not carriers:
                    carriers.extend(Carrier(ecm,"carrier_"+label) for label in ("a","b"))
                step=info.iterations-1
                if step>=round(.5/dt) and (step-round(.5/dt))%round(CONTROL/dt)==0:
                    seq=len(obs)+1
                    t=round((seq-1)*CONTROL,6)
                    states=[car.sample(ecm) for car in carriers]
                    bay_occupied = bool(gz.World(gz.world_entity(ecm)).model_by_name(ecm,"blocked_load"))
                    request=dict(seq=seq,mode=mode,priority=args.priority,a_dir=1,b_dir=-1,
                                 a_x_m=states[0]["x_m"],b_x_m=states[1]["x_m"],
                                 a_speed_mps=abs(states[0]["speed_mps"]),b_speed_mps=abs(states[1]["speed_mps"]),
                                 bay_available=not bay_occupied,predicted_clearance_m=prediction_gap,
                                 body_half_width_m=HALF_WIDTH,bay_offset_m=BAY)
                    decision=arbiter.resolve(request)
                    if decision["seq"]!=seq:
                        raise ValueError("Control reply joined to wrong measurement")
                    shapes=[polygon(s["x_m"],s["y_m"],s["yaw_rad"]) for s in states]
                    row=dict(time_s=t,seq=seq,reason=decision["reason"],clearance_m=clearance(*shapes),
                             static_clearance_m=min(clearance(s,w) for s in shapes for w in corridor))
                    for i,(label,direction,st) in enumerate(zip(("a","b"),(1,-1),states)):
                        lane=decision[label+"_lane"]
                        cap=decision[label+"_cap_mps"]
                        cur,f,trg=drive(st,direction,lane,cap)
                        force[i]=(cur,f)
                        row.update({label+"_"+key:val for key,val in st.items()})
                        row.update({label+"_state":lane+("-yield" if decision[label+"_hold"] else "-through"),
                                    label+"_cap_mps":cap,label+"_target_mps":trg,label+"_force_n":f,
                                    label+"_curvature_1pm":cur})
                        if arrivals[i] is None and abs(st["x_m"]-direction*START)<.085 and abs(st["speed_mps"])<.055:
                            arrivals[i]=t
                    frames.append(dict(time_s=t,seq=seq,poses_a=carriers[0].pose_array(ecm),poses_b=carriers[1].pose_array(ecm)))
                    obs.append(row)
                    done=all(v is not None for v in arrivals) or (blocked and t>=7.)
                for car,(cur,f) in zip(carriers,force):
                    car.apply(ecm,cur,f)
            except Exception as exc:
                error=exc
        fixture.on_pre_update(update)
        fixture.finalize()
        server=fixture.server()
        for _ in range(26):
            if not server.run(True,round(1./dt),False):
                raise RuntimeError("Physical server stopped")
            if done or error:
                break
        if error:
            raise error
        identity=arbiter.run_id
    with (out/"trace.csv").open("w",encoding="utf8",newline="") as f:
        w=csv.DictWriter(f,fieldnames=obs[0])
        w.writeheader()
        w.writerows(obs)
    with gzip.open(out/"poses.json.gz","wt",encoding="utf8",compresslevel=5) as f:
        json.dump(dict(schema="loadwise-passing-poses/1",run_id=identity,model_id=MODEL_ID,
                       model_sha256=model_sha256(),profile=PROFILE,link_order=LINK_ORDER,
                       pose_components=["x","y","z","qx","qy","qz","qw"],frames=frames),
                  f,allow_nan=False,separators=(",",":"))
    encounter=[r for r in obs if abs(r["a_x_m"]-r["b_x_m"])<=2.5]
    minimums={label:min((abs(r[label+"_speed_mps"]) for r in encounter),default=None) for label in ("a","b")}
    standstill={label:sum(abs(r[label+"_speed_mps"])<.06 for r in encounter)*CONTROL for label in ("a","b")}
    min_gap=min(r["clearance_m"] for r in obs)
    min_static=min(r["static_clearance_m"] for r in obs)
    passed=bool(min_gap>=.05 and min_static>=.03)
    if blocked:
        passed &= all(abs(obs[-1][lab+"_speed_mps"])<.06 and d*obs[-1][lab+"_x_m"]<-3.60
                      for lab,d in zip(("a","b"),(1,-1))) and not encounter
    elif mode=="rolling":
        passed &= all(v is not None for v in arrivals) and all(v is not None and v>.45 for v in minimums.values())
    else:
        passed &= all(v is not None for v in arrivals) and max(standstill.values())>=.10
    result=dict(schema="loadwise-passing-trial/1",run_id=identity,mode=mode,priority=args.priority,
                blocked_bay=blocked,model_id=MODEL_ID,model_sha256=model_sha256(),profile=PROFILE,
                plant="Gazebo Harmonic Sim8/DART",control="QNX 8.0" if args.owner_config else "HOST REFERENCE",
                step_s=dt,sample_period_s=CONTROL,total_samples=len(obs),status="PASS" if passed else "FAIL",
                dock_times_s=arrivals,makespan_s=max(arrivals) if all(v is not None for v in arrivals) else None,
                min_clearance_m=min_gap,min_static_clearance_m=min_static,predicted_pass_clearance_m=prediction_gap,
                encounter_min_mps=minimums,encounter_stopped_s=standstill,
                route_lengths_m={label:sum(math.hypot(y[label+"_x_m"]-x[label+"_x_m"],y[label+"_y_m"]-x[label+"_y_m"])
                                         for x,y in zip(obs,obs[1:])) for label in ("a","b")},
                files={p:sha(out/p) for p in ("trace.csv","poses.json.gz","world.sdf")})
    write_json(out/"trial.json",result)
    print(json.dumps(result),flush=True)
    return 0 if passed else 1


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--mode",choices=("rolling","hold"),required=True)
    parser.add_argument("--priority",choices=("a","b"),default="a")
    parser.add_argument("--blocked",action="store_true")
    parser.add_argument("--dt",type=float,choices=(.001,.0005),default=DT)
    parser.add_argument("--owner-config",type=Path)
    parser.add_argument("--deployment",type=Path)
    parser.add_argument("--traffic-build",type=Path,help="Traffic executable deployment receipt for this verified guest")
    parser.add_argument("--proof",type=Path)
    parser.add_argument("--host-binary",type=Path)
    raise SystemExit(run(parser.parse_args()))
