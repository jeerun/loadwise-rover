"""Reconcile the release stills with Gazebo samples and asset bytes using only the standard library."""
import argparse
import base64
from copy import deepcopy
import gzip
import hashlib
import json
import math
from pathlib import Path
import re
import struct

from isaac_bridge.check_industrial import check, jpeg_size, read_json
from isaac_bridge.studio_atlas import ROOT, presentation_hash, sha
from operator_ui.export_sim_library import CASES, trial
from operator_ui.target_records import route_proof


def validate(folder, report, evaluated=None):
    check((report["schema"],report["mode"],report["renderer"],report["render_mode"],report["resolution"]) ==
          ("loadwise-vehicle-atlas/1","RECORDED REPLAY","Isaac Sim 6.2.0","PathTracing",[1920,1080]),"Wrong capture mode")
    check("RTX" in report["gpu"] and report["samples"]>=16,"Missing GPU or sample evidence")
    check([s["index"] for s in report["shots"]]==list(range(len(CASES))),"Missing or duplicated trial")
    check(report["source_page_sha256s"]==[report["source_page_sha256"]] and
          set(report["source_page_sha256s"])=={s["source_page_sha256"] for s in report["shots"]},
          "Release plates must share the same source-page snapshot")
    check({p.name for p in folder.glob("[0-9][0-9].jpg")}=={f"{i:02}.jpg" for i in range(len(CASES))},"JPEG inventory")
    check(set(report["renderer_sources_sha256_lf"])=={"studio_atlas.py","industrial_gallery.py","industrial_racks.py","finish.py"},
          "Unexpected renderer source set")
    tools={ROOT/"isaac_bridge"/p:v for p,v in report["renderer_sources_sha256_lf"].items()}
    tools[ROOT/"operator_ui/capture_studio_sources.mjs"]=report["exporter_sha256_lf"]
    for path,digest in tools.items():
        check(hashlib.sha256(path.read_bytes().replace(b"\r\n",b"\n")).hexdigest()==digest,"Changed renderer or exporter: "+path.name)
    for i,shot in enumerate(report["shots"]):
        m=trial(CASES[i])
        check((shot["file"],shot["family"],shot["title"],shot["directory"],shot["run"],shot["inputs"])==
              (f"{i:02}.jpg",m["family"],m["title"],m["directory"],m["run"],m["inputs"]),f"Changed trial {i}")
        pic=(folder/shot["file"]).read_bytes()
        check(hashlib.sha256(pic).hexdigest()==shot["sha256"] and jpeg_size(pic)==(1920,1080),f"Invalid JPEG for {i}")
        frame=shot["frame"]
        check(type(frame) is int and 0<=frame<m["count"],f"Frame outside source {i}")
        raw=gzip.decompress(base64.b64decode(m["motion"]))
        offset=frame*(4+28*len(m["links"]))
        t,=struct.unpack_from("<f",raw,offset)
        source_pose=struct.unpack_from("<7f",raw,offset+4+28*m["links"].index(m["anchor"]))
        physical=shot["physical"]
        check(shot["time_sim_s"]==physical["time_sim_s"] and abs(t-shot["time_sim_s"])<=2e-5 and
              physical["anchor"]==m["anchor"] and len(physical["anchor_pose_m_xyzw"])==7 and
              max(abs(a-b) for a,b in zip(physical["anchor_pose_m_xyzw"],source_pose))<=2e-5,f"Unobserved sample {i}")
        proof=None
        source=ROOT/"results"/m["directory"]
        if (source/"mission.json").is_file():
            proof=route_proof(ROOT/"results",source,read_json(source/"mission.json"))
        check(physical["native_route_proof_sha256"]==(proof["receipt_sha256"] if proof else None),f"Wrong native-route evidence {i}")
        check(shot["render_mode_setting"]=="PathTracing" and shot["instances"]>0 and shot["triangles"]>0 and
              12<shot["mean_rgb"]<233 and shot["std_rgb"]>14 and shot["elapsed_wall_s"]>0,f"Invalid capture metadata {i}")
        check(all(re.fullmatch(r"[0-9a-f]{64}",shot[k]) for k in
              ("evaluated_frame_sha256","source_page_sha256","presentation_sha256")),f"Invalid source fingerprint {i}")
        check(shot["camera"] in ("follow","detail","overview") and 10<shot["vertical_fov_deg"]<110 and
              len(shot["eye_m"])==len(shot["target_m"])==3 and math.dist(shot["eye_m"],shot["target_m"])>0,f"Invalid camera {i}")
        if evaluated:
            obj=read_json(evaluated/f"{i:02}.json")
            digest=presentation_hash(obj)
            check(digest==shot["presentation_sha256"],f"Changed evaluated geometry, texture, optics or pose: {i}")
            if shot["source_page_sha256"]==obj["source_page_sha256"]:
                check(sha(evaluated/f"{i:02}.json")==shot["evaluated_frame_sha256"],f"Changed captured export {i}")
    return {"status":"PASS","stills":len(CASES),"source_pose_checks":len(CASES),"resolution":report["resolution"],
            "matched_evaluated_frames":len(CASES) if evaluated else None}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--atlas",type=Path,default=ROOT/"results/vehicle-atlas")
    p.add_argument("--evaluated",type=Path,help="Also compare complete evaluated geometry/texture/camera exports from Chrome.")
    p.add_argument("--sheet",type=Path,help="Write a visual inspection contact sheet using Pillow.")
    p.add_argument("--negative",action="store_true",help="Also require rejection of six in-memory receipt changes.")
    p.add_argument("--output",type=Path,help="Save the offline audit result as JSON.")
    args=p.parse_args()
    report=read_json(args.atlas/"atlas.json")
    result=validate(args.atlas,report,args.evaluated)
    if args.negative:
        def changed(action,expected):
            copy=deepcopy(report)
            action(copy)
            try:
                validate(args.atlas,copy)
            except ValueError as err:
                if expected in str(err):
                    return
                raise
            raise AssertionError("Accepted a tampered atlas: "+expected)
        changed(lambda r:r["shots"].pop(),"Missing or duplicated")
        changed(lambda r:r["shots"][0].update(sha256=r["shots"][1]["sha256"]),"Invalid JPEG")
        changed(lambda r:r["shots"][0].update(time_sim_s=4.321),"Unobserved sample")
        changed(lambda r:r["shots"][0]["physical"]["anchor_pose_m_xyzw"].__setitem__(0,24),"Unobserved sample")
        changed(lambda r:r["shots"][0]["physical"].update(native_route_proof_sha256="0"*64),"Wrong native-route")
        changed(lambda r:r["shots"][0].update(inputs={}),"Changed trial")
        result["rejected_mutations"]=6
    result["schema"]="loadwise-vehicle-atlas-audit/1"
    result["atlas_sha256_lf"]=hashlib.sha256((args.atlas/"atlas.json").read_bytes().replace(b"\r\n",b"\n")).hexdigest()
    result["joined_native_route_receipts"]=sum(s["physical"]["native_route_proof_sha256"] is not None for s in report["shots"])
    payload=json.dumps(result,indent=2,allow_nan=False)
    print(payload)
    if args.output:
        args.output.write_text(payload+"\n",encoding="utf8",newline="\n")
    if args.sheet:
        contact_sheet(args.atlas,report,args.sheet)


def contact_sheet(folder,report,out):
    from PIL import Image, ImageDraw, ImageFont
    cols,w,h=4,352,232
    shots=report["shots"]
    sheet=Image.new("RGB",(w*cols,h*math.ceil(len(shots)/cols)),(25,31,34))
    draw=ImageDraw.Draw(sheet)
    font=ImageFont.load_default(size=16)
    small=ImageFont.load_default(size=12)
    for j,s in enumerate(shots):
        x,y=j%cols*w,j//cols*h
        with Image.open(folder/s["file"]) as img:
            thumb=img.resize((w-8,(w-8)*9//16),Image.Resampling.LANCZOS)
            sheet.paste(thumb,(x+4,y+3))
        draw.text((x+5,y+197),s["title"],font=font,fill="#f4f4ed")
        draw.text((x+6,y+217),f"{s['index']:02}    {s['family']}    {s['time_sim_s']:.2f} s",font=small,fill="#c3cacc")
    sheet.save(out,quality=91,subsampling=0)


if __name__=="__main__":
    main()
