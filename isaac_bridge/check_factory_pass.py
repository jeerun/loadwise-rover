"""Verify the rolling-pass photograph and video against both carriers and the QNX replies."""
import argparse
import csv
import gzip
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from isaac_bridge.check_endurance_media import digest,jpeg_dimensions


def check(folder,ffmpeg=None):
    if not __debug__:
        raise RuntimeError("Enable Python assertions to verify passing-bay evidence.")
    media=json.loads((folder/"media.json").read_bytes())
    assert media["schema"]=="loadwise-factory-passing-film/1" and media["mode"]=="RECORDED REPLAY"
    for name,expected in media["code_sha256_lf"].items():
        assert hashlib.sha256((ROOT/name).read_bytes().replace(b"\r\n",b"\n")).hexdigest()==expected,name
    source=ROOT/media["source_folder"]
    for name,expected in media["source_files_sha256"].items():
        assert digest(source/name)==expected,name
    native=json.loads((source/"receipt.json").read_bytes())
    trial=json.loads((source/"trial.json").read_bytes())
    poses=json.loads(gzip.decompress((source/"poses.json.gz").read_bytes()))
    packets=[json.loads(line) for line in gzip.decompress((source/"exchange.ndjson.gz").read_bytes()).splitlines()]
    with (source/"trace.csv").open(encoding="utf8",newline="") as stream:
        observations=list(csv.DictReader(stream))
    assert trial["status"]=="PASS" and trial["control"]=="QNX 8.0" and trial["profile"]=="low_centered"
    assert native["status"]=="passed" and native["execution"]=="LIVE QNX" and native["guest_identity"]==media["guest"]
    assert native["exchange_sha256"]==digest(source/"exchange.ndjson.gz")
    assert all(item["run_id"]==media["run_id"] and item["model_sha256"]==media["model_sha256"] for item in (trial,native,poses))
    assert media["pose_links_per_frame"]==18 and len(poses["link_order"])==9
    def check_join(witness):
        seq=witness["seq"];i=seq-1;frame=poses["frames"][i];row=observations[i]
        wire=packets[i]["reply"].split()
        assert wire[:4]==["LWTRAFFIC1","C",media["run_id"],str(seq)]
        assert wire[-1]==media["model_sha256"] and packets[i]["reply"]==witness["native_reply"]
        assert int(row["seq"])==frame["seq"]==seq
        assert witness["time_s"]==frame["time_s"]==float(row["time_s"])
        assert witness["reason"]==wire[11]==row["reason"]
        assert witness["clearance_m"]==float(row["clearance_m"])
        for j,label in enumerate(("a","b")):
            assert len(frame["poses_"+label])==9
            base=frame["poses_"+label][0]
            assert abs(base[0]-float(row[label+"_x_m"]))<1.e-8 and abs(base[1]-float(row[label+"_y_m"]))<1.e-8
            assert witness[label+"_state"]==row[label+"_state"]==wire[4+j]+("-yield" if wire[6+j]=="1" else "-through")
            assert witness[label+"_speed_mps"]==float(row[label+"_speed_mps"])
            assert float(wire[9+j])==float(row[label+"_cap_mps"])
    photo=media["photo"]; movie=media["movie"]
    assert digest(folder/photo["file"])==photo["sha256"] and jpeg_dimensions(folder/photo["file"])==(1920,1080)
    assert digest(folder/movie["file"])==movie["sha256"]
    check_join(photo)
    seq=movie["sequence"]
    for w in seq:
        check_join(w)
    assert all(b["seq"]==a["seq"]+2 and abs(b["time_s"]-a["time_s"]-.04)<1.e-8 for a,b in zip(seq,seq[1:]))
    assert [r["seq"] for r in seq].count(photo["seq"])==1
    stream=movie["stream"]
    if ffmpeg:
        stream=json.loads(subprocess.check_output([str(ffmpeg.with_name("ffprobe"+ffmpeg.suffix)),"-v","error",
            "-count_frames","-select_streams","v:0","-show_entries","stream=width,height,nb_read_frames,r_frame_rate,duration",
            "-of","json",str(folder/movie["file"])]))["streams"][0]
        subprocess.run([str(ffmpeg),"-v","error","-xerror","-i",str(folder/movie["file"]),"-f","null","-"],check=True)
    assert (stream["width"],stream["height"],int(stream["nb_read_frames"]),stream["r_frame_rate"])==(1920,1080,len(seq),"25/1")
    return dict(status="PASS",frame_joins=len(seq),physical_links_per_frame=18,
                photo_time_s=photo["time_s"],native_reply_seq=photo["seq"],clearance_m=photo["clearance_m"],
                codec_full_decode=bool(ffmpeg))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folder",type=Path,default=ROOT/"results/endurance-review/passing-bay")
    parser.add_argument("--ffmpeg",type=Path)
    args=parser.parse_args()
    print(json.dumps(check(args.folder,args.ffmpeg),indent=2))
