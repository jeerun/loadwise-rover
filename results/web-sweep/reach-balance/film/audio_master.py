"""Time-locked audio mix, captions and chapter metadata. Never stretches pictures."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys

root=Path(sys.argv[1])
source=root/sys.argv[2]
work=root/sys.argv[3]
pilot=sys.argv[4]=="pilot" if len(sys.argv)>4 else False
work.mkdir()
ff=os.getenv("LW_FF","ffmpeg")
fps=30
end=2107 if sys.argv[4:]==["delivery"] else 1780
mix=source/"rough.wav"
captions=(source/"captions.srt").read_text(encoding="utf8").strip().split("\n\n")
chapters=(source/"chapters.txt").read_text(encoding="utf8").strip().split("[CHAPTER]\n")
assert f"END={end}\n" in chapters[-1]
if pilot:
    # Skip only the relay footage still being rendered in the full edition.
    splice=1035
    tail=1630
    delta=tail-splice
    end-=delta
    short=work/"pilot.wav"
    sample=48000//fps
    cmd=f"[0:a]atrim=end_sample={splice*sample},afade=t=out:st=34.12:d=0.36,asetpts=PTS-STARTPTS[A];"
    cmd+=f"[0:a]atrim=start_sample={tail*sample},asetpts=PTS-STARTPTS,afade=t=in:st=0:d=0.06[B];"
    cmd+="[A][B]concat=n=2:v=0:a=1[a]"
    subprocess.run([ff,"-nostdin","-v","error","-n","-i",str(mix),"-filter_complex",cmd,"-map","[a]",str(short)],check=True)
    mix=short
    def sub(t):
        ts=round(int(t[:2])*1000+int(t[3:])-delta*1000/fps)
        return f"{ts//1000:02d},{ts%1000:03d}"
    captions=captions[:10]+[re.sub(r"\d\d,\d\d\d",lambda r:sub(r[0]),captions[-1]).replace("16\n","11\n",1)]
    chapters=chapters[:5]+[chapters[-1].replace("START=1630","START=1035").replace("END=1780","END=1185")]
    chapters[0]=chapters[0].replace("Could it tip?","Could it tip? | Short preview")
(work/"captions.srt").write_text("\n\n".join(captions)+"\n",encoding="utf8",newline="\n")
(work/"chapters.txt").write_text("[CHAPTER]\n".join(chapters)+"\n",encoding="utf8",newline="\n")
recipe="loudnorm=I=-16:LRA=7:TP=-2"
def passes(opts):
    out=subprocess.run([ff,"-hide_banner","-nostdin","-loglevel","info","-n","-i",str(mix),*opts],check=True,
                       capture_output=True).stderr.decode("utf-8","replace")
    return json.loads(out[out.rindex("{"):out.rindex("}")+1])
first=passes(["-af",recipe+":print_format=json","-f","null","-"])
second=recipe+f":measured_I={first['input_i']}:measured_LRA={first['input_lra']}:measured_TP={first['input_tp']}:measured_thresh={first['input_thresh']}:offset={first['target_offset']}:linear=true:print_format=json"
output=work/"english.wav"
last=passes(["-af",second,"-ar","48000","-c:a","pcm_s24le",str(output)])
assert abs(float(last["output_i"])+16)<.5 and float(last['output_tp'])<=-1.7
summary={"input":first,"normalized":last,"sha256":hashlib.sha256(output.read_bytes()).hexdigest(),"pilot":pilot,"frames":end}
(work/"mix.json").write_text(json.dumps(summary,indent=2)+"\n",encoding="utf-8",newline="\n")
print(end,"frames",len(captions),"subtitles",len(chapters)-1,"chapters",last["output_i"],"LUFS",last["output_tp"],"dBTP")
