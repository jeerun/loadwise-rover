"""Check the 5 g reference and empty pickup interface using the original Gazebo wrench packets."""
import argparse
import base64
from collections import defaultdict
import gzip
import hashlib
import json
import math
from pathlib import Path
import statistics
import struct
import sys
from xml.etree import ElementTree as ET

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from gazebo_bridge.crossing_contacts import fields, entity, stamp
from gazebo_bridge.scout_scale_calibration import PLAN, calibration_world
from scripts.evidence_compare import check_record
from scripts.provenance import source_sha256

BASE=PLAN.parent
SOURCE="source_table::source::support"
SPECIMEN="specimen::specimen::loose"
WITNESS={"balance_scout::left::tire","ground::floor::ground"}


def fz(wrench):
    vector=dict(fields(wrench)).get(2,b"")
    return struct.unpack("<d",dict(fields(vector)).get(4,bytes(8)))[0]


def messages(raw):
    for tag,value in fields(raw):
        if tag!=2:
            continue
        entry=list(fields(value))
        top=dict(entry)
        if not any(key==4 for key,_ in entry):
            continue
        t=stamp(top[1])
        names=[entity(top[i])["name"] for i in (2,3)]
        wrench=[dict(fields(v)) for key,v in entry if key==7]
        if not wrench:
            yield t,names,None
            continue
        totals=[sum(fz(w[i]) for w in wrench) for i in (6,7)]
        yield t,names,totals


def inspect(folder):
    spec=json.loads(PLAN.read_bytes())
    receipt=json.loads((folder/"receipt.json").read_bytes())
    probe=json.loads((folder/"scale.json").read_bytes())
    empty=receipt["case"]=="tare"
    for name,value in receipt["artifact_sha256"].items():
        assert hashlib.sha256((folder/name).read_bytes()).hexdigest()==value,name
    for name,value in receipt["source_sha256_lf"].items():
        assert source_sha256(ROOT/name)==value,name
    assert source_sha256(PLAN)==receipt["plan_sha256"]
    raw=(folder/"world.sdf").read_bytes()
    assert raw==calibration_world(receipt["step_s"],empty)
    world=ET.fromstring(raw).find("world")
    g=-float(world.findtext("gravity").split()[2])
    source=world.find("model[@name='source_table']/link[@name='source']")
    assert source.findtext("sensor/contact/collision")=="support"
    assert world.findtext("model[@name='balance_scout']/link[@name='left']/sensor/contact/collision")=="tire"
    item=world.find("model[@name='specimen']")
    assert (item is None) == empty
    if not empty:
        assert float(item.findtext("link/inertial/mass"))==spec["expected_g"]*.001
        assert not item.findall("joint") and item.findtext("static","false")=="false"
    pts=json.loads(gzip.decompress((folder/"poses.json.gz").read_bytes()))
    assert len(pts)==receipt["control_samples"]==110 and abs(pts[-1]["time_s"]-spec["horizon_s"])<1e-9
    assert all(p["source"]==pts[0]["source"] and (p["item"] is None)==empty for p in pts)
    window=spec["window_s"]
    data=json.loads(gzip.decompress((folder/"contact-packets.json.gz").read_bytes()))
    assert len(data)==receipt["contact_packets"]
    wheel=set(); reactions=defaultdict(list); other=0; residual=0.
    for encoded in data:
        for t,names,w in messages(base64.b64decode(encoded,validate=True)):
            if not window[0]<=t<=window[1]:
                continue
            pair=set(names)
            if pair==WITNESS and w and abs(w[0])>1e-9:
                wheel.add(t)
            if SOURCE in pair or SPECIMEN in pair:
                if pair!={SOURCE,SPECIMEN}:
                    other+=1
                    continue
                assert w is not None and all(math.isfinite(v) for v in w)
                residual=max(residual,abs(sum(w)))
                reactions[t].append(abs(w[names.index(SOURCE)]))
    wheel_ok=len(wheel)>=spec["minimum_wheel_floor_samples"] and max(wheel)-min(wheel)>=spec["minimum_witness_span_s"]
    result=dict(case=receipt["case"],step_s=receipt["step_s"],control_samples=len(pts),contact_packets=len(data),
                positive_wheel_ground_ticks=len(wheel),positive_wheel_ground_span_s=max(wheel)-min(wheel) if wheel else None,
                specimen_present=not empty,unique_support_specimen_ticks=len(reactions),other_support_or_specimen_contact_records=other,
                peak_equal_opposite_residual_n=residual if reactions else None,actual_estimator_status=probe["scale_status"],
                actual_estimator_mass_g=probe["scale_mass_g"],interface_force_median_n=None,force_derived_mass_g=None,
                absolute_error_g=None,mass_interdecile_span_g=None)
    if empty:
        result["passed"]=bool(wheel_ok and not reactions and not other and probe["scale_mass_g"] is None and not probe["reaction_n_by_sim_s"])
        return result
    # Two contact sensors may emit the same solver pair in opposite orders. Compare
    # magnitudes within a physics tick. Count each tick only once.
    assert all(max(values)-min(values)<1e-8 for values in reactions.values())
    measured={t:statistics.median(fs) for t,fs in reactions.items()}
    for t,value in probe["reaction_n_by_sim_s"]:
        assert t in measured and abs(measured[t]-value)<1e-8
    median=statistics.median(measured.values())
    estimated=median*1000/g
    quantiles=statistics.quantiles(measured.values(),n=10,method="inclusive")
    spread=(quantiles[-1]-quantiles[0])*1000/g
    error=abs(estimated-spec["expected_g"])
    result.update(interface_force_median_n=median,force_derived_mass_g=estimated,absolute_error_g=error,
                  mass_interdecile_span_g=spread,
                  passed=bool(wheel_ok and residual<1e-6 and not other and len(measured)>=spec["minimum_force_timestamps"] and
                              max(measured)-min(measured)>=spec["minimum_witness_span_s"] and error<=spec["allowed_abs_error_g"] and
                              spread<=spec["allowed_decile_span_g"] and probe["scale_status"]=="weighed" and
                              abs(probe["scale_mass_g"]-estimated)<spec["allowed_abs_error_g"]))
    return result


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write",action="store_true")
    args=parser.parse_args()
    runs={key:inspect(BASE/key) for key in ("tare-2ms","tare-1ms","reference-2ms","reference-1ms")}
    out={"schema":"loadwise-scale-calibration-audit/1","plan_sha256":source_sha256(PLAN),"runs":runs}
    file=BASE/"audit.json"
    if args.write:
        file.write_bytes((json.dumps(out,indent=2)+"\n").encode())
    else:
        check_record(json.loads(file.read_bytes()),out)
    print({n:(r["force_derived_mass_g"],r["passed"]) for n,r in runs.items()})

