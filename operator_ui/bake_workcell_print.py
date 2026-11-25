"""Draw original receiving-line waybills, rack addresses and station plates for the optical set."""
from pathlib import Path
import random
from PIL import Image, ImageDraw, ImageFont, ImageOps

OUT=Path(__file__).resolve().parents[1]/"assets/factory-optics/workcell-print"


def draw_all():
    OUT.mkdir(exist_ok=True)
    # Refinish the existing CC0 concrete scan as a neutral sealed interior slab.
    # Retain the photographic stone pattern; the coating reduces albedo contrast.
    with Image.open(OUT.parent / "concrete_floor_02_diff_1k.jpg") as photo:
        grain=ImageOps.grayscale(photo)
        channels=[grain.point(lambda value, base=base: round(base+.32*(value-111))) for base in (117,121,120)]
        Image.merge("RGB",channels).save(OUT/"sealed-slab.jpg",quality=96,subsampling=0)
        grain.point(lambda value: round(144 + .14*(value-111))).save(OUT/"sealed-roughness.png")
    font=ImageFont.load_default
    for key,number in (("aisle1","04"),("aisle3","05")):
        img=Image.new("RGB",(400,480),"#e7e3d5");d=ImageDraw.Draw(img)
        d.rectangle((0,0,400,94),fill="#203946")
        d.text((26,14),"PARTS STORE",font=font(size=49),fill="#f0ead9")
        d.text((18,84),number,font=font(size=234),fill="#192329")
        d.rectangle((0,344,400,363),fill="#ce802d")
        d.text((23,383),"RECEIVING   /   A",font=font(size=39),fill="#26333a")
        img.save(OUT/(key+".png"))
    for key,title,ref in (("freight","RECEIVING","T-0573 / INBOUND"),("parts","ASSEMBLY PARTS","KIT 61  /  LOT 08"),
                          ("bin","BIN  A-04","REPLENISH"),("line","02   |   INDUCTION","ROLLER TRANSFER")):
        img=Image.new("RGB",(512,200),"#e5e1d1");d=ImageDraw.Draw(img)
        d.rectangle((0,0,12,200),fill="#b97129")
        d.text((24,8),title,font=font(size=45),fill="#17262c")
        d.line((23,72,483,72),fill="#454942",width=3)
        d.text((24,79),ref,font=font(size=28),fill="#1c292e")
        x=25;rng=random.Random(key)
        while x<345:
            width=rng.choice((2,3,4,6));d.rectangle((x,126,x+width,176),fill="#29312b");x+=width+rng.randint(2,6)
        d.text((378,134),"LWR",font=font(size=30),fill="#283937")
        img.save(OUT/(key+".png"))


if __name__=="__main__":
    draw_all()
