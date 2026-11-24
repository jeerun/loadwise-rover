"""Original Endurance cargo bodywork, in the new plant's metre-scale link frames."""
import math

from pxr import Gf, Usd, UsdGeom

from isaac_bridge.finish import bar, bind, material, shell
from isaac_bridge.industrial_vehicle import cylinder
from isaac_bridge.lifting_hardware import rocker

BASE='/World/Rover/base'
LINKS=('base','knuckle_fl','wheel_fl','knuckle_fr','wheel_fr','knuckle_rl','wheel_rl','knuckle_rr','wheel_rr')


def metalwork(stage):
    values={
        'Carbon':((.019,.027,.031),.35,.20), 'Graphite':((.041,.056,.063),.35,.36),
        'Flank':((.085,.107,.116),.32,.43), 'Pan':((.023,.030,.033),.46,.32),
        'Titanium':((.49,.51,.49),.28,.79), 'Machined':((.60,.66,.67),.24,.86),
        'Bronze':((.495,.273,.096),.37,.64), 'SafetyAmber':((.93,.34,.022),.34,.18),
        'Case':((.70,.085,.008),.37,.10), 'DarkOrange':((.245,.025,.005),.44,.19),
        'CaseSeal':((.021,.026,.024),.67,.04), 'Rubber':((.016,.019,.020),.65,.025),
        'Tread':((.025,.029,.029),.82,.02), 'Glass':((.016,.037,.045),.14,.35),
        'Ceramic':((.74,.75,.71),.38,.09), 'Red':((.55,.018,.008),.35,.10)}
    out={key:material(stage,'Endurance'+key,color,rough,metal) for key,(color,rough,metal) in values.items()}
    out['Marker']=material(stage,'EnduranceMarker',(.69,.84,.85),.26,.13,(.64,.90,.91))
    return out


def surface(stage,path,points,faces,mat,normals=None):
    mesh=UsdGeom.Mesh.Define(stage,path)
    mesh.CreatePointsAttr(points)
    mesh.CreateFaceVertexCountsAttr([len(face) for face in faces])
    mesh.CreateFaceVertexIndicesAttr([i for face in faces for i in face])
    mesh.CreateSubdivisionSchemeAttr('none')
    mesh.CreateDoubleSidedAttr(True)
    if normals:
        mesh.CreateNormalsAttr(normals)
        mesh.SetNormalsInterpolation('vertex')
    bind(mesh.GetPrim(),mat)
    return mesh


def cabinet(stage,path,sections,mat):
    """Form a sealed sheet-metal housing from bevelled rectangular cross-sections."""
    verts=[];faces=[]
    for z,x0,x1,half,cut in sections:
        verts.extend((x,y,z) for x,y in ((x0+cut,-half),(x1-cut,-half),(x1,-half+cut),
            (x1,half-cut),(x1-cut,half),(x0+cut,half),(x0,half-cut),(x0,-half+cut)))
    for k in range(len(sections)-1):
        for i in range(8):
            a=8*k+i;b=8*k+(i+1)%8
            faces.append((a,b,b+8,a+8))
    faces.extend((list(reversed(range(8))),list(range(len(verts)-8,len(verts)))))
    return surface(stage,path,verts,faces,mat)


def side_plate(stage,path,outline,y,thickness,mat):
    pts=[(x,y+d,z) for d in (-thickness/2,thickness/2) for x,z in outline]
    n=len(outline)
    faces=[list(range(n)),list(reversed(range(n,2*n)))]
    faces.extend((i,n+i,n+(i+1)%n,(i+1)%n) for i in range(n))
    return surface(stage,path,pts,faces,mat)


def front_sheet(stage,path,coords,mat):
    # Folded aluminium faces and marker inlays live just off their parent skin.
    return surface(stage,path,coords,[list(range(len(coords)))],mat)


def stencil(stage,path,word,scale,point,mat):
    """Original single-stroke shop markings, cut as triangles into both renderers."""
    strokes={
        'L':[[[0,1],[0,0],[.65,0]]], 'W':[[[0,1],[.12,0],[.38,.55],[.65,0],[.78,1]]],
        'A':[[[0,0],[.26,1],[.40,1],[.68,0]],[[.12,.38],[.56,.38]]],
        'C':[[[.63,.86],[.51,1],[.13,1],[.01,.87],[.01,.14],[.13,0],[.51,0],[.64,.13]]],
        'D':[[[0,0],[0,1],[.40,1],[.65,.78],[.65,.20],[.42,0],[0,0]]],
        'E':[[[.63,1],[0,1],[0,0],[.63,0]],[[0,.52],[.48,.52]]],
        'I':[[[.10,1],[.56,1]],[[.33,1],[.33,0]],[[.10,0],[.56,0]]],
        'N':[[[0,0],[0,1],[.64,0],[.64,1]]],
        'O':[[[.12,0],[0,.15],[0,.86],[.13,1],[.50,1],[.64,.86],[.64,.15],[.50,0],[.12,0]]],
        'R':[[[0,0],[0,1],[.50,1],[.64,.87],[.64,.65],[.48,.52],[0,.52]],[[.31,.52],[.68,0]]],
        'S':[[[.63,.95],[.48,1],[.13,1],[.02,.87],[.02,.66],[.14,.55],[.51,.46],[.63,.34],[.63,.14],[.50,0],[.14,0],[0,.09]]],
        'T':[[[0,1],[.67,1]],[[.33,1],[.33,0]]],
        'V':[[[0,1],[.31,0],[.37,0],[.68,1]]],
        'Y':[[[0,1],[.33,.54],[.64,1]],[[.33,.54],[.33,0]]],
        'B':[[[0,0],[0,1],[.49,1],[.62,.88],[.62,.67],[.49,.56],[0,.56]],[[.46,.56],[.66,.42],[.66,.14],[.51,0],[0,0]]],
        '0':[[[.1,0],[0,.12],[0,.88],[.1,1],[.56,1],[.66,.88],[.66,.12],[.56,0],[.1,0]]],
        '2':[[[0,.80],[.10,1],[.54,1],[.66,.86],[.64,.67],[.02,.10],[.02,0],[.67,0]]],
        '3':[[[.02,1],[.62,1],[.36,.56],[.64,.48],[.65,.15],[.52,0],[0,0]]],
        'K':[[[.01,0],[.01,1]],[[.64,1],[.04,.47],[.68,0]]],
        'G':[[[.64,.85],[.55,1],[.12,1],[.01,.85],[.01,.15],[.13,0],[.55,0],[.65,.10],[.65,.48],[.36,.48]]],
        '/':[[[0,0],[.40,1]]]}
    verts=[];quads=[];advance=0.
    for ch in word:
        for line in ([] if ch==' ' else strokes[ch]):
            for a,b in zip(line,line[1:]):
                dx,dy=b[0]-a[0],b[1]-a[1]; length=math.hypot(dx,dy)
                ux,uy=-dy/length*.047,dx/length*.047
                i=len(verts)
                verts.extend(point(scale*(advance+x),scale*y) for x,y in (
                    (a[0]-ux,a[1]-uy),(b[0]-ux,b[1]-uy),(b[0]+ux,b[1]+uy),(a[0]+ux,a[1]+uy)))
                quads.append([i,i+1,i+2,i+3])
        advance+=.95 if ch!=' ' else .36
    return surface(stage,path,verts,quads,mat)


def running_gear(stage,tag,radius,width,m):
    w='/World/Rover/wheel_'+tag
    k='/World/Rover/knuckle_'+tag
    sign=1 if tag[1]=='l' else -1
    wheel=UsdGeom.Xform.Define(stage,w+'/Rotating')
    w=str(wheel.GetPath())
    cylinder(stage,w+'/TubelessCarcass',(0,0,0),radius*.966,width*.98,'Y',m['Rubber'])
    # Profiled tread jointed across the crown. Every outside block reaches the
    # actual contact radius; relief and sipes are carved inward.
    pts=[]; faces=[]
    for hand in (-1,1):
        for j in range(48):
            theta=math.tau*j/48
            start=len(pts)
            for fraction,rad,direction in ((.018,.985,0),(.08,1.,.008),(.57,1.,.036),(.85,.995,.063),(1.,.976,.075)):
                for shift,depth in ((-.056,-.018),(-.052,0),(.046,0),(.052,-.018)):
                    a=theta+direction+shift
                    pts.append((radius*(rad+depth)*math.cos(a),hand*width*.5*fraction,radius*(rad+depth)*math.sin(a)))
            for row in range(4):
                for col in range(3):
                    a=start+4*row+col
                    f=[a,a+1,a+5,a+4]
                    faces.append(f if hand<0 else f[::-1])
    surface(stage,w+'/DirectionalCrown',pts,faces,m['Tread'])
    outer=sign*width*.505
    # The hub motor and its service cover occupy the wheel centre. The visible
    # black tyre and the removable cover are on the measured spinning link.
    cylinder(stage,w+'/Sidewall',(0,outer,0),radius*.87,.0016,'Y',m['Rubber'])
    cylinder(stage,w+'/PressedRim',(0,outer+sign*.0013,0),radius*.68,.003,'Y',m['Titanium'])
    cylinder(stage,w+'/RetainingBead',(0,outer+sign*.0025,0),radius*.63,.003,'Y',m['Carbon'])
    cylinder(stage,w+'/DriveCover',(0,outer+sign*.0049,0),radius*.57,.006,'Y',m['Flank'])
    cylinder(stage,w+'/ServiceRing',(0,outer+sign*.0082,0),radius*.30,.0018,'Y',m['Machined'])
    cylinder(stage,w+'/SealedAxle',(0,outer+sign*.0096,0),radius*.255,.0026,'Y',m['Carbon'])
    for j in range(6):
        a=math.tau*j/6
        pos=(radius*.455*math.cos(a),outer+sign*.0085,radius*.455*math.sin(a))
        cylinder(stage,w+f'/CoverBoss{j}',pos,.0065,.0033,'Y',m['Pan'])
        cylinder(stage,w+f'/CoverBolt{j}',(pos[0],pos[1]+sign*.0017,pos[2]),.0047,.002,'Y',m['Titanium'])
        cylinder(stage,w+f'/HexSocket{j}',(pos[0],pos[1]+sign*.00285,pos[2]),.0021,.0005,'Y',m['Carbon'])
    bar(stage,k+'/AxleUpright',(.003,-sign*width*.29,-.013),(-.015,-sign*width*.40,.036),.037,.022,m['Flank'])
    cylinder(stage,k+'/MotorEndPlate',(0,-sign*(width/2+.007),0),radius*.47,.011,'Y',m['Pan'])
    # A fixed pressed mudguard turns with its kingpin and keeps its service
    # opening above the actual wheel radius. It cannot rotate with the tyre.
    profile=[(-.075,.077),(-.057,.098),(-.037,.108),(.043,.108),(.061,.101),(.078,.081)]
    points=[];faces=[]
    for x,z in profile:
        points.extend(((x,-width*.56,z-.008),(x,-width*.56,z-.002),(x,-width*.49,z),
                       (x,width*.49,z),(x,width*.56,z-.002),(x,width*.56,z-.008)))
    for i in range(len(profile)-1):
        for j in range(5):
            a=6*i+j;faces.append((a,a+1,a+7,a+6))
    surface(stage,k+'/PressedGuard',points,faces,m['Graphite'])
    for j,x in enumerate((-.047,.047)):
        bar(stage,k+f'/GuardStay{j}',(x,-sign*width*.52,.091),(x*.42,-sign*width*.52,.035),.009,.009,m['Flank'])


def body(stage,spec,m,parts):
    root=BASE+'/Carrier'
    hx=spec['contact_half_length_m'];hy=spec['contact_half_width_m']
    front=parts['crash_nose'];rear=parts['rear_crush']
    nose=front['center_m'][0]+front['dimensions_m'][0]/2
    tail=rear['center_m'][0]-rear['dimensions_m'][0]/2
    # The low battery enclosure is broad through its service doors and steps
    # inward before each axle to provide steering clearance.
    cabinet(stage,root+'/Underpan',[(.045,-.296,.286,.170,.046),(.052,-.308,.292,.190,.044),
            (.071,-.308,.292,.200,.046)],m['Pan'])
    cabinet(stage,root+'/BatteryCase',[(.062,-.275,.265,.195,.056),(.074,-.284,.278,.217,.053),
            (.172,-.281,.278,.217,.053),(.186,-.273,.271,.206,.052)],m['Graphite'])
    cabinet(stage,root+'/UpperEquipmentDeck',[(.176,-.319,.300,.182,.053),(.186,-.323,.303,.194,.054),
            (.194,-.320,.300,.192,.054)],m['Flank'])
    for end,x0,x1 in (('Front',.198,nose),('Rear',tail,-.198)):
        q=root+'/'+end
        cabinet(stage,q+'/Frame',[(.071,x0+.004,x1-.006,.125,.044),(.078,x0,x1,.148,.038),
                (.124,x0,x1,.148,.038),(.131,x0+.005,x1-.007,.142,.038)],m['Pan'])
        cabinet(stage,q+'/Header',[(.128,x0+.008,x1-.043,.141,.033),(.134,x0+.004,x1-.042,.151,.038),
                (.180,x0+.004,x1-.042,.151,.038),(.191,x0+.011,x1-.052,.144,.038)],m['Graphite'])
        cabinet(stage,q+'/RemovableLid',[(.191,x0+.015,x1-.052,.143,.035),(.195,x0+.015,x1-.052,.143,.035),
                (.199,x0+.019,x1-.056,.139,.035)],m['Flank'])
        for j,xx in enumerate((x0+.058,x1-.095)):
            for i,s in enumerate((-1,1)):
                cylinder(stage,q+f'/CoverScrew{j}{i}',(xx,s*.114,.1993),.0045,.0008,'Z',m['Titanium'])
                cylinder(stage,q+f'/Socket{j}{i}',(xx,s*.114,.19975),.002,.0004,'Z',m['Carbon'])
        endx=x1-.008 if end=='Front' else x0+.008
        shell(stage,q+'/ShockBumper',(endx,0,.101),(.016,.206,.045),.004,m['Rubber'])
        shell(stage,q+'/ImpactRetainer',(endx+(.0086 if end=='Front' else -.0086),0,.103),
              (.0018,.155,.009),.0005,m['SafetyAmber'])
    for s in (-1,1):
        q=root+('/Port' if s>0 else '/Starboard')
        y=s*.2178
        shell(stage,q+'/ServiceGasket',(-.019,y,.126),(.388,.0034,.088),.001,m['Carbon'])
        shell(stage,q+'/BatteryAccess',(-.019,y+s*.0022,.126),(.380,.0037,.081),.0012,m['Flank'])
        # Gravure-style manufacturer identification. It is readable from each
        # side and built from the same physical geometry in browser and RTX.
        face=y+s*.00445
        stencil(stage,q+'/Maker','LOADWISE',.021,
                lambda u,v:(.005+s*(.077-u),face,.122+v),m['Ceramic'])
        for j,dx in enumerate((-.172,.140)):
            cylinder(stage,q+f'/DoorLatch{j}',(dx,face,.147),.0085,.0023,'Y',m['Titanium'])
            shell(stage,q+f'/DriverSlot{j}',(dx,face+s*.00125,.147),(.008,.0005,.0018),.0001,m['Carbon'])
        for j in range(5):
            shell(stage,q+f'/Vent{j}',(-.153+j*.012,face,.110),(.005,.0018,.026),.0005,m['Carbon'])
        shell(stage,q+'/SideBumper',(-.010,y+s*.003,.081),(.395,.011,.020),.0027,m['Rubber'])
        for j,xx in enumerate((-.158,.121)):
            shell(stage,q+f'/Retroreflector{j}',(xx,y+s*.009,.082),(.053,.0012,.008),.0003,m['SafetyAmber'])
        for direction in (-1,1):
            x=direction*hx
            for fore in (-1,1):
                bar(stage,q+f'/ControlArm{direction+1}_{fore+1}',(x+fore*.052,s*.130,.101),
                    (x+fore*.012,s*(hy-.034),.101),.019,.018,m['Graphite'])
            shell(stage,q+f'/CarrierFlange{direction+1}',(x,s*.142,.104),(.111,.022,.048),.004,m['Pan'])
    scanner=parts['front_scanner'];xc,yc,zc=scanner['center_m'];dx,dy,dz=scanner['dimensions_m']
    face=xc+dx/2
    # An extended external optical window fronts the mass-modelled scanner.
    header_x=nose-.042
    shell(stage,root+'/FrontScannerWindow',(header_x+.0017,0,zc+.005),(.004,.198,.036),.001,m['Glass'])
    for j,y in enumerate((-.064,-.034,.016)):
        cylinder(stage,root+f'/ScannerBezel{j}',(header_x+.0046,y,zc+.005),.010,.003,'X',m['Titanium'])
        cylinder(stage,root+f'/ScannerLens{j}',(header_x+.0063,y,zc+.005),.0075,.001,'X',m['Glass'])
    for j,s in enumerate((-1,1)):
        shell(stage,root+f'/FrontMarker{j}',(header_x+.0030,s*.088,.174),(.005,.038,.0055),.001,m['Marker'])
    host_x=header_x+.00425
    shell(stage,root+'/DockMarkPlate',(host_x,.066,zc+.003),(.0008,.034,.031),.00018,m['Ceramic'])
    pattern=('1111111','1000001','1011101','1010101','1011001','1000001','1111111')
    for i,row in enumerate(pattern):
        for j,cell in enumerate(row):
            if cell=='1':
                shell(stage,root+f'/DockPrint{i}{j}',(host_x+.00044,.066+(j-3)*.0036,zc+.003+(3-i)*.0036),
                      (.00012,.00361,.00361),.00002,m['Carbon'])
    for j,s in enumerate((-1,1)):
        shell(stage,root+f'/RearMarker{j}',(tail+.006,s*.070,.151),(.007,.044,.006),.0009,m['Red'])


def lift_cassette(stage,items,m):
    root=BASE+'/CargoFixture'
    tray=items['tray']; x,y,z=tray['center_m']; dx,dy,dz=tray['dimensions_m']
    # The mounting pan is a sandwich with folded edge returns. Its top plane
    # coincides with the cargo underside in every selected mass configuration.
    shell(stage,root+'/TrayFrame',(x,y,z-.002),(dx,dy,dz-.004),.006,m['Graphite'])
    shell(stage,root+'/ContactPlate',(x,y,z+dz/2-.002),(dx-.004,dy-.004,.004),.001,m['Titanium'])
    for j,offset in enumerate((-.19,.19)):
        shell(stage,root+f'/TrayCrossMember{j}',(x+offset,y,z-dz/2-.004),
              (.036,dy-.036,.016),.0028,m['Graphite'])
    for direction in (-1,1):
        yc=direction*(dy/2-.003)
        shell(stage,root+f'/TrayEdge{direction+1}',(x,yc,z-.001),(dx*.925,.006,.012),.0018,m['Carbon'])
        for j in range(8):
            xc=x+dx*(j-3.5)/8.5
            cylinder(stage,root+f'/Fixing{direction+1}_{j}',(xc,direction*(dy/2-.012),z+dz/2+.0004),
                     .0034,.0008,'Z',m['Graphite'])
    for side in ('l','r'):
        rail=items['rail_'+side]; rx,ry,rz=rail['center_m']; sx,sy,sz=rail['dimensions_m']
        branch=root+'/'+side
        shell(stage,branch+'/LowerRail',(rx,ry,rz),(sx,sy,sz),.004,m['Graphite'])
        for edge in (-1,1):
            shell(stage,branch+f'/Runner{edge+1}',(rx,ry+edge*(sy/2-.003),rz+sz/2-.001),(sx-.007,.006,.004),.001,m['Machined'])
        for label in ('forward','aft'):
            arm=items[f'arm_{side}_{label}']; center=arm['center_m']; angle=arm['rpy_rad'][1]
            length,width,_=arm['dimensions_m']; axis=Gf.Vec3d(math.cos(angle),0,-math.sin(angle))
            arm_start=Gf.Vec3d(*center)-axis*(length/2)
            node=branch+'/'+label
            xf=UsdGeom.Xform.Define(stage,node)
            xf.AddTranslateOp().Set(arm_start);xf.AddRotateYOp().Set(math.degrees(angle))
            rocker(stage,node+'/Forging',length,width,m['Titanium'] if label=='forward' else m['Graphite'])
            for j,t in enumerate((0.,.5,1.)):
                pos=(length*t,0,0)
                cylinder(stage,node+f'/Bush{j}',pos,.0128,width+.004,'Y',m['Bronze'])
                cylinder(stage,node+f'/Cap{j}',(length*t,(1 if side=='l' else -1)*(width/2+.003),0),
                         .009,.003,'Y',m['Machined'])
            for j,f in enumerate((-.5,.5)):
                point=Gf.Vec3d(*center)+axis*length*f
                shell(stage,node.rsplit('/',1)[0]+f'/{label}Shoe{j}',tuple(point),(.042,.026,.014),.003,m['Graphite'])
    pivot_x,_,pivot_z=items['arm_l_forward']['center_m']
    cylinder(stage,root+'/TransverseShaft',(pivot_x,0,pivot_z),.010,.30,'Y',m['Machined'])
    lower=items['rail_l']['center_m'][2]
    for j,sign in enumerate((-1,1)):
        yc=sign*.040
        a=Gf.Vec3d(pivot_x-.173,yc,lower+.003)
        b=Gf.Vec3d(pivot_x,yc,pivot_z)
        delta=b-a; span=delta.GetLength();axis=delta.GetNormalized()
        # A pinned length-setting strut braces the fixed cassette. The replay
        # never drives this hardware through a lift stroke between profiles.
        axis_frame=root+f'/RackLock{j}'
        xf=UsdGeom.Xform.Define(stage,axis_frame)
        xf.AddTranslateOp().Set(a)
        xf.AddOrientOp().Set(Gf.Quatf(Gf.Rotation(Gf.Vec3d(0,0,1),axis).GetQuat()))
        sleeve=.117
        cylinder(stage,axis_frame+'/Sleeve',(0,0,sleeve/2),.0168,sleeve,'Z',m['Flank'])
        cylinder(stage,axis_frame+'/Gland',(0,0,sleeve),.0185,.013,'Z',m['Bronze'])
        cylinder(stage,axis_frame+'/LockRod',(0,0,(sleeve+span)/2),.0092,span-sleeve,'Z',m['Machined'])
        for k,p in enumerate((a,b)):
            cylinder(stage,root+f'/StrutClevis{j}{k}',tuple(p),.018,.025,'Y',m['Graphite'])
            cylinder(stage,root+f'/StrutPin{j}{k}',tuple(p),.0085,.031,'Y',m['Titanium'])
    for tag in ('fl','fr','rl','rr'):
        latch=items['latch_'+tag]; cx,cy,cz=latch['center_m']; a,b,c=latch['dimensions_m']; s=1 if tag[0]=='f' else -1
        shell(stage,root+'/Shoe'+tag,(cx,cy,cz),(a,b,c),.003,m['Graphite'])
        cylinder(stage,root+'/SpringPin'+tag,(cx-s*.003,cy,cz+.002),.005,b+.003,'Y',m['Machined'])
    if 'cargo' in items:
        equipment_case(stage,root+'/TransitCase',items['cargo'],m)


def equipment_case(stage,root,item,m):
    cx,cy,cz=item['center_m']; a,b,c=item['dimensions_m']
    # Skins, bumpers and fitted lid stay within the real cargo dimensions.
    shell(stage,root+'/Body',(cx,cy,cz-.010),(a-.009,b-.009,c-.020),.011,m['Case'])
    shell(stage,root+'/UpperSeal',(cx,cy,cz+c/2-.020),(a-.004,b-.004,.007),.002,m['CaseSeal'])
    shell(stage,root+'/Lid',(cx,cy,cz+c/2-.0105),(a,b,.015),.005,m['Case'])
    for i,s in enumerate((-1,1)):
        for j,t in enumerate((-1,1)):
            x=cx+s*(a/2-.010);y=cy+t*(b/2-.009)
            shell(stage,root+f'/Bumper{i}{j}',(x,y,cz-.008),(.020,.018,c-.025),.004,m['DarkOrange'])
            shell(stage,root+f'/LidCorner{i}{j}',(x,y,cz+c/2-.007),(.021,.018,.014),.003,m['Graphite'])
            cylinder(stage,root+f'/CornerPin{i}{j}',(x,y,cz+c/2-.0005),.003,.001,'Z',m['Machined'])
        y=cy+s*(b/2-.0026)
        shell(stage,root+f'/Inset{i}',(cx,y,cz+.002),(a*.36,.003,.048),.001,m['DarkOrange'])
        shell(stage,root+f'/Handle{i}',(cx,y+s*.0014,cz+.010),(a*.26,.002,.013),.0006,m['Carbon'])
        for j,xn in enumerate((-.37,-.29,.29,.37)):
            shell(stage,root+f'/Rib{i}{j}',(cx+xn*a,y,cz-.010),(.009,.005,c*.64),.002,m['Case'])
        for j,xn in enumerate((-.31,.31)):
            x=cx+xn*a
            shell(stage,root+f'/LatchPlate{i}{j}',(x,y+s*.0008,cz+.039),(.025,.004,.035),.001,m['Graphite'])
            shell(stage,root+f'/LatchHandle{i}{j}',(x,y+s*.0027,cz+.036),(.016,.002,.017),.0006,m['Machined'])
    for i,yn in enumerate((-.38,.38)):
        shell(stage,root+f'/LidRib{i}',(cx,cy+yn*b,cz+c/2-.002),(a*.83,.015,.004),.0013,m['DarkOrange'])
    for i,s in enumerate((-1,1)):
        face=cx+s*(a/2-.0039)
        shell(stage,root+f'/AssetPlate{i}',(face,cy,cz-.001),(.002,b*.67,.053),.0006,m['Carbon'])
        stencil(stage,root+f'/MassStamp{i}','30 KG',.019,
                lambda u,v:(face+s*.0012,cy+s*(-.040+u),cz-.010+v),m['Ceramic'])
    stencil(stage,root+'/LidMark','LW / 02',.026,
            lambda u,v:(cx-.070+u,cy-.013+v,cz+c/2-.0027),m['DarkOrange'])


def author_vehicle(stage,profile):
    from sim.endurance import SPEC,model_sha256,parts,wheel_center
    UsdGeom.Xform.Define(stage,'/World/Rover')
    for link in LINKS:
        frame=UsdGeom.Xform.Define(stage,'/World/Rover/'+link)
        origin=(0,0,0) if link=='base' else wheel_center(link[-2:])
        frame.AddTranslateOp().Set(Gf.Vec3d(*origin))
        frame.AddOrientOp(UsdGeom.XformOp.PrecisionDouble).Set(Gf.Quatd(1))
    m=metalwork(stage)
    items={item['name']:item for item in parts(profile)}
    body(stage,SPEC,m,items)
    lift_cassette(stage,items,m)
    for tag in ('fl','fr','rl','rr'):
        running_gear(stage,tag,SPEC['wheel_radius_m'],SPEC['wheel_width_m'],m)
    prim=stage.GetPrimAtPath('/World/Rover')
    prim.SetCustomDataByKey('vehicle_id',SPEC['model_id'])
    prim.SetCustomDataByKey('canonical_sha256',model_sha256())
    prim.SetCustomDataByKey('payload_profile',profile)


def stage_for_profile(profile):
    stage=Usd.Stage.CreateInMemory()
    world=UsdGeom.Xform.Define(stage,'/World')
    stage.SetDefaultPrim(world.GetPrim())
    UsdGeom.SetStageUpAxis(stage,UsdGeom.Tokens.z)
    UsdGeom.SetStageMetersPerUnit(stage,1.)
    author_vehicle(stage,profile)
    return stage
