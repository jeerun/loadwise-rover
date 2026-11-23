"""Plot the matched native QNX experiment. Render with Python 3 and Pillow 12.1.1.

From the repository root:
    python -m pip install Pillow==12.1.1  # in a project-local environment
    python gazebo_bridge/plot_tradeoff.py

Inputs: sim/profiles.json and results/qnx_curved_replicates/comparison.json.
"""
import argparse
import json
from pathlib import Path
import sys

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from sim.parameters import PROFILES, SPEC, parameters

RUNS = ROOT / "results/qnx_curved_replicates"
LABELS = {"low_centered": ("Low", "centered"), "raised_centered": ("Raised", "centered"),
          "raised_offset": ("Raised", "offset")}
PAPER, INK, SECONDARY = "#FAFAF7", "#172D31", "#40565A"
TEAL, WARM, CARGO = "#006A63", "#AA4020", "#E8AE59"
GRID, EDGE = "#D1DBD6", "#92A49F"
SCALE = 2


def font(size, bold):
    names = (("segoeuib.ttf", "DejaVuSans-Bold.ttf") if bold else ("segoeui.ttf", "DejaVuSans.ttf"))
    for name in names:
        try:
            return ImageFont.truetype(name, round(size * SCALE))
        except OSError:
            continue
    return ImageFont.load_default(size=round(size * SCALE))


def figure():
    image = Image.new("RGB", (680 * SCALE, 875 * SCALE), PAPER)
    draw = ImageDraw.Draw(image)
    fonts = {}
    def xy(points):
        return tuple(round(n*SCALE) for n in points)
    def line(coords, fill, width=1):
        draw.line(xy(coords), fill=fill, width=round(width*SCALE))
    def rect(coords, fill, outline=None, width=1):
        draw.rectangle(xy(coords), fill=fill, outline=outline, width=round(width*SCALE))
    def dot(coords, fill, outline=None, width=1):
        draw.ellipse(xy(coords), fill=fill, outline=outline, width=round(width*SCALE))
    def text(x, y, value, size, color=INK, bold=False, anchor="lt", backing=False):
        if (size,bold) not in fonts:
            fonts[size,bold] = font(size,bold)
        f = fonts[size,bold]
        if backing:
            l,t,r,b = draw.textbbox(xy((x,y)),value,font=f,anchor=anchor)
            draw.rectangle((l-SCALE,t,r+SCALE,b+SCALE),fill=PAPER)
        draw.text(xy((x,y)),value,font=f,fill=color,anchor=anchor)
    def com(x, y):
        dot((x-6.5,y-6.5,x+6.5,y+6.5),PAPER,INK,1.8)
        line((x-9,y,x+9,y),INK,1.2)
        line((x,y-9,x,y+9),INK,1.2)

    data = json.loads((RUNS/"comparison.json").read_bytes())
    pairs = {(r["profile"], r["block"]): r["adaptive_minus_fixed_s"] for r in data["paired_differences"]}
    if len(pairs)!=9 or any(pairs.get((p,b)) is None for p in PROFILES for b in (1,2,3)):
        raise ValueError("The figure needs all nine verified matched dockings")
    outcomes = [r for r in data["outcomes"] if r["scenario"]=="mission" and r["policy"] in ("adaptive","conservative")]
    if len(outcomes)!=18 or not all(r["verified"] and r["outcome"]=="docked" for r in outcomes):
        raise ValueError("This figure's comparison requires 18 verified dockings")

    text(31,22,"Payload position and docking time",36,bold=True)
    text(32,76,f"Same {SPEC['payload']['mass_kg']:g} kg cargo on the same {SPEC['base']['mass_kg']:g} kg rover",23,SECONDARY)
    line((32,119,648,119),GRID)
    text(32,135,"Rear view, equal scale",21,bold=True)
    com(415,150)
    text(434,139,"Combined center of mass",18,SECONDARY)

    floor = 361
    pixels_per_m = 163
    positions = (153,356,558)
    for height,label in ((1.0,"1.0 m"),(.5,"0.5"),(0.,"0")):
        y = floor - pixels_per_m*height
        text(69,y,label,18,SECONDARY,anchor="rm")
        line((78,y,640,y),EDGE if height==0 else GRID,1.4 if height==0 else 1)
    for p, xc in zip(PROFILES,positions):
        name,kind = LABELS[p]
        # Looking forward from behind the rover: body +y (left) is screen-left.
        def end_yz(y,z):
            return xc - y*pixels_per_m, floor - z*pixels_per_m
        def box(center, dimensions, color):
            _,cy,cz = center
            _,width,height = dimensions
            x1,y1 = end_yz(cy+width/2,cz+height/2)
            x2,y2 = end_yz(cy-width/2,cz-height/2)
            rect((x1,y1,x2,y2),color,INK,1.3)
        for y in range(round(floor-pixels_per_m*1.07), floor, 8):
            line((xc,y,xc,y+4),EDGE)
        box(SPEC["base"]["center_m"],SPEC["base"]["dimensions_m"],"#648985")
        box(SPEC["profiles"][p],SPEC["payload"]["dimensions_m"],CARGO)
        radius = SPEC["wheel_radius_m"]
        for lateral in (-SPEC["contact_half_width_m"],SPEC["contact_half_width_m"]):
            x,y=end_yz(lateral,radius)
            r=radius*pixels_per_m
            dot((x-r,y-r,x+r,y+r),INK)
        com(*end_yz(*parameters(p)["com_m"][1:]))
        text(xc,377,name+" / "+kind,20,bold=True,anchor="mt")
    low,raised,offset = (SPEC["profiles"][p] for p in ("low_centered","raised_centered","raised_offset"))
    text(32,407,f"Cargo centers sit {low[2]:.2f} m or {raised[2]:.2f} m above ground. "
         f"The offset is {abs(offset[1]):.2f} m right.",17,SECONDARY)
    text(32,431,"The raised cargo is rigidly attached.",17,SECONDARY)
    line((32,454,648,454),GRID)
    text(31,470,"Adaptive minus fixed docking time",33,bold=True)
    text(32,517,"18 dockings across three paired blocks. Time in simulated seconds.",19,SECONDARY)

    left,right = 157,635
    lo,hi = -1.8,.30
    def xval(seconds):
        return left + (seconds-lo)/(hi-lo)*(right-left)
    top,bottom = 578,790
    for value,label in ((-1.5,"−1.5"),(-1.,"−1.0"),(-.5,"−0.5"),(0.,"0 s")):
        x=xval(value)
        text(x,558,label,18,INK if value==0 else SECONDARY,bold=(value==0),anchor="mt")
        line((x,top,x,bottom),EDGE if value==0 else GRID,2 if value==0 else 1)
    origin=xval(0)
    for index,p in enumerate(PROFILES):
        name,kind = LABELS[p]
        y0 = 586 + index*79
        text(32,y0+3,name,22,bold=True)
        text(32,y0+32,kind,18,SECONDARY)
        if index:
            line((32,y0-11,648,y0-11),GRID)
        for block in (1,2,3):
            value=pairs[p,block]
            x,y=xval(value), y0+(block-1)*23
            shade = WARM if value>0 else TEAL
            text(143,y,"B"+str(block),16,SECONDARY,anchor="rm")
            line((min(x,origin),y,max(x,origin),y),shade,2.2)
            dot((x-4,y-4,x+4,y+4),shade)
            sign = "−" if value<0 else "+"
            text(x+9,y,sign+f"{abs(value):.2f}",18,shade,bold=True,anchor="lm",backing=True)
    text(32,814,"Below zero means adaptive docked sooner.",21,bold=True)
    text(32,845,"The offset profile changed sign across the three blocks.",19,WARM)
    return image


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path,default=RUNS/"payload-tradeoff.png")
    path = parser.parse_args().out
    figure().save(path,optimize=True)
