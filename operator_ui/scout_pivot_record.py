"""Join each photographed rotary-arm Scout pose to its wheel reply and exact contact tick."""
import gzip
import hashlib
import json
import math
import xml.etree.ElementTree as ET
from pathlib import Path
from operator_ui.scout_grip_record import ROOT, require, read_lines
from runtime.check_scout_qnx import parse_command
from gazebo_bridge.check_scout_place import bounds

SOURCE = Path("results/scout-pivot-grip/native")


def load_pivot(source=SOURCE):
    folder = ROOT / source
    motion = folder / "motion"
    native = json.loads((folder / "native.json").read_bytes())
    receipt = json.loads((motion / "receipt.json").read_bytes())
    geometry = json.loads((motion / "geometry.json").read_bytes())
    world = (motion / "world.sdf").read_bytes()
    model_hash = hashlib.sha256(world).hexdigest()
    require(native["status"] == "completed" and receipt["run_id"] == native["run_id"]
            and model_hash == geometry["world_sha256"] == native["host_gate"]["world_sha256"],
            "Wrong rotary-arm model or native session")
    links = [v["name"] for v in geometry["links"]]
    sdf = ET.fromstring(world)
    robot = sdf.find("world/model[@name='balance_scout']")
    require(all(robot.find(f"joint[@name='{joint}_{side}']").get("type") == "revolute"
                for joint in ("shoulder", "elbow", "wrist_pitch") for side in ("l", "r")),
            "Expected two independently articulated rotary arms")
    require(all(robot.find(f"link[@name='pad_{side}']/collision[@name='ledge']") is None for side in ("l", "r")),
            "The rotary-arm trial requires opposed side faces")
    specimen = sdf.find("world/model[@name='specimen']")
    require(specimen.findtext("static","false") == "false" and not specimen.findall("joint")
            and all("specimen" not in (j.findtext(end) or "") for j in sdf.iter("joint") for end in ("parent","child")),
            "Specimen is mechanically attached")
    mass_g = 1000 * float(specimen.findtext("link/inertial/mass"))
    archive = {source.as_posix()+"/native.json": hashlib.sha256((folder/"native.json").read_bytes()).hexdigest()}
    for names, base in ((native["artifact_sha256"], folder), (receipt["recorded_sha256"], motion)):
        for name, wanted in names.items():
            file = base / name
            actual = hashlib.sha256(file.read_bytes()).hexdigest()
            require(wanted == actual, "Changed source file "+name)
            archive[file.relative_to(ROOT).as_posix()] = actual
    rows = read_lines(motion / "control.ndjson.gz")
    packets = read_lines(folder / "exchange.jsonl.gz")
    require(len(rows) == len(packets) == receipt["control_samples"], "Incomplete native wheel loop")
    for index, (row, packet) in enumerate(zip(rows, packets, strict=True), 1):
        cmd = parse_command(packet["reply"])
        require(index == row["tick"] == cmd["tick"] == packet["tick"] and
                cmd["wheel_torque_nm"] == row["wheel_torque_nm"], "Mismatched wheel decision")
    contacts = json.loads(gzip.decompress((motion/"contact-times.json.gz").read_bytes()))
    bits = {}
    dt = receipt["step_s"]
    for pair,times in contacts.items():
        if "specimen::" not in pair:
            continue
        bit = (1 if "::pad_l::face" in pair else 2 if "::pad_r::face" in pair else
               4 if "source_table::source::support" in pair else 0)
        require(bit, "Unexpected contact with loose part in this recorded case: "+pair)
        for t in times:
            tick=round(t/dt)
            require(abs(t-tick*dt)<1e-8,"Solver contact timestamp is off step")
            bits[tick] = bits.get(tick, 0) | bit
    hold_start, hold_end = receipt["hold_window_s"]
    events = dict(first_grip=min(k for k,v in bits.items() if v&3==3)*dt,
                  last_source=max(k for k,v in bits.items() if v&4 and k*dt<hold_start)*dt,
                  returned=min(k for k,v in bits.items() if v&4 and k*dt>hold_end)*dt,
                  last_pad=max(k for k,v in bits.items() if v&3)*dt)
    frames=[]
    shape = next(l for l in geometry["links"] if l["name"] == "specimen")["visuals"][0]
    table = next(l for l in geometry["links"] if l["name"] == "source")
    support = next(v for v in table["visuals"] if v["name"] == "support")
    joint_keys = ["shoulder","elbow","wrist_pitch"]
    if receipt["model"]=="scout-industrial-shoulder-v2":
        joint_keys.insert(1,"deck_pivot")
        for side in ("l","r"):
            hinge=robot.find(f"joint[@name='deck_pivot_{side}']")
            require(hinge.get("type")=="revolute" and hinge.findtext("parent")=="riser_"+side
                    and hinge.findtext("child")=="upper_"+side, "Unregistered above-deck joint")
    for seq,f in enumerate(read_lines(motion/"frames.ndjson.gz"), 1):
        seq_ok = f["links"] == links and f["seq"] == seq and f["session_id"] == receipt["run_id"]
        require(seq_ok and abs(f["time_s"]-seq/25)<1e-8,"Incorrect frame identity or cadence")
        poses=f["poses"]
        bottom=bounds(poses[links.index("specimen")],(shape["pose"][:3],shape["size"]))[2][0]
        top=bounds(poses[links.index("source")],(support["pose"][:3],support["size"]))[2][1]
        t=f["time_s"]
        sample=rows[round(t/.01)-1]
        require(math.isclose(bottom-top,sample["clearance_m"],abs_tol=1e-9) and
                f["telemetry"]["wheel_torque_nm"] == sample["wheel_torque_nm"],"Geometry and measured sample disagree")
        torque=sample["wheel_torque_nm"]
        rotary=[math.degrees(sample[name+"_"+side]) for side in ("l","r") for name in joint_keys]
        if "deck_pivot" in joint_keys:
            for side in ("l","r"):
                # Rotation of the child in its parent frame. Both frames share the +Y hinge axis.
                a=poses[links.index("riser_"+side)][3:]
                b=poses[links.index("upper_"+side)][3:]
                relative_y=a[3]*b[1]-a[1]*b[3]+a[0]*b[2]-a[2]*b[0]
                relative_w=sum(x*y for x,y in zip(a,b))
                angle=2*math.atan2(relative_y,relative_w)
                require(abs(math.remainder(angle-sample["deck_pivot_"+side],2*math.pi))<2e-5,
                        "Measured deck angles disagree with adjacent link poses")
        frames.append([t,seq,poses,(bottom-top)*1000,sample["pitch_deg"],bits.get(round(t/dt),0),torque,torque,rotary])
    require(len(frames)==receipt["pose_count"] and all(receipt["gate"].values()),"Incomplete pickup or physical gates")
    return dict(kind="pivot",source=source.as_posix(),run_id=receipt["run_id"],mass_g=mass_g,
                step_s=dt,geometry=geometry,links=links,frames=frames,events=events,
                summary=receipt,source_sha256=archive,
                native=dict(guest=native["guest_identity"],binary_sha256=native["downloaded_guest_elf_sha256"],
                            commands=len(packets),control_period_s=.01))
