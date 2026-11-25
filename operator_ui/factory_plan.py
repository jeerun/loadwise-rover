"""Project the registered factory furniture into the orthographic floor survey."""
import gzip
import hashlib
import itertools
import json


def factory_plan(path,scout):
    original=path.read_bytes()
    layout=json.loads(gzip.decompress(original))
    boxes={}
    for key,g in layout["geometry"].items():
        v=g["positions"]
        boxes[key]=list(itertools.product(*[(min(v[i::3]),max(v[i::3])) for i in range(3)]))
    marks=[]
    for instance in layout["instances"]:
        if "hall" not in instance["views"]:
            continue
        matrix=instance["matrix"]
        transformed=[[sum(matrix[4*j+i]*p[j] for j in range(3))+matrix[12+i] for i in range(3)]
                     for p in boxes[instance["geometry"]]]
        low=list(map(min,zip(*transformed)));high=list(map(max,zip(*transformed)))
        dx,dy,dz=[b-a for a,b in zip(low,high)]
        if high[2]<.07 or low[2]>3.3 or dx*dy<.025 or dx*dy>23 or dz<.012:
            continue
        marks.append([round(v,3) for v in [*low[:2],dx,dy,high[2]]])
    shot=layout["sources"]["inspection"]
    row=scout["frames"][shot["frame"]]
    if abs(row[0]-shot["simulation_s"])>1e-8 or shot["run_id"]!=scout["mission"]:
        raise ValueError("Scout frame and floor survey differ")
    body=shot["link_matrices"]["body"]
    shift=[round(body[12+i]-row[1][scout["links"].index("body")][i],6) for i in (0,1)]
    return dict(scout_origin_xy_m=shift,footprints=sorted(marks,key=lambda row:row[4]),anchors=layout["anchors"],
                scene_sha256=hashlib.sha256(original).hexdigest())
