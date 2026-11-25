"""Translate the dispatch floor's actual metre-scale meshes into optical USD batches."""
from collections import defaultdict
from functools import lru_cache

import numpy as np


@lru_cache(maxsize=512)
def formed_box(dimensions):
    """An edge radius in metres, bounded by the part's original outside dimensions."""
    dims=np.array(dimensions)
    half=dims/2
    radius=min(.013, min(dims)*.095, np.median(dims)*.022)
    corners, normals, faces=[],[],[]
    for axis in range(3):
        u,v=(axis+1)%3,(axis+2)%3
        for sign in (-1,1):
            uv_axes=[]
            for dim in (u,v):
                h=half[dim]
                uv_axes.append((-h,-h+radius*.51,-h+radius,h-radius,h-radius*.51,h))
            offset=len(corners)
            for y in uv_axes[1]:
                for x in uv_axes[0]:
                    p=np.zeros(3);p[axis]=sign*half[axis];p[u]=x;p[v]=y
                    inside=np.clip(p,-half+radius,half-radius)
                    n=p-inside;n/=np.linalg.norm(n)
                    corners.append(inside+radius*n);normals.append(n)
            for row in range(5):
                for col in range(5):
                    i=offset+row*6+col
                    f=[i,i+1,i+7,i,i+7,i+6]
                    if sign<0:f=[i,i+7,i+1,i,i+6,i+7]
                    faces.extend(f)
    return np.asarray(corners),np.asarray(normals),np.asarray(faces,dtype=np.int32)


def geometry_arrays(geometry):
    pos=np.asarray(geometry.get('positions',geometry.get('position')),dtype=np.float64).reshape(-1,3)
    raw=geometry.get('indices',geometry.get('index'))
    idx=np.arange(len(pos),dtype=np.int32) if raw is None else np.asarray(raw,dtype=np.int32).ravel()
    if len(idx)%3 or min(idx)<0 or max(idx)>=len(pos):
        raise ValueError('Only indexed source triangles can be photographed')
    raw_normal=geometry.get('normals',geometry.get('normal'))
    if raw_normal is None:
        triangles=idx.reshape(-1,3)
        area=np.cross(pos[triangles[:,1]]-pos[triangles[:,0]],pos[triangles[:,2]]-pos[triangles[:,0]])
        normal=np.zeros_like(pos)
        for column in range(3):np.add.at(normal,triangles[:,column],area)
        normal/=np.linalg.norm(normal,axis=1).clip(1.e-10)[:,None]
    else:
        normal=np.asarray(raw_normal,dtype=np.float64).reshape(-1,3)
    lo,hi=pos.min(axis=0),pos.max(axis=0)
    is_box=len(pos)==24 and len(idx)==36 and np.all(np.minimum(abs(pos-lo),abs(pos-hi))<1.e-6)
    return pos,normal,idx,is_box,lo,hi


def geometry_batches(stage, model, material):
    from pxr import Gf,Sdf,UsdGeom,Vt
    from isaac_bridge.finish import bind,block,material as coating,shell
    data={k:geometry_arrays(v) for k,v in model['geometry'].items()}
    groups=defaultdict(list); polished=0; cartons=0
    material['paper_tape']=coating(stage,'SealingPaper',(.36,.245,.132),.44,.01)
    material['label']=coating(stage,'CartonLabel',(.72,.705,.616),.81)
    material['ink']=coating(stage,'PackingInk',(.037,.048,.046),.75)
    rover_coatings={v['name'].removeprefix('GuardianFinish_Endurance'):material[k]
                   for k,v in model['materials'].items() if v['name'].startswith('GuardianFinish_Endurance')}
    # Separate optical fasteners and covers follow each measured small rover link.
    scout=UsdGeom.Xform.Define(stage,'/World/Factory/InspectionHardware')
    wheel_count=0
    authored_scout=sum(1 for i in model['instances'] if i['views']==['inspection'] and i['matrix'][14]<.20)
    for item in model['instances']:
        g=item['geometry'];m=item['material']
        p,n,idx,box,lo,hi=data[g]
        M=np.asarray(item['matrix'],dtype=np.float64).reshape(4,4).T
        if not np.isfinite(M).all() or not np.allclose(M[3],(0,0,0,1),atol=1.e-6):
            raise ValueError('Invalid affine Three.js world matrix')
        A=M[:3,:3]
        scale=np.linalg.norm(A,axis=0)
        if min(scale)<1.e-9:raise ValueError('Singular source transform')
        same_orientation=np.linalg.det(A)>0
        physical=(hi-lo)*scale
        if m+'::floor' in material and min(physical[:2])>2. and physical[2]<.12 and M[2,3]<.04:
            m+='::floor'
        elif m+'::pallet' in material and box and min(physical)>.014 and physical[2]<.20:
            m+='::pallet'
        if box and min(physical)>.007 and np.max(physical)<8.:
            q,normal,faces=formed_box(tuple(np.round(physical,7)))
            rot=A/scale
            points=q@rot.T + A@((lo+hi)/2) + M[:3,3]
            normal=normal@np.linalg.inv(rot)
            polished+=1
        else:
            points=p@A.T+M[:3,3]
            normal=n@np.linalg.inv(A)
            faces=idx
        normal/=np.linalg.norm(normal,axis=1).clip(1.e-12)[:,None]
        if not same_orientation:faces=faces.reshape(-1,3)[:,::-1].ravel()
        # Planar world UVs retain the floor coating grain at the same scale
        # across independent slabs, material batches and camera views.
        # Project onto each surface plane. A shoulder or an upright enclosure
        # receives an actual machining grain rather than a collapsed XY sample.
        dominant=np.abs(normal).argmax(axis=1)
        uv=np.empty((len(points),2))
        density=.5 if m.endswith('::floor') else (2. if m.endswith('::pallet') else .77)
        if model['materials'][item['material']]['name'].startswith('Scout '):density=4.
        for a,(u,v) in enumerate(((1,2),(0,2),(0,1))):
            ids=dominant==a
            uv[ids,0]=points[ids,u]*density
            uv[ids,1]=points[ids,v]*density
        visibility=tuple(sorted(item.get('views',model['cameras'])))
        if not visibility:continue
        groups[(m,visibility)].append((points,normal,faces,uv))
        if box and model['materials'][item['material']]['name']=='glass' and np.allclose(physical,(.165,.011,.112),atol=.0001):
            x,y,z=physical/2
            # The insert sits flush on the existing south-facing pendant window.
            center=A@((lo+hi)/2)+M[:3,3]
            orient=A/scale
            quad=np.array([(-x+.002,-y-.00015,-z+.002),(x-.002,-y-.00015,-z+.002),
                           (x-.002,-y-.00015,z-.002),(-x+.002,-y-.00015,z-.002)])@orient.T+center
            groups[('pendant',visibility)].append((quad,np.tile(-orient[:,1],(4,1)),
                np.array((0,1,2,0,2,3)),np.array(((0,0),(1,0),(1,1),(0,1)))))
        if box and model['materials'][item['material']]['name'] in ('kraft','carton') and min(physical)>.1:
            cartons+=1
            X,Y,Z=physical*.5
            orient=A/scale;center=A@((lo+hi)/2)+M[:3,3]
            def face(key,quad):
                xyz=np.asarray(quad)@orient.T+center
                n0=np.cross(xyz[1]-xyz[0],xyz[2]-xyz[0]);n0/=np.linalg.norm(n0)
                groups[(key,visibility)].append((xyz,np.tile(n0,(4,1)),
                    np.array((0,1,2,0,2,3)),np.zeros((4,2))))
            band=min(.023,Y*.14)
            face('paper_tape',[(-X+.003,-band,Z+.0006),(X-.003,-band,Z+.0006),
                                (X-.003,band,Z+.0006),(-X+.003,band,Z+.0006)])
            x=.28*X;z=.18*Z;w=min(.054,X*.3);h=min(.031,Z*.32);side=-Y-.00065
            face('label',[(x-w,side,z-h),(x+w,side,z-h),(x+w,side,z+h),(x-w,side,z+h)])
            for j in (0,2,3,5,6,8,10):
                l=x-w*.76+w*.126*j;r=l+w*(.050 if j%2 else .075)
                face('ink',[(l,side-.0004,z-h*.56),(r,side-.0004,z-h*.56),
                            (r,side-.0004,z+h*.62),(l,side-.0004,z+h*.62)])
        scout_body=box and np.allclose(physical,(.076,.128,.066),atol=1.e-5)
        scout_tire=not box and np.all((physical>.046)&(physical<.049))
        if authored_scout<=3 and visibility==('inspection',) and (scout_body or scout_tire):
            part=UsdGeom.Xform.Define(stage,scout.GetPath().AppendChild('Link'+str(wheel_count if not box else 'Body')))
            part.AddTransformOp().Set(Gf.Matrix4d(*M.T.ravel().tolist()))
            path=str(part.GetPath())
            if box:
                shell(stage,path+'/TopServiceCover',(0,0,.0328),(.066,.107,.0029),.002,rover_coatings['Graphite'])
                shell(stage,path+'/SensorWindow',(.038,0,.006),(.002,.075,.017),.001,rover_coatings['Glass'])
                block(stage,path+'/StatusWindow',(.0391,-.007,.008),(.0007,.017,.0023),rover_coatings['SafetyAmber'])
                for j,(x,y) in enumerate(((-.024,-.040),(.024,-.040),(.024,.040),(-.024,.040))):
                    head=UsdGeom.Cylinder.Define(stage,path+'/CaptiveScrew'+str(j))
                    head.CreateRadiusAttr(.0021);head.CreateHeightAttr(.0007)
                    head.AddTranslateOp().Set(Gf.Vec3d(x,y,.0344))
                    bind(head.GetPrim(),rover_coatings['Machined'])
            else:
                outward=1 if wheel_count==0 else -1
                wheel_count+=1
                for j,(radius,y,length,mat) in enumerate(((.014,.0201,.0055,'Graphite'),(.009,.0229,.0014,'Machined'),
                                                         (.0033,.0238,.0015,'DarkOrange'))):
                    hub=UsdGeom.Cylinder.Define(stage,path+'/Hub'+str(j))
                    hub.CreateAxisAttr('Y');hub.CreateRadiusAttr(radius);hub.CreateHeightAttr(length)
                    hub.AddTranslateOp().Set(Gf.Vec3d(0,outward*y,0))
                    bind(hub.GetPrim(),rover_coatings[mat])
    by_view=defaultdict(list)
    triangles=0
    for ordinal,((key,views),parts) in enumerate(groups.items()):
        path=f'/World/Factory/Batch_{ordinal:04}'
        mesh=UsdGeom.Mesh.Define(stage,path)
        points,normals,indices,uvs=[],[],[],[]
        at=0
        for p,n,i,uv in parts:
            points.append(p);normals.append(n);indices.append(i+at);uvs.append(uv);at+=len(p)
        faces=np.concatenate(indices)
        triangles+=len(faces)//3
        mesh.CreatePointsAttr(Vt.Vec3fArray.FromNumpy(np.concatenate(points).astype(np.float32)))
        mesh.CreateNormalsAttr(Vt.Vec3fArray.FromNumpy(np.concatenate(normals).astype(np.float32)))
        mesh.SetNormalsInterpolation('vertex')
        mesh.CreateFaceVertexCountsAttr(Vt.IntArray.FromNumpy(np.full(len(faces)//3,3,dtype=np.int32)))
        mesh.CreateFaceVertexIndicesAttr(Vt.IntArray.FromNumpy(faces.astype(np.int32)))
        mesh.CreateSubdivisionSchemeAttr('none')
        mesh.CreateDoubleSidedAttr(True)
        UsdGeom.PrimvarsAPI(mesh).CreatePrimvar('st',Sdf.ValueTypeNames.TexCoord2fArray,'vertex').Set(
            Vt.Vec2fArray.FromNumpy(np.concatenate(uvs).astype(np.float32)))
        bind(mesh.GetPrim(),material[key])
        by_view[views].append(UsdGeom.Imageable(mesh))
    def show(view):
        if view=='inspection':scout.MakeVisible()
        else:scout.MakeInvisible()
        for views, meshes in by_view.items():
            for mesh in meshes:
                if view in views:mesh.MakeVisible()
                else:mesh.MakeInvisible()
    return show,dict(source_instances=len(model['instances']),geometry_count=len(data),mesh_batches=len(groups),
                     optically_formed_boxes=polished,triangles=triangles,packed_cartons=cartons,
                     inspection_wheel_hubs=wheel_count,inspection_source_components=authored_scout)
