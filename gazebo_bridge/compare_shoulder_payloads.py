"""Rebuild the fixed-envelope shoulder payload comparison from physical and native records."""
import argparse
from pathlib import Path
import xml.etree.ElementTree as ET

from runtime.build_scout_shoulder import plant_sha256
from runtime.scout_pivot_qnx import read, require, store
from runtime.scout_shoulder_qnx import physical, verify
from runtime.target_proof import sha
from scripts.evidence_compare import check_record

BASE=Path(__file__).resolve().parents[1]/"results/scout-shoulder-v2"

def compare():
    plan=read(BASE/"plan.json")
    trials=[]
    plants=set()
    invariant=None
    registered=plan["payload_grid_kg"]
    for kg in registered:
        base=BASE if kg==1 else BASE/"ballast"/f"{int(kg)}kg"
        path=base/"host-1ms"
        measured,plant=physical(path)
        require(kg==plant.masses["specimen"] and measured["step_s"]==.001,"Different trial mass or integration step")
        world=(path/"world.sdf").read_bytes()
        tree=ET.fromstring(world)
        root=tree.find("world/model[@name='specimen']/link")
        root.remove(root.find("inertial"))
        matched=ET.tostring(tree)
        if invariant is None:invariant=matched
        require(matched==invariant,"The physical environment changed outside specimen mass/inertia")
        signature=plant_sha256(world)
        require(signature not in plants,"Different loads share a physical signature")
        plants.add(signature)
        bad=[k for k,v in measured["gate"].items() if not v]
        row={k:measured[k] for k in ("run_id","minimum_hold_clearance_m","peak_pitch_deg","pivot_hold_excursion_rad",
                                      "minimum_hub_edge_above_lid_m","hold_contact_fraction","returned_contact_fraction")}
        row.update(kg=kg,passed=not bad,failed_gates=bad,source=path.relative_to(BASE).as_posix(),
                   receipt_sha256=sha(path/"receipt.json"),registered_plant_sha256=signature)
        trials.append(row)
    passed=[r["kg"] for r in trials if r["passed"]]
    require(bool(passed),"No completed physical pickup to compare")
    highest=max(passed)
    for row in trials:
        if row["kg"] not in (registered[0],highest):continue
        base=BASE/Path(row["source"]).parent
        fine,_=physical(base/"host-fine")
        native=verify(base/"native")
        require(fine["step_s"]==.0005 and native["payload_kg"]==row["kg"] and
                fine["mass_g"]==row["kg"]*1000 and all(native["gate"].values()) and all(fine["gate"].values()),
                "Qualified run did not reproduce at its registered payload")
        differences={key:abs(row[name]-fine[name]) for key,name in
                     (("clearance_m","minimum_hold_clearance_m"),("peak_pitch_deg","peak_pitch_deg"))}
        require(all(v<=plan["timestep_tolerances"][k] for k,v in differences.items()),"Fine-step tolerance exceeded")
        proof=read(base/"native/native.json")
        require(proof["identity_args"][-1]==row["registered_plant_sha256"] and
                proof["identity_fixtures"]["other_payload"]==dict(exit=6,output_bytes=0),"Incorrect native payload dispatch")
        row["fine"]=dict(run_id=fine["run_id"],absolute_differences=differences,receipt_sha256=sha(base/"host-fine/receipt.json"))
        row["native"]=dict(run_id=native["run_id"],commands=native["commands"],applied_pairs=native["joined_to_both_wheels"],
                           portable_replies_matched=native["host_cpp_equal"],guest=proof["guest_identity"]["release"],
                           deployed_binary_sha256=proof["downloaded_guest_elf_sha256"],receipt_sha256=sha(base/"native/native.json"))
    return dict(schema="loadwise-shoulder-payload-study/1",model="scout-industrial-shoulder-v2",plan_sha256=sha(BASE/"plan.json"),
                maximum_tested_full_cycle_kg=highest,trials=trials)

if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--write",action="store_true")
    args=ap.parse_args()
    doc=compare()
    if args.write:store(BASE/"payloads.json",doc)
    else:check_record(read(BASE/"payloads.json"),doc)
    print("Highest passing mass in the registered full-cycle tests:",doc["maximum_tested_full_cycle_kg"],"kg")
