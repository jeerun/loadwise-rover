"""Drop a sphere onto the crossing cart and independently decode its first contact with protoc."""
import argparse
import base64
import gzip
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from gazebo_bridge.crossing_contacts import ContactRecorder, decode
from gazebo_bridge.mission import gz
from sim.crossing_world import CART_X, START_Y, crossing_world


def measure(out):
    out.mkdir(parents=True, exist_ok=False)
    with tempfile.TemporaryDirectory(prefix="loadwise-contact-") as temp:
        scratch = Path(temp)
        sdf = ET.fromstring(crossing_world(.002))
        model = ET.SubElement(sdf.find("world"), "model", name="drop_witness")
        ET.SubElement(model, "pose").text = f"{CART_X} {START_Y} 1.2 0 0 0"
        model.append(ET.fromstring(
            '<link name="ball"><inertial><mass>1</mass><inertia><ixx>.004</ixx><iyy>.004</iyy>'
            '<izz>.004</izz></inertia></inertial><collision name="ball_surface"><geometry>'
            '<sphere><radius>.10</radius></sphere></geometry></collision></link>'))
        world = out/"world.sdf"
        world.write_bytes(ET.tostring(sdf))
        recorder = ContactRecorder()
        fixture = gz.TestFixture(str(world.resolve()))
        fixture.finalize()
        if not fixture.server().run(True, 300, False):
            raise RuntimeError("Contact positive-control fixture stopped early")
        capture = recorder.finish(scratch)
        raw = json.loads(gzip.decompress((scratch/"contact-packets.json.gz").read_bytes()))
        first = next((base64.b64decode(item) for item in raw if decode(base64.b64decode(item))), None)
        if first is None:
            raise ValueError("The drop fixture produced no contact messages. Check the contact plugin topic.")
        event, = decode(first)
        names = {event["collision1"]["name"], event["collision2"]["name"]}
        if names != {"drop_witness::ball::ball_surface","cross_cart::cart::cart_body"} or event["points"] < 1:
            raise ValueError("First contact did not involve the test sphere and cart body")
        prefix = Path(sys.prefix)/"Library"
        compiler = prefix/"bin/protoc.exe"
        schemas = prefix/"share/gz/gz-msgs10/protos"
        text = subprocess.check_output([str(compiler), "-I"+str(schemas), "--decode=gz.msgs.Contacts",
                                        "gz/msgs/contacts.proto"], input=first).decode()
        if not all(name in text for name in names) or "position {" not in text:
            raise ValueError("Independent protobuf decode disagrees with the sensor witness")
        (out/"first-contact.prototxt").write_text(text, encoding="utf-8", newline="\n")
        report = dict(schema="loadwise-crossing-contact-witness/1", step_s=.002, steps=300,
                      message_count=capture["message_count"], contact_count=len(capture["contacts"]),
                      first_contact=event, first_packet_b64=base64.b64encode(first).decode("ascii"),
                      first_packet_sha256=hashlib.sha256(first).hexdigest(),
                      world_sha256=hashlib.sha256(world.read_bytes()).hexdigest(),
                      independent_decoder=subprocess.check_output([str(compiler),"--version"], text=True).strip())
        (out/"witness.json").write_bytes((json.dumps(report,indent=2)+"\n").encode())
        return report


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", required=True, type=Path)
    args = p.parse_args()
    print(measure(args.out)["first_contact"])
