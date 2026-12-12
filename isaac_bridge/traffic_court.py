"""Optical finishes only. The plant's traffic court, lanes and stops stay unchanged."""
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from pxr import Gf, Sdf, UsdGeom, UsdShade, Vt

from isaac_bridge.factory_studio_finishes import texture_input
from isaac_bridge.finish import LOOKS, bind, material, shell
from isaac_bridge.capture_square_factory import require

ROOT = Path(__file__).resolve().parents[1]
FONT = ROOT / "operator_ui/vendor/barlow-condensed/BarlowCondensed-SemiBold.ttf"


def glaze(model):
    """Make the three outbound wall panels facing the court observation windows."""
    index = len(model["materials"])
    model["materials"].append(dict(model["materials"][144], name="Outbound glass",
                                   rough=.11, color=[.17, .30, .34]))
    for x in (29.1, 32.1, 35.1):
        row, = [p for p in model["instances"] if p[0] == "hall" and p[2] == 144
                and np.allclose(p[3][12:15], [x, 9.31, 1.22], atol=.00001)]
        row[2] = index
    return index


def print_plate(stage, cache, name, text, centre, normal, width, height, parent):
    # Plane facing local +/- X or +Y, parented to the rig for the carrier ID.
    mat = material(stage, name, (.01, .02, .02), .52, .05)
    image = Image.new("RGB", (round(192 * width / height), 192), "#12252B")
    ink = ImageDraw.Draw(image)
    face = ImageFont.truetype(str(FONT), 148)
    ink.rectangle((10, 18, 26, 174), fill="#FFB435")
    ink.text((image.width // 2 + 9, 87), text, font=face, fill="#FCFAEF", anchor="mm")
    path = cache / (name + ".png")
    image.save(path)
    shader = UsdShade.Shader.Get(stage, mat.GetPath().AppendChild("Surface"))
    texture_input(stage, mat, shader, "diffuseColor", path, True)
    up = np.array((0., 0., height / 2))
    right = np.cross((0., 0., 1.), normal) * (width / 2)
    mesh = UsdGeom.Mesh.Define(stage, parent + "/" + name)
    mesh.CreatePointsAttr([tuple(centre + a*right + b*up) for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))])
    mesh.CreateFaceVertexCountsAttr([4])
    mesh.CreateFaceVertexIndicesAttr([0, 1, 2, 3])
    mesh.CreateSubdivisionSchemeAttr("none")
    UsdGeom.PrimvarsAPI(mesh).CreatePrimvar("st", Sdf.ValueTypeNames.TexCoord2fArray, "vertex").Set(
        [(0, 0), (1, 0), (1, 1), (0, 1)])
    bind(mesh.GetPrim(), mat)


def court_finish(stage, cache):
    """Use metre-space UVs for the jointed court instead of a single stretched tile."""
    mesh = UsdGeom.Mesh.Get(stage, "/World/Hall/Material_216")
    xy = np.asarray(mesh.GetPointsAttr().Get())[:, :2]
    require(abs(np.ptp(xy[:, 0]) - 35.91) < .001, "Unexpected court mesh")
    st = UsdGeom.PrimvarsAPI(mesh).GetPrimvar("st")
    st.Set(Vt.Vec2fArray.FromNumpy(np.ascontiguousarray(xy / 2.8, dtype=np.float32)))
    mat = UsdShade.Material.Get(stage, LOOKS + "/M216")
    shader = UsdShade.Shader.Get(stage, mat.GetPath().AppendChild("Surface"))
    grain = np.asarray(Image.open(ROOT / "assets/factory-optics/concrete_floor_02_diff_1k.jpg")
                       .convert("L"), dtype=float) / 255
    values = grain - grain.mean()
    surface = np.stack([values * .36 + l for l in (.32, .36, .38)], axis=-1)
    surface[[0, -1], :, :] *= .48
    surface[:, [0, -1], :] *= .48
    for slot, plane in (("diffuseColor", surface), ("roughness", np.clip(.265 + values, .18, .62))):
        texture = cache / ("court-" + slot + ".png")
        Image.fromarray(np.clip(plane * 255, 0, 255).astype("uint8")).save(texture)
        texture_input(stage, mat, shader, slot, texture, slot == "diffuseColor")
    normal = UsdShade.Shader.Get(stage, mat.GetPath().AppendChild("MappedSurfaceNormal"))
    normal.GetInput("file").Set(Sdf.AssetPath((ROOT / "assets/factory-optics/concrete_floor_02_nor_gl_1k.jpg").as_posix()))
    normal.GetInput("scale").Set(Gf.Vec4f(.35, .35, 2, 1))
    normal.GetInput("bias").Set(Gf.Vec4f(-.175, -.175, -1, 0))


def dress(stage, cache, window):
    court_finish(stage, cache)
    glass = UsdShade.Shader.Get(stage, LOOKS + f"/M{window:03d}/Surface")
    glass.CreateInput("opacity", Sdf.ValueTypeNames.Float).Set(.062)
    alloy = material(stage, "Extrusion", (.23, .32, .32), .31, .7)
    enamel = material(stage, "Enamel", (.044, .10, .102), .32, .35)
    kick = material(stage, "DoorTrim", (.021, .038, .041), .49, .40)
    amber = material(stage, "Amber", (.93, .43, .045), .38, .17)
    light = material(stage, "Diffuser", (.81, .84, .85), .6, 0., (3.1, 3., 2.5))
    prefix = "/World/CourtTrim"
    serial = 0

    def piece(x, y, z, dx, dy, dz, mat, bevel=.003):
        nonlocal serial
        serial += 1
        require(y + dy/2 < 9.47, "Trim extends over the drain")
        shell(stage, f"{prefix}/Section{serial}", (x, y, z), (dx, dy, dz), bevel, mat)

    for x in (29.1, 32.1, 35.1, 38.1):
        piece(x, 9.365, .176, 2.995, .04, .35, enamel)
        piece(x, 9.395, .045, 2.999, .045, .09, kick)
        piece(x, 9.395, .36, 2.994, .073, .034, alloy)
        piece(x, 9.391, .279, 2.94, .014, .014, amber)
        piece(x, 9.362, 1.41, 2.995, .05, .051, kick)
        for side in (-1, 1):
            piece(x + side * .742, 9.39, .178, 1.455, .015, .139, kick)
            for z in (.14, .177, .214):
                piece(x + side * .742, 9.402, z, 1.415, .023, .015, enamel)
        for offset in (-1.5, -.75, 0., .75):
            main = offset == -1.5
            piece(x+offset, 9.353, 1.398, .085 if main else .028, .070, 2.04, kick)
            piece(x+offset, 9.39, 1.398, .047 if main else .014, .01, 2.04, alloy)
        piece(x-1.5, 9.389, .347, .124, .107, .694, kick, .012)
        piece(x-1.5, 9.444, .375, .113, .015, .562, amber)
        for z in (.475, .562):
            piece(x-1.5, 9.454, z, .112, .01, .043, kick)
        piece(x, 9.386, 2.20, 2.66, .10, .063, alloy)
        piece(x, 9.39, 2.16, 2.54, .08, .027, light)

    print_plate(stage, cache, "CourtPlate", "E   OUTBOUND", (37., 9.407, .836), (0, 1, 0), .622, .123, prefix)
    # The display asset has a 30 kg inscription. The traffic register reports
    # only 'case'. Replace the inscription with the actual vehicle identifier.
    for sign in (-1, 1):
        print_plate(stage, cache, "Carrier" + ("A" if sign > 0 else "B"), "CV2",
                    (-.07 + sign*.1878, 0, .759), (sign, 0, 0), .097, .047, "/World/Units/CV2/shell")
