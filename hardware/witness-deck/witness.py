"""Capture four load bridges and reduce a declared static hold to a horizontal pressure point."""
import argparse
import csv
import hashlib
import json
import math
from pathlib import Path
import statistics
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
CELLS = ("fl", "fr", "rl", "rr")
HEADER = ["format", "frame", "t_ms", *(c+"_"+f for c in CELLS for f in ("n","ms","raw"))]
RECORD = HEADER + ["host_rx_ms"]
N = 8
G = 9.80665
U32 = 2**32
PROFILES = ("raised_centered", "raised_offset")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save(path, data):
    # Preserve an earlier calibration, raw capture or result when a command is repeated.
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(json.dumps(data, allow_nan=False, indent=2)+"\n")


def metadata(path):
    return path.with_suffix(path.suffix+".meta.json")


def finite(value):
    return isinstance(value, (float,int)) and not isinstance(value,bool) and math.isfinite(value)


def uint(text):
    if not text.isascii() or not text.isdecimal() or not 0 <= int(text) < U32:
        raise ValueError("invalid_uint32")
    return int(text)


def diff(now, previous):
    return (now-previous) % U32


def scan(path):
    meta = json.loads(metadata(path).read_bytes())
    if (meta["schema"]!="loadwise-witness-capture/1" or meta["csv_sha256"]!=digest(path)
            or meta["origin"] not in ("synthetic","usb-capture")):
        raise ValueError("Capture provenance differs from the CSV")
    window = []
    counts = {}
    previous = None
    total = 0
    last_error = None
    with path.open(encoding="utf-8",newline="") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames != RECORD:
            raise ValueError("Unsupported witness capture header")
        for row in reader:
            total += 1
            try:
                if None in row or None in row.values() or row["format"]!="LWD1":
                    raise ValueError("malformed_row")
                frame, now, rx = (uint(row[k]) for k in ("frame","t_ms","host_rx_ms"))
                counters=[]; stamps=[]; values=[]; ages=[]
                for cell in CELLS:
                    if any(row[cell+"_"+k]=="" for k in ("n","ms","raw")):
                        raise ValueError("missing_"+cell)
                    count, stamp = uint(row[cell+"_n"]), uint(row[cell+"_ms"])
                    value = int(row[cell+"_raw"])
                    age = diff(now,stamp)
                    if not -8388608 < value < 8388607:
                        raise ValueError("adc_range_"+cell)
                    if age > 200:
                        raise ValueError("stale_"+cell)
                    counters.append(count); stamps.append(stamp); values.append(value); ages.append(age)
                if max(ages)-min(ages)>120:
                    raise ValueError("channel_time_skew")
                if previous:
                    p_frame,p_now,p_rx,p_counts,p_stamps = previous
                    if diff(frame,p_frame)!=1 or not 80<=diff(now,p_now)<=400:
                        raise ValueError("frame_discontinuity")
                    # USB arrival time and board milliseconds are checked within their own domains.
                    if not 20<=rx-p_rx<=500:
                        raise ValueError("host_arrival_discontinuity")
                    for i,cell in enumerate(CELLS):
                        advances=diff(counters[i],p_counts[i]); elapsed=diff(stamps[i],p_stamps[i])
                        if not 1<=advances<=4 or not 40*advances<=elapsed<=240*advances:
                            raise ValueError("unreliable_advance_"+cell)
                previous=(frame,now,rx,counters,stamps)
                window.append(values)
                window=window[-N:]
                last_error=None
            except (ValueError,TypeError) as error:
                key=str(error) if isinstance(error,ValueError) and str(error).isidentifier() else "malformed_row"
                counts[key]=counts.get(key,0)+1
                last_error=key
                previous=None
                window=[]
    if not finite(meta["trailing_silence_ms"]) or not 0<=meta["trailing_silence_ms"]<=400:
        last_error="capture_silence"
        window=[]
    if total!=meta["frames"]:
        raise ValueError("Capture frame count differs")
    return dict(origin=meta["origin"],total_frames=total,invalid_rows=counts,last_error=last_error,
                window=window,csv_sha256=meta["csv_sha256"])


def static_counts(path):
    sample=scan(path)
    if len(sample["window"])!=N:
        raise ValueError("Calibration requires eight consecutive fresh observations in "+path.name)
    return sample, [statistics.mean(column) for column in zip(*sample["window"])]


def calibration(zero,tare,references,kg,span_x,span_y):
    if not all(finite(v) and v>0 for v in (kg,span_x,span_y)):
        raise ValueError("Use positive measured dimensions and reference mass")
    baseline, zeros=static_counts(zero)
    assembled, offsets=static_counts(tare)
    all_inputs=[baseline,assembled]
    cells={}; reference_hash={}
    for i,cell in enumerate(CELLS):
        ref,loaded=static_counts(references[i]);all_inputs.append(ref)
        scale=(loaded[i]-zeros[i])/(G*kg)
        if abs(scale)<1:
            raise ValueError("Reference load produced negligible response in "+cell)
        for capture in (baseline,assembled,ref):
            series=[v[i] for v in capture["window"]]
            if (max(series)-min(series))/abs(scale)>.20:
                raise ValueError("Calibration hold varies more than 0.20 N in "+cell)
        cells[cell]=dict(x_m=(1 if i<2 else -1)*span_x/2,y_m=(1 if i%2==0 else -1)*span_y/2,
                         tare_counts=offsets[i],counts_per_n=scale)
        reference_hash[cell]=ref["csv_sha256"]
    if len({c["origin"] for c in all_inputs})!=1:
        raise ValueError("Calibration inputs have different origins")
    return dict(schema="loadwise-witness-calibration/1",origin=baseline["origin"],reference_mass_kg=kg,g_mps2=G,
                support_span_m=[span_x,span_y],cells=cells,zero_sha256=baseline["csv_sha256"],
                deck_tare_sha256=assembled["csv_sha256"],reference_sha256=reference_hash)


def qnx_reference(profile):
    if profile not in PROFILES:
        raise ValueError("Unknown manually declared profile")
    base=ROOT/"results/qnx_curved"/(profile+"_adaptive_mission")
    native_path=base/"native.json"; mission_path=base/"mission.json"
    receipt=json.loads(native_path.read_bytes()); mission=json.loads(mission_path.read_bytes())
    if not (receipt["run_id"]==mission["run_id"] and receipt["profile"]==mission["profile"]==profile
            and receipt["guest_identity"]["system"]=="QNX" and receipt["status"]=="passed" and receipt["guest_binary_verified_this_trial"]
            and receipt["mission_sha256"]==digest(mission_path) and receipt["trace_sha256"]==digest(base/"trace.csv")
            and mission["execution"]=="external-target" and mission["adapter"]=="qnx-pulse"):
        raise ValueError("Native mission evidence mismatch")
    return dict(declared_profile=profile,relationship="archived independent comparison",bench_input_delivered_to_qnx=False,
                run_id=mission["run_id"],guest=receipt["guest_identity"],route_elapsed_sim_s=mission["terminal"]["time_s"],
                receipt=native_path.relative_to(ROOT).as_posix(),receipt_sha256=digest(native_path),
                mission_sha256=receipt["mission_sha256"],trace_sha256=receipt["trace_sha256"])


def analyze(path,cal_path,profile):
    capture=scan(path)
    cal=json.loads(cal_path.read_bytes())
    if cal["schema"]!="loadwise-witness-calibration/1" or cal["origin"]!=capture["origin"] or set(cal["cells"])!=set(CELLS):
        raise ValueError("Calibration provenance, channels or format differ")
    if (not isinstance(cal["support_span_m"],list) or len(cal["support_span_m"])!=2
            or not all(finite(v) and v>0 for v in cal["support_span_m"]) or cal["g_mps2"]!=G):
        raise ValueError("Invalid calibration units or footprint")
    for i,name in enumerate(CELLS):
        c=cal["cells"][name]
        if (not all(finite(c[k]) for k in ("counts_per_n","tare_counts","x_m","y_m"))
                or abs(c["counts_per_n"])<1 or abs(c["tare_counts"])>=8388608
                or not math.isclose(c["x_m"],(1 if i<2 else -1)*cal["support_span_m"][0]/2)
                or not math.isclose(c["y_m"],(1 if i%2==0 else -1)*cal["support_span_m"][1]/2)):
            raise ValueError("Invalid calibration for "+name)
    window=capture.pop("window")
    result=dict(schema="loadwise-witness-hold/1",**capture,calibration_sha256=digest(cal_path),
                accepted_static=False,reason=capture["last_error"] or "insufficient_window",used_frames=len(window),
                corner_force_n=None,total_force_n=None,cop_xy_m=None,manually_declared=qnx_reference(profile))
    if len(window)!=N:
        return result
    forces=[]
    for i,name in enumerate(CELLS):
        c=cal["cells"][name]
        series=[(row[i]-c["tare_counts"])/c["counts_per_n"] for row in window]
        if max(series)-min(series)>.20:
            result["reason"]="varying_load_"+name
            return result
        force=statistics.mean(series)
        if force<-.05:
            result["reason"]="negative_support_"+name
            return result
        forces.append(force)
    total=sum(forces)
    if total<.5:
        result["reason"]="insufficient_load"
        return result
    cop=[sum(f*cal["cells"][name][axis] for f,name in zip(forces,CELLS))/total for axis in ("x_m","y_m")]
    if any(abs(p)>span/2+1e-8 for p,span in zip(cop,cal["support_span_m"])):
        result["reason"]="outside_support"
        return result
    result.update(accepted_static=True,reason="static_hold",corner_force_n=dict(zip(CELLS,forces)),total_force_n=total,cop_xy_m=cop)
    return result


def capture_stream(port,path,seconds,clock=time.monotonic):
    if not finite(seconds) or not 2<=seconds<=300:
        raise ValueError("Capture duration must be 2 to 300 seconds")
    if metadata(path).exists():
        raise FileExistsError(metadata(path))
    start=clock(); last=start; frames=0; tracking=False
    with path.open("x",newline="",encoding="ascii") as f:
        writer=csv.writer(f,lineterminator="\n");writer.writerow(RECORD)
        while clock()-start<seconds:
            line=port.readline(300)
            if not line:
                continue
            try:
                columns=line.decode("ascii").strip().split(",")
            except UnicodeDecodeError:
                columns=["invalid"]
            if columns==HEADER and not tracking:
                continue
            if not tracking and columns[0]!="LWD1":
                continue
            tracking=True;last=clock()
            # Retain malformed or truncated input as an explicit rejected frame.
            if len(columns)!=len(HEADER) or not line.endswith(b"\n"):
                columns=["invalid"]+[""]*(len(HEADER)-1)
            writer.writerow([*columns,round(1000*(last-start))]);frames+=1
        tail=round(1000*(clock()-last))
    return frames,tail


def main():
    p=argparse.ArgumentParser(description=__doc__);commands=p.add_subparsers(dest="cmd",required=True)
    c=commands.add_parser("capture"); c.add_argument("--port",required=True);c.add_argument("--seconds",type=float,default=6.0);c.add_argument("--out",type=Path,required=True)
    k=commands.add_parser("calibrate");k.add_argument("--zero",type=Path,required=True);k.add_argument("--tare",type=Path,required=True)
    for name in CELLS:k.add_argument("--ref-"+name,type=Path,required=True)
    k.add_argument("--kg",type=float,required=True);k.add_argument("--span-x-m",type=float,required=True);k.add_argument("--span-y-m",type=float,required=True);k.add_argument("--out",type=Path,required=True)
    a=commands.add_parser("analyze");a.add_argument("--csv",type=Path,required=True);a.add_argument("--calibration",type=Path,required=True)
    a.add_argument("--profile",choices=PROFILES,required=True);a.add_argument("--out",type=Path,required=True)
    args=p.parse_args()
    if args.cmd=="capture":
        import serial
        with serial.Serial(args.port,115200,timeout=.25) as connection:
            frames,tail=capture_stream(connection,args.out,args.seconds)
        save(metadata(args.out),dict(schema="loadwise-witness-capture/1",origin="usb-capture",frames=frames,
             trailing_silence_ms=tail,csv_sha256=digest(args.out),host_clock="monotonic elapsed ms",baud=115200))
        print(f"{frames} rows saved; last USB silence {tail} ms")
        return 0 if frames else 2
    if args.cmd=="calibrate":
        sample=calibration(args.zero,args.tare,[getattr(args,"ref_"+n) for n in CELLS],args.kg,args.span_x_m,args.span_y_m)
    else:
        sample=analyze(args.csv,args.calibration,args.profile)
    save(args.out,sample)
    print(args.out, sample.get("reason","calibration"))
    return 0 if sample.get("accepted_static",True) else 2


if __name__=="__main__":
    try:
        sys.exit(main())
    except (ValueError,OSError,KeyError,TypeError,ImportError) as exc:
        sys.exit(str(exc))
