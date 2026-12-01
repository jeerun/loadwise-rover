"""Compile the LWFC security policy variants on the build host and record a receipt. Nothing is pushed anywhere.

The policy text is in this folder: lwfc.secpol (one type per role), lwfc-single.secpol (one type for the whole set)
and default-permissive.secpol (the P1 add-on, compiled before either). Every variant of VARIANTS is compiled twice
with the QNX SDP 8.0 secpolcompile, each time from fresh LF copies of its sources in a new temporary folder, and the
two outputs must be identical. The outputs are hashed and deleted with their folder: no compiled policy enters the
repository and no SDP file is copied. Nothing here contacts a QNX guest.

  python runtime/lwfc/policy/compile_policy.py --write [--out results/lwfc-policy/compile-receipt.json]
      compile and write a new receipt; an existing file is never overwritten (a later receipt takes a new name)
  python runtime/lwfc/policy/compile_policy.py --check [--receipt results/lwfc-policy/compile-receipt.json]
      compile again and compare the sources, both outputs of every variant and the tool with the receipt; with the
      receipt's tool, also run the probes of its recorded compiler behaviour again and compare their results
  python runtime/lwfc/policy/compile_policy.py --readme-block [--receipt ...]
      print the README block made from the receipt (tests/test_lwfc_policy.py compares the README with it)

secpolcompile is taken from $QNX_HOST/usr/bin, then from PATH, then from the default SDP 8.0 folder in the home
folder. It checks the QNX licence before any operation (exit 129-133). The receipt names no workstation path: the
tool is recorded relative to its SDP installation, with the version of its SDP package read from the installation's
package metadata (secpolcompile has no version option). Python 3.12 standard library only.
"""
import argparse
import base64
import datetime
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
RECEIPT = ROOT / "results/lwfc-policy/compile-receipt.json"
SCHEMA = "loadwise-lwfc-policy-compile/1"
STATUS = "designed and compiled on the host; never pushed to a guest; enforcement not tested"

PER_ROLE = "lwfc.secpol"
SINGLE = "lwfc-single.secpol"
ADDON = "default-permissive.secpol"
SOURCES = (PER_ROLE, SINGLE, ADDON)
# id, sources in compile order, mutable (-m). P2: no rule for type default; P1: with the add-on.
VARIANTS = (
    ("p2-per-role", (PER_ROLE,), False),
    ("p1-per-role", (ADDON, PER_ROLE), False),
    ("p2-single", (SINGLE,), False),
    ("p1-single", (ADDON, SINGLE), False),
    ("p2-per-role-mutable", (PER_ROLE,), True),
    ("p1-per-role-mutable", (ADDON, PER_ROLE), True),
    ("p2-single-mutable", (SINGLE,), True),
    ("p1-single-mutable", (ADDON, SINGLE), True),
)
# One-line policies that record how this secpolcompile treats a file-type prefix on a /dev/name/local path.
PREFIX_PROBES = (
    ("name-prefix", "type probe_t;\nallow_attach probe_t name:/dev/name/local/probe;\n"),
    ("name-plus-prefix", "type probe_t;\nallow_attach probe_t name+:/dev/name/local/probe;\n"),
)
LICENCE_EXITS = range(129, 134)
QNX_ENV = ("QNX_HOST", "QNX_TARGET", "QNX_CONFIGURATION")
BEGIN = "<!-- compile-receipt:begin -->"
END = "<!-- compile-receipt:end -->"


class LicenceError(RuntimeError):
    pass


def rel(name):
    return "runtime/lwfc/policy/" + name


def lf(data):
    return data.replace(b"\r\n", b"\n")


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def source_bytes(name):
    return lf((HERE / name).read_bytes())


def source_digests():
    """LF size and SHA-256 of every policy source, as the receipt records them."""
    return {rel(n): {"bytes_lf": len(source_bytes(n)), "sha256_lf": sha256(source_bytes(n))} for n in SOURCES}


def argv(sources, mutable, out):
    return ["secpolcompile"] + (["-m"] if mutable else []) + ["-o", out] + list(sources)


def find_tool():
    """(path, how it was found) of secpolcompile, or (None, None)."""
    names = ("secpolcompile.exe", "secpolcompile")
    if os.environ.get("QNX_HOST"):
        for name in names:
            candidate = Path(os.environ["QNX_HOST"]) / "usr" / "bin" / name
            if candidate.is_file():
                return candidate, "QNX_HOST"
    on_path = shutil.which("secpolcompile")
    if on_path:
        return Path(on_path), "PATH"
    host = {"win32": "win64", "linux": "linux"}.get(sys.platform)
    if host:
        for name in names:
            candidate = Path.home() / "qnx800" / "host" / host / "x86_64" / "usr" / "bin" / name
            if candidate.is_file():
                return candidate, "the default SDP 8.0 folder in the home folder"
    return None, None


def tool_record(tool, found_by):
    """The tool as the receipt names it: relative to its SDP installation, with its SDP package and digests."""
    data = tool.read_bytes()
    record = {"name": "secpolcompile", "found_by": found_by, "bytes": len(data), "sha256": sha256(data)}
    parts = tool.resolve().parts
    if len(parts) >= 7 and parts[-6] == "host":
        relative = "/".join(parts[-6:])
        record["file"] = relative
        record.update(package_record(tool.resolve().parents[5], relative, data))
    else:
        record["file"] = tool.name
        record["package"] = None
    return record


def package_record(sdp, relative, data):
    """The SDP package that installed this file, from the installation's own package metadata (read only)."""
    digest = base64.b64encode(hashlib.sha512(data).digest()).decode()
    for descriptor in sorted((sdp / ".packages" / "metadata").glob("*/*/AssetDescriptor.json")):
        try:
            assets = json.loads(descriptor.read_text(encoding="utf-8", errors="replace")).get("assets", [])
        except ValueError:
            continue
        for asset in assets:
            if asset.get("name") != relative:
                continue
            resource = json.loads((descriptor.parent / "ResourceDescriptor.afd").read_text(encoding="utf-8", errors="replace"))
            provides = [p for p in resource.get("provides", []) if p.startswith("buildversion:")]
            return {
                "package": {
                    "id": resource.get("id"),
                    "version": resource.get("version"),
                    "build_version": provides[0].rsplit("(", 1)[-1].rstrip(")") if provides else None,
                    "marketing_version": resource.get("properties", {}).get("com.qnx.marketingVersion"),
                },
                "package_size_matches": str(asset.get("size")) == str(len(data)),
                "package_sha512_matches": asset.get("digestSHA512") == digest,
            }
    return {"package": None}


def run(tool, files, args):
    """Run secpolcompile once in a new temporary folder holding only `files`; returns the record and the output."""
    with tempfile.TemporaryDirectory(prefix="lwfc-secpol-") as tmp:
        for name, data in files:
            (Path(tmp) / name).write_bytes(data)
        result = subprocess.run([str(tool)] + args[1:], cwd=tmp, stdin=subprocess.DEVNULL, capture_output=True, timeout=120)
        if result.returncode in LICENCE_EXITS:
            raise LicenceError("secpolcompile stopped at its licence check (exit %d)" % result.returncode)

        def text(raw):
            out = raw.decode("utf-8", "replace").replace("\r\n", "\n")
            for form in {tmp, tmp.replace("\\", "/"), str(Path(tmp).resolve())}:
                out = out.replace(form, "<tmp>")
            return out

        record = {"exit": result.returncode, "stdout": text(result.stdout), "stderr": text(result.stderr)}
        output = None
        if "-o" in args:
            produced = Path(tmp) / args[args.index("-o") + 1]
            output = produced.read_bytes() if produced.is_file() else None
        if output is not None:
            record.update(bytes=len(output), sha256=sha256(output))
        return record, output


def compile_twice(tool, variant_id, sources, mutable):
    """One VARIANTS entry compiled twice from fresh LF copies; the outputs are compared, hashed and discarded."""
    out = variant_id + ".bin"
    args = argv(sources, mutable, out)
    files = [(n, source_bytes(n)) for n in sources]
    compiles = [run(tool, files, args)[0] for _ in range(2)]
    entry = {"id": variant_id, "sources": [rel(n) for n in sources], "mutable": mutable, "argv": args, "compiles": compiles}
    ok = all(c["exit"] == 0 and c.get("sha256") for c in compiles)
    entry["identical"] = ok and len({(c["sha256"], c["bytes"]) for c in compiles}) == 1
    if entry["identical"]:
        entry.update(bytes=compiles[0]["bytes"], sha256=compiles[0]["sha256"])
    return entry


def observations(tool, variants):
    """How this secpolcompile treats the choices the policy text relies on, recorded rather than assumed."""
    by_id = {v["id"]: v for v in variants}
    found = {}
    for probe_id, text in PREFIX_PROBES:
        record, _ = run(tool, [("probe.secpol", text.encode())], ["secpolcompile", "probe.secpol"])
        found[probe_id] = dict(source=text, argv=["secpolcompile", "probe.secpol"], **record)
    crlf, _ = run(tool, [(PER_ROLE, source_bytes(PER_ROLE).replace(b"\n", b"\r\n"))], argv((PER_ROLE,), False, "crlf.bin"))
    found["crlf-source"] = dict(note="lwfc.secpol with CRLF line endings instead of LF", argv=argv((PER_ROLE,), False, "crlf.bin"),
                                same_sha256_as="p2-per-role", same=crlf.get("sha256") == by_id["p2-per-role"].get("sha256"), **crlf)
    files = [(n, source_bytes(n)) for n in (PER_ROLE, ADDON)]
    late, _ = run(tool, files, argv((PER_ROLE, ADDON), False, "late.bin"))
    found["addon-last"] = dict(note="the add-on compiled after lwfc.secpol instead of before", argv=argv((PER_ROLE, ADDON), False, "late.bin"),
                               same_sha256_as="p1-per-role", same=late.get("sha256") == by_id["p1-per-role"].get("sha256"), **late)
    return found


def make_receipt(tool, found_by):
    variants = [compile_twice(tool, *v) for v in VARIANTS]
    return {
        "schema": SCHEMA,
        "status": STATUS,
        "evidence": "Host only: the Windows build host compiled the policy text with the QNX SDP 8.0 secpolcompile. No QNX "
                    "guest was contacted; nothing was pushed to, started on or measured on a QNX target.",
        "created_utc": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "clock": "host UTC (the build host's wall clock); no QNX or plant time appears here",
        "host": {"platform": sys.platform, "python": platform.python_version()},
        "environment": {name: ("set" if os.environ.get(name) else "not set") for name in QNX_ENV},
        "tool": tool_record(tool, found_by),
        "licence_check": "passed: every compile below got past the licence check (exit 129-133 would stop the receipt)",
        "procedure": "Each variant was compiled twice. Each compile ran in a new temporary folder that held only LF copies "
                     "of the variant's sources, with argv as recorded ({out} written there); the outputs were hashed "
                     "and the folder deleted. No compiled policy is kept or committed.",
        "sources": source_digests(),
        "variants": variants,
        "observations": observations(tool, variants),
        "not_done": [
            "never pushed to a guest: no secpolpush, no /proc/boot/secpol.bin on any QNX system",
            "enforcement not tested: no connection, attach or ability was refused or granted by a policy",
            "the compiled policies are not in the repository; only their digests are",
        ],
        "checked_by": ["tests/test_lwfc_policy.py", "python runtime/lwfc/policy/compile_policy.py --check"],
    }


def problems(receipt, tool):
    """Differences between a receipt and the current sources and a fresh compile with `tool`."""
    found = []
    if receipt.get("schema") != SCHEMA:
        found.append("schema is not " + SCHEMA)
    if receipt.get("sources") != source_digests():
        found.append("the policy sources differ from the receipt's LF digests")
    if tool is None:
        return found
    if receipt["tool"]["sha256"] != sha256(tool.read_bytes()):
        found.append("the installed secpolcompile differs from the receipt's; record a new receipt under a new name")
        return found
    recorded = {v["id"]: v for v in receipt.get("variants", [])}
    fresh = []
    for variant_id, sources, mutable in VARIANTS:
        now = compile_twice(tool, variant_id, sources, mutable)
        fresh.append(now)
        old = recorded.get(variant_id)
        if not now["identical"]:
            found.append("%s: the two compiles differ or failed" % variant_id)
        elif old is None or (old.get("sha256"), old.get("bytes"), old.get("argv")) != (now["sha256"], now["bytes"], now["argv"]):
            found.append("%s: %s differs from the receipt" % (variant_id, now["sha256"]))
    return found + observation_problems(receipt.get("observations", {}), tool, fresh)


# What observation_problems compares: the probes' exit and output, and the two comparison compiles' result and digest.
OBSERVED = {"name-prefix": ("exit", "stdout", "stderr"), "name-plus-prefix": ("exit", "stdout", "stderr"),
            "crlf-source": ("same", "exit", "stdout", "stderr", "bytes", "sha256"),
            "addon-last": ("same", "exit", "stdout", "stderr", "bytes", "sha256")}


def observation_problems(recorded, tool, variants):
    """Differences between a receipt's recorded compiler behaviour and the same probes run again with `tool` (the
    receipt's tool). `variants` are fresh compile_twice entries that include p2-per-role and p1-per-role."""
    now = observations(tool, variants)
    found = []
    for key, fields in OBSERVED.items():
        old, new = recorded.get(key, {}), now[key]
        if [old.get(f) for f in fields] != [new.get(f) for f in fields]:
            found.append("observation %s: %s differs from the receipt's %s" % (
                key, {f: new.get(f) for f in fields}, {f: old.get(f) for f in fields}))
    return found


def short(text):
    return " ".join(text.split())


def readme_block(receipt):
    """The README block that quotes the receipt; every number in it comes from the receipt."""
    tool = receipt["tool"]
    package = tool.get("package") or {}
    obs = receipt["observations"]
    lines = [
        BEGIN,
        "Generated from [compile-receipt.json](compile-receipt.json) by "
        "`python runtime/lwfc/policy/compile_policy.py --readme-block`; `tests/test_lwfc_policy.py` requires this "
        "block to equal the receipt.",
        "",
        "Compiled on the build host at %s (host UTC) with `secpolcompile` (`%s`, %s bytes, SHA-256 `%s`) from the QNX "
        "SDP 8.0 package `%s` version `%s` (%s). Its SHA-512 %s the digest in the package's own metadata. Each variant "
        "was compiled twice from LF copies of its sources; both outputs were identical every time."
        % (receipt["created_utc"], tool["file"], tool["bytes"], tool["sha256"], package.get("id"), package.get("version"),
           package.get("marketing_version"), "equals" if tool.get("package_sha512_matches") else "does NOT equal"),
        "",
        "| Variant | Sources, in compile order | Mutable (`-m`) | Bytes | SHA-256 of both outputs |",
        "|---|---|---|---:|---|",
    ]
    for v in receipt["variants"]:
        lines.append("| `%s` | %s | %s | %s | `%s` |" % (v["id"], ", ".join("`%s`" % s.rsplit("/", 1)[-1] for s in v["sources"]),
                                                       "yes" if v["mutable"] else "no", v["bytes"], v["sha256"]))
    lines += ["", "| Source | LF bytes | LF SHA-256 |", "|---|---:|---|"]
    for path, digest in receipt["sources"].items():
        lines.append("| `%s` | %s | `%s` |" % (path, digest["bytes_lf"], digest["sha256_lf"]))
    lines += [
        "",
        "Recorded compiler behaviour: a `name:` prefix on a `/dev/name/local` path stopped the compile (exit %s: `%s`), "
        "and so did `name+:` (exit %s: `%s`); a CRLF copy of `lwfc.secpol` compiled to %s bytes as the LF copy; compiling "
        "the add-on after `lwfc.secpol` instead of before gave %s output (`%s`)."
        % (obs["name-prefix"]["exit"], short(obs["name-prefix"]["stderr"]), obs["name-plus-prefix"]["exit"],
           short(obs["name-plus-prefix"]["stderr"]), "the same" if obs["crlf-source"]["same"] else "different",
           "the same" if obs["addon-last"]["same"] else "a different", obs["addon-last"].get("sha256")),
        END,
    ]
    return "\n".join(lines)


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def main(argv_=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--write", action="store_true", help="compile and write a new receipt (never overwrites)")
    mode.add_argument("--check", action="store_true", help="compile again and compare with the receipt")
    mode.add_argument("--readme-block", action="store_true", help="print the README block made from the receipt")
    parser.add_argument("--out", default=str(RECEIPT), help="receipt to write (--write)")
    parser.add_argument("--receipt", default=str(RECEIPT), help="receipt to read (--check, --readme-block)")
    args = parser.parse_args(argv_)
    if args.readme_block:
        print(readme_block(load(args.receipt)))
        return 0
    tool, found_by = find_tool()
    if tool is None:
        print("secpolcompile (QNX SDP 8.0) was not found: set QNX_HOST or put it on PATH", file=sys.stderr)
        return 2
    try:
        if args.check:
            found = problems(load(args.receipt), tool)
            for line in found:
                print("FAIL " + line)
            print("receipt %s: %s" % (Path(args.receipt).name, "FAIL" if found else "OK, every variant compiled twice to the "
                                      "recorded bytes and every recorded compiler probe gave the recorded result"))
            return 1 if found else 0
        out = Path(args.out)
        if out.exists():
            print("%s exists and is never overwritten; give a later receipt a new name with --out" % out, file=sys.stderr)
            return 1
        receipt = make_receipt(tool, found_by)
        bad = [v["id"] for v in receipt["variants"] if not v["identical"]]
        if bad:
            print("not written: these variants did not compile twice to identical bytes: " + ", ".join(bad), file=sys.stderr)
            return 1
        out.parent.mkdir(parents=True, exist_ok=True)
        with open(out, "x", encoding="utf-8", newline="\n") as f:  # "x": refuse an existing file even in a race
            f.write(json.dumps(receipt, indent=2) + "\n")
        print("wrote %s: %d variants, each compiled twice to identical bytes" % (out.name, len(receipt["variants"])))
        return 0
    except LicenceError as error:
        print(error, file=sys.stderr)
        return 3


if __name__ == "__main__":
    sys.exit(main())
