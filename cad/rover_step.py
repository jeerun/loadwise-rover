"""Export or round-trip the rover geometry in the canonical Gazebo SDF as STEP assemblies."""
import argparse
from collections import Counter
from dataclasses import dataclass
import hashlib
from importlib.metadata import version
import json
import math
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

from OCP.Bnd import Bnd_Box
from OCP.BRepAdaptor import BRepAdaptor_Surface
from OCP.BRepBndLib import BRepBndLib
from OCP.BRepCheck import BRepCheck_Analyzer
from OCP.BRepGProp import BRepGProp
from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox, BRepPrimAPI_MakeSphere
from OCP.GProp import GProp_GProps
from OCP.IFSelect import IFSelect_RetDone
from OCP.Quantity import Quantity_Color, Quantity_TOC_RGB
from OCP.STEPCAFControl import STEPCAFControl_Reader, STEPCAFControl_Writer
from OCP.TCollection import TCollection_ExtendedString
from OCP.TDataStd import TDataStd_Name
from OCP.TDocStd import TDocStd_Document
from OCP.TopAbs import TopAbs_FACE, TopAbs_SOLID
from OCP.TopExp import TopExp_Explorer
from OCP.TopLoc import TopLoc_Location
from OCP.TopoDS import TopoDS
from OCP.XCAFDoc import XCAFDoc_ColorGen, XCAFDoc_DocumentTool, XCAFDoc_ShapeTool
from OCP.collections import Sequence_TCollection_AsciiString, Sequence_TDF_Label
from OCP.gp import gp_Pnt, gp_Trsf, gp_Vec

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from sim.gazebo_world import world_sdf
from sim.parameters import PROFILES, parameters
from scripts.provenance import source_sha256

MM_PER_M = 1000
ABS_TOL_MM = 1e-4
REL_VOLUME_TOL = 1e-8


@dataclass
class Part:
    name: str
    kind: str
    size_mm: tuple
    center_mm: tuple
    color: tuple

    def bounds(self):
        half = (self.size_mm[0],)*3 if self.kind=="sphere" else tuple(v/2 for v in self.size_mm)
        return [c-h for c,h in zip(self.center_mm,half)] + [c+h for c,h in zip(self.center_mm,half)]

    def volume(self):
        return 4*math.pi*self.size_mm[0]**3/3 if self.kind=="sphere" else math.prod(self.size_mm)


def xyz_mm(node):
    pose = [float(x) for x in node.findtext("pose", "0 0 0 0 0 0").split()]
    if len(pose)!=6 or any(pose[3:]) or (node.find("pose") is not None and node.find("pose").attrib):
        raise ValueError("This exporter supports unrotated parent-relative rover SDF poses")
    return tuple(v*MM_PER_M for v in pose[:3])


def components(sdf):
    """Read link-local solids in the rover model frame, excluding world spawn height."""
    model = ET.fromstring(sdf).find("./world/model[@name='rover']")
    if model is None:
        raise ValueError("No rover model in SDF")
    parts = []
    for link in model.findall("link"):
        origin = xyz_mm(link)
        for collision in link.findall("collision"):
            geometry = collision.find("geometry")[0]
            kind = geometry.tag
            if kind not in ("box","sphere"):
                raise ValueError("Unexpected rover primitive " + kind)
            size = geometry.findtext("size" if kind=="box" else "radius")
            center = tuple(a+b for a,b in zip(origin,xyz_mm(collision)))
            tag = collision.attrib["name"]
            visual = link.find(f"visual[@name='{tag}']")
            color = tuple(float(v) for v in visual.findtext("material/diffuse").split()[:3])
            name = link.attrib["name"] if tag=="tire" else tag
            parts.append(Part(name,kind,tuple(float(v)*MM_PER_M for v in size.split()),center,color))
    return parts


def title(label, text):
    TDataStd_Name.Set_s(label,TCollection_ExtendedString(text))


def label_name(label):
    attr = TDataStd_Name()
    if not label.FindAttribute(TDataStd_Name.GetID_s(),attr):
        raise ValueError("Missing STEP component occurrence name")
    return attr.Get().ToExtString()


def export_step(path, parts, profile):
    doc=TDocStd_Document(TCollection_ExtendedString("BinXCAF"))
    shapes=XCAFDoc_DocumentTool.ShapeTool_s(doc.Main())
    colors=XCAFDoc_DocumentTool.ColorTool_s(doc.Main())
    assembly=shapes.NewShape()
    title(assembly,"LoadWise Rover "+profile)
    models={}
    for p in parts:
        key=p.kind,p.size_mm,p.color
        if key not in models:
            if p.kind=="sphere":
                shape=BRepPrimAPI_MakeSphere(p.size_mm[0]).Shape()
            else:
                corner=gp_Pnt(*(-v/2 for v in p.size_mm))
                shape=BRepPrimAPI_MakeBox(corner,*p.size_mm).Shape()
            definition=shapes.AddShape(shape,False)
            title(definition,"wheel_contact_sphere" if p.kind=="sphere" else p.name)
            colors.SetColor(definition,Quantity_Color(*p.color,Quantity_TOC_RGB),XCAFDoc_ColorGen)
            models[key]=definition
        transform=gp_Trsf()
        transform.SetTranslation(gp_Vec(*p.center_mm))
        occurrence=shapes.AddComponent(assembly,models[key],TopLoc_Location(transform))
        title(occurrence,p.name)
    shapes.UpdateAssemblies()
    writer=STEPCAFControl_Writer()
    writer.SetNameMode(True)
    writer.SetColorMode(True)
    if not writer.Transfer(doc) or writer.Write(str(path))!=IFSelect_RetDone:
        raise ValueError("STEP export failed")


def shape_bounds(shape):
    box=Bnd_Box()
    BRepBndLib.AddOptimal_s(shape,box,False,False)
    return [*box.CornerMin().Coord(),*box.CornerMax().Coord()]


def verify_step(path, parts, profile):
    doc=TDocStd_Document(TCollection_ExtendedString("BinXCAF"))
    reader=STEPCAFControl_Reader()
    reader.SetNameMode(True)
    reader.SetColorMode(True)
    if reader.ReadFile(str(path))!=IFSelect_RetDone or not reader.Transfer(doc):
        raise ValueError("STEP import failed")
    lengths=Sequence_TCollection_AsciiString()
    reader.Reader().FileUnits(lengths,Sequence_TCollection_AsciiString(),Sequence_TCollection_AsciiString())
    unit_names=[lengths.Value(i).ToCString() for i in range(1,lengths.Length()+1)]
    if not unit_names or any(unit.lower() not in ("millimetre","millimeter","mm") for unit in unit_names):
        raise ValueError("Expected STEP millimetre units, got "+str(unit_names))
    shapes=XCAFDoc_DocumentTool.ShapeTool_s(doc.Main())
    roots=Sequence_TDF_Label()
    shapes.GetFreeShapes(roots)
    if roots.Length()!=1 or not shapes.IsAssembly_s(roots.Value(1)):
        raise ValueError("STEP did not import as one assembly")
    assembly=roots.Value(1)
    if label_name(assembly)!="LoadWise Rover "+profile:
        raise ValueError("Unexpected product name")
    each=Sequence_TDF_Label()
    shapes.GetComponents_s(assembly,each)
    expected={p.name:p for p in parts}
    records={}
    for i in range(1,each.Length()+1):
        label=each.Value(i)
        name=label_name(label)
        p=expected[name]
        if name in records:
            raise ValueError("Duplicated component "+name)
        shape=shapes.GetShape_s(label)
        if not BRepCheck_Analyzer(shape).IsValid():
            raise ValueError("Invalid BREP solid "+name)
        solids=TopExp_Explorer(shape,TopAbs_SOLID)
        count=0
        while solids.More():
            count+=1
            solids.Next()
        surfaces=Counter()
        faces=TopExp_Explorer(shape,TopAbs_FACE)
        while faces.More():
            face=TopoDS.Face(faces.Current())
            surfaces[BRepAdaptor_Surface(face).GetType().name]+=1
            faces.Next()
        bounds=shape_bounds(shape)
        props=GProp_GProps()
        BRepGProp.VolumeProperties_s(shape,props,True)
        centroid=props.CentreOfMass().Coord()
        volume=props.Mass()
        target_type = {"GeomAbs_Sphere":1} if p.kind=="sphere" else {"GeomAbs_Plane":6}
        error=max(abs(a-b) for a,b in zip(bounds,p.bounds()))
        center_error=max(abs(a-b) for a,b in zip(centroid,p.center_mm))
        if (count!=1 or surfaces!=target_type or max(error,center_error)>ABS_TOL_MM or
                not math.isclose(volume,p.volume(),rel_tol=REL_VOLUME_TOL)):
            raise ValueError(f"{name} round-trip mismatch: {surfaces}, {bounds}, {centroid}, {volume}")
        records[name]=dict(bounds_mm=bounds,geometric_centroid_mm=centroid,volume_mm3=volume,
                           surfaces=dict(surfaces),bounds_max_error_mm=error,centroid_max_error_mm=center_error)
    if set(records)!=set(expected):
        raise ValueError("Incomplete STEP assembly")
    return dict(file=path.name,sha256=hashlib.sha256(path.read_bytes()).hexdigest(),units=unit_names,
                assembly_bounds_mm=shape_bounds(shapes.GetShape_s(assembly)),components=records)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dir",type=Path,default=ROOT/"cad/step",help="Existing STEP folder to verify, or new export directory")
    parser.add_argument("--export",action="store_true",help="Generate STEP files in a fresh directory before reimport")
    parser.add_argument("--report",type=Path,help="Optional new JSON verification receipt")
    args=parser.parse_args()
    if args.report and args.report.exists():
        parser.error("Choose an unused report path")
    if args.export:
        args.dir.mkdir(parents=True,exist_ok=False)
    results={}
    for profile in ("empty",)+PROFILES:
        sdf=world_sdf(profile)
        parts=components(sdf)
        path=args.dir/(profile+".step")
        if args.export:
            export_step(path,parts,profile)
        result=verify_step(path,parts,profile)
        result["sdf_sha256"]=hashlib.sha256(sdf.encode("utf-8")).hexdigest()
        result["declared_mass_kg"]=parameters(profile)["mass_kg"]
        result["declared_mass_com_m"]=parameters(profile)["com_m"]
        if profile in PROFILES:
            run_dir=ROOT/"results/qnx_curved"/(profile+"_adaptive_mission")
            recorded=run_dir/"world.sdf"
            digest=hashlib.sha256(recorded.read_bytes()).hexdigest()
            mission=json.loads((run_dir/"mission.json").read_bytes())
            native=json.loads((run_dir/"native.json").read_bytes())
            if (native["status"]!="passed" or mission["run_id"]!=native["run_id"] or
                    digest!=mission["world_sha256"] or digest!=native["world_sha256"] or
                    components(recorded.read_text(encoding="utf-8"))!=parts):
                raise ValueError("The retained native experiment world differs from the exported geometry")
            result["matched_native_world"]=dict(path=recorded.relative_to(ROOT).as_posix(),sha256=digest,
                                                run_id=mission["run_id"])
        results[profile]=result
        print(f"{profile}: {len(parts)} analytic solids, bounds mm {result['assembly_bounds_mm']}")
    if args.report:
        args.report.parent.mkdir(parents=True,exist_ok=True)
        sources=("sim/profiles.json","sim/parameters.py","sim/gazebo_world.py","cad/rover_step.py")
        proof=dict(schema="loadwise-cad-roundtrip/1",reader="Open CASCADE XDE via cadquery-ocp-novtk",
                   package_version=version("cadquery-ocp-novtk"),python=sys.version.split()[0],
                   abs_tolerance_mm=ABS_TOL_MM,relative_volume_tolerance=REL_VOLUME_TOL,
                   source_sha256={s:source_sha256(ROOT/s) for s in sources},profiles=results)
        args.report.write_bytes((json.dumps(proof,indent=2,allow_nan=False)+"\n").encode())


if __name__=="__main__":
    main()
