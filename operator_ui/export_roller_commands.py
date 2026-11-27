"""Export the offline RT1 controller replay from the original guest journals."""
import argparse
import gzip
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from runtime.rail_loading_zones import RESULT, STOCK, audit, read, require

PAGE = ROOT/"submission/Roller-Commands.html"
TEMPLATE = ROOT/"operator_ui/static/roller_commands.html"


def render():
    checked=audit(RESULT)
    receipt=read(RESULT/"native.json")
    require(checked==read(RESULT/"audit.json"),"The native archive failed its audit")
    stock={c["cargo_id"]:c["contents"] for c in read(STOCK)["cartons"]}
    cases=[]
    for name,case in receipt["cases"].items():
        with gzip.open(RESULT/case["journal"],"rt",encoding="ascii") as stream:
            packets=[json.loads(line) for line in stream]
        cases.append(dict(id=name,packets=packets,hash=case["sha256"],ready=case["ready"],
                          units=[dict(**s,contents=stock.get(s["unit_id"],"Secured parts bin"),
                                      height=receipt["carton_fit"][s["unit_id"]]["loaded_height_m"]
                                      if s["unit_id"] in stock else None)
                                 for s in checked[name]["secured"]]))
    data=dict(cases=cases,guest=receipt["guest_identity"],elf=receipt["guest_elf_sha256"],
              model=receipt["build"]["model"],spec=receipt["model"],start=receipt["started_utc"])
    encoded=json.dumps(data,separators=(",",":"),allow_nan=False).replace("<","\\u003c")
    return TEMPLATE.read_text(encoding="utf-8").replace("__ZONE_RECORDS__",encoded)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check",action="store_true")
    parser.add_argument("--out",type=Path,default=PAGE)
    args=parser.parse_args()
    document=render().encode()
    if args.check:
        require(args.out.read_bytes()==document,"Regenerate the RT1 command page")
    else:
        args.out.write_bytes(document)
    print(f"{len(document):,} bytes, self-contained RT1 roller command replay.")
