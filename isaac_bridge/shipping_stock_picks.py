"""Front-face photo picking resolved against the same-shutter RTX camera depth."""
from array import array
import gzip
import hashlib
import json
import math
import sys

TOLERANCE_M = .004
PRINT_OFFSET_M = .002

def max_rectangle(mask):
    """Largest pixel-aligned all-true rectangle; return exclusive right and bottom."""
    h,w=mask.shape
    heights=[0]*(w+1);best=(0,None)
    for y,row in enumerate(mask):
        for x in range(w):
            heights[x]=heights[x]+1 if row[x] else 0
        stack=[]
        for x,height in enumerate(heights):
            start=x
            while stack and stack[-1][1]>height:
                start,old=stack.pop();area=(x-start)*old
                if area>best[0]:best=(area,(start,y+1-old,x,y+1))
            if height and (not stack or stack[-1][1]<height):stack.append((start,height))
    return best[1]

def photographic_picks(np,slots,matrix,projection,focal,dim,packed):
    width,height=dim;eye=matrix[3,:3];right,up,back=matrix[:3,:3];items=[]
    for slot in slots:
        center=np.asarray(slot["center_xyz_m"]);half=np.asarray(slot["size_m"])/2
        left,front,base=center-half;end,_,top=center+half;front-=PRINT_OFFSET_M
        corners=np.array([[left,front,top,1],[end,front,top,1],[end,front,base,1],[left,front,base,1]])
        clip=corners@projection;uv=(.5+clip[:,:2]/clip[:,3,None]*[.5,-.5])*dim
        x0,y0=np.maximum(np.floor(uv.min(0)),0).astype(int);x1,y1=np.minimum(np.ceil(uv.max(0)),dim).astype(int)
        yy,xx=np.mgrid[y0:y1,x0:x1]
        horizontal=((xx+.5)/width-.5)*36/focal;vertical=(.5-(yy+.5)/height)*20.25/focal
        ray=horizontal[:,:,None]*right+vertical[:,:,None]*up-back
        z=(front-eye[1])/ray[:,:,1];points=eye+z[:,:,None]*ray
        # Margin of 4 mm guards the edge texels and the 2 mm wrap on neighboring faces.
        interior=(points[:,:,0]>left+.004)&(points[:,:,0]<end-.004)&(points[:,:,2]>base+.004)&(points[:,:,2]<top-.004)
        actual=packed[y0:y1,x0:x1]*.001
        valid=interior&(actual>0)&(np.abs(actual-z)<=TOLERANCE_M)
        candidate=max_rectangle(valid);poly=[];count=0;drange=[]
        if candidate:
            x,y,r,b=candidate;x+=2;y+=2;r-=2;b-=2
            if min(r-x,b-y)>=8:
                patch=actual[y:b,x:r];count=patch.size;drange=[round(float(patch.min()),3),round(float(patch.max()),3)]
                poly=[[int(x+x0),int(y+y0)],[int(r+x0),int(y+y0)],[int(r+x0),int(b+y0)],[int(x+x0),int(b+y0)]]
        items.append(dict(id=slot["id"],center_xyz_m=slot["center_xyz_m"],size_m=slot["size_m"],visible=bool(poly),
                          front_corners_px=uv.round(4).tolist(),pick_polygon_px=poly,depth_range_m=drange,
                          verified_pixels=count,matched_face_pixels=int(valid.sum()),projected_interior_pixels=int(interior.sum())))
    return dict(schema="loadwise-shipping-stock-photo-picks/1",width=width,height=height,origin="top-left",items=items,
                depth_unit_m=.001,depth_encoding="row-major little-endian unsigned 16-bit millimetres, 0 means no hit",
                depth_annotator="distance_to_image_plane",max_depth_error_m=TOLERANCE_M,printed_face_offset_m=PRINT_OFFSET_M,
                method="Project the actual printed south face through the OpenUSD shutter. Accept only the interior pixels whose camera-plane depth agrees with its ray intersection. Inset the largest solid rectangle by two further pixels.")

def verify_picks(folder,view,slots):
    """Reproject corners from the USD matrix and check EVERY selectable pixel using only Python."""
    from isaac_bridge.capture_square_factory import require,sha
    path=folder/view["picks_file"];r=json.loads(path.read_bytes());width,height=view["dimensions"]
    require(sha(path)==view["picks_sha256"] and r["image_sha256"]==view["sha256"] and (r["width"],r["height"])==(width,height)
            and r["schema"]=="loadwise-shipping-stock-photo-picks/1" and r["depth_annotator"]=="distance_to_image_plane"
            and r["max_depth_error_m"]==TOLERANCE_M and r["origin"]=="top-left","Different picking or optical registration")
    dep=folder/r["depth_file"];require(sha(dep)==r["depth_sha256"],"Different camera depth file")
    depth=array("H");depth.frombytes(gzip.decompress(dep.read_bytes()))
    if sys.byteorder!="little":depth.byteswap()
    require(len(depth)==width*height,"Depth resolution differs")
    m=view["camera_matrix_world"];clip=view["world_to_clip"];fx=view["focal_mm"];used=set()
    require(len(slots)==len(r["items"])==30,"Thirty original carton addresses required")
    for slot,q in zip(slots,r["items"]):
        require(all(q[k]==slot[k] for k in ("id","center_xyz_m","size_m")),"Carton geometry differs")
        x,y,z=q["center_xyz_m"];w,d,h=q["size_m"];front=y-d/2-PRINT_OFFSET_M
        for (cx,cz),projected in zip(((x-w/2,z+h/2),(x+w/2,z+h/2),(x+w/2,z-h/2),(x-w/2,z-h/2)),q["front_corners_px"]):
            point=(cx,front,cz,1);t=[sum(point[i]*clip[i][j] for i in range(4)) for j in range(4)]
            require(abs(projected[0]-(.5+.5*t[0]/t[3])*width)<.001 and abs(projected[1]-(.5-.5*t[1]/t[3])*height)<.001,"Carton face projection differs")
        poly=q["pick_polygon_px"]
        if not poly:
            require(not q["visible"] and q["verified_pixels"]==0,"Occluded carton has active hotspot");continue
        (l,t),(rt,t2),(rgt,b),(l2,b2)=poly
        require(q["visible"] and t==t2 and rt==rgt and b==b2 and l==l2 and 0<=l<rt<=width and 0<=t<b<=height
                and q["verified_pixels"]==(rt-l)*(b-t) and q["matched_face_pixels"]>=q["verified_pixels"],"Invalid hotspot")
        for other in used:require(rt<=other[0] or other[2]<=l or b<=other[1] or other[3]<=t,"Overlapping active hotspots")
        used.add((l,t,rt,b))
        for px,py in ((l,t),(rt-1,t),(rt-1,b-1),(l,b-1)):
            hx=((px+.5)/width-.5)*36/fx;vy=(.5-(py+.5)/height)*20.25/fx
            direction=[m[0][j]*hx+m[1][j]*vy-m[2][j] for j in range(3)]
            expected=(front-m[3][1])/direction[1]
            require(abs(m[3][0]+direction[0]*expected-x)<w/2 and abs(m[3][2]+direction[2]*expected-z)<h/2,"Active pixel outside carton")
        lo=hi=None
        for py in range(t,b):
            vy=(.5-(py+.5)/height)*20.25/fx;vertical=m[1][1]*vy-m[2][1]
            for px in range(l,rt):
                hx=((px+.5)/width-.5)*36/fx;expected=(front-m[3][1])/(m[0][1]*hx+vertical)
                mm=depth[py*width+px]
                if mm==0 or abs(mm*.001-expected)>TOLERANCE_M:raise ValueError("Foreground blocks active photo pixel "+q["id"])
                lo=mm if lo is None else min(lo,mm);hi=mm if hi is None else max(hi,mm)
        require([round(lo*.001,3),round(hi*.001,3)]==q["depth_range_m"],"Hotspot depth range differs")
    print(f"PASS {len(used)} visible carton hotspots, every active pixel checked against same-shutter depth")
