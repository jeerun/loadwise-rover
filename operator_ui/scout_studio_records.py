"""Join the two Scout inspection photographs to the physics samples that can be opened in the console."""
import base64
import gzip
import hashlib
import io
import json
import math

from isaac_bridge.check_industrial import jpeg_size


def build(receipts):
    portraits = receipts.json("results/product-studio/portraits.json")
    if portraits["mode"] != "RECORDED REPLAY":
        raise ValueError("Scout inspection requires recorded poses")
    atlas = receipts.json("results/vehicle-atlas/atlas.json")["shots"]
    by_name = {shot["file"]: shot for shot in portraits["photos"]}
    cards = []
    for key, filename, record_key in (("grip", "scout-grip.jpg", "handling-4g"),
                                       ("fall", "scout-recovery.jpg", "recovery-front-lever-1ms")):
        shot = by_name[filename]
        reference = atlas[shot["index"]]
        if any(shot[field] != reference[field] for field in ("directory", "run", "frame", "time_sim_s", "inputs")):
            raise ValueError("Scout inspection camera differs from atlas frame")
        folder = "results/" + shot["directory"]
        native = receipts.json(folder.removesuffix("/motion") + "/native.json")
        image = receipts.raw("results/product-studio/" + filename)
        frames = receipts.raw(folder + "/frames.ndjson.gz")
        if (shot["sha256"] != hashlib.sha256(image).hexdigest() or jpeg_size(image) != (3840, 2160)
                or shot["inputs"]["frames.ndjson.gz"] != hashlib.sha256(frames).hexdigest()
                or native["artifact_sha256"]["motion/frames.ndjson.gz"] != shot["inputs"]["frames.ndjson.gz"]
                or native["status"] != "completed" or native["session_id"] != shot["run"]):
            raise ValueError("Scout photograph, physical trace or native session mismatch")
        with gzip.GzipFile(fileobj=io.BytesIO(frames)) as source:
            frame = next((row for row in map(json.loads, source)
                          if math.isclose(row["time_s"], shot["time_sim_s"], rel_tol=0, abs_tol=1e-8)), None)
        if frame is None or frame["session_id"] != native["session_id"]:
            raise ValueError("Missing matching recorded Scout observation")
        guest = native["guest_identity"]
        if guest["system"] != "QNX" or guest["processor"] != "x86_64":
            raise ValueError("Scout photograph requires the native QNX recording")
        cards.append(dict(key=key, recording=record_key, run=frame["session_id"], seq=frame["seq"],
                          seconds=frame["time_s"], mass_g=native["mass_g"], guest=guest["system"] + " " + guest["release"],
                          renderer=portraits["renderer"], image="data:image/jpeg;base64," + base64.b64encode(image).decode("ascii")))
    return cards
