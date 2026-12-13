"""Local English voice for the reach-truck short. Expects Kokoro 1.0 / sherpa ONNX."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import wave

import numpy as np
import sherpa_onnx

p = argparse.ArgumentParser()
p.add_argument("model",type=Path)
p.add_argument("script",type=Path)
p.add_argument("output",type=Path)
p.add_argument("--terms",type=Path,help="Optional extra words for the local English voice")
a = p.parse_args()
a.output.mkdir(exist_ok=False,parents=True)
lex=a.output/"extra.txt"
lex.write_text("millimeters m ˈ ɪ l ə m ˌ i ɾ ə ɹ z\nthat's ð ˈ æ t s\n",encoding="utf-8",newline="\n")
if a.terms:
    with lex.open("a",encoding="utf-8",newline="\n") as stream:
        stream.write(a.terms.read_text(encoding="utf-8").strip()+"\n")
model=a.model
config=sherpa_onnx.OfflineTtsConfig(model=sherpa_onnx.OfflineTtsModelConfig(
    kokoro=sherpa_onnx.OfflineTtsKokoroModelConfig(
        model=str(model/"model.onnx"),voices=str(model/"voices.bin"),
        tokens=str(model/"tokens.txt"),lexicon=f"{lex},{model/'lexicon-us-en.txt'}"),
    num_threads=4,provider="cpu",debug=False))
assert config.validate()
tts=sherpa_onnx.OfflineTts(config)
rate=tts.sample_rate
voice={"model":"Kokoro-82M v1.0 / af_heart","license":"Apache-2.0","sample_rate":rate,
       "source":"https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/kokoro-multi-lang-v1_0.tar.bz2",
       "synthesis":"Offline English narration. Speech only.","speaker_id":3,"cues":{}}
for name,speed,text in json.loads(a.script.read_bytes()):
    segments=[]
    def stamp():
        return round(sum(map(len,segments))/rate,6)
    cues=[]
    for phrase in re.findall(r"[^.!?]+[.!?]",text):
        clean=phrase.strip()
        if segments:
            segments.append(np.zeros(round((.40 if cues[-1]["text"].endswith("?") else .24)*rate),np.float32))
        synthesis=clean.replace("Q N X","queue en ex")
        audio=tts.generate(synthesis,sid=voice["speaker_id"],speed=speed)
        assert audio.sample_rate==rate
        v=np.array(audio.samples,np.float32)
        keep=np.flatnonzero(abs(v)>.002)
        start=stamp()
        segments.append(v[max(0,keep[0]-int(rate*.045)):keep[-1]+int(rate*.065)])
        cues.append({"from":start,"to":stamp(),"text":clean.replace("Q N X","QNX")})
    signal=np.concatenate(segments)
    peak=np.max(abs(signal))
    assert peak>.01 and np.all(np.isfinite(signal))
    pcm=np.rint(27800*signal/peak).astype("<i2")
    path=a.output/f"{name}.wav"
    with wave.open(str(path),"wb") as out:
        out.setparams((1,2,rate,0,"NONE","uncompressed"))
        out.writeframes(pcm.tobytes())
    voice["cues"][name]={"speed":speed,"seconds":stamp(),"lines":cues,
                         "sha256":hashlib.sha256(path.read_bytes()).hexdigest()}
    print(name,stamp(),flush=True)
(a.output/"voice.json").write_text(json.dumps(voice,indent=2)+"\n",encoding="utf-8",newline="\n")
