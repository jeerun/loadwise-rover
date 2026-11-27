"""Exercise team kit repair on loopback. The real-kit drill takes an already packed kit.json."""
import argparse
from contextlib import contextmanager
import copy
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest
from zipfile import ZipFile

if __package__:
    from . import kit_download as kit
else:
    import kit_download as kit


@contextmanager
def server(folder, manifest):
    """Expose only registered objects on an ephemeral loopback port."""
    sizes = {p["sha256"]+".part": p["bytes"] for p in manifest["parts"]}
    state = {"fault": "disconnect", "key": manifest["parts"][1]["sha256"]+".part", "requests":[]}
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            leaf = self.path.rsplit("/",1)[-1]
            if self.path=="/kit.json":
                path, expected = folder/"kit.json", (folder/"kit.json").stat().st_size
            elif self.path=="/parts/"+leaf and leaf in sizes:
                path, expected = folder/"parts"/leaf,sizes[leaf]
            else:
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Length",str(expected))
            self.end_headers()
            state["requests"].append(leaf)
            with path.open("rb") as file:
                corrupt = leaf==state["key"] and state["fault"]=="corrupt"
                if leaf==state["key"] and state["fault"]=="disconnect":
                    self.wfile.write(file.read(min(65536,expected//2)))
                    self.close_connection=True
                    return
                while data:=file.read(kit.MIB):
                    if corrupt:
                        data=bytes([data[0]^1])+data[1:]
                        corrupt=False
                    self.wfile.write(data)
    http=ThreadingHTTPServer(("127.0.0.1",0),Handler)
    t=threading.Thread(target=http.serve_forever,daemon=True)
    t.start()
    try:
        yield f"http://127.0.0.1:{http.server_port}/kit.json",state
    finally:
        http.shutdown()
        http.server_close()
        t.join()


def drill(manifest_file, output):
    start=time.monotonic()
    m=kit.validate(json.loads(manifest_file.read_bytes()))
    if len(m["parts"])<2:
        raise RuntimeError("Drill needs at least two parts")
    if output.exists():
        raise RuntimeError("Choose a fresh drill output directory")
    rejected = []
    with server(manifest_file.parent,m) as (url,state):
        for fault in ("disconnect","corrupt"):
            state["fault"]=fault
            try:
                kit.fetch(url,output,progress=lambda _:None)
            except kit.KitError as error:
                rejected.append(str(error))
            else:
                raise AssertionError("Accepted "+fault)
            valid=list((output/".loadwise-parts").glob("*.part"))
            assert len(valid)==1 and kit.matches(valid[0],m["parts"][0]["bytes"],m["parts"][0]["sha256"]), (
                "Expected one completed part before the injected failure",rejected,state["requests"])
            assert not (output/m["file"]).exists() and not list((output/".loadwise-parts").glob(".partial-*"))
        state["fault"]=None
        recovered=kit.fetch(url,output,kit.hash_file(manifest_file),progress=lambda _:None)
        extra_before=len(state["requests"])
        again=kit.fetch(url,output,progress=lambda _:None)
        assert again["already_complete"] and state["requests"][extra_before:]==["kit.json"]
    assert recovered["cached_parts"]>=1 and recovered["sha256"]==m["sha256"]
    assert kit.hash_file(output/m["file"])==m["sha256"]
    with ZipFile(output/m["file"]) as z:
        assert z.comment.decode()==m["source_revision"]
    return dict(schema="loadwise-team-download-drill/1",file=m["file"],version=m["version"],bytes=m["bytes"],
                source_revision=m["source_revision"],sha256=m["sha256"],manifest_sha256=kit.hash_file(manifest_file),
                elapsed_s=round(time.monotonic()-start,3),parts=len(m["parts"]),part_bytes=m["part_bytes"],
                rejected_faults=rejected,cached_on_recovery=recovered["cached_parts"],
                downloaded_on_recovery=recovered["downloaded_parts"],first_part_requests=state["requests"].count(m["parts"][0]["sha256"]+".part"),
                subsequent_verified_zip="used existing ZIP; fetched manifest only")


class KitDownloadTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        revision="a"*40
        self.zip=self.root/"team-v1.zip"
        with ZipFile(self.zip,"w") as z:
            z.comment=revision.encode()
            z.writestr("MANIFEST.json",json.dumps(dict(schema="loadwise-submission-kit/1",private_source_revision=revision)))
            z.writestr("source.zip",b"a"*(1024*1024)+b"b"*(1024*1024)+b"c"*4096)
        self.release=self.root/"release"
        self.manifest=kit.pack(self.zip,self.release,"v1",1,progress=lambda _:None)

    def test_interrupted_then_corrupt_http_reuses_verified_chunk(self):
        receipt=drill(self.release/"kit.json",self.root/"client")
        self.assertEqual(receipt["first_part_requests"],1)
        self.assertEqual(receipt["cached_on_recovery"],1)

    def test_local_cache_repair_and_pinned_manifest(self):
        client=self.root/"local"
        with self.assertRaisesRegex(kit.KitError,"trusted digest"):
            kit.fetch(str(self.release/"kit.json"),client,"0"*64)
        first=kit.fetch(str(self.release/"kit.json"),client,progress=lambda _:None)
        Path(first["file"]).unlink()
        part=client/".loadwise-parts"/(self.manifest["parts"][0]["sha256"]+".part")
        # Same-length damage must be detected even with an otherwise complete cache.
        with part.open("r+b") as f:
            f.write(b"!")
        second=kit.fetch(str(self.release/"kit.json"),client,progress=lambda _:None)
        self.assertEqual(second["downloaded_parts"],1)
        self.assertEqual((client/self.zip.name).read_bytes(),self.zip.read_bytes())

    def test_reject_paths_bad_sizes_and_reserved_devices(self):
        for name in ("../Kit.zip","NUL.zip","thing.zip:exe","C:/foreign.zip","a\\b.zip"):
            with self.subTest(name=name),self.assertRaises(kit.KitError):
                kit.validate({**self.manifest,"file":name})
        for key,bad in [("bytes",1),("part_bytes",2**31),("source_revision","unknown")]:
            with self.subTest(key=key),self.assertRaises(kit.KitError):
                kit.validate({**self.manifest,key:bad})
        invalid=copy.deepcopy(self.manifest)
        invalid["parts"][0]["sha256"]="../not-a-part"
        with self.assertRaises(kit.KitError):
            kit.validate(invalid)

    def test_wrong_revision_leaves_previous_zip_intact(self):
        target = self.root / "wrong-revision"
        target.mkdir()
        previous = target / self.zip.name
        previous.write_bytes(b"previous download")
        changed = {**self.manifest, "source_revision": "b"*40}
        (self.release / "kit.json").write_text(json.dumps(changed), encoding="utf8")
        with self.assertRaisesRegex(kit.KitError, "source revision"):
            kit.fetch(str(self.release / "kit.json"), target, progress=lambda _:None)
        self.assertEqual(previous.read_bytes(), b"previous download")
        self.assertEqual(list(target.glob(".partial-*")), [])

    def test_100_gib_manifest_has_no_32_bit_limit(self):
        manifest={**self.manifest,"bytes":100*2**30,"part_bytes":2**30,
                  "parts":[{"bytes":2**30,"sha256":hashlib.sha256(str(i).encode()).hexdigest()} for i in range(100)]}
        self.assertEqual(len(kit.validate(manifest)["parts"]),100)


if __name__=="__main__":
    if len(sys.argv)>1 and sys.argv[1]=="--exercise":
        cli=argparse.ArgumentParser(description=__doc__)
        cli.add_argument("--exercise",type=Path,required=True)
        cli.add_argument("--output",type=Path,required=True)
        cli.add_argument("--receipt",type=Path,required=True)
        args=cli.parse_args()
        result=drill(args.exercise.resolve(),args.output.resolve())
        args.receipt.write_text(json.dumps(result,indent=2)+"\n",encoding="utf8")
        print(json.dumps(result))
    else:
        unittest.main()
