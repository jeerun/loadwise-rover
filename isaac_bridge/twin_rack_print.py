"""Receiving-room carton print, registered to the existing rack instances."""
import random


STOCK = (
    ("FILTER ELEMENTS", "FL 24", (187,151,106), (52,72,69)),
    ("PRECISION BEARINGS", "BR 18", (175,139,94), (64,63,53)),
    ("DRIVE PARTS", "DP 04", (197,160,114), (77,83,86)),
    ("M12 FIXINGS", "FX 12", (177,143,101), (105,61,45)),
    ("COUPLING SETS", "CS 06", (157,127,90), (54,62,50)),
    ("MOTOR HOUSING", "MH 21", (193,152,102), (67,67,59)),
    ("WASHERS", "WS 08", (163,133,99), (60,75,74)),
    ("PACKING INSERTS", "PI 16", (196,164,124), (73,69,62)),
)


def print_sheet(cache, font_path):
    import numpy as np
    from PIL import Image, ImageDraw, ImageFont

    sheet = Image.new("RGB", (2048, 2048), (150,125,92))
    fonts = {size:ImageFont.truetype(str(font_path),size) for size in (15,18,21,25,30,34,40,53)}
    areas = {}
    for i, (kind, mark, kraft, ink) in enumerate(STOCK):
        for end in (False, True):
            rng = np.random.default_rng(500+i*2+end)
            yy, xx = np.indices((320,512))
            fiber = rng.normal(0,2.2,(320,512)) + 1.6*np.cos(yy*.054+xx*.002)
            paper = np.uint8(np.clip(fiber[:,:,None] + kraft,0,255))
            tile = Image.fromarray(paper)
            draw = ImageDraw.Draw(tile)
            # Tape folds over the printed side panel from the closed top flaps.
            if not end:
                tape_color = tuple(int(channel*.91) for channel in kraft)
                draw.rectangle((233,0,278,61+i*2),fill=tape_color)
                draw.line((254,0,255,62+i*2),fill=tuple(c-19 for c in tape_color),width=2)
            # Scored folds and minor bruising at the ends, narrower than the ink.
            draw.line((2,4,3,316),fill=tuple(c-21 for c in kraft),width=2)
            draw.line((4,313,505,316),fill=tuple(c-13 for c in kraft),width=2)
            draw.line((506,9,477+i*2,22,468+i*3,24),fill=tuple(c-20 for c in kraft),width=2)
            if end:
                if i%3!=2:
                    draw.text((27,153),mark,font=fonts[53],fill=ink)
                    draw.line((30,221,167,221),fill=ink,width=4)
                for x in (412,445):
                    draw.polygon([(x,237),(x+10,217),(x+21,237)],fill=ink)
                    draw.rectangle((x+7,234,x+14,269),fill=ink)
                draw.line((405,275,473,275),fill=ink,width=4)
            elif i%3==0:
                # Screen print on brown board rather than another white sticker.
                draw.text((26,114),kind,font=fonts[40],fill=ink)
                draw.text((28,174),mark,font=fonts[25],fill=ink)
                draw.line((28,211,194,211),fill=ink,width=3)
            elif i%3==1:
                draw.text((28,161),mark,font=fonts[53],fill=ink)
                draw.text((30,228),kind,font=fonts[21],fill=ink)
            if not end and i%3!=0:
                x, y = 311, 139 if i%2 else 93
                draw.rounded_rectangle((x,y,x+158,y+110),radius=2,fill=(218,214,191))
                draw.text((x+8,y+4),"RECEIVING",font=fonts[15],fill=ink)
                draw.text((x+8,y+23),mark,font=fonts[30],fill=(54,53,45))
                cur=x+10
                while cur<x+143:
                    width=int(rng.integers(1,5))
                    draw.rectangle((cur,y+69,cur+width,y+93),fill=(59,57,49))
                    cur+=width+int(rng.integers(2,6))
            u=(i%4)*512
            v=((i//4)+(2 if end else 0))*320
            sheet.paste(tile,(u,v))
            areas[(i,end)] = (u,v,512,320)
    draw = ImageDraw.Draw(sheet)
    # Beam tags can be identified against their actual row, bay and tier.
    for row in range(2):
        for bay in range(10):
            for level in range(3):
                index=row*30+bay*3+level
                u,v=(index%8)*256,1280+(index//8)*92
                draw.rectangle((u,v,u+255,v+87),fill=(222,215,187))
                draw.rectangle((u+4,v+4,u+57,v+83),fill=(54,70,65))
                draw.text((u+14,v+15),"NS"[row],font=fonts[40],fill=(226,223,196))
                draw.text((u+65,v+6),f"{bay+1:02d} / {level+1}",font=fonts[40],fill=(44,47,40))
                draw.line((u+67,v+65,u+228,v+65),fill=(61,64,60),width=4)
                areas[(row,bay,level)] = (u,v,256,88)
    path = cache/"rack-stock-print.png"
    sheet.save(path)
    return path, areas


def install(stage, cache, font_path):
    from pxr import Sdf, UsdGeom
    from isaac_bridge.finish import bind
    from isaac_bridge.industrial_gallery import textured
    from isaac_bridge.industrial_racks import ROOT

    texture, areas = print_sheet(cache,font_path)
    mat = textured(stage,"ReceivingStockPrint",{"diffuseColor":texture},.83)
    points,uvs=[],[]

    def panel(corners, area):
        u,v,w,h=area
        a,b=(u+1)/2048,(u+w-1)/2048
        c,d=1-(v+h-1)/2048,1-(v+1)/2048
        points.extend(corners)
        uvs.extend(((a,c),(b,c),(b,d),(a,d)))

    for row,(name,sign) in enumerate((("NorthRow",-1),("SouthRow",1))):
        parts=UsdGeom.PointInstancer.Get(stage,f"{ROOT}/{name}/Components")
        names=[path.name.removeprefix("Part") for path in parts.GetPrototypesRel().GetTargets()]
        rng=random.Random(565+row)
        for proto, pos, size in zip(parts.GetProtoIndicesAttr().Get(),parts.GetPositionsAttr().Get(),
                                      parts.GetScalesAttr().Get(),strict=True):
            x,y,z=pos
            sx,sy,sz=size
            item=names[proto]
            if item.startswith("Kraft"):
                if rng.random()<.24:
                    continue
                stock=rng.randrange(len(STOCK))
                left,right=x+sign*sx/2,x-sign*sx/2
                bottom,top=z-sz/2,z+sz/2
                front=y+sign*(sy/2+.0046)  # clears the existing blank carton sticker
                panel([(left,front,bottom),(right,front,bottom),(right,front,top),(left,front,top)],
                      areas[(stock,False)])
                end=x-sx/2-.0009
                panel([(end,y+sy/2,bottom),(end,y-sy/2,bottom),(end,y-sy/2,top),(end,y+sy/2,top)],
                      areas[(stock,True)])
            elif item=="Label" and abs(sx-.19)<.001:
                bay=round((x+.97+16.35)/2.78-.5)
                level=min(range(3),key=lambda n:abs(z-(.234,2.094,3.974)[n]))
                face=y+sign*(sy/2+.001)
                left,right=x+sign*sx/2,x-sign*sx/2
                panel([(left,face,z-sz/2),(right,face,z-sz/2),(right,face,z+sz/2),(left,face,z+sz/2)],
                      areas[(row,bay,level)])
    if not points:
        raise ValueError("Receiving rack geometry is absent")
    mesh=UsdGeom.Mesh.Define(stage,ROOT+"/StockPrint")
    mesh.CreatePointsAttr(points)
    mesh.CreateFaceVertexCountsAttr([4]*(len(points)//4))
    mesh.CreateFaceVertexIndicesAttr(list(range(len(points))))
    mesh.CreateSubdivisionSchemeAttr("none")
    mesh.CreateDoubleSidedAttr(True)
    UsdGeom.PrimvarsAPI(mesh.GetPrim()).CreatePrimvar("st",Sdf.ValueTypeNames.TexCoord2fArray,
                                                     UsdGeom.Tokens.vertex).Set(uvs)
    bind(mesh.GetPrim(),mat)
