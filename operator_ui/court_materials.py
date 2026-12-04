"""Bake small offline textures from the registered factory probe and concrete scan."""
import argparse
import base64
import hashlib
import io
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OPTICS = ROOT / "assets/factory-optics"
OUT = OPTICS / "packing-crossing"
PROBE = ROOT / "results/endurance-review/factory-square/drive-plates/square-drive.hdr"
INPUTS = {"probe": PROBE, "albedo": OPTICS / "concrete_floor_02_diff_1k.jpg",
          "normal": OPTICS / "concrete_floor_02_nor_gl_1k.jpg"}
OUTPUTS = {"probe": "factory.rgbe", "albedo": "concrete.jpg", "normal": "concrete-normal.jpg"}
WIDTH, HEIGHT = 192, 96


def digest(data):
    return hashlib.sha256(data).hexdigest()


def probe_texels(raw):
    """Decode the scanline RLE used by this specific Radiance probe before averaging linear light."""
    import numpy as np

    stream = io.BytesIO(raw)
    while True:
        line = stream.readline()
        if not line:
            raise ValueError("Missing Radiance image dimensions")
        if line.startswith(b"-Y "):
            y_axis, height, x_axis, width = line.split()
            break
    w, h = int(width), int(height)
    if (y_axis, x_axis, w, h) != (b"-Y", b"+X", 1024, 512):
        raise ValueError("Unexpected registered probe projection")
    rows = np.empty((h, w, 4), dtype=np.uint8)
    header = bytes((2, 2, w >> 8, w & 255))
    for row in rows:
        if stream.read(4) != header:
            raise ValueError("Invalid Radiance scanline")
        for ch in range(4):
            pos = 0
            while pos < w:
                code = stream.read(1)[0]
                n = code - 128 if code > 128 else code
                if not n or pos + n > w:
                    raise ValueError("Invalid Radiance run")
                values = stream.read(1) * n if code > 128 else stream.read(n)
                row[pos:pos+n, ch] = np.frombuffer(values, dtype=np.uint8)
                pos += n
    from PIL import Image
    scale = np.exp2(rows[:,:,3].astype(np.float32) - 136)
    rgb = rows[:,:,:3].astype(np.float32) * scale[:,:,None]
    reduced = np.stack([np.asarray(Image.fromarray(rgb[:,:,i]).resize((WIDTH, HEIGHT), Image.Resampling.BOX))
                        for i in range(3)], axis=-1)
    maximum = reduced.max(axis=-1)
    if maximum.max() <= 1:
        raise ValueError("The light probe lost its high dynamic range")
    exponent = np.frexp(maximum)[1]
    encoded = np.zeros((HEIGHT, WIDTH, 4), dtype=np.uint8)
    encoded[:,:,:3] = np.clip(reduced * np.exp2(8 - exponent)[:,:,None], 0, 255).astype(np.uint8)
    encoded[:,:,3] = np.where(maximum > 0, exponent + 128, 0)
    return encoded.tobytes()


def bake():
    import numpy as np
    from PIL import Image
    sources = {key: path.read_bytes() for key, path in INPUTS.items()}
    result = {"probe": probe_texels(sources["probe"])}
    for key in ("albedo", "normal"):
        with Image.open(io.BytesIO(sources[key])) as image:
            out = io.BytesIO()
            tile = image.convert("RGB").resize((384, 384), Image.Resampling.LANCZOS)
            if key == "albedo":
                # A sealed grey slab retains the scan's aggregate and worn patches.
                # Center its linear reflectance so brown staining does not tint the whole road.
                linear = ((np.asarray(tile, dtype=np.float32)/255 + .055)/1.055) ** 2.4
                luma = linear @ [.2126, .7152, .0722]
                lo, mid, hi = np.percentile(luma, [3, 50, 97])
                grain = np.clip((luma - mid) / max(hi - lo, .001), -.8, .8)
                sealed = .48 + .13 * grain
                grey = np.rint((1.055 * sealed**(1/2.4) - .055) * 255).astype(np.uint8)
                tile = Image.fromarray(grey)
            tile.save(out, format="JPEG", quality=84, subsampling=0, optimize=True)
            result[key] = out.getvalue()
    OUT.mkdir(parents=True, exist_ok=True)
    for key, data in result.items():
        (OUT / OUTPUTS[key]).write_bytes(data)
    receipt = {"inputs": {k:digest(b) for k,b in sources.items()},
               "textures": {k:digest(b) for k,b in result.items()}, "probe_size": [WIDTH, HEIGHT]}
    (OUT / "materials.json").write_bytes((json.dumps(receipt, indent=2) + "\n").encode())


def read_textures():
    record = json.loads((OUT / "materials.json").read_bytes())
    if record["inputs"] != {k:digest(p.read_bytes()) for k,p in INPUTS.items()}:
        raise ValueError("Road material source changed")
    textures = {k:(OUT / f).read_bytes() for k,f in OUTPUTS.items()}
    if (record["textures"] != {k:digest(b) for k,b in textures.items()} or
            record["probe_size"] != [WIDTH, HEIGHT] or len(textures["probe"]) != WIDTH*HEIGHT*4):
        raise ValueError("Road material registration differs")
    return {"size":[WIDTH, HEIGHT], **{k:base64.b64encode(b).decode("ascii") for k,b in textures.items()}}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bake", action="store_true")
    if parser.parse_args().bake:
        bake()
    read_textures()
    print("PASS packing road reflection probe and concrete texture registration")
