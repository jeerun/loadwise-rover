"""Original link-mounted production skins for the measured 89 kg cargo forklift."""
import math
from pxr import UsdGeom
from isaac_bridge.carrier_bodywork import pressing
from isaac_bridge.endurance_vehicle import surface,stencil
from isaac_bridge.finish import material,shell,bar
from isaac_bridge.industrial_vehicle import cylinder


def dress(stage,links):
    base=links["base"]+"/CounterbalancedDrive";mast=links["mast_assembly"]+"/PrecisionMast";fork=links["fork"]+"/Carriage"
    finishes={
        "Saffron":((.63,.276,.045),.41,.26),"Iron":((.070,.096,.092),.40,.63),
        "Shoe":((.026,.039,.038),.65,.20),"Machined":((.425,.48,.475),.33,.78),
        "Wear":((.208,.25,.254),.31,.83),"Gasket":((.019,.023,.02),.82,.02),
        "Ivory":((.79,.77,.64),.45,.26),"Glass":((.018,.045,.054),.17,.31),
        "Brass":((.46,.292,.125),.40,.67),"Lamp":((.90,.85,.66),.27,.18)}
    m={key:material(stage,"MixedFork"+key,c,r,metal,(1.20,.99,.64) if key=="Lamp" else None)
       for key,(c,r,metal) in finishes.items()}
    def panel(path,p,size,r,mat):shell(stage,path,p,size,r,m[mat])
    def pin(path,p,r,h,axis,mat):cylinder(stage,path,p,r,h,axis,m[mat])
    # The original flat 640 × 400 mm drive deck is enclosed by folded flanks.
    pressing(stage,base+"/TruckPan",[(-.335,.159,.129,.207,.017),(-.294,.193,.120,.228,.021),
           (-.184,.199,.117,.246,.015),(.194,.199,.117,.246,.015),(.295,.179,.128,.232,.012),
           (.319,.161,.143,.204,.012)],m["Iron"])
    pressing(stage,base+"/SideImpactRubber",[(-.336,.161,.144,.177,.009),(-.292,.197,.132,.179,.010),
           (.206,.199,.132,.179,.010),(.307,.171,.147,.179,.009)],m["Shoe"])
    # The bright folded access panel meets an edge return at each axle cradle.
    # A dark seat for each fastener gives the catches depth in a three-quarter view.
    for i,s in enumerate((-1,1)):
        panel(base+f"/SideSeal{i}",(-.010,s*.2005,.200),(.402,.004,.063),.0018,"Gasket")
        panel(base+f"/ServiceDoor{i}",(-.010,s*.204,.201),(.395,.005,.056),.0021,"Iron")
        panel(base+f"/LiftIDInlay{i}",(.069,s*.2072,.205),(.162,.0028,.028),.001,"Saffron")
        for j,x in enumerate((-.183,-.061,.168)):
            pin(base+f"/AccessCatch{i}_{j}",(x,s*.208,.199),.0055,.003,"Y","Machined")
        for j in range(6):
            panel(base+f"/IntakeSlot{i}_{j}",(-.153+j*.015,s*.2074,.203),(.008,.0018,.024),.0008,"Gasket")
    panel(base+"/BatteryCoverSeal",(.092,0,.245),(.255,.302,.018),.007,"Gasket")
    panel(base+"/StampedDeck",(.092,0,.256),(.247,.295,.016),.006,"Iron")
    for x in (-.009,.191):
        for s in (-1,1):pin(base+f"/QuarterTurn{int(x*1000)+100}_{s+1}",(x,s*.125,.265),.005,.002,"Z","Machined")
    # Each visible steering unit bridges its actual 80 mm tyre into the body.
    for tag in ("fl","fr","rl","rr"):
        sx=1 if tag[0]=="f" else -1;sy=1 if tag[1]=="l" else -1
        p=links["knuckle_"+tag]+"/CastSteering";hub=links["wheel_"+tag]+"/Keeper"
        bar(stage,base+"/Cradle"+tag,(sx*.264,sy*.165,.159),(sx*.336,sy*.187,.105),.038,.040,m["Iron"])
        panel(p+"/Clevis",(0,-sy*.032,.036),(.044,.022,.085),.005,"Iron")
        pin(p+"/Kingpin",(0,-sy*.038,.067),.017,.028,"Z","Wear")
        verts=[];faces=[]
        profile=[(.087,-.030),(.092,-.034),(.096,-.026),(.096,.026),(.092,.034),(.087,.030)]
        for k in range(29):
            a=math.radians(31+k*118/28)
            for radius,y in profile:verts.append((radius*math.cos(a),y,radius*math.sin(a)))
            if k:
                for j in range(len(profile)-1):
                    v=(k-1)*len(profile)+j;faces.append((v,v+1,v+1+len(profile),v+len(profile)))
        surface(stage,p+"/WheelGuard",verts,faces,m["Iron"])
        pin(hub+"/HubFlange",(0,sy*.037,0),.030,.003,"Y","Wear")
        pin(hub+"/BronzeDustRing",(0,sy*.0393,0),.019,.0026,"Y","Brass")
        pin(hub+"/OuterDustCap",(0,sy*.041,0),.015,.0024,"Y","Iron")
        for k in range(4):
            a=(k+.5)*math.pi/2
            pin(hub+f"/CaptiveBolt{k}",(.023*math.cos(a),sy*.0402,.023*math.sin(a)),.0027,.003,"Y","Machined")
    # Five cast sections converge into the rolled rear shoulder and a short service lid.
    shape=[(-.340,.115,.258,.385,.044),(-.328,.151,.246,.413,.047),(-.306,.174,.239,.439,.042),
           (-.258,.187,.239,.458,.031),(-.190,.190,.242,.465,.026),(-.124,.187,.246,.455,.021),
           (-.070,.169,.252,.425,.018),(-.043,.143,.264,.397,.018)]
    pressing(stage,mast+"/CastCounterweight",shape,m["Saffron"])
    pressing(stage,mast+"/ServiceLid",[(-.260,.117,.450,.458,.0035),(-.226,.139,.455,.464,.0035),
             (-.191,.142,.459,.467,.0035),(-.141,.123,.450,.458,.0035)],m["Iron"])
    for j in range(5):
        panel(mast+f"/PanelLouvre{j}",(-.233+j*.017,0,.463),(.006,.126,.003),.001,"Shoe")
    panel(mast+"/RearSocket",(-.341,0,.349),(.005,.156,.043),.002,"Iron")
    panel(mast+"/RearOptic",(-.344,0,.35),(.004,.084,.024),.0015,"Glass")
    for i,s in enumerate((-1,1)):
        panel(mast+f"/SideVentFrame{i}",(-.205,s*.1905,.378),(.126,.003,.044),.0012,"Iron")
        for j in range(6):
            bar(stage,mast+f"/HeatReturn{i}_{j}",(-.255+j*.017,s*.192,.364),
                (-.245+j*.017,s*.192,.392),.005,.0018,m["Shoe"])
        panel(mast+f"/SideUnitPlate{i}",(-.178,s*.1905,.312),(.135,.005,.049),.0015,"Iron")
        stencil(stage,mast+f"/UnitCode{i}","LW / 02",.019,lambda u,v:(-.178+s*(.052-u),s*.1935,.303+v),m["Ivory"])
        for x in (-.234,-.122):
            pin(mast+f"/LabelRivet{i}_{int(-x*1000)}",(x,s*.1939,.312),.002,.0016,"Y","Machined")
    # C-sections reveal polished roller faces from the side. Their flange and
    # web stay within each registered mast post's 45 × 45 mm cross-section.
    for n,sign in enumerate((-1,1)):
        y=sign*.185;q=mast+f"/Column{n}"
        panel(q+"/ReturnWeb",(.307,y+sign*.019,.51),(.044,.007,.780),.002,"Iron")
        for j,x in enumerate((.2885,.3255)):
            panel(q+f"/FoldedFlange{j}",(x,y,.51),(.007,.043,.780),.002,"Iron")
        panel(q+"/RollerRace",(.322,y-sign*.010,.503),(.003,.020,.737),.001,"Wear")
        panel(q+"/ToeCasting",(.296,y,.160),(.071,.060,.081),.005,"Iron")
        panel(q+"/ToeFlange",(.280,y,.127),(.106,.068,.014),.004,"Saffron")
        for j,x in enumerate((.249,.306)):
            pin(q+f"/FootBolt{j}",(x,y,.137),.008,.006,"Z","Machined")
        panel(q+"/EndCap",(.307,y,.891),(.044,.043,.018),.003,"Shoe")
        # Visible open drive-chain path ends inside the guide, away from the load.
        for seg in range(34):
            z=.17+.020*seg
            panel(q+f"/ChainPlate{seg}",(.300,y-sign*.028,z),(.009,.004,.018),.0015,"Wear" if seg%2 else "Iron")
        pin(q+"/CrownSheave",(.301,y-sign*.027,.865),.021,.012,"Y","Wear")
        pin(q+"/SheavePin",(.301,y-sign*.035,.865),.007,.006,"Y","Machined")
        # Bearing rollers and the hooked backrest belong to the moving carriage.
        k=fork+f"/Bearing{n}"
        panel(k+"/Cheek",(.330,y-sign*.029,.132),(.052,.014,.156),.004,"Shoe")
        for j,z in enumerate((.075,.183)):
            pin(k+f"/Roller{j}",(.306,y-sign*.010,z),.017,.018,"Y","Wear")
            pin(k+f"/BronzeBush{j}",(.306,y-sign*.022,z),.009,.006,"Y","Brass")
            pin(k+f"/StubPin{j}",(.306,y-sign*.026,z),.005,.005,"Y","Machined")
        panel(fork+f"/BackrestReturn{n}",(.358,sign*.184,.179),(.022,.023,.241),.002,"Iron")
    for j,z in enumerate((.249,.873)):
        panel(mast+f"/MastYoke{j}",(.295,0,z),(.032,.346,.038),.004,"Iron")
    # A visible cylinder, polished rod and clevis describe the registered
    # prismatic axis. The rod head is carried at the real fork transform.
    pin(mast+"/LiftCylinder",(.286,0,.365),.023,.414,"Z","Iron")
    pin(mast+"/LiftGland",(.286,0,.575),.026,.017,"Z","Wear")
    # Truncated inside the housing for this high stationary shutter; the body
    # and rod are distinct registered links, independent of wheel inclination.
    pin(fork+"/PistonHead",(.286,0,.164),.012,.072,"Z","Machined")
    panel(fork+"/CylinderClevis",(.320,0,.193),(.082,.047,.022),.004,"Iron")
    pin(fork+"/CrossPin",(.287,0,.190),.009,.055,"Y","Machined")
    for i,s in enumerate((-1,1)):
        # Reinforced mast heels join the frame inside the original drive footprint.
        bar(stage,mast+f"/ToeKnee{i}",(.185,s*.163,.231),(.285,s*.180,.342),.022,.023,m["Iron"])
        pin(mast+f"/HeelPivot{i}",(.283,s*.187,.331),.013,.028,"Y","Machined")
    # Crown, register and two load-retaining bars. The protected area stays behind the pallet.
    for i,z in enumerate((.074,.158,.291)):
        panel(fork+f"/CrossRail{i}",(.356,0,z),(.026,.392,.031 if i<2 else .021),.003,"Iron")
    for i,y in enumerate((-.102,-.034,.034,.102)):
        panel(fork+f"/LoadGuard{i}",(.356,y,.224),(.010,.009,.116),.0015,"Wear")
    for i,sign in enumerate((-1,1)):
        y=sign*.115
        panel(fork+f"/HookHeel{i}",(.367,y,.106),(.035,.064,.128),.004,"Wear")
        pin(fork+f"/TinePin{i}",(.368,y,.169),.008,.068,"Y","Machined")
        # Forged blade, real 600 mm length and 25 mm heel; the taper reduces
        # the tip from below, preserving its top load-support surface.
        path=fork+f"/Tine{i}"
        upper=.060;half=.0325
        sections=[(.3625,half,.035),(.430,half,.035),(.796,half,.038),(.936,.030,.050),(.9625,.026,.055)]
        points=[(x,y+dy,zz) for x,w,lower in sections for dy,zz in ((-w,lower),(w,lower),(w,upper),(-w,upper))]
        faces=[[3,2,1,0],[16,17,18,19]]
        for j in range(4):
            for k in range(4):
                a=j*4+k;b=j*4+(k+1)%4;faces.append((a,b,b+4,a+4))
        surface(stage,path,points,faces,m["Wear"])
    for n,s in enumerate((-1,1)):
        panel(base+f"/ApproachBezel{n}",(.313,s*.118,.185),(.014,.057,.028),.004,"Shoe")
        panel(base+f"/TaskGlass{n}",(.321,s*.118,.187),(.003,.036,.011),.001,"Lamp")
    return {"family":"LoadWise compact counterbalance F02","vehicle":"floor-standing unmanned electric forklift",
            "measured_mast_xy_m":[.307,.185],"mast_height_m":.780,"carriage_link":"fork","mast_link":"mast_assembly",
            "blade_length_m":.600,"blade_heel_thickness_m":.025,"blade_width_m":.065,
            "optical_scope":"Stationary chain and fixed sheaves illustrate the drive path. Carriage and rollers follow the Gazebo fork link."}
