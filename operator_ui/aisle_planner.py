"""Build the optional local aisle worksheet from the same route and judge functions as the guest."""
import argparse
import base64
import hashlib
import json
import math
from pathlib import Path
import re
import subprocess
import tempfile

from operator_ui.check_square_live import verify
from operator_ui.paired_optics_build import checked_bundle
from runtime.square_dispatch import CPP, MAX_AGE, ROLES, ROOT, SITE, model, read, sha

FOLDER = ROOT / "operator_ui/static/aisles"
RECEIPT = ROOT / "results/endurance-v2/square-dispatch-live/receipt-a0b26f4.json"
KERNEL = FOLDER / "route.wasm"
PIN = FOLDER / "build.json"
PAGE = "submission/Aisle-Planner.html"
VERSION = "0.14.1"
COMPILE = ["c++", "-target", "wasm32-wasi", "-std=c++17", "-Os", "-DNDEBUG",
           "-fno-exceptions", "-fno-rtti", "-c", "planner.cpp", "-o", "planner.o"]
LINK = ["wasm-ld", "--no-entry", "--strip-all", "planner.o", "-o", "route.wasm"]


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(value):
    return hashlib.sha256(value).hexdigest()


def source():
    """Keep the C++ core byte-for-byte. Only storage, bounds and I/O change."""
    cpp = CPP.read_text(encoding="utf-8")
    template = (FOLDER / "planner.cpp.in").read_text(encoding="utf-8")
    types = cpp[cpp.index("struct Node "):cpp.index('#include "square_dispatch_model.inc"')]
    code = cpp[cpp.index("struct Request "):cpp.index("int main(")]
    require(code.count("bool route(") == 1 and code.count("Answer judge(") == 1,
            "Locate the route kernel in square_dispatch.cpp")
    return (template.replace("// @TYPES@", types).replace("// @JUDGE@", code)
            .replace("@AGE@", str(MAX_AGE))).encode()


def pin(data):
    return dict(compiler="zig " + VERSION, compile=COMPILE, link=LINK,
                source_sha256=digest(source()), wasm_sha256=digest(data))


def compile_kernel(exe):
    exe = str(exe.resolve())
    require(subprocess.check_output([exe, "version"], text=True).strip() == VERSION, "Use Zig " + VERSION)
    with tempfile.TemporaryDirectory(prefix="aisles-") as work:
        (Path(work) / "planner.cpp").write_bytes(source())
        for command in (COMPILE, LINK):
            subprocess.run([exe, *command], check=True, cwd=work)
        return (Path(work) / "route.wasm").read_bytes()


def checked_kernel():
    data = KERNEL.read_bytes()
    require(len(data) <= 8192 and data.startswith(b"\0asm") and read(PIN) == pin(data),
            "Rebuild the route kernel and run its cross-checks")
    return data


def demo():
    site = read(SITE)
    nodes, edges, _ = model(site)
    points = {n["id"]: n["xy_m"] for n in nodes}
    labels = {s["id"]: s for s in site["stations"]}
    receipt = read(RECEIPT)
    verify(receipt)
    history = []
    for row in receipt["cases"]:
        result = row["result"]
        history.append({k: result[k] for k in (
            "vehicle", "origin_station", "destination", "decision", "reason", "seq", "input_age_ms",
            "waypoints", "distance_m", "min_clearance_m", "reply", "closed_edges", "door_open")})
    pattern = re.search(r"reasons\[\]=\{([^}]*)\}", CPP.read_text(encoding="utf-8"))
    reasons = json.loads("[" + pattern[1] + "]")
    return dict(sha256=sha(SITE), roles=[dict(id=k, **site["vehicles"][k]) for k in ROLES],
                ageLimit=MAX_AGE, reasons=reasons, banks=site["banks"], points=points,
                links=[dict(id=e["id"], a=e["a"], b=e["b"], gate=bool(e.get("gate")),
                            width=e["width_m"], length=math.dist(points[e["a"]], points[e["b"]])) for e in edges],
                stops=labels, cases=history, run=receipt["status"]["run_id"], receipt=sha(RECEIPT),
                kernel=sha(KERNEL), guest=receipt["status"]["guest_elf_sha256"])


def render():
    binary = checked_kernel()
    config = json.dumps(demo(), ensure_ascii=True, sort_keys=True, separators=(",", ":")).replace("<", "\\u003c")
    script = "\n".join(checked_bundle(bundle=b).decode("utf-8") for b in ("aisle-plan", "aisle-desk"))
    script = '(() => {"use strict";\nconst site=' + config + ';\nconst wasm="' + base64.b64encode(binary).decode() + '";\n' + script + "\n})();"
    require("</script" not in script.lower(), "Unsafe HTML in planner")
    raw = (FOLDER / "desk.html").read_text(encoding="utf-8")
    # Strip template indentation only, before substituting the signed script.
    raw = "\n".join(line.strip() for line in raw.splitlines()) + "\n"
    for key, value in (("@STYLE@", (FOLDER / "desk.css").read_text(encoding="utf-8")),
                       ("@POLICY@", base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()),
                       ("@RUN@", script)):
        require(raw.count(key) == 1, "Missing inline planner slot")
        raw = raw.replace(key, value)
    output = raw.encode()
    require(len(output) <= 96 * 1024, "Aisle planner exceeds 96 KiB")
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--zig", type=Path, help="Rebuild with the given compiler and compare the bytes")
    parser.add_argument("--register", action="store_true", help="Write a new binary and compiler receipt")
    parser.add_argument("--out", type=Path, help="Write the standalone worksheet")
    args = parser.parse_args()
    if args.register and args.zig is None:
        parser.error("--register needs --zig")
    if args.zig:
        data = compile_kernel(args.zig)
        if args.register:
            KERNEL.write_bytes(data)
            PIN.write_text(json.dumps(pin(data), indent=2) + "\n", encoding="utf8", newline="\n")
        require(data == checked_kernel(), "The compiled kernel differs from the registered build")
        print("Route kernel", len(data), digest(data))
    if args.out or not args.zig:
        page = render()
        if args.out:
            args.out.parent.mkdir(parents=True, exist_ok=True)
            args.out.write_bytes(page)
        print(PAGE, len(page), digest(page))


if __name__ == "__main__":
    main()
