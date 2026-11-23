"""Generate synthetic captures, exercise the bench workflow and verify committed receipts."""
import argparse
import csv
import io
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

import witness as w
from render_sheet import sheet

DEST = w.ROOT / "results/witness-deck"
SCRIPT = Path(w.__file__).resolve()
ZERO = [110000, -160000, 220000, -255000]
TARE = [120000, -175000, 230500, -266000]
GAIN = [10000, -12000, 9500, -11000]


def rows(raw, count=12, start=1000):
    result = []
    for i in range(count):
        now = (start + 125*i) % w.U32
        row = dict(format="LWD1", frame=i+1, t_ms=now, host_rx_ms=125*i+5)
        for j, cell in enumerate(w.CELLS):
            row[cell+"_n"] = 9 + (125*i // 100)
            row[cell+"_ms"] = (start + 100*(125*i // 100)-10-j) % w.U32
            row[cell+"_raw"] = raw[j]
        result.append(row)
    return result


def write_capture(path, records, tail=30, origin="synthetic"):
    with path.open("x", newline="", encoding="ascii") as stream:
        writer = csv.DictWriter(stream, fieldnames=w.RECORD, lineterminator="\n")
        writer.writeheader()
        writer.writerows(records)
    w.save(w.metadata(path), dict(schema="loadwise-witness-capture/1", origin=origin, frames=len(records),
                                 trailing_silence_ms=tail, csv_sha256=w.digest(path),
                                 host_clock="synthetic elapsed ms", baud=115200))


def cli(*args):
    run = subprocess.run([sys.executable, str(SCRIPT), *map(str,args)], capture_output=True, text=True)
    if run.returncode:
        raise RuntimeError(run.stderr or run.stdout)


def ensure(check, message):
    if not check:
        raise AssertionError(message)


def suite(out, work):
    inputs = out/"cal-inputs"
    inputs.mkdir()
    write_capture(inputs/"zero.csv", rows(ZERO))
    write_capture(inputs/"tare.csv", rows(TARE))
    refs = []
    for i, cell in enumerate(w.CELLS):
        load = ZERO.copy()
        load[i] += round(w.G * GAIN[i])
        ref = inputs/(cell+".csv")
        write_capture(ref, rows(load))
        refs.extend(["--ref-"+cell, ref])
    cal = out/"calibration.json"
    cli("calibrate","--zero",inputs/"zero.csv","--tare",inputs/"tare.csv",*refs,"--kg",1,
        "--span-x-m",.2,"--span-y-m",.15,"--out",cal)
    gen = lambda weights: [b+round(w.G*s*n) for b,s,n in zip(TARE,GAIN,weights)]
    centered = gen([.25]*4)
    shifted = gen([.15,.35,.15,.35])
    for name, raw, y, profile in [("centered",centered,0,w.PROFILES[0]),("shifted",shifted,-.03,w.PROFILES[1])]:
        capture = out/(name+".csv")
        result = out/(name+".json")
        write_capture(capture, rows(raw))
        cli("analyze","--csv",capture,"--calibration",cal,"--profile",profile,"--out",result)
        sample=json.loads(result.read_text())
        ensure(sample["accepted_static"] and sample["origin"]=="synthetic", name)
        ensure(abs(sample["total_force_n"]-w.G)<.0003 and abs(sample["cop_xy_m"][0])<.000002
               and abs(sample["cop_xy_m"][1]-y)<.000002, name+" recovery")
        ensure(not sample["manually_declared"]["bench_input_delivered_to_qnx"], "comparison label")
    cases = {}

    def fault(label, expected, field=None, value=None, *, raw=None, count=12, start=1000, tail=30, end=-1):
        data=rows(raw if raw is not None else centered, count, start)
        if field:
            data[end][field]=value
        path=work/(label+".csv")
        write_capture(path,data,tail)
        measured=w.analyze(path,cal,w.PROFILES[0])
        ensure(measured["reason"]==expected, f'{label} expected {expected}, got {measured["reason"]}')
        if expected!="static_hold":
            ensure(all(measured[k] is None for k in ("corner_force_n","cop_xy_m","total_force_n")),label+" suppressed")
        cases[label]=expected

    fault("missing","missing_fr","fr_raw","")
    fault("positive_rail","adc_range_rl","rl_raw",8388607)
    fault("negative_rail","adc_range_rr","rr_raw",-8388608)
    fault("stale","stale_fl","fl_ms",2000)
    fault("future","stale_fl","fl_ms",2500)
    fault("channel_skew","channel_time_skew","fl_ms",2310,count=13)
    fault("frozen_channel","unreliable_advance_fl","fl_n",21)
    fault("replayed_frame","frame_discontinuity","frame",11)
    fault("host_gap","host_arrival_discontinuity","host_rx_ms",2000)
    fault("disconnected","capture_silence",tail=900)
    fault("short","insufficient_window",count=7)
    fault("unloaded","insufficient_load",raw=TARE)
    fault("varying_load","varying_load_fl","fl_raw",centered[0]+15000)
    fault("negative_reaction","negative_support_fl",raw=gen([-.08,.4,.38,.30]))
    fault("adc_recovery","static_hold","fl_raw","",count=20,end=9)
    fault("clock_wrap","static_hold",start=w.U32-700)

    bad=work/"bad.csv"
    write_capture(bad,rows(centered))
    with bad.open("ab") as stream:
        stream.write(b" ")
    other=work/"other.csv"
    write_capture(other,rows(centered),origin="usb-capture")
    for label,path,reason in [("changed_bytes",bad,"provenance"),("unmatched_origin",other,"provenance")]:
        try:
            w.analyze(path,cal,w.PROFILES[0])
        except ValueError as error:
            ensure(reason in str(error),label);cases[label]="rejected"
        else:
            raise AssertionError(label)

    # The same serial reader used on a PC receives a deterministic line stream.
    timer=[0.0]
    data=rows(centered,20)
    text=io.StringIO()
    writer=csv.DictWriter(text,fieldnames=w.HEADER,extrasaction="ignore",lineterminator="\n")
    writer.writeheader();writer.writerows(data)
    class SerialFixture:
        stream=io.BytesIO(text.getvalue().encode("ascii"))
        def readline(self,limit):
            timer[0] += .125
            return self.stream.readline(limit)
    saved=work/"capture.csv"
    frames,tail=w.capture_stream(SerialFixture(),saved,2.125,lambda:timer[0])
    ensure(frames==16 and tail==0,"serial line stream")
    w.save(w.metadata(saved),dict(schema="loadwise-witness-capture/1",origin="synthetic",
                                 frames=frames,trailing_silence_ms=tail,csv_sha256=w.digest(saved)))
    ensure(w.analyze(saved,cal,w.PROFILES[0])["accepted_static"],"serial line ingestion")
    cases["serial_line_ingestion"]="16 synthetic frames"
    w.save(out/"selftest.json",dict(schema="loadwise-witness-selftest/1",origin="synthetic",
           physical_trials=0,fixtures={"centered":"centered.json","shifted_30mm_right":"shifted.json"},
           calibration_method="isolated 1 kg reference per cell plus assembled deck tare",
           expected_net_force_n=w.G,expected_centered_xy_m=[0,0],expected_shifted_xy_m=[0,-.03],
           checks=cases))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    action=p.add_mutually_exclusive_group(required=True)
    action.add_argument("--check",action="store_true"); action.add_argument("--write",action="store_true")
    args=p.parse_args()
    with tempfile.TemporaryDirectory() as name:
        work=Path(name); out=work/"witness-deck";out.mkdir()
        suite(out,work)
        artifacts=sorted(path for path in out.rglob("*") if path.is_file())
        for source in artifacts:
            target=DEST/source.relative_to(out)
            if args.write and not target.exists():
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source,target)
            ensure(target.is_file() and source.read_bytes()==target.read_bytes(),str(target))
        checked_sheet = sheet(out)
        target_sheet = DEST/"force-sheet.html"
        if args.write and not target_sheet.exists():
            target_sheet.write_text(checked_sheet, encoding="utf-8", newline="\n")
        ensure(target_sheet.read_text(encoding="utf-8")==checked_sheet,"force sheet")
        compile_result = json.loads((DEST/"compile.json").read_bytes())
        import hashlib
        sketch = (w.ROOT/compile_result["source"]).read_text(encoding="utf-8")
        ensure(hashlib.sha256(sketch.encode()).hexdigest()==compile_result["source_lf_sha256"],"compiled sketch")
        print(f"PASS {len(artifacts)} synthetic artifacts; 2 static holds, 19 fault, recovery and ingestion checks.")


if __name__=="__main__":
    main()
