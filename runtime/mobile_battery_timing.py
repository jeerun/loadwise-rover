"""Summarize host-monotonic timing of both QNX decisions in the mobile battery trial."""
import argparse
import json
import math
from pathlib import Path

from runtime.check_mobile_battery_qnx import DEFAULT, check, lines, read, sha, write


def distribution(values):
    times=sorted(values)
    check(times and all(math.isfinite(t) and t>=0 for t in times),"Invalid host elapsed duration")
    def rank(percent):
        return round(times[(percent*len(times)+99)//100-1],6)
    return dict(n=len(times),p50=rank(50),p95=rank(95),p99=rank(99),max=round(times[-1],6))


def measure(folder,audited):
    session=read(folder/"mobile-native.json")
    check(session["mode"]=="QNX" and session["status"]=="complete" and session["run_id"]==audited["run_id"] and
          sha(folder/"mobile-native.json")==audited["mobile_native_sha256"],"Wrong or unaudited mobile session")
    files=("mobile-control.jsonl.gz","station-control/wire.jsonl.gz","drive-control/interactions.jsonl.gz")
    check(all(sha(folder/name)==session["registered_files"][name] for name in files),"Changed monotonic timing evidence")
    combined,station,drive=(lines(folder/name) for name in files)
    check(len(combined)==len(station)==len(drive)==session["samples"]==audited["physical_samples"],"Missing timing samples")
    both=[];station_ms=[];drive_ms=[]
    missed=masked=0;lease=session["host_lease_ms"]
    for seq,(pair,s,r) in enumerate(zip(combined,station,drive,strict=True),1):
        check(seq==pair["seq"]==s["seq"]==r["index"]+1 and pair["decision"]["run_id"]==session["run_id"] and
              s["request"].split()[1]==session["run_id"] and pair["route_request"]==r["request"] and
              pair["route_reply"]==r["reply"],"Different station and road samples")
        elapsed=pair["host_elapsed_ms"]; one=s["host_roundtrip_ns"]/1e6; two=r["host_roundtrip_ms"]
        # NativeRoute stores the second elapsed value rounded to the nearest 0.00001 ms.
        check(elapsed+.0000051>=one+two,"Serial subintervals exceed the host envelope")
        both.append(elapsed);station_ms.append(one);drive_ms.append(two)
        expired=elapsed+pair["observation"]["age_ms"]>lease
        applied=pair["decision"]["reason"]=="HOST_LEASE_EXPIRED" and pair["decision"]["drive_reason"]=="HOST_LEASE_EXPIRED"
        check(expired==applied,"Host lease decision differs from the measured sample age")
        missed+=expired
        masked+=s["applied"]["reason"]=="HOST_LEASE_EXPIRED"
    check(missed==audited["host_expired_samples"],"Timing and audited physics disagree on fallback")
    return dict(run_id=session["run_id"],world_sha256=session["world_sha256"],outcome=audited["outcome"],
                combined_host_ms=distribution(both),station_roundtrip_host_ms=distribution(station_ms),
                road_roundtrip_host_ms=distribution(drive_ms),host_lease_ms=lease,
                combined_expiries=missed,station_expired_permits=masked,
                source_sha256={name:session["registered_files"][name] for name in files})


def report(folder):
    audit=read(folder/"native-audit.json")
    return dict(schema="loadwise-mobile-battery-timing/1",audit_sha256=sha(folder/"native-audit.json"),
        quantiles="Nearest rank on all 3,300 paired physical control samples per named run, milliseconds.",
        host_clock="Windows host time.monotonic_ns; synchronous SSH to the QNX 8.0.0 VirtualBox guest.",
        combined_interval="Before the station decision call to after parsing the road governor reply, including interlock routing.",
        station_interval="Before writing LWBAT1 observation to the SSH process to receipt of its response line; includes guest IPC and return transport.",
        road_interval="Before writing LWROUTE1 to the second SSH process to return of its decoded response line; source rounded to 0.00001 ms.",
        guest_timing="Station returns a cumulative 50 ms timer-pulse count. Neither protocol reports per-sample guest start/end timestamps or CPU duration.",
        interpretation="Elapsed host time during synchronous Gazebo acquisition on this workstation. Each physical control tick waited for both replies.",
        runs={name:measure(folder/name,audit["runs"][name]) for name in ("native","native-wrong-id")})


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dir",type=Path,default=DEFAULT)
    group=parser.add_mutually_exclusive_group()
    group.add_argument("--check",action="store_true");group.add_argument("--write",action="store_true")
    args=parser.parse_args()
    result=report(args.dir);receipt=args.dir/"timing.json"
    if args.check:check(result==read(receipt),"Regenerate or inspect mobile timing evidence")
    if args.write:write(receipt,result)
    print(json.dumps(result,indent=2))
