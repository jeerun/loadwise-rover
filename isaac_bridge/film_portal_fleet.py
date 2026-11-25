"""Replay each recorded body as a double-precision USD matrix, including near-zero wheel angles."""
import argparse
import json
from pathlib import Path
import sys
import traceback

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from isaac_bridge.capture_packing_studio import capture,sha
from isaac_bridge.capture_portal_fleet import Passage


class MatrixPassage(Passage):
    def place(self,stage,i):
        import numpy as np
        from pxr import Gf,Usd,UsdGeom
        from isaac_bridge.product_motion import rigid
        if not hasattr(self,"matrix_ops"):
            self.matrix_ops={}
            for name,links in self.rigs.items():
                ops=[]
                for loc,_ in links:
                    node=UsdGeom.Xformable(loc.GetAttr().GetPrim())
                    node.ClearXformOpOrder();ops.append((node,node.AddTransformOp(opSuffix="recordedPose")))
                self.matrix_ops[name]=ops
        worst=0.
        for name,poses in self.frames[i]["poses"].items():
            for (node,op),p in zip(self.matrix_ops[name],poses,strict=True):
                q=np.asarray(p[3:]);norm=np.linalg.norm(q)
                if not np.isfinite(p).all() or abs(norm-1)>1e-6:raise ValueError("Invalid recorded rigid pose")
                m=rigid([*p[:3],*(q/norm)])
                op.Set(Gf.Matrix4d(*m.ravel().tolist()))
                observed=np.asarray(node.ComputeLocalToWorldTransform(Usd.TimeCode.Default()))
                worst=max(worst,float(np.max(abs(observed-rigid(p)))))
        if worst>1e-7:raise ValueError(f"Measured link matrix differs at {i}: {worst}")
        return worst

    def film(self,stage,folder,app,cfg,cam,op,rep,clock,receipt):
        try:
            super().film(stage,folder,app,cfg,cam,op,rep,clock,receipt)
            path=folder/"passage-camera.json";r=json.loads(path.read_bytes())
            r["matrix_registration"]={"source":"isaac_bridge/film_portal_fleet.py","sha256_lf":sha(Path(__file__),True),
                                      "method":"One double-precision rigid matrix per link from the recorded xyz and normalized xyzw."}
            path.write_text(json.dumps(r,indent=2)+"\n",encoding="utf-8")
        except BaseException:
            (folder/"capture-failure.txt").write_text(traceback.format_exc(),encoding="utf-8")
            traceback.print_exc();raise


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("output",type=Path);p.add_argument("--ffmpeg",type=Path)
    p.add_argument("--preflight",action="store_true");p.add_argument("--check",action="store_true")
    a=p.parse_args();subject=MatrixPassage();subject.ffmpeg=a.ffmpeg
    if a.check:
        if not a.ffmpeg:p.error("Specify FFmpeg to decode the registered video")
        subject.verify(a.output,a.ffmpeg)
        r=json.loads((a.output/"passage-camera.json").read_bytes())
        if r["matrix_registration"]["sha256_lf"]!=sha(Path(__file__),True):raise ValueError("Different matrix replay recipe")
    elif a.preflight:
        from pxr import Usd,UsdGeom
        a.output.mkdir(parents=True,exist_ok=True)
        s=Usd.Stage.CreateInMemory();s.SetDefaultPrim(UsdGeom.Xform.Define(s,"/World").GetPrim())
        subject.assemble(s,a.output)
        print("219 x 36 verified; worst matrix error",max(subject.place(s,i) for i in range(0,len(subject.frames),2)))
    elif a.ffmpeg:capture(a.output,False,subject.assemble,subject.film)
    else:p.error("Choose --preflight or specify an FFmpeg executable")
