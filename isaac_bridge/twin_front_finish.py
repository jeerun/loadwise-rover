"""Optical finishes for the native twin-pickup replay. Coordinates are metres."""
import xml.etree.ElementTree as ET


FONT = "operator_ui/vendor/barlow-condensed/BarlowCondensed-SemiBold.ttf"
CONCRETE = "assets/factory-optics/concrete_floor_02_diff_1k.jpg"
NORMAL = "assets/factory-optics/concrete_floor_02_nor_gl_1k.jpg"
PLY = "assets/factory-optics/plywood_diff_1k.jpg"


def floor_finish(stage, cache, root):
    """Retain the registered concrete scan at the scale of a sealed slab."""
    import numpy as np
    from PIL import Image, ImageFilter
    from pxr import UsdGeom
    from isaac_bridge.finish import bind
    from isaac_bridge.industrial_gallery import textured

    with Image.open(root/CONCRETE) as source:
        scan=source.convert("L")
        smooth=np.asarray(scan.filter(ImageFilter.GaussianBlur(11)),dtype=float)
        micro=np.asarray(scan.filter(ImageFilter.GaussianBlur(1.4)),dtype=float)-smooth
    shade=.68*(smooth-smooth.mean())+.19*micro
    color=np.uint8(np.clip(shade[:,:,None]+np.array([117,117,112]),0,255))
    color_path=cache/"sealed-concrete.png"
    Image.fromarray(color).save(color_path)
    with Image.open(root/NORMAL) as source:
        normal=np.asarray(source.convert("RGB").filter(ImageFilter.GaussianBlur(.75)),dtype=float)
    normal=np.uint8(np.clip((normal-[128,128,255])*[.11,.11,.045]+[128,128,255],0,255))
    normal_path=cache/"slab-normal.png"
    Image.fromarray(normal).save(normal_path)
    rough_path=cache/"slab-roughness.png"
    Image.fromarray(np.uint8(np.clip(145+.24*micro+.55*(smooth-smooth.mean()),122,169))).save(rough_path)
    mat=textured(stage,"SealedReceivingConcrete",dict(diffuseColor=color_path,normal=normal_path,
                 roughness=rough_path),.51)
    mesh=stage.GetPrimAtPath("/World/Bays/Floor")
    bind(mesh,mat)
    UsdGeom.PrimvarsAPI(mesh).GetPrimvar("st").Set([(0,0),(10,0),(10,5),(0,5)])


def carton_label(cache, root, bay, panel):
    """A corrugated board print. Top-face U runs across the carton width."""
    import numpy as np
    from PIL import Image, ImageDraw, ImageFont

    top=panel=="Lid"
    width, height=(768,1152) if top else (768,486)
    rng=np.random.default_rng((650 if bay=="a" else 720)+(1 if top else 0))
    fiber=rng.normal(0,2.1,(height,width))
    tone=(188,147,98) if bay=="a" else (175,138,96)
    yy,xx=np.indices((height,width))
    board=fiber + .9*np.cos(xx*.46)+1.4*np.cos(yy*.019+xx*.0011)
    pixels=np.uint8(np.clip(board[:,:,None]+tone,0,255))
    image=Image.fromarray(pixels)
    draw=ImageDraw.Draw(image,"RGBA")
    # The end flaps meet beneath one 48 mm translucent strip. The carrier
    # keeps two narrow polymer bands around the carton and timber deck.
    tape_half=int(width*.048/.25/2)
    end=height if top else int(height*.058/.16)
    draw.rectangle([width//2-tape_half,0,width//2+tape_half,end],fill=(179,146,89,95))
    draw.line([width//2,0,width//2,end],fill=(70,53,35,135),width=3)
    draw.line([width//2-tape_half,0,width//2-tape_half,end],fill=(224,191,139,147),width=2)
    draw.line([width//2+tape_half,0,width//2+tape_half,end],fill=(101,74,43,96),width=2)
    draw.line([2,0,2,height-1],fill=(93,63,41,90),width=3)
    draw.line([width-2,0,width-2,height-1],fill=(210,168,121,130),width=3)
    if top:
        # A 94 x 64 mm shipping label, before the first transverse band.
        x,y=31,687
        box_w,box_h=285,191
        draw.rounded_rectangle([x,y,x+box_w,y+box_h],radius=6,fill=(226,224,204,255))
        for text,offset,size in ((f"LANE {bay.upper()}",(15,8),41),("PALLETIZED LOAD",(16,55),22),("33 kg GROSS",(16,87),34)):
            draw.text((x+offset[0],y+offset[1]),text,font=ImageFont.truetype(str(root/FONT),size),fill=(45,46,41,255))
        draw.line((x+15,y+82,x+box_w-15,y+82),fill=(84,83,71,255),width=2)
        draw.text((x+16,y+143),"30 kg carton   /   3 kg pallet",
                  font=ImageFont.truetype(str(root/FONT),19),fill=(61,57,47,255))
    else:
        for x in (42,81):
            draw.polygon([(x,303),(x+12,278),(x+25,303)],fill=(66,54,40,224))
            draw.rectangle([x+9,298,x+16,345],fill=(66,54,40,224))
        draw.line((35,353,116,353),fill=(66,54,40,224),width=5)
    path=cache/(bay+"-"+panel+".png")
    image.save(path)
    return path


def cargo_finish(stage,cache,root,sdf,paths):
    from pxr import UsdGeom
    from isaac_bridge.finish import block, material
    from isaac_bridge.industrial_gallery import quad, textured

    wood=textured(stage,"TwinPalletWood",{"diffuseColor":root/PLY},.71)
    band=material(stage,"TwinWovenBands",(.047,.066,.053),.58,.03)
    world=ET.parse(sdf)
    for bay in ("a","b"):
        shapes={c.get("name"):c for c in world.findall(f".//model[@name='pallet_{bay}']/link/collision")}
        base=paths[bay]["pallet"]["load"]
        UsdGeom.Imageable(stage.GetPrimAtPath(base+"/Product")).MakeInvisible()
        for name in ("pallet_deck","runner_left","runner_center","runner_right","cargo"):
            shape=shapes[name]
            x,y,z,roll,pitch,yaw=map(float,shape.findtext("pose").split())
            if any((roll,pitch,yaw)):
                raise ValueError("Review carton finish for rotated collision boxes")
            dx,dy,dz=map(float,shape.findtext("geometry/box/size").split())
            if name=="pallet_deck":
                # Each board stays within the continuous load-bearing deck.
                deck_top=z+dz/2
                deck_bottom=z-dz/2
                deck_edges=(y-dy/2,y+dy/2)
                for n in range(5):
                    py=y+dy*((n+.5)/5-.5)
                    width=dy/5-.0018
                    block(stage,base+"/Deck"+str(n),(x,py,z-.00012),(dx,width,dz-.00024),wood)
                    a,b=x-dx/2,x+dx/2
                    c,d=py-width/2,py+width/2
                    start=n*.145
                    quad(stage,base+"/DeckGrain"+str(n),[(a,c,deck_top),(b,c,deck_top),
                         (b,d,deck_top),(a,d,deck_top)],wood,
                         ((.12,start),(.92,start),(.92,start+.132),(.12,start+.132)))
                continue
            if name!="cargo":
                block(stage,base+"/"+name,(x,y,z),(dx,dy,dz),wood)
                continue
            if abs(z-dz/2-deck_top)>1e-6:
                raise ValueError("Carton does not meet deck")
            face=textured(stage,"KraftEnd"+bay,{"diffuseColor":carton_label(cache,root,bay,"End")},.82)
            cover=textured(stage,"KraftLid"+bay,{"diffuseColor":carton_label(cache,root,bay,"Lid")},.80)
            body=material(stage,"KraftEdge"+bay, (.41,.275,.151) if bay=="a" else (.365,.244,.146),.84)
            block(stage,base+"/Board",(x,y,z),(dx-.0003,dy-.0003,dz-.0003),body)
            x0,x1=x-dx/2,x+dx/2
            y0,y1=y-dy/2,y+dy/2
            z0,z1=z-dz/2,z+dz/2
            quad(stage,base+"/CartonTop",[(x0,y1,z1),(x0,y0,z1),(x1,y0,z1),(x1,y1,z1)],cover)
            quad(stage,base+"/FrontPrint",[(x0,y1,z0),(x0,y0,z0),(x0,y0,z1),(x0,y1,z1)],face)
            quad(stage,base+"/BackPrint",[(x1,y0,z0),(x1,y1,z0),(x1,y1,z1),(x1,y0,z1)],face)
            for n,cx in enumerate((x0+.054,x1-.060)):
                r=.006
                quad(stage,base+"/BandTop"+str(n),[(cx-r,y1,z1+.00035),(cx-r,y0,z1+.00035),
                     (cx+r,y0,z1+.00035),(cx+r,y1,z1+.00035)],band)
                for side,edge in enumerate((y0-.00035,y1+.00035)):
                    quad(stage,base+f"/BandEdge{n}_{side}",[(cx-r,edge,z0),(cx+r,edge,z0),(cx+r,edge,z1),(cx-r,edge,z1)],band)
                    outer=deck_edges[side]
                    seat=deck_top+.00035
                    quad(stage,base+f"/StrapDeck{n}_{side}",[(cx-r,edge,seat),(cx+r,edge,seat),
                         (cx+r,outer,seat),(cx-r,outer,seat)],band)
                    quad(stage,base+f"/StrapReturn{n}_{side}",[(cx-r,outer,seat),(cx+r,outer,seat),
                         (cx+r,outer,deck_bottom),(cx-r,outer,deck_bottom)],band)


def install(stage,cache,root,sdf,paths):
    from isaac_bridge import twin_rack_print

    floor_finish(stage,cache,root)
    cargo_finish(stage,cache,root,sdf,paths)
    twin_rack_print.install(stage,cache,root/FONT)
