"""Optical receiving hardware in the frame of the measured shelf contact plate."""
from pxr import Gf, UsdGeom

from isaac_bridge.endurance_vehicle import equipment_case, stencil
from isaac_bridge.finish import shell
from isaac_bridge.industrial_vehicle import cylinder


def movable_case(stage, mats, dimensions):
    existing = stage.GetPrimAtPath('/World/Rover/base/CargoFixture/TransitCase')
    if not existing:
        raise ValueError('Expected the original latched transit case on the carrier')
    stage.RemovePrim(existing.GetPath())
    path = '/World/Transfer/Case'
    frame = UsdGeom.Xform.Define(stage, path)
    equipment_case(stage, path + '/Surface', {'center_m': (0, 0, 0), 'dimensions_m': dimensions}, mats)
    return frame


def pusher_face(stage, mats, dimensions):
    path = '/World/Transfer/Pusher'
    frame = UsdGeom.Xform.Define(stage, path)
    dx, dy, dz = dimensions
    shell(stage, path + '/AnodizedBlade', (0, 0, 0), (dx, dy, dz), .003, mats['Titanium'])
    # The pads are flush with the collision face. The optical skin remains
    # inside the pusher's recorded outer dimensions.
    for i, x in enumerate((-.33 * dx, .33 * dx)):
        shell(stage, path + f'/ContactPad{i}', (x, .5 * dy - .0018, 0),
              (.17 * dx, .0036, .84 * dz), .001, mats['Rubber'])
    shell(stage, path + '/AmberSpine', (0, 0, .5 * dz - .0015),
          (.82 * dx, .7 * dy, .003), .0007, mats['SafetyAmber'])
    return frame


def pusher_drive(stage, mats, home, pad_depth):
    """Fixture skin between the stationary service foot and the measured pad back face."""
    root = '/World/Transfer/PusherDrive'
    node = UsdGeom.Xform.Define(stage, root)
    node.AddTranslateOp().Set(Gf.Vec3d(*home[:3]))
    node.AddOrientOp(UsdGeom.XformOp.PrecisionDouble).Set(Gf.Quatd(home[6], Gf.Vec3d(*home[3:6])))
    z_floor = -home[2]
    fixed_y = -.40
    shell(stage, root+'/Shoe',(0,fixed_y-.062,z_floor+.008),(.202,.172,.016),.005,mats['Titanium'])
    shell(stage, root+'/Housing',(0,fixed_y-.062,z_floor/2),(.151,.125,-z_floor),
          .012,mats['Graphite'])
    shell(stage, root+'/Cover',(0,fixed_y-.068,-.002),(.185,.145,.067),.010,mats['Flank'])
    shell(stage, root+'/Mark',(0,fixed_y-.068,.032),(.139,.011,.004),.001,mats['SafetyAmber'])
    y_axis = Gf.Rotation(Gf.Quatd(home[6], Gf.Vec3d(*home[3:6]))).TransformDir(Gf.Vec3d(0,1,0))
    stages = []
    for k, radius in enumerate((.024,.019,.014,.009)):
        outer = UsdGeom.Xform.Define(stage, root+f'/TubeStage{k}')
        position, scale = outer.AddTranslateOp(), outer.AddScaleOp()
        for j, x in enumerate((-.057,.057)):
            cylinder(stage, str(outer.GetPath())+f'/Tube{j}',(x,0,0),radius,1.,'Y',
                     mats['Flank'] if k==0 else mats['Machined'])
        stages.append((position,scale))

    def update(pad):
        offset = Gf.Dot(Gf.Vec3d(*pad[:3])-Gf.Vec3d(*home[:3]),y_axis)
        exposed = offset - pad_depth/2 - fixed_y
        if exposed <= 0:
            raise ValueError('Observed pusher moved behind its fixed housing')
        step = exposed / len(stages)
        for i,(p,s) in enumerate(stages):
            p.Set(Gf.Vec3d(0,fixed_y+(i+.5)*step,0))
            s.Set(Gf.Vec3f(1,step+.0002,1))
    return update


def receiving_surface(stage, mats, dimensions, height_above_floor, powered):
    """Plate origin is its collision center. Longitudinal transport is along local Y."""
    path = '/World/Transfer/ReceivingTable'
    frame = UsdGeom.Xform.Define(stage, path)
    width, length, thickness = dimensions
    top = thickness / 2
    floor = -height_above_floor
    sill = min(.070, .21 * height_above_floor)
    steel, charcoal, bright = mats['Titanium'], mats['Graphite'], mats['Machined']
    coat = mats['SafetyAmber']
    shell(stage, path + '/ClosedDeck', (0, 0, -.002), (width, length, thickness-.004),
          .003, charcoal)
    if powered:
        # The physical model can represent belt traction on a common support
        # plane. These axially symmetric rollers are optical; rotation is unmeasured.
        radius = .012
        count = max(9, round((length - .004) / .027))
        pitch = (length - .004) / count
        for i in range(count):
            y = (.5 + i - count / 2) * pitch
            cylinder(stage, path + f'/Roll{i:03}', (0, y, top - radius),
                     radius, width - .045, 'X', bright if i % 4 else steel)
    else:
        shell(stage, path + '/ContactBed', (0, 0, top - .002), (width - .008, length - .004, .004),
              .0009, steel)
        for i, fraction in enumerate((-.32, -.12, .12, .32)):
            shell(stage, path + f'/WearStrip{i}', (fraction * width, 0, top - .0004),
                  (.019, length - .014, .0008), .00019, bright)
    for i, side in enumerate((-1, 1)):
        x = side * (width / 2 - .014)
        shell(stage, path + f'/BoxRail{i}', (x, 0, top - sill / 2 - .003),
              (.027, length, sill), .004, charcoal)
        shell(stage, path + f'/Edge{i}', (x, 0, top - .004), (.025, length - .004, .008),
              .001, coat)
        for j, fraction in enumerate((-.43, .43)):
            y = fraction * length
            foot_z = floor + .008
            column_top = top - sill / 2
            shell(stage, path + f'/Column{i}{j}', (x, y, (foot_z + column_top) / 2),
                  (.035, .043, column_top - foot_z), .003, charcoal)
            shell(stage, path + f'/Foot{i}{j}', (x, y, foot_z), (.058, .066, .016), .004, steel)
            cylinder(stage, path + f'/CaptiveBolt{i}{j}', (x - side*.017, y + .021, foot_z+.008),
                     .004, .003, 'Z', bright)
        for j in range(5):
            y = (j-2) * length/5.2
            cylinder(stage, path+f'/RailFixing{i}{j}', (x+side*.014, y, top-.039),
                     .004, .002, 'X', bright)
    for i, y in enumerate((-.43 * length, .43 * length)):
        shell(stage, path + f'/Stretcher{i}', (0, y, floor + .093), (width - .036, .026, .027),
              .003, charcoal)
    face_x = width/2 + .001
    shell(stage, path+'/Placard', (face_x, .2*length, top-.044), (.004, .215, .031),
          .001, charcoal)
    stencil(stage, path + '/CellName', 'LINE 02' if powered else 'BAY A', .014,
            lambda u,v: (face_x+.0021, .2*length-.063+u, top-.051+v), mats['Ceramic'])
    return frame
