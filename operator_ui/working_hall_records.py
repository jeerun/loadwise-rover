"""Join each offline traffic camera to both measured vehicles and its native QNX permit."""
import base64
import csv
import gzip
import hashlib
import json
from pathlib import Path

from isaac_bridge.check_endurance_media import jpeg_dimensions
from operator_ui.endurance_records import require
from sim.endurance import model_sha256

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT/"results/endurance-v2/traffic/rolling-pass"
CAMERAS = ROOT/"results/endurance-review/working-hall"
VIEWS = ("hall","carriers")


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def cameras(recording, folder=CAMERAS):
    receipt = (folder/"camera.json").read_bytes()
    media = json.loads(receipt)
    native = json.loads((SOURCE/"receipt.json").read_bytes())
    require(media["schema"]=="loadwise-working-hall-studio/1" and media["mode"]=="RECORDED REPLAY"
            and media["source"]==SOURCE.relative_to(ROOT).as_posix()
            and media["run_id"]==native["run_id"]==recording["run_id"] and media["model_sha256"]==model_sha256()
            and native["guest_identity"]==media["guest"] and native["execution"]=="LIVE QNX",
            "Working-hall cameras require a registered two-carrier QNX recording")
    poses = json.loads(gzip.decompress((SOURCE/"poses.json.gz").read_bytes()))
    packets = [json.loads(line) for line in gzip.decompress((SOURCE/"exchange.ndjson.gz").read_bytes()).splitlines()]
    with (SOURCE/"trace.csv").open(encoding="utf8",newline="") as stream:
        observations = list(csv.DictReader(stream))
    require(len(poses["frames"])==len(packets)==len(observations)==len(recording["rows"])
            and poses["run_id"]==media["run_id"],"Incomplete traffic source")
    required_sources = {"trace.csv","poses.json.gz","world.sdf","trial.json","receipt.json","exchange.ndjson.gz"}
    require(set(media["source_files_sha256"])==required_sources,"Missing working-hall source identity")
    for name,expected in media["source_files_sha256"].items():
        require(Path(name).name==name and digest((SOURCE/name).read_bytes())==expected,"Changed working-hall source")
    views = {}
    attachments = []
    for name in VIEWS:
        shot = media[name]
        seq = shot["seq"]
        require(type(seq) is int and 1<=seq<=len(observations),"Photo outside the recorded physical trajectory")
        frame, packet, row = poses["frames"][seq-1], packets[seq-1], observations[seq-1]
        observed = {side:frame["poses_"+side] for side in ("a","b")}
        command = packet["reply"].split()
        require(frame["seq"]==packet["seq"]==int(row["seq"])==seq and shot["native_reply"]==packet["reply"]
                and command[:4]==["LWTRAFFIC1","C",media["run_id"],str(seq)] and command[-1]==media["model_sha256"]
                and shot["time_s"]==frame["time_s"]==float(row["time_s"])==recording["rows"][seq-1][0]
                and shot["pose_sha256"]==digest(json.dumps(observed,separators=(",",":")).encode())
                and all(len(p)==9 for p in observed.values()) and shot["applied_link_count"]==18
                and shot["reason"]==command[11]==row["reason"]
                and all(shot[k]==float(row[k]) for k in ("a_speed_mps","b_speed_mps","clearance_m")),
                "Working-hall image, traffic permit and physical sample disagree")
        file = folder/(name+".jpg")
        raw = file.read_bytes()
        require(shot["file"]==file.name and digest(raw)==shot["sha256"] and
                (shot["width"],shot["height"])==jpeg_dimensions(file)==(3840,2160),"Working-hall photograph differs")
        views[name]={k:shot[k] for k in ("seq","time_s","pose_sha256","native_reply","reason","clearance_m",
                                         "a_speed_mps","b_speed_mps","sha256","width","height","file")}
        attachments.append(f'<script type="application/octet-stream" id="workingPhoto-{name}">'
                           +base64.b64encode(raw).decode("ascii")+"</script>")
    return dict(run_id=media["run_id"],source=media["source"],guest=media["guest"],views=views,
                receipt_sha256=digest(receipt)), "\n".join(attachments)
