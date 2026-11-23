"""Project the reimported STEP geometry into a static exploded view and a guide section."""
import argparse
import hashlib
import html
import json
from pathlib import Path

HERE=Path(__file__).resolve().parent


def render(data,climb=None):
    limits=data["configurations"]
    exploded=limits["exploded"]["components"]
    moving=climb["configurations"]["mid-climb"]["components"] if climb else limits["mid-grade"]["components"]
    ev=(climb or data)["evidence"]
    items=[]

    def text(x,y,value,size=15,color="#21362f",weight=400,anchor="start"):
        items.append(f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" font-weight="{weight}" text-anchor="{anchor}">{html.escape(str(value))}</text>')

    def line(x1,y1,x2,y2,color="#85938b",dashed=False):
        dash='stroke-dasharray="5 4"' if dashed else ''
        items.append(f'<path d="M{x1:.2f} {y1:.2f} L{x2:.2f} {y2:.2f}" fill="none" stroke="{color}" {dash}/>')

    def palette(name):
        if name=="secured_cargo":
            return ("#d69858","#bd7b3e","#a86635")
        if name=="deck":
            return ("#668b85","#386762","#577b76")
        if "slider" in name:
            return ("#efb03c","#c88720","#d89a2a")
        return ("#c5ceca","#81948c","#95a69d")

    # Orthographic isometric camera in deck coordinates. Positive x projects right, y left, z up.
    def iso(x,y,z):
        return 310+.32*(.8660254*x-.8660254*y),346+.32*(.5*x+.5*y-z)

    def face(points,color):
        contour=" ".join(f"{a:.2f},{b:.2f}" for a,b in points)
        items.append(f'<polygon points="{contour}" fill="{color}" stroke="#384940" stroke-width=".8" stroke-linejoin="round"/>')

    def draw_part(name,part):
        x0,y0,z0,x1,y1,z1=part["bounds_mm"]
        if name.startswith("wheel_"):
            x,y=iso(*part["geometric_centroid_mm"])
            # The projection uses a conventional cabinet-like vertical scale. Balls are drawn as
            # round symbols and the STEP file retains their exact B-rep spherical surfaces.
            r=(x1-x0)*.15
            items.append(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="{r:.2f}" fill="#414c46" stroke="#25372d" stroke-width="1.5"/>')
            return
        col=palette(name)
        for coords,ink in [([(x0,y1,z0),(x1,y1,z0),(x1,y1,z1),(x0,y1,z1)],col[1]),
                           ([(x1,y0,z0),(x1,y1,z0),(x1,y1,z1),(x1,y0,z1)],col[2]),
                           ([(x0,y0,z1),(x1,y0,z1),(x1,y1,z1),(x0,y1,z1)],col[0])]:
            face([iso(*p) for p in coords],ink)

    text(34,46,"Two-axle suspension",34,weight=600)
    slope="ascent" if climb else "descent"
    text(34,75,"Gazebo rolling "+slope+"   /   assembly and strut section",17)
    line(34,94,1038,94,"#334b3d");line(599,112,599,586)
    text(34,130,"Exploded assembly",21,weight=600)
    text(34,153,"Cargo, deck, carriers and four spherical tire contacts",14)
    # Depth-sort the actual occurrence centers. Guides can be partially occluded by the deck.
    for name,part in sorted(exploded.items(),key=lambda kv:sum(kv[1]["geometric_centroid_mm"])):
        draw_part(name,part)

    text(622,130,"Mid-grade strut section",21,weight=600)
    text(622,153,"Deck-fixed view · cut along x–z through each guide",14)
    text(719,211,"REAR",14,weight=600,anchor="middle")
    text(939,211,"FRONT",14,weight=600,anchor="middle")
    for end,cx in [("rear",719),("front",939)]:
        axle=moving[end+"_axle"]["geometric_centroid_mm"]
        def screen(x,z):
            return cx+(x-axle[0])*1.20,251-z*1.15
        def section(name,fill):
            x0,_,z0,x1,_,z1=moving[name]["bounds_mm"]
            sx,sy=screen(x0,z1)
            items.append(f'<rect x="{sx:.3f}" y="{sy:.3f}" width="{(x1-x0)*1.20:.3f}" height="{(z1-z0)*1.15:.3f}" fill="{fill}" stroke="#36483f"/>')
        deck_bottom=moving["deck"]["bounds_mm"][2]
        _,py=screen(axle[0],deck_bottom)
        items.append(f'<rect x="{cx-57}" y="{py-15:.1f}" width="114" height="15" fill="#638981" stroke="#344f43"/>')
        for tag in ("aft","forward"):
            section("illustrative_"+end+"_guide_"+tag,"#9aaca3")
        section("illustrative_"+end+"_slider","#d99a32")
        section(end+"_axle","#6e877c")
        _,neutral=screen(axle[0],limits["nominal"]["components"][end+"_axle"]["geometric_centroid_mm"][2])
        line(cx-68,neutral,cx+68,neutral,"#6c7b70",True)
        _,actual=screen(axle[0],axle[2])
        line(cx+31,actual,cx+60,actual)
        line(cx+49,neutral,cx+49,actual)
        text(cx,542,f'{ev[end+"_travel_mm"]:+.2f} mm',19,weight=600,anchor="middle")
    text(622,574,"Dashed lines mark the neutral axle centers.",14)
    line(34,606,1038,606,"#334b3d")
    text(34,635,f'Host Gazebo sample at {ev["sim_time_s"]:.2f} s, deck x = {ev["deck_x_m"]:.3f} m. Positive travel extends the carrier below the deck.',15)
    text(34,662,"Gold sliders and open guides illustrate the prismatic joints. Manufacturing details and actuator design are open.",14)
    caption=("The exploded STEP assembly is at left. Two cuts at right show rear extension and front retraction on the measured ascent."
             if climb else "The exploded STEP assembly is at left. Two cuts at right show rear retraction and front extension on the measured descent.")
    return ('<svg xmlns="http://www.w3.org/2000/svg" width="1072" height="685" viewBox="0 0 1072 685" role="img" aria-labelledby="title desc">\n'
            '<title id="title">Two-axle rolling suspension assembly and strut section</title>'
            f'<desc id="desc">{caption}</desc>\n'
            '<rect width="1072" height="685" fill="#f8f7ee"/><g font-family="Arial, Helvetica, sans-serif">\n'
            +'\n'.join(items)+'\n</g></svg>\n')


if __name__=="__main__":
    args=argparse.ArgumentParser(description=__doc__)
    args.add_argument("--check",action="store_true")
    args.add_argument("--climb",action="store_true")
    cfg=args.parse_args()
    receipt=json.loads((HERE/"roundtrip.json").read_bytes())
    folder=HERE/"climb" if cfg.climb else HERE
    climbing=json.loads((folder/"roundtrip.json").read_bytes()) if cfg.climb else None
    receipts=[(HERE,receipt)]
    if climbing:
        receipts.append((folder,climbing))
    source_digests={}
    for base,r in receipts:
        source_digests.update({base/c["file"]:c["sha256"] for c in r["configurations"].values()})
        source_digests.update({HERE.parents[1]/name:sha for name,sha in r["evidence"]["input_sha256"].items()})
    if any(hashlib.sha256(path.read_bytes()).hexdigest()!=sha for path,sha in source_digests.items()):
        raise SystemExit("STEP or source run differs from the files used to draw the section")
    content=render(receipt,climbing)
    target=folder/"section.svg"
    if cfg.check:
        if target.read_text(encoding="utf-8")!=content:
            raise SystemExit("Drawing differs from imported STEP geometry")
    else:
        target.write_text(content,encoding="utf-8",newline="\n")
