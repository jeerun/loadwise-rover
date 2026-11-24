"""Verify the moving scout viewport against the original filmed Gazebo process and screen captures."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import shutil
import struct

ROOT = Path(__file__).resolve().parents[1]
DEFAULT = ROOT/"results/scout-live/browser"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def attach(browser,sessions):
    report=read(browser/"browser.json")
    film=report["movie"]
    archive=browser/"filmed"
    archive.mkdir(exist_ok=True)
    matches=[p for p in sessions.glob("session-*/receipt.json") if read(p)["session_id"]==film["run_id"]]
    assert len(matches)==1
    source=matches[0].parent
    receipt=read(matches[0])
    raw=(source/"frames.ndjson").read_bytes()
    assert sha(raw)==receipt["artifact_sha256"]["frames.ndjson"]==report["matched"][-1]["sha256_journal"]
    (archive/"frames.ndjson.gz").write_bytes(gzip.compress(raw,mtime=0))
    shutil.copyfile(matches[0],archive/"receipt.json")
    movie_frames=sessions/"video"
    shots=sorted(movie_frames.glob("f*.jpg"))
    assert len(shots)==film["screen_captures"]
    for name,original in (("first",shots[0]),("last",shots[-1])):
        shutil.copyfile(original,archive/(name+".jpg"))
    if (movie_frames/"endpoints.json").exists():
        endpoints=read(movie_frames/"endpoints.json")
        origin="Chromium DOM at the two recorded frame times"
    else:
        # These labels were transcribed from the first and last original, unhashed-overlay JPEGs.
        assert film["sha256"]=="c45dac7d76699b3e76fc1e9b8bf80933dc840ec56ad33fb12110d2b47d308a05"
        endpoints={"first":{"time_s":.01,"display":dict(timer="0.01 s",left="-0.86",right="-0.86",speed="-11.5",pitch="+7.07",height="0.0")},
                   "last":{"time_s":18.5,"display":dict(timer="18.50 s",left="0.00",right="0.00",speed="0.0",pitch="-2.56",height="0.0")}}
        origin="Read from original unmodified first and last capture JPEGs"
    endings={}
    ui_sources={}
    for name,captured_hash in report["source_sha256"].items():
        b=(ROOT/"operator_ui/static"/name).read_bytes()
        assert sha(b)==captured_hash
        endings[name]=[n for n,line in enumerate(b.split(b"\n")) if line.endswith(b"\r")]
        ui_sources[name]=b.decode("utf-8")
    source_bytes=json.dumps(ui_sources,ensure_ascii=False,separators=(",",":")).encode("utf-8")
    (archive/"ui-source.json.gz").write_bytes(gzip.compress(source_bytes,mtime=0))
    worker=ROOT/"gazebo_bridge/scout_live.py"
    original=archive/"worker-source.py.gz"
    if not original.exists():
        original.write_bytes(gzip.compress(worker.read_bytes().replace(b"\r\n",b"\n"),mtime=0))
    assert sha(gzip.decompress(original.read_bytes()))==receipt["source_sha256_lf"]["gazebo_bridge/scout_live.py"]
    manifest={"schema":"loadwise-filmed-scout/1","run_id":film["run_id"],"endpoints_source":origin,
              "endpoints":endpoints,"capture_source_crlf_lines":endings,
              "receipt_sha256":sha(matches[0].read_bytes()),
              "jpeg_sha256":{n:sha((archive/(n+".jpg")).read_bytes()) for n in ("first","last")}}
    (archive/"manifest.json").write_text(json.dumps(manifest,indent=2)+"\n",encoding="utf8")


def check_filmed_ui(archive,report,manifest):
    ui_sources=json.loads(gzip.decompress((archive/"ui-source.json.gz").read_bytes()))
    assert set(ui_sources)==set(report["source_sha256"])==set(manifest["capture_source_crlf_lines"])
    for name,captured in report["source_sha256"].items():
        original=ui_sources[name].encode("utf-8")
        assert sha(original)==captured, f"Filmed UI source differs: {name}"
        crlf=[n for n,line in enumerate(original.split(b"\n")) if line.endswith(b"\r")]
        assert crlf==manifest["capture_source_crlf_lines"][name], name


def check(browser):
    report=read(browser/"browser.json")
    film=report["movie"]
    archive=browser/"filmed"
    manifest=read(archive/"manifest.json")
    receipt=read(archive/"receipt.json")
    assert film["run_id"]==manifest["run_id"]==receipt["session_id"]
    assert receipt["status"]=="complete" and receipt["case"]=="both" and film["full_decode"]
    assert sha((browser/film["filename"]).read_bytes())==film["sha256"]
    assert sha((archive/"receipt.json").read_bytes().replace(b"\r\n",b"\n"))==manifest["receipt_sha256"]
    journal=gzip.decompress((archive/"frames.ndjson.gz").read_bytes())
    assert sha(journal)==receipt["artifact_sha256"]["frames.ndjson"]
    frames=list(map(json.loads,journal.splitlines()))
    assert len(frames)==receipt["physical_samples"]==464
    assert all(f["session_id"]==film["run_id"] and len(f["poses"])==len(f["links"])==14 for f in frames)
    assert all(a["time_s"]<b["time_s"] and a["seq"]<b["seq"] for a,b in zip(frames,frames[1:]))
    assert report["world_sha256"]==receipt["artifact_sha256"]["world.sdf"]==sha((ROOT/"results/scout-place/both-2ms/world.sdf").read_bytes())
    check_filmed_ui(archive,report,manifest)
    for name,digest in receipt["source_sha256_lf"].items():
        if name=="gazebo_bridge/scout_live.py":
            data=gzip.decompress((archive/"worker-source.py.gz").read_bytes())
        else:
            data=(ROOT/name).read_bytes()
        assert sha(data.replace(b"\r\n",b"\n"))==digest, name
    for name,digest in report["screenshots"].items():
        data=(browser/(name+".png")).read_bytes()
        assert sha(data)==digest and data.startswith(b"\x89PNG\r\n\x1a\n")
        assert list(struct.unpack(">II",data[16:24]))==report["mobile" if name=="mobile" else "desktop"]
    for key,t in (("first",film["first_s"]),("last",film["last_s"])):
        values=manifest["endpoints"][key]; display=values["display"]
        assert values["time_s"]==t==float(display["timer"].split()[0])
        row=next(f for f in frames if f["time_s"]==t)
        telemetry=row["telemetry"]
        for field,value,tolerance in (
            ("left",telemetry["left_omega_radps"],.0051),("right",telemetry["right_omega_radps"],.0051),
            ("speed",telemetry["axle_vx_mps"]*1000,.051),("pitch",telemetry["pitch_deg"],.0051),
            ("height",(telemetry["obj_low_m"]-telemetry["source_top_m"])*1000,.051)):
            assert abs(value-float(display[field]))<=tolerance,(key,field)
        assert sha((archive/(key+".jpg")).read_bytes())==manifest["jpeg_sha256"][key]
        specimen=row["poses"][row["links"].index("specimen")]
        if "specimen" in values:
            assert specimen==values["specimen"] and values["run_id"]==film["run_id"]
        elif key=="first":
            reference=next(w for w in report["matched"] if w["kind"]=="first")
            assert reference["time_s"]==t and reference["specimen"]==specimen
        if key=="last":
            reference=next(w for w in report["matched"] if w["kind"]=="filmed final")
            assert reference["run_id"]==film["run_id"] and reference["specimen"]==specimen
            assert reference["pitch_deg"]==telemetry["pitch_deg"] and reference["sha256_journal"]==sha(journal)
    print(f'Verified {film["screen_captures"]} capture receipt, 464 physical samples, 14 world poses, both screen endpoints, movie and PNGs.')


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--browser",type=Path,default=DEFAULT)
    cli.add_argument("--attach",type=Path,help="Attach the exact filmed worker from a completed local browser capture")
    args=cli.parse_args()
    if args.attach:
        attach(args.browser,args.attach)
    check(args.browser)
