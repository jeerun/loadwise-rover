"""Exercise the archival verifier against re-signed, deliberately corrupted scratch copies."""
import gzip
import json
import shutil
import tempfile
from pathlib import Path

from runtime.rail_loading_zones import RESULT, audit, read, require, save, sha


def tamper(out, case, edit, expected):
    receipt = read(out/"native.json")
    record = receipt["cases"][case]
    journal = out/record["journal"]
    with gzip.open(journal,"rt",encoding="ascii") as stream:
        packets = [json.loads(line) for line in stream]
    edit(packets)
    with gzip.open(journal,"wt",encoding="ascii") as stream:
        for packet in packets:
            stream.write(json.dumps(packet)+"\n")
    record["sha256"] = sha(journal)
    save(out/"native.json",receipt)
    try:
        audit(out)
    except ValueError as exc:
        require(str(exc)==expected, f"Wrong reason for rejecting changed data: {exc}")
    else:
        raise ValueError("Re-signed inconsistent journal was accepted")


def change(packets, reason, column, field, value):
    row=next(r for r in packets if r[1].split()[2]==reason)
    cells=row[column].split()
    cells[field]=value
    row[column]=" ".join(cells)


def main():
    require(audit(RESULT)==read(RESULT/"audit.json"), "Original journal failed")
    cases=[
        ("INDEX",0,4,"0.05","Load jumped into the indexing study"),
        ("SECURED",0,10,"0","Unit declared secure before the observed stopped latch"),
        ("PATH_OCCUPIED",1,3,"0.3","Held request moved the drive"),
    ]
    with tempfile.TemporaryDirectory(prefix="lw-rail-zone-audit-") as directory:
        for i,(reason,column,field,value,expected) in enumerate(cases):
            copy=Path(directory)/str(i)
            shutil.copytree(RESULT,copy)
            tamper(copy,"three_cartons_on_freight_carriers",
                   lambda rows: change(rows,reason,column,field,value),expected)
    print("Verified both native journals. Rejected teleported entry, false latch and moving occupied zone.")


if __name__=="__main__":
    main()
