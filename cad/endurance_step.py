"""Write and independently reimport the Endurance mechanical assembly in millimetres."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import sys

from OCP.BRepCheck import BRepCheck_Analyzer
from OCP.BRepGProp import BRepGProp
from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox, BRepPrimAPI_MakeCylinder
from OCP.GProp import GProp_GProps
from OCP.IFSelect import IFSelect_RetDone
from OCP.Quantity import Quantity_Color, Quantity_TOC_RGB
from OCP.STEPCAFControl import STEPCAFControl_Reader, STEPCAFControl_Writer
from OCP.TCollection import TCollection_ExtendedString
from OCP.TDocStd import TDocStd_Document
from OCP.TopLoc import TopLoc_Location
from OCP.XCAFDoc import XCAFDoc_ColorGen, XCAFDoc_DocumentTool
from OCP.collections import Sequence_TDF_Label
from OCP.gp import gp_Ax1, gp_Ax2, gp_Dir, gp_Pnt, gp_Trsf, gp_Vec

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from cad.rover_step import label_name, title
from sim.endurance import MODEL_ID, SPEC, model_sha256, parts


def assembly(path, profile):
    doc = TDocStd_Document(TCollection_ExtendedString("BinXCAF"))
    tool = XCAFDoc_DocumentTool.ShapeTool_s(doc.Main())
    colors = XCAFDoc_DocumentTool.ColorTool_s(doc.Main())
    root = tool.NewShape()
    title(root, "LoadWise Endurance " + profile)
    for p in parts(profile):
        x,y,z = (1000 * d for d in p["dimensions_m"])
        if p["shape"] == "cylinder_y":
            shape = BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(0,-y/2,0),gp_Dir(0,1,0)),x/2,y).Shape()
        else:
            shape = BRepPrimAPI_MakeBox(gp_Pnt(-x/2,-y/2,-z/2),x,y,z).Shape()
        definition = tool.AddShape(shape,False)
        title(definition,p["name"])
        rgb = (.92,.27,.044) if p["name"] == "cargo" else (.19,.21,.21)
        colors.SetColor(definition,Quantity_Color(*rgb,Quantity_TOC_RGB),XCAFDoc_ColorGen)
        pose = gp_Trsf()
        pose.SetRotation(gp_Ax1(gp_Pnt(0,0,0),gp_Dir(0,1,0)),p["rpy_rad"][1])
        pose.SetTranslationPart(gp_Vec(*(1000*v for v in p["center_m"])))
        title(tool.AddComponent(root,definition,TopLoc_Location(pose)),p["name"])
    tool.UpdateAssemblies()
    writer=STEPCAFControl_Writer()
    writer.SetNameMode(True)
    writer.SetColorMode(True)
    if not writer.Transfer(doc) or writer.Write(str(path)) != IFSelect_RetDone:
        raise ValueError("STEP writer failed")


def inspect(path, profile):
    components = {p["name"]: p for p in parts(profile)}
    doc=TDocStd_Document(TCollection_ExtendedString("BinXCAF"))
    reader=STEPCAFControl_Reader()
    reader.SetNameMode(True)
    if reader.ReadFile(str(path)) != IFSelect_RetDone or not reader.Transfer(doc):
        raise ValueError("STEP reader failed")
    tool=XCAFDoc_DocumentTool.ShapeTool_s(doc.Main())
    roots, labels=Sequence_TDF_Label(), Sequence_TDF_Label()
    tool.GetFreeShapes(roots)
    if roots.Length() != 1 or label_name(roots.Value(1)) != "LoadWise Endurance " + profile:
        raise ValueError("Root product differs")
    tool.GetComponents_s(roots.Value(1),labels)
    seen, max_error = set(), 0.
    for i in range(1,labels.Length()+1):
        label=labels.Value(i)
        name=label_name(label)
        if name in seen:
            raise ValueError("Duplicate component " + name)
        seen.add(name)
        p=components[name]
        shape=tool.GetShape_s(label)
        props=GProp_GProps()
        BRepGProp.VolumeProperties_s(shape,props,True)
        size=[1000*d for d in p["dimensions_m"]]
        volume=math.pi*(size[0]/2)**2*size[1] if p["shape"] == "cylinder_y" else math.prod(size)
        error=max(abs(1000*ref-v) for ref,v in zip(p["center_m"],props.CentreOfMass().Coord()))
        if not BRepCheck_Analyzer(shape).IsValid() or not math.isclose(props.Mass(),volume,rel_tol=1e-7) or error>1e-4:
            raise ValueError("Imported solid differs from its declared equivalent: "+name)
        max_error=max(max_error,error)
    if seen != components.keys():
        raise ValueError("Imported component set differs")
    return dict(file=path.name,components=len(seen),max_centroid_error_mm=max_error,
                sha256=hashlib.sha256(path.read_bytes()).hexdigest())


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path,default=ROOT/"cad/endurance")
    parser.add_argument("--export",action="store_true")
    args=parser.parse_args()
    if args.export:
        args.out.mkdir(exist_ok=False,parents=True)
    results={}
    for profile, center in SPEC["profiles"].items():
        if center is None:
            continue
        path=args.out/(profile+".step")
        if args.export:
            assembly(path,profile)
        results[profile]=inspect(path,profile)
    record=dict(model=MODEL_ID,model_sha256=model_sha256(),units="mm",scope="Declared equivalent solids in the locked transport poses",profiles=results)
    if args.export:
        (args.out/"roundtrip.json").write_text(json.dumps(record,indent=2)+"\n",encoding="utf8",newline="\n")
    else:
        saved=json.loads((args.out/"roundtrip.json").read_bytes())
        if record["model_sha256"]!=saved["model_sha256"] or any(saved["profiles"][p]["sha256"]!=v["sha256"] for p,v in results.items()):
            raise ValueError("CAD receipt differs")
    print(json.dumps(record,indent=2))


if __name__=="__main__":
    main()
