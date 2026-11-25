"""Register the orange shelf strips in the Shipping F photograph using its original depth pass."""
from array import array
import gzip
import math
import sys

from isaac_bridge.shipping_stock_picks import TOLERANCE_M


def shelf_labels(view, slots, fixtures, depth_file):
    width, height = view["dimensions"]
    depth = array("H", gzip.decompress(depth_file.read_bytes()))
    if sys.byteorder != "little":
        depth.byteswap()
    if len(depth) != width*height:
        raise ValueError("Wrong photographic depth resolution")
    m, clip = view["camera_matrix_world"], view["world_to_clip"]
    fx = view["focal_mm"]
    def project(point):
        c = [sum(p*a[j] for p,a in zip(point,clip)) for j in (0,1,3)]
        return ((.5+.5*c[0]/c[2])*width,(.5-.5*c[1]/c[2])*height)
    fixture_map = {f["id"]: f for f in fixtures}
    paths = {}
    for slot in slots:
        fixture = fixture_map[slot["rack_id"]]
        # Physical front strip as drawn by fleet_carton_finish, in factory metres.
        x = slot["center_xyz_m"][0]
        y = fixture["center_xy_m"][1]-fixture["size_m"][1]/2+.008
        z = slot["bottom_m"]-.101
        span, half_h = .38, .056
        corners = [project((x+dx,y,z+dz,1.)) for dz in (half_h,-half_h) for dx in (-span,span)]
        left, right = max(0,math.floor(min(a for a,b in corners))), min(width,math.ceil(max(a for a,b in corners)))
        top, bottom = max(0,math.floor(min(b for a,b in corners))), min(height,math.ceil(max(b for a,b in corners)))
        # The manifest table covers parts of the lower beam. Build only from visible pixels.
        # Merge equal successive scanline spans to keep the SVG paths small.
        bands, last = [], {}
        for py in range(top,bottom):
            sy = (.5-(py+.5)/height)*20.25/fx
            begin, spans = None, []
            for px in range(left,right):
                sx = ((px+.5)/width-.5)*36/fx
                dx,dy,dz = [m[0][j]*sx+m[1][j]*sy-m[2][j] for j in range(3)]
                ray = (y-m[3][1])/dy
                visible = (abs(m[3][0]+dx*ray-x) < span and abs(m[3][2]+dz*ray-z) < half_h
                           and abs(depth[py*width+px]*.001-ray) <= TOLERANCE_M)
                if visible and begin is None:
                    begin = px
                if not visible and begin is not None:
                    spans.append((begin,px))
                    begin = None
            if begin is not None:
                spans.append((begin,right))
            current = {}
            for l,r in spans:
                if r-l < 4:
                    continue
                if (l,r) in last:
                    rect = last[l,r]
                    rect[3] = py+1
                else:
                    rect = [l,py,r,py+1]
                    bands.append(rect)
                current[l,r] = rect
            last = current
        if bands:
            paths[slot["id"]] = " ".join(f"M{l} {t}h{r-l}v{b-t}h{l-r}Z" for l,t,r,b in bands)
    return paths
