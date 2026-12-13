"""Narration, instrumental bed, caption and chapter timings for the balance film."""
import hashlib
import json
import math
from pathlib import Path
import sys
import textwrap
import wave

import numpy as np

root=Path(sys.argv[1])
out=root/sys.argv[2]
out.mkdir()
relay=len(sys.argv)==4
voice=root/(sys.argv[3] if relay else "speech2")
directory=Path(__file__).resolve().parents[1]/"delivery" if relay else root
plan=json.loads((directory/"edit.json").read_bytes())
credits=json.loads((voice/"voice.json").read_bytes())
rate=48000
fps=plan["rate"]
end=plan["frames"]
sr=credits["sample_rate"]
assert rate==sr*2 and not rate%fps
length=rate*end//fps
rng=np.random.default_rng(237516)
stems=np.zeros(length,np.float64)
pads=np.zeros((length,2),np.float64)
fx=np.zeros_like(pads)
cues=[]
ms=lambda t:round(t*1000)
def timecode(v):
    m,s=divmod(ms(v),60000)
    return f"00:{m:02d}:{s//1000:02d},{s%1000:03d}"

for name,k in plan["starts"].items():
    p=voice/(name+".wav")
    v=credits["cues"][name]
    assert hashlib.sha256(p.read_bytes()).hexdigest()==v["sha256"]
    with wave.open(str(p),"rb") as fp:
        assert (fp.getnchannels(),fp.getsampwidth(),fp.getframerate())==(1,2,sr)
        mono=np.frombuffer(fp.readframes(fp.getnframes()),"<i2").astype(np.float64)/32768
    # Overlap-free clips. Remove DC and taper at the PCM boundaries.
    mono-=np.mean(mono)
    mono[:200]*=np.linspace(0,1,200)
    mono[-480:]*=np.linspace(1,0,480)
    mono*=.121/math.sqrt(float(np.mean(mono**2)))
    # Soft peak control, then 24 to 48 kHz via half-band reconstruction.
    mono=.86*np.tanh(mono/.86)
    up=np.zeros(len(mono)*2)
    up[::2]=mono
    filt=np.sinc(np.arange(-48,49)/2)*np.hamming(97)
    up=np.convolve(up,filt,mode="same")
    i=k*rate//fps
    dst=stems[i:i+len(up)]
    assert len(dst)==len(up) and not np.any(dst)
    dst+=up
    for line in v["lines"]:
        s,e=k/fps+line["from"],k/fps+line["to"]
        assert e<=length/rate and (not cues or s>cues[-1][1])
        sentence=line["text"].replace("Forty eight","Forty-eight").replace("go ahead.","go-ahead.")
        parts=textwrap.wrap(sentence,42,break_long_words=False)
        if len(parts)==2:
            words=sentence.split()
            candidates=[(" ".join(words[:k])," ".join(words[k:])) for k in range(1,len(words))]
            parts=min(((a,b) for a,b in candidates if max(len(a),len(b))<=42),
                      key=lambda pair:abs(len(pair[0])-len(pair[1]))+
                      (10 if pair[0].split()[-1] in {"the","in","to","a","and","of","at","on"} else 0)-
                      (12 if pair[0].endswith(",") else 0))
        if len(parts)>2:
            words=sentence.split()
            mid=min(range(1,len(words)),key=lambda m:abs(len(" ".join(words[:m]))-len(" ".join(words[m:]))))
            for j,group in enumerate([words[:mid],words[mid:]]):
                a=s if j==0 else s+(e-s)*mid/len(words)
                b=e if j==1 else s+(e-s)*mid/len(words)-.01
                cues.append((a,b,"\n".join(textwrap.wrap(" ".join(group),39))))
        else:
            cues.append((s,e,"\n".join(parts)))
subtitles="\n\n".join(f"{j+1}\n{timecode(a)} --> {timecode(b)}\n{msg}" for j,(a,b,msg) in enumerate(cues))+"\n"
(out/"captions.srt").write_text(subtitles,encoding="utf-8",newline="\n")
scope=plan["scope"] if relay else "Frame-checked browser relay with recorded Gazebo and QNX trials. English synthetic narration and original sound design."
meta=";FFMETADATA1\ntitle="+plan["name"]+"\ncomment="+scope+"\n"
for j,(frame,title) in enumerate(plan["chapters"]):
    stop=plan["chapters"][j+1][0] if j+1<len(plan["chapters"]) else end
    meta+=f"[CHAPTER]\nTIMEBASE=1/{fps}\nSTART={frame}\nEND={stop}\ntitle={title}\n"
(out/"chapters.txt").write_text(meta,encoding="utf-8",newline="\n")

def window(t,dur):
    index=round(t*rate)
    k=min(length-index,round(dur*rate))
    return slice(index,index+k),np.arange(k,dtype=np.float64)/rate
def env(t,fade,tail):
    return np.minimum(t/fade,1)*np.minimum((t[-1]-t)/tail,1)
def stereo(dst,w,s,v,p=0.):
    dst[w,0]+=v*s*math.sqrt(1-p)
    dst[w,1]+=v*s*math.sqrt(1+p)
def hz(n):
    return 440*2**((n-69)/12)
tau=math.tau
def pluck(t,n,v,p=0.):
    w,x=window(t,1.9)
    arg=tau*x*hz(n)
    sig=np.sin(arg+.68*np.sin(2*arg)*np.exp(-x*9))+.17*np.sin(arg*2.005)
    stereo(pads,w,sig*env(x,.012,.35)*np.exp(-x*3.8),v,p)
def bass(t,n,v):
    w,x=window(t,.67)
    phase=tau*hz(n)*x
    s=np.sin(phase)+.38*np.sin(2*phase)+.14*np.sin(3*phase)
    stereo(pads,w,s*env(x,.035,.21)*np.exp(-x*4.4),v)
def kick(t,v):
    w,x=window(t,.36)
    s=np.sin(tau*(49*x+.96*(1-np.exp(-x*72))))
    stereo(pads,w,s*env(x,.004,.10)*np.exp(-x*11),v)
def snap(t,v,pan=0):
    w,x=window(t,.085)
    z=rng.normal(0,.25,len(x))
    s=.6*z-.4*np.roll(z,1)+.2*np.sin(1670*tau*x)+.3*np.sin(881*tau*x)
    stereo(fx,w,s*np.exp(-63*x)*env(x,.002,.02),v,pan)
def pad(t,notes,dur,v):
    w,x=window(t,dur)
    for j,n in enumerate(notes):
        pan=[-.45,.25,-.15,.45][j%4]
        f=hz(n)
        for off in (-.19,.19):
            phase=tau*x*(f+off)+rng.uniform(0,6.28)
            s=np.sin(phase+.035*np.sin(phase*3))
            stereo(pads,w,s*env(x,.8,.96),v,pan)
def soft_clack(t,v):
    w,x=window(t,.45)
    z=rng.normal(0,.5,len(x))
    s=sum(.49**k*np.sin(tau*f*x) for k,f in enumerate([139,355,826,1935]))
    s=s*np.exp(-x*27)+np.convolve(z,np.ones(5)*.2,"same")*np.exp(-x*62)
    stereo(fx,w,s*env(x,.003,.1),v)
    snap(t+.039,.65*v)
def servo(t,dur,v,p,down):
    w,x=window(t,dur)
    f=202 if down else 285
    phi=np.cumsum(f*env(x,.36,.47)**.55+14*np.sin(tau*x*.42)+87)
    s=np.sin(tau*phi/rate)+.34*np.sin(tau*phi*3/rate)
    noise=rng.normal(0,1,len(x))
    s+=np.convolve(noise,np.hanning(16)/7.5,"same")
    stereo(fx,w,s*env(x,.33,.39),v,p)
def air(t,v):
    w,x=window(t,.68)
    n=rng.normal(0,1,len(x))
    s=np.convolve(n,np.hanning(42)/13,"same")-np.convolve(n,np.hanning(82)/26,"same")
    stereo(fx,w,s*(np.sin(math.pi*x/x[-1])**2),v,-.17)
# Original score. 120 beats per minute, with space around the paired stops.
def brake_score():
    notes=[(38,[50,57,60,65]),(34,[46,53,57,62]),(41,[53,57,60,67]),(36,[48,55,62,64])]
    for i in range(15):
        f,upper=notes[i%4]
        level=.55 if 4<=i<6 else 1.
        if i>=13:
            f,upper=notes[0]
        pad(4*i,upper,5.05,.0053*level)
        if i==14:
            pluck(56.5,77,.013,.27)
            pluck(56.75,69,.013,-.31)
            continue
        for j in range(8):
            k=4*i+j*.5
            if k>=54.2 or 18.5<=k<21.5:
                continue
            if j in [0,1,3,4,6,7]:
                bass(k,f+12*(j in (3,7)),(.046 if j%4==0 else .027)*level)
            if j in [0,4,7]:
                kick(k,.072*level if j!=7 else .035*level)
            if i not in (0,1,4,5) and j in [1,3,5,7]:
                snap(k+.25,.023*level,.4 if j<4 else -.4)
            if j in (1,4,7):
                pluck(k+.25,upper[{1:3,4:1,7:2}[j]]+12,.013*level,[-.26,.14,.32][j%3])
    for k in [0,185,428,758,1035,1346,1630]:
        t=k/fps
        kick(t,.098)
        if t>0:air(t-.495,.033)
    for k in [34,341,560,927,1504,1563]:
        soft_clack(k/fps,.059)
    for k in [927,1630]:
        pluck(k/fps,69,.037,-.21)
        pluck(k/fps+.115,76,.028,.26)
    servo(.27,1.32,.006,.1,False)
    servo(34.5,3.09,.008,-.11,True)
    servo(48.31,2.01,.006,.18,True)
    servo(50.34,1.82,.004,.21,False)


def relay_score():
    # Link the score to the change of custody. The operator hold is quiet.
    # Foley is editorial. No microphone or drive signal is implied.
    chords=[(33,[45,52,59,61]),(37,[49,56,61,64]),(30,[42,52,57,61]),(38,[50,57,61,64])]
    for k in range(24):
        start=3*k
        root,tones=chords[(k//2)%4] if k<22 else chords[0]
        level=.54 if 12<=k<15 else .76 if k<15 else 1.
        pad(start,tones,4.25,.006*level)
        for j in range(6):
            t=start+.5*j
            if t>=68.7 or 42.40<=t<44.:continue
            if j in (0,2,5):
                bass(t,root+(12 if j==2 else 0),.065*level)
            if j in (0,3) and k>1:kick(t,.063*level)
            if j in (0,1,3,4,5) and k>2:
                snap(t+.24,.017*level,(-1)**j*.31)
            if j in (1,4) or (k>14 and j==5):
                pluck(t+.15,tones[(k+j)%3+1]+12,.016*level,.31 if j==1 else -.18)
    for f in (0,246,735,954,1319,1713,2013):
        kick(f/fps,.094)
        if f>0:air(f/fps-.49,.025)
    for f in (492,1112,2068):
        soft_clack(f/fps,.072)
    for f in (1319,2068):
        pluck(f/fps,73,.034,-.3)
        pluck(f/fps+.187,80,.024,.2)
    for a,b,down in ((246,350,False),(492,501,False),(643,735,True),(1102,1117,True),(2052,2068,True)):
        servo(a/fps,(b-a)/fps,.008,.17,down)
    # Use actual exported travel to vary the register of the motor texture.
    import gzip
    source=Path(__file__).resolve().parents[1]/"delivery/delivery.json.gz"
    rows=json.loads(gzip.decompress(source.read_bytes()))["frames"]
    xy=np.array([f["cart"]["vehicle_xy_m"] for f in rows])
    clocks=np.array([f["clock"] for f in rows])
    speed=np.r_[0,np.linalg.norm(np.diff(xy,axis=0),axis=1)/np.diff(clocks)]
    speed+=np.array([abs(f["feeder"]["speed_m_s"]) for f in rows])
    motion=np.interp(np.arange(length)/rate*fps,np.arange(len(rows)),speed)
    phase=np.cumsum((85.+motion*175.)*tau/rate)
    hum=np.sin(phase)+.35*np.sin(2*phase+.28*np.sin(phase))+.15*np.sin(5.03*phase)
    stereo(fx,slice(None),hum*np.sqrt(motion),.011,-.13)


if relay:
    relay_score()
else:
    brake_score()
# Duck backing under speech, then let each scene change breathe.
bins=(length+479)//480
loud=np.sqrt(np.mean(np.pad(stems,(0,bins*480-length)).reshape(-1,480)**2,axis=1))
kernel=np.hanning(61)
active=np.convolve((loud>.012).astype(float),kernel/kernel.sum(),"same")
duck=1-.52*np.minimum(1,active*2.15)
mix=stems[:,None]+fx+1.13*pads*np.interp(np.arange(length)/480,np.arange(bins),duck)[:,None]
mix*=env(np.arange(length)/rate,.008,1.47)[:,None]
mix*=.91/np.max(abs(mix))
audio=out/"rough.wav"
with wave.open(str(audio),"wb") as f:
    f.setparams((2,2,rate,0,"NONE","uncompressed"))
    f.writeframes(np.rint(mix*32767).astype("<i2").tobytes())
print(len(cues),"subtitles",len(mix)/rate,"s",hashlib.sha256(audio.read_bytes()).hexdigest())
