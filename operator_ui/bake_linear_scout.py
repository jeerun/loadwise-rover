"""Author the industrial linear-foot Scout's link-local presentation geometry."""
import argparse
import gzip
import json
import math
from pathlib import Path

from operator_ui.bake_industrial_scout import ROOT, matrix, mesh_from_faces, produced_boxes, radial, sha
from scripts.provenance import source_sha256


SOURCE = ROOT / "results/industrial-linear-hop/active-1ms"
PARENT = ROOT / "results/scout-industrial-grip/mechanism.json.gz"
OUTPUT = SOURCE.parent / "production-mechanism.json.gz"


def shell_rings(sections):
    """Loft rounded clipped corners through the pan's successive pressings."""
    rings = []
    for z, x, y, cx, cy in sections:
        ring = []
        for sx, sy, start in ((1,1,0),(-1,1,90),(-1,-1,180),(1,-1,270)):
            for step in range(7):
                a = math.radians(start + 15 * step)
                ring.append((sx * (x-cx) + cx*math.cos(a), sy*(y-cy) + cy*math.sin(a), z))
        rings.append(ring)
    surface = mesh_from_faces([list(reversed(rings[0])), rings[-1]])
    for bottom, top in zip(rings,rings[1:]):
        faces=[]
        for i in range(len(top)):
            j=(i+1)%len(top)
            faces.append([bottom[i], bottom[j], top[j], top[i]])
        band=mesh_from_faces(faces)
        face_normals=[band["normals"][i*12:i*12+3] for i in range(len(faces))]
        # The press die is continuously radiused around each horizontal
        # corner. Each change in draft and both horizontal caps remain crisp.
        for i,normal in enumerate(face_normals):
            for corner,neighbour in enumerate((i-1,(i+1)%len(faces),(i+1)%len(faces),i-1)):
                other=face_normals[neighbour]
                if sum(a*b for a,b in zip(normal,other))<math.cos(math.radians(30)):continue
                n=[a+b for a,b in zip(normal,other)];length=math.sqrt(sum(a*a for a in n))
                k=12*i+3*corner
                band["normals"][k:k+3]=[round(a/length,8) for a in n]
        at=len(surface["positions"])//3
        surface["positions"].extend(band["positions"]);surface["normals"].extend(band["normals"])
        surface["indices"].extend(at+i for i in band["indices"])
    return surface


def bake():
    receipt=json.loads((SOURCE/"receipt.json").read_bytes())
    physical=json.loads((SOURCE/"geometry.json").read_bytes())
    assert receipt["model"]=="industrial-scout-linear-foot-v1" and receipt["enabled"]
    assert receipt["outcome"]["whole_machine_airborne"] and receipt["outcome"]["terminal_balance"]
    for name in ("world.sdf","geometry.json","frames.ndjson.gz"):
        assert sha(SOURCE/name)==receipt["recorded_sha256"][name]
    assert physical["world_sha256"]==sha(SOURCE/"world.sdf")
    shapes={link["name"]:link["visuals"] for link in physical["links"]}
    assert shapes["body"][0]["size"]==[.38,.544,.33] and shapes["body"][0]["pose"][2]==.185
    for side in ("left","right"):
        assert shapes[side][0]["radius"]==.120 and shapes[side][0]["length"]==.090
        assert shapes[side+"_foot"][0]["size"]==[.104,.076,.016]
    art=json.loads(gzip.decompress(PARENT.read_bytes()))
    parts=art["instances"]
    keep_body={"Fixed formed steel wheel guard","Stepped mudguard bracket","Shoulder cover hardpoint","Foot fastener"}
    art["instances"]=[p for p in parts if (p["link"] in shapes and p["link"] not in ("left","right","body")) or
                       (p["link"]=="body" and p["part"] in keep_body) or
                       (p["link"] in ("left","right") and p["part"] in ("Moulded industrial cylindrical tyre","Closed powder coated wheel center"))]
    geo,mats=art["geometry"],art["materials"]
    finishes={
        "ceramic":("Storm enamel","526969",.40,.41),"graphite":("Textured impact graphite","28383a",.55,.25),
        "inlay":("Fireclay anodized strip","cf773a",.41,.60),"visor":("Smoked sapphire window","162b30",.17,.40),
        "optical":("Coated imager objective","426c72",.12,.44),"brass":("Hard anodized bearing","b48b50",.35,.69),
        "shoe":("Moulded tread compound","262c2c",.83,.015),"light":("Frosted marker","f5d6a7",.32,.07),
    }
    for k,(name,h,rough,metal) in finishes.items():
        mats[k]=dict(name=name,color_srgb=[int(h[i:i+2],16)/255 for i in (0,2,4)],roughness=rough,metalness=metal,
                     emissive=[.42,.22,.07] if k=="light" else [0,0,0])

    def add(link,part,g,material,center=(0,0,0),scale=(1,1,1),axis="Y"):
        art["instances"].append(dict(link=link,part=part,geometry=g,material=material,matrix=matrix(*center,scale,axis)))

    def box(link,part,pt,size,mat,bevel=.0014,corner=.003):
        key="linear_box_"+str((*size,bevel,corner))
        if key not in geo:geo[key]=produced_boxes(*size,bevel,corner)
        add(link,part,key,mat,pt)

    def cyl(link,part,pt,r,t,mat,axis="Y",hex_head=False):
        add(link,part,"servo_socket" if hex_head else "round_boss",mat,pt,(r,t,r),axis)

    def ring(part,spec,material):
        geo[part]=shell_rings(spec);add("body",part,part,material)

    ring("Stamped lower armature",[(.027,.147,.218,.023,.038),(.038,.159,.240,.028,.040),
         (.077,.182,.261,.042,.060),(.094,.184,.263,.040,.058),(.100,.175,.258,.034,.054)],"graphite")
    ring("Floating perimeter rubbing belt",[(.082,.179,.259,.040,.058),(.089,.190,.271,.047,.073),
         (.104,.190,.271,.047,.073),(.116,.181,.263,.042,.066)],"shoe")
    ring("Sculpted equipment nacelle",[(.110,.167,.248,.040,.061),(.129,.178,.263,.048,.072),
         (.151,.180,.266,.046,.075),(.256,.171,.259,.039,.071),(.277,.158,.249,.042,.064)],"ceramic")
    ring("Overhanging formed service brow",[(.261,.164,.251,.041,.066),(.271,.182,.264,.046,.071),
         (.282,.188,.268,.048,.072),(.301,.184,.265,.045,.070),(.328,.160,.242,.037,.059),
         (.338,.152,.229,.033,.051)],"graphite")
    ring("Inset chamfered service deck",[(.324,.155,.234,.034,.052),(.333,.158,.236,.036,.052),
         (.346,.148,.223,.032,.046)],"ceramic")
    # The lower skid is a separate drawn tray. Its visible angled returns
    # follow the front/rear casting instead of wrapping the tyre swept area.
    ring("Press-formed belly skid",[(.020,.138,.190,.040,.047),(.025,.149,.209,.038,.048),
         (.047,.164,.225,.033,.055),(.066,.177,.240,.037,.057),(.073,.177,.240,.037,.057)],"iron")
    for sign in (-1,1):
        def lip(z):
            return sign*(.150+(z-.025)*.65)
        # Pressing is narrower at the bottom; the two raised edges catch a
        # grazing highlight at normal 720p review distances.
        outline=[(-.151,.033),(.151,.033),(.174,.046),(.174,.062),
                 (.159,.069),(-.159,.069),(-.174,.062),(-.174,.046)]
        plates=[[(lip(z)+sign*offset,y,z) for y,z in outline] for offset in (.002,.006)]
        g="Pressed maintenance plate "+str(sign)
        inner,outer=plates
        faces=[inner[::-1],outer]
        for j in range(len(outline)):
            n=(j+1)%len(outline)
            faces.append([inner[j],inner[n],outer[n],outer[j]])
        geo[g]=mesh_from_faces(faces if sign>0 else [f[::-1] for f in faces])
        add("body","Detachable formed skid face",g,"rim")
        for y in (-.143,-.071,0,.071,.143):
            box("body","Pressed skid stiffening land",(lip(.052)+sign*.007,y,.052),(.006,.013,.027),"graphite",.0012,.002)
        for y in (-.140,.140):
            cyl("body","Recessed skid retainer",(lip(.062)+sign*.009,y,.062),.0047,.0025,"silver","X",True)
    # The two faces differ: stereo ranging and a wide visor at the nose, a
    # service latch and protected cooling channels at the rear.
    for sign in (-1,1):
        for side in (-1,1):
            box("body","Brow edge return",(.165*sign,.174*side,.283),(.027,.068,.014),"inlay",.002,.008)
            box("body","Side service belt",(0,.259*side,.145),(.156,.012,.013),"inlay",.0014,.003)
        if sign==1:
            box("body","Recessed front visor surround",(.177,0,.209),(.019,.371,.081),"graphite",.003,.009)
            box("body","Polarized stereo visor",(.185,0,.213),(.007,.343,.060),"visor",.0015,.003)
            for side in (-1,1):
                for radius,depth,x,mat in ((.019,.003,.188,"iron"),(.014,.002,.1892,"rim"),(.011,.0014,.190,"optical"),(.006,.001,.1906,"visor")):
                    cyl("body","Stereo optical assembly",(x,.115*side,.211),radius,depth,mat,"X")
                box("body","Frosted white position light",(.185,.189*side,.267),(.009,.046,.008),"light",.001,.002)
        else:
            box("body","Recessed battery cassette",(-.172,0,.201),(.018,.348,.108),"graphite",.003,.008)
            box("body","Service cover inset",(-.180,0,.202),(.009,.316,.087),"ceramic",.0015,.005)
            for k in range(9):
                box("body","Vent louvre return",(-.185,-.111+.027*k,.207),(.006,.009,.039),"iron",.001,.002)
            for side in (-1,1):
                box("body","Rear service latch",(-.185,.139*side,.192),(.006,.017,.044),"brass",.001,.003)
                box("body","Rear running lamp",(-.182,.170*side,.268),(.009,.042,.008),"light",.001,.002)
    # Preserve original optical signature, repositioned onto a solid panel
    # directly below the nose's common sensor visor.
    for p in parts:
        if p["part"]=="Enclosure maker mark":
            tr=list(p["matrix"]);tr[12]=.1805;tr[13]-=.114;tr[14]-=.062
            art["instances"].append({**p,"matrix":tr,"material":"ivory"})
    for s in (-1,1):
        for x in (-.089,.041):
            box("body","Sealed deck inspection insert",(x,s*.128,.343),(.050,.095,.006),"iron",.0008,.008)
            for dx in (-.018,.018):
                cyl("body","Captive flush deck screw",(x+dx,s*.125,.3465),.0035,.001,"silver","Z",True)

    geo["tapered_drive_dish"]=radial([(-.022,0),(-.022,.072),(-.016,.077),(.014,.077),(.020,.074),
                                      (.021,.068),(.012,.061),(.004,.037),(.013,.025),(.013,0)],96)
    for side,link in ((1,"left"),(-1,"right")):
        # Revolved disc carries six actual cast spokes and a sealed center hub.
        add(link,"Turned outer wheel dish","tapered_drive_dish","rim",(0,side*.022,0),(1,side,1))
        for k in range(6):
            a=2*math.pi*k/6
            x,z=.047*math.cos(a),.047*math.sin(a)
            dims=(.055,.009,.013);key="Ribbed forged spoke"
            if key not in geo:geo[key]=produced_boxes(*dims,.0015,.003)
            m=matrix(x,side*.040,z);m[0],m[2],m[8],m[10]=math.cos(a),math.sin(a),-math.sin(a),math.cos(a)
            art["instances"].append(dict(link=link,part=key,geometry=key,material="graphite",matrix=m))
            bx,bz=.0635*math.cos(a),.0635*math.sin(a)
            cyl(link,"Wheel lug washer",(bx,side*.044,bz),.006,.002,"iron")
            cyl(link,"Captive six-point lug",(bx,side*.045,bz),.0042,.003,"silver",hex_head=True)
        cyl(link,"Drive bearing seal",(0,side*.044,0),.026,.005,"brass")
        cyl(link,"Hub marker inset",(0,side*.0455,0),.017,.003,"graphite")
        cyl(link,"Drive spindle cap",(0,side*.046,0),.009,.002,"silver",hex_head=True)

        # Anchor optical guide rails and drive pod to the chassis. Only the
        # actual prismatic shaft, its retainer and sole travel with the foot.
        ym=side*.423
        box("body","Suspended bridge casting",(0,side*.346,.185),(.094,.173,.044),"graphite",.004,.011)
        for x in (-.041,.041):
            face=math.copysign(1.,x)
            box("body","Recessed channel bed",(x-face*.006,ym,.119),(.014,.069,.202),"graphite",.002,.005)
            for dy in (-.025,.025):
                box("body","Machined U guide cheek",(x+face*.003,ym+dy,.119),(.022,.018,.202),"rim",.0022,.0035)
                box("body","Polished wear edge",(x+face*.014,ym+dy,.112),(.002,.006,.151),"silver",.0005,.001)
            box("body","Guide pocket wear insert",(x+face*.002,ym,.108),(.004,.022,.152),"iron",.0008,.003)
            # Removable warm-enamel inspection door covers only the service
            # end of the channel. The sliding witness faces remain exposed.
            box("body","Access cover gasket",(x+face*.013,ym,.180),(.004,.057,.065),"graphite",.001,.004)
            box("body","Orange guide access cover",(x+face*.015,ym,.180),(.004,.052,.058),"inlay",.001,.004)
            for dy in (-.018,.018):
                cyl("body","Service cover fastener",(x+face*.018,ym+dy,.201),.003,.002,"iron","X",True)
            for z in (.041,.120):
                cyl("body","Counterbored guide fixing",(x+face*.005,ym,z),.0055,.003,"silver","X",True)
        box("body","Servo gearhead lower shoulder",(0,ym,.225),(.110,.080,.016),"graphite",.002,.007)
        box("body","Sealed servo motor cover",(0,ym,.241),(.107,.079,.036),"ceramic",.004,.010)
        box("body","Gearhead indexed lid",(0,ym,.256),(.095,.070,.008),"graphite",.001,.006)
        for x in (-.034,.034):
            for dy in (-.020,.020):
                cyl("body","Servo cover fixing",(x,ym+dy,.260),.0035,.002,"silver","Z",True)
        for x in (-.022,-.011,0,.011,.022):
            box("body","Gearhead cooling rib",(x,ym,.260),(.003,.034,.003),"rim",.0004,.001)
        box("body","Stroke datum insert",(.041,ym+side*.037,.159),(.011,.003,.031),"inlay",.0005,.001)
        foot=link+"_foot"
        box(foot,"Reciprocating machined slide",(0,0,.015),(.037,.032,.174),"silver",.002,.004)
        box(foot,"Slide wear face",(0,side*.016,.011),(.024,.002,.150),"iron",.0006,.002)
        box(foot,"Forged sole retainer",(0,0,-.0755),(.102,.074,.007),"ceramic",.001,.006)
        box(foot,"Elastomer sole web",(0,0,-.0795),(.101,.074,.009),"shoe",.001,.006)
        for x in (-.038,-.019,0,.019,.038):
            box(foot,"Floor contact land",(x,0,-.0855),(.015,.070,.005),"shoe",.0008,.003)

    assert {p["link"] for p in art["instances"]}==set(shapes)-{"floor"}
    assert all(p["geometry"] in geo and p["material"] in mats for p in art["instances"])
    for field,lookup in (("geometry",geo),("materials",mats)):
        used={p["geometry" if field=="geometry" else "material"] for p in art["instances"]}
        art[field]={k:v for k,v in lookup.items() if k in used}
    art.pop("case_size_m")
    art.update(model_id=receipt["model"],run_id=receipt["run_id"],source_receipt_sha256=sha(SOURCE/"receipt.json"),
               source_geometry_sha256=sha(SOURCE/"geometry.json"),source_world_sha256=sha(SOURCE/"world.sdf"),
               source_poses_sha256=sha(SOURCE/"frames.ndjson.gz"),source_mesh_sha256=sha(PARENT),
               sources_sha256_lf={p:source_sha256(ROOT/p) for p in ("operator_ui/bake_linear_scout.py","operator_ui/bake_industrial_scout.py")},
               decision_owner="Host reference in the plate source. Native wheel replay uses the same geometry.",
               hand_owner="Host simulation holds neutral arms and drives both finite linear feet.",
               replaces={k:[s["name"] for s in values] for k,values in shapes.items() if k!="floor"})
    return json.dumps(art,sort_keys=True,separators=(",",":"),allow_nan=False).encode()


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--check",action="store_true")
    args=cli.parse_args()
    baked=bake()
    if args.check:
        # Only floats may vary between libm builds. Keys, strings, source
        # hashes, references, counts and vertex order must still match.
        def compare(a,b):
            if type(a) is not type(b):return False
            if isinstance(a,dict):return a.keys()==b.keys() and all(compare(v,b[k]) for k,v in a.items())
            if isinstance(a,list):return len(a)==len(b) and all(compare(x,y) for x,y in zip(a,b))
            if isinstance(a,float):return math.isfinite(a) and math.isfinite(b) and abs(a-b)<=1e-12
            return a==b
        assert compare(json.loads(gzip.decompress(OUTPUT.read_bytes())),json.loads(baked)),"Rebake the linear-foot presentation tooling"
    else:OUTPUT.write_bytes(gzip.compress(baked,compresslevel=9,mtime=0))
    print(OUTPUT.name,sha(OUTPUT))
