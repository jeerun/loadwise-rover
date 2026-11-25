"""Optical workcell surrounding the measured SDF pickup stand for close photography."""
from pxr import Gf,UsdGeom
from isaac_bridge.finish import bind,block,material,shell


def dress(stage):
    root="/World/ServiceCell"
    UsdGeom.Xform.Define(stage,root)
    gray=material(stage,"CellPaint",(.127,.171,.165),.46,.21)
    drawer=material(stage,"CellPanel",(.173,.208,.200),.43,.25)
    gasket=material(stage,"CellGasket",(.025,.032,.035),.71,.04)
    metal=material(stage,"CellGalvanized",(.32,.363,.37),.34,.77)
    amber=material(stage,"CellStripe",(.545,.288,.053),.56,.12)
    steel=material(stage,"CellBlueSteel",(.083,.118,.13),.34,.55)
    # Low service cabinets run along the opposite side of the pickup bay.
    # All optical structures are behind the historic west edge of the mechanism.
    for i,(y,w) in enumerate(((-.74,.66),(-.04,.68),(.67,.69),(1.38,.68))):
        s=f"{root}/Bay{i}"
        block(stage,s+"Plinth",(-.70,y,.040),(.294,w-.035,.079),gasket)
        shell(stage,s+"Frame",(-.73,y,.313),(.34,w,.49),.012,gray)
        shell(stage,s+"DoorSeal",(-.555,y,.312),(.011,w-.038,.450),.004,gasket)
        shell(stage,s+"AccessPanel",(-.548,y,.311),(.011,w-.050,.443),.004,drawer)
        block(stage,s+"Sill",(-.545,y,.079),(.016,w-.025,.018),metal)
        for j in range(7):
            yy=y-.19+j*.038
            shell(stage,s+"Vent"+str(j),(-.541,yy,.154),(.006,.020,.066),.002,steel)
        for j,yy in enumerate((y-.24,y+.24)):
            hinge=UsdGeom.Cylinder.Define(stage,s+"Pivot"+str(j))
            hinge.CreateRadiusAttr(.007);hinge.CreateHeightAttr(.037)
            hinge.AddTranslateOp().Set(Gf.Vec3d(-.536,yy,.344))
            bind(hinge.GetPrim(),metal)
        block(stage,s+"KickStripe",(-.534,y,.053),(.002,w-.080,.008),amber)
    for i,yy in enumerate((-.85,.16,1.17)):
        s=f"{root}/BenchPost{i}"
        shell(stage,s,(-.95,yy,.39),(.045,.046,.78),.003,steel)
        shell(stage,s+"Foot",(-.95,yy,.014),(.095,.08,.027),.003,metal)
    shell(stage,root+"/Worktop",(-.81,.14,.79),(.54,2.55,.043),.006,metal)
    # A scribed concrete joint and old lane stripe give the pickup room scale.
    block(stage,root+"/FloorJoint",(-.352,.1,.00005),(.0027,2.8,.0001),gasket)
    block(stage,root+"/AisleEdge",(-.411,.12,.00007),(.012,2.7,.00013),amber)
    return dict(kind="Optical maintenance cell",front_face_x_m=-.534,
                nearest_physical_pickup_link="/World/Rig/source",collision=False)
