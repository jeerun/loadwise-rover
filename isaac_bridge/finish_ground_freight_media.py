"""Publish the complete native optical recording within the public site's per-object budget."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

from isaac_bridge.capture_ground_freight import OUT,read,require,sha,verify
from isaac_bridge.check_ground_freight_optical_stage import check,container

BITRATE=4_950_000
LIMIT=24*1024*1024


def distribute(source,folder,ffmpeg,actor):
    source=source.resolve();folder=folder.resolve()
    require(source!=folder and not folder.exists(),"Choose a fresh distribution directory")
    verify(source)
    receipt=read(source/"camera.json");m=receipt["movie"];master=source/m["file"]
    require(container(master)["frames"]==len(m["frames"]) and sha(actor)==receipt["stage_export_sha256"],"Raw master inputs differ")
    version=subprocess.check_output([str(ffmpeg),"-version"],text=True).splitlines()[0]
    folder.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="ground-distribution-",dir=folder.parent) as temporary:
        tmp=Path(temporary)
        ready=tmp/"ready";ready.mkdir();output=ready/"passage.mp4"
        common=["-hide_banner","-loglevel","error","-nostdin","-y","-i",str(master),"-map","0:v:0","-an",
                "-map_metadata","-1","-c:v","libx264","-preset","medium","-b:v",str(BITRATE),
                "-threads","6","-pix_fmt","yuv420p","-passlogfile",str(tmp/"statistics")]
        subprocess.run([str(ffmpeg),*common,"-pass","1","-f","null",os.devnull],check=True)
        subprocess.run([str(ffmpeg),*common,"-pass","2","-movflags","+faststart",str(output)],check=True)
        subprocess.run([str(ffmpeg),"-v","error","-xerror","-i",str(output),"-f","null","-"],check=True)
        require(output.stat().st_size<=LIMIT and container(master)==container(output),"Distribution budget or sample clocks differ")
        receipt["distribution"]={"schema":"loadwise-ground-freight-distribution/1","master_sha256":m["sha256"],
            "master_bytes":m["bytes"],"master_camera_sha256":sha(source/"camera.json"),
            "original_encoding":{"codec":"libx264","crf":18,"preset":"veryfast","input":"native render-product rgb24"},
            "ffmpeg_version":version,"ffmpeg_binary_sha256":sha(ffmpeg),"source_sha256_lf":sha(Path(__file__),True),
            "codec":"libx264","passes":2,"threads":6,"preset":"medium","target_bitrate_bps":BITRATE,
            "native_1080p_preserved":True,"full_decode_passed":True,"container":container(output)}
        m.update(sha256=sha(output),bytes=output.stat().st_size)
        for view in receipt["views"].values():shutil.copyfile(source/view["file"],ready/view["file"])
        (ready/"camera.json").write_bytes((json.dumps(receipt,allow_nan=False,indent=2)+"\n").encode())
        verify(ready);check(ready,actor,write=True);check(ready,actor)
        ready.rename(folder)
    print("Released",output.name,m["bytes"],m["sha256"])


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--source",type=Path,required=True);cli.add_argument("--ffmpeg",type=Path,required=True)
    cli.add_argument("--stage",type=Path,required=True);cli.add_argument("--out",type=Path,default=OUT)
    args=cli.parse_args();distribute(args.source,args.out,args.ffmpeg,args.stage)
