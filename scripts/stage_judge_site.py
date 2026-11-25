"""Build a narrow, static, account-free public factory demonstration."""
import argparse
import base64
import gzip
import hashlib
from html.parser import HTMLParser
import json
from pathlib import Path, PurePosixPath
import posixpath
import re
from urllib.parse import urlsplit

from scripts.judge_workcells import card_files

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT/"build/judge-online/dist"
SQUARE = "results/endurance-review/factory-square/isaac/"
GATE = "results/endurance-review/shipping-door/"
PAGES = ("Factory-Photographs.html","Factory-Square.html","Shipping-F.html")
CAP = 24*1024*1024


def need(ok, message):
    if not ok:
        raise ValueError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def load(path):
    return json.loads((ROOT/path).read_bytes())


class PublicHTML(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.links=[]
        self.layers=[]
        self.capture=False

    def handle_starttag(self, tag, attrs):
        a=dict(attrs)
        for k in ("href","src","poster"):
            if a.get(k): self.links.append(a[k])
        if tag=="script":
            self.capture=a.get("type") in ("text/plain","application/octet-stream")

    def handle_endtag(self, tag):
        if tag=="script":
            self.capture=False

    def handle_data(self, text):
        if self.capture and text.strip():
            try:
                raw=base64.b64decode(text.strip(),validate=True)
            except ValueError:
                return
            if raw.startswith(b"\x1f\x8b"):
                self.layers.append(gzip.decompress(raw))


def scan_text(raw):
    decoded=raw.decode("utf-8","replace").lower().replace("\\","/")
    for marker in ("c:/users/","/users/jeeru","/home/jeeru","/users//jeeru",".ssh/",
                   "operator-local.json",'"identity_file":','"known_hosts":',"-----begin private key",
                   "-----begin openssh private key","github_pat_"):
        need(marker not in decoded,"Private marker found in public material: "+marker)
    need(not re.search(r"\b(?:192\.168|10\.\d{1,3}|172\.(?:1[6-9]|2\d|3[01]))\.\d{1,3}\.\d{1,3}\b",decoded),
         "Private network address found in public material")


def inspect_payload(value, links):
    if isinstance(value,dict):
        for k,v in value.items():
            if k=="href" and isinstance(v,str): links.append(v)
            if isinstance(v,str) and k.endswith("b64"):
                nested=base64.b64decode(v,validate=True)
                if nested.startswith(b"\x1f\x8b"):
                    nested=gzip.decompress(nested)
                scan_text(nested)
                if nested[:1] in (b"[",b"{"): inspect_payload(json.loads(nested),links)
            elif isinstance(v,(dict,list)):
                inspect_payload(v,links)
    elif isinstance(value,list):
        for row in value:
            if isinstance(row,(dict,list)): inspect_payload(row,links)


def check_links(files):
    for dest,raw in files.items():
        if not dest.endswith(".html"):
            continue
        scan_text(raw)
        parser=PublicHTML()
        parser.feed(raw.decode("utf-8"))
        for embedded in parser.layers:
            scan_text(embedded)
            if embedded[:1] in (b"[",b"{"): inspect_payload(json.loads(embedded),parser.links)
        for link in parser.links:
            target=urlsplit(link)
            if not target.path or target.scheme in ("blob","data"): continue
            need(not target.scheme and not target.netloc,"Public page contains an external resource: "+link)
            path=posixpath.normpath(posixpath.join(str(PurePosixPath(dest).parent),target.path))
            need(path in files,"Unpublished link from "+dest+" to "+path)


def stage(out,check):
    need(out.resolve().is_relative_to((ROOT/"build").resolve()),"Use a staging folder within build")
    files={}
    for name in PAGES:
        path="submission/"+name
        files[path]=(ROOT/path).read_bytes()
    # Use the same landing at the domain root without changing its #shipping anchor.
    landing=files["submission/"+PAGES[0]].decode().replace("../results/","results/")
    files["index.html"]=re.sub(r'href="([A-Za-z-]+\.html(?:#[A-Za-z-]+)?)"',r'href="submission/\1"',landing).encode()
    for name,raw in card_files(ROOT).items():
        files["submission/"+name]=raw
    square=load(SQUARE+"camera.json")
    gate=load(GATE+"isaac/camera.json")
    film=load(GATE+"tour/receipt.json")
    need(square["dimensions"]==gate["dimensions"]==[3840,2160] and
         film["frames"]==film["decoded_frames"]==469 and film["fps"]==25 and film["duration_s"]==18.76,
         "Wrong registered photography or walkthrough")
    expected={SQUARE+shot+".jpg":square["views"][shot]["sha256"] for shot in ("square","court","scout")}
    expected[GATE+"isaac/passage.jpg"]=gate["views"]["passage"]["sha256"]
    expected[GATE+"tour/dispatch.mp4"]=film["files"]["dispatch.mp4"]
    for path,checksum in expected.items():
        raw=(ROOT/path).read_bytes()
        need(digest(raw)==checksum,"Optical registration differs: "+path)
        scan_text(raw)
        files[path]=raw
    files["NOTICES.txt"]=((ROOT/"LICENSE").read_text("utf-8")+"\nThree.js r160 and RGBELoader\n"
        +(ROOT/"operator_ui/vendor/three-r160/LICENSE").read_text("utf-8")
        +"\nPoly Haven, CC0: https://polyhaven.com/license\nMachine Shop 01 by Sergej Majboroda, "
         "https://polyhaven.com/a/machine_shop_01\nConcrete Floor 02 and Plywood by Rob Tuytel, "
         "https://polyhaven.com/a/concrete_floor_02 and https://polyhaven.com/a/plywood\n").encode()
    check_links(files)
    need(all(len(v)<=CAP for v in files.values()) and sum(map(len,files.values()))<=40*1024*1024,"Unexpected public payload")
    manifest=dict(schema="loadwise-public-judge-stage/2",
                  files={k:dict(bytes=len(v),sha256=digest(v)) for k,v in sorted(files.items())})
    files["manifest.json"]=(json.dumps(manifest,indent=2)+"\n").encode()
    out.mkdir(parents=True,exist_ok=True)
    present={f.relative_to(out).as_posix() for f in out.rglob("*") if f.is_file()}
    need(present<=files.keys(),"Output contains off-register files; select a clean staging directory")
    for path,raw in files.items():
        f=out/path
        need(f.resolve().is_relative_to(out.resolve()),"Path escapes the public release")
        if check:
            need(f.is_file() and f.read_bytes()==raw,"Staged file differs: "+path)
        else:
            f.parent.mkdir(parents=True,exist_ok=True)
            f.write_bytes(raw)
    print(f"{len(files)} public files, {sum(map(len,files.values())):,} bytes; largest {max(map(len,files.values())):,} bytes; registered images, decoded data and links verified.")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path,default=DIST)
    parser.add_argument("--check",action="store_true")
    opts=parser.parse_args()
    stage(opts.out,opts.check)
