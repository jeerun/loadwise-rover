"""Refine the four optical sheet-metal tire guards for the close UHD camera."""
import math


def guard_mesh(side):
    """Sweep a rolled rectangular section between the two original guard angles."""
    inner, outer = .090, .093
    near, far = -.024, .025
    fillet = .0007
    section = []
    corners = [(inner+fillet, near+fillet, 180), (outer-fillet, near+fillet, 270),
               (outer-fillet, far-fillet, 0), (inner+fillet, far-fillet, 90)]
    for radius, axial, degrees in corners:
        for step in range(5):
            phi = math.radians(degrees+90*step/4)
            nr, ny = math.cos(phi), math.sin(phi)
            section.append((radius+fillet*nr, axial+fillet*ny, nr, ny))

    points, normals, faces = [], [], []
    segments, count = 96, len(section)
    for ring in range(segments+1):
        theta = math.radians(32+116*ring/segments)
        co, si = math.cos(theta), math.sin(theta)
        for radius, axial, nr, ny in section:
            points.append((radius*co, side*axial, radius*si))
            normals.append((nr*co, side*ny, nr*si))
        if ring:
            for j in range(count):
                a, b = (ring-1)*count+j, (ring-1)*count+(j+1)%count
                face = [a,b,b+count,a+count]
                faces.append(face if side==1 else face[::-1])

    # Duplicate the end vertices for a crisp cut face at either end of the sheet.
    for ring, outward in [(0,-1),(segments,1)]:
        theta = math.radians(32+116*ring/segments)
        normal = (-outward*math.sin(theta), 0., outward*math.cos(theta))
        begin = len(points)
        points.extend(points[ring*count:(ring+1)*count])
        normals.extend([normal]*count)
        cap = list(range(begin,begin+count))
        faces.append(cap if outward==side else cap[::-1])
    return points, normals, faces


def refine_wheel_arches(stage):
    from pxr import UsdGeom, UsdPhysics

    guards = [prim for prim in stage.Traverse() if prim.GetName()=="TireGuard"]
    if len(guards)!=4:
        raise ValueError("Expected four optical tire guards on the steering knuckles")
    for prim in guards:
        if not prim.IsA(UsdGeom.Mesh) or prim.HasAPI(UsdPhysics.CollisionAPI):
            raise ValueError(f"Refusing to change a physical or unsupported tire guard: {prim.GetPath()}")
        mesh = UsdGeom.Mesh(prim)
        original = mesh.GetPointsAttr().Get()
        if len(original)!=76 or not math.isclose(abs(original[0][1]),.024,abs_tol=1e-7):
            raise ValueError("The original stamped guard changed; check its design dimensions")
        side = 1 if original[0][1]<0 else -1
        points, normals, faces = guard_mesh(side)
        mesh.CreatePointsAttr().Set(points)
        mesh.CreateNormalsAttr().Set(normals)
        mesh.SetNormalsInterpolation(UsdGeom.Tokens.vertex)
        mesh.CreateFaceVertexCountsAttr().Set([len(f) for f in faces])
        mesh.CreateFaceVertexIndicesAttr().Set([v for face in faces for v in face])
        mesh.CreateExtentAttr().Set(UsdGeom.PointBased.ComputeExtent(mesh.GetPointsAttr().Get()))
    return dict(guards=len(guards), angular_segments=96, original_segments=18,
                radius_range_m=[.090,.093], edge_radius_m=.0007, surface="optical mesh")
