"""Check the parts of the LWFC film's record that scripts/capture_lwfc_edit.py --check does not cover.

The film, submission/LoadWise-Factory-Control.{mp4,srt,json}, is bound to its edit by digest, so the edit and its --check
stay as they made the film. The independent review of the film (2026-12-01/02) found that --check re-hashes only filmed
pages whose path ends in .html: the film-source page of the traffic-kill run, a .html.gz that takes T08-T12 filmed, could
be replaced and --check still printed PASS. This script adds what it leaves out (the Python 3.12 standard library; no
ffmpeg, no Pillow; git is optional):

  pages   every take receipt's page equals the page its take plan and the film receipt name. A .html.gz page is gunzipped:
          its gzip and page digests and sizes must equal results/lwfc/film/source/pages.json, the take receipts and
          results/lwfc/film/after-review/source-pages.json. A .html page must equal its digest. The browser-check folders
          that pages.json lists must still hold their files.
  sums    results/lwfc/film/SHA256SUMS (the release build: every file there except README.md and after-review/) and
          results/lwfc/film/after-review/SHA256SUMS (the files added after the review) hold, and each lists every file.
  living  results/lwfc/film/after-review/living-sources.json lists, for the documents whose film claims the edit binds by
          their text (LIVING in the edit), exactly the receipt's figures that cite them, with the build-time digest the
          receipt recorded (provenance, not a binding); each phrase is in the document now and in the edit's source.
  limits  the known limits that results/lwfc/film/README.md lists for the film, re-derived from the film's record and the
          files it cites: runs per cut, two narrated generalisations, the S4 and S12 tags, the S8 label, the S11 chip,
          captions and chapters.

With git, a repository and the build commit in this clone, living also compares each living document at the build commit
with the build digest. Without git, without a repository (an extracted kit) or without the commit (a shallow clone) that
step is skipped and the report says why. A file that a check needs and that is missing or unreadable is a FAIL line of
that check, not a traceback.

  python -m scripts.check_lwfc_film --check [--negative]
      --negative also tampers with in-memory copies (a forged or recompressed film-source page, a changed reference frame,
      unlisted files, a living document without its phrase, a wrong build digest, a caption that no longer breaks
      mid-sentence, a missing review record) and requires the check that covers each to fail. Nothing on disk is changed.
"""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
FILM = "results/lwfc/film"
REVIEW = FILM + "/after-review"
RECEIPT = "submission/LoadWise-Factory-Control.json"
SRT = "submission/LoadWise-Factory-Control.srt"
TAKES = FILM + "/takes.json"
FIGURES = FILM + "/figures.json"
PAGES = FILM + "/source/pages.json"
PAGES_REVIEW = REVIEW + "/source-pages.json"
LIVING = REVIEW + "/living-sources.json"
README = FILM + "/README.md"
EDIT = "scripts/capture_lwfc_edit.py"
RUN_A = "shift-a-20261201t124203z"
RUN_K = "shift-f-traffic-kill-20261201t130124z"
RUN_F = "shift-f-forged-20261201t131342z"


def sha(data):
    return hashlib.sha256(data).hexdigest()


class Missing(FileNotFoundError):
    """A file of the record that is not there; its argument is the path relative to the checkout."""


class Tree:
    """The checkout as files. overrides replace a file's bytes (or remove it, with None) in memory only; git is the git
    executable that the provenance steps run."""

    def __init__(self, root=ROOT, overrides=None, git="git"):
        self.root = Path(root)
        self.overrides = dict(overrides or {})
        self.git = git

    def read(self, rel):
        if rel in self.overrides:
            if self.overrides[rel] is None:
                raise Missing(rel)
            return self.overrides[rel]
        try:
            return (self.root / rel).read_bytes()
        except FileNotFoundError:
            raise Missing(rel) from None

    def exists(self, rel):
        if rel in self.overrides:
            return self.overrides[rel] is not None
        return (self.root / rel).exists()

    def json(self, rel):
        return json.loads(self.read(rel))

    def text(self, rel):
        return self.read(rel).decode("utf-8")

    def lines(self, rel):
        return self.text(rel).split("\n")

    def listing(self, folder):
        """Relative POSIX paths of every file under folder, overrides applied."""
        found = {p.relative_to(self.root).as_posix() for p in (self.root / folder).rglob("*") if p.is_file()}
        found |= {k for k, v in self.overrides.items() if v is not None and k.startswith(folder + "/")}
        return sorted(found - {k for k, v in self.overrides.items() if v is None})


def git(t, *args):
    """git in this checkout: (stdout, None), or (None, why it did not run or what it said when it failed)."""
    if not t.exists(".git"):
        return None, "no git repository here"
    try:
        done = subprocess.run([t.git, "-C", str(t.root), *args], capture_output=True)
    except OSError:
        return None, "git not found"
    if done.returncode:
        return None, (done.stderr.decode("utf-8", "replace").strip().splitlines() or [f"git exited {done.returncode}"])[0]
    return done.stdout, None


def skip_provenance(t, commit):
    """None when this clone holds the commit; otherwise why the provenance steps for it are skipped."""
    _, why = git(t, "cat-file", "-e", f"{commit}^{{commit}}")
    if why and re.search(r"(?i)not a valid object name|invalid object name|unknown revision|bad object", why):
        return "not in this clone"
    return why


# ---- pages ----------------------------------------------------------------------------------------------------------------
def check_pages(t, report=None):
    out = []
    rec, plan, index, review = t.json(RECEIPT), t.json(TAKES), t.json(PAGES), t.json(PAGES_REVIEW)
    listed = {p["file"]: p for p in index["pages"]}
    reviewed = {p["file"]: p for p in review["pages"]}
    if set(reviewed) != set(listed):
        out.append(f"{PAGES_REVIEW} covers {sorted(reviewed)}, {PAGES} lists {sorted(listed)}")
    page_of = {x["id"]: x["page"] for x in plan["takes"]}
    if set(rec["takes"]) != set(page_of):
        out.append(f"the film receipt's takes differ from {TAKES}")
    filmed = {}
    for tid, take in sorted(rec["takes"].items()):
        body = t.read(take["receipt"])
        if sha(body) != take["receipt_sha256"]:
            out.append(f"{take['receipt']} differs from the film receipt")
            continue
        page = json.loads(body)["page"]
        entry = plan["pages"].get(page_of.get(tid), {})
        path = entry.get("path") or entry.get("gz")
        if not (page["path"] == take["page"] == path and page["sha256"] == take["page_sha256"] == entry.get("sha256")):
            out.append(f"{tid}: its receipt, the film receipt and {TAKES} name different pages")
            continue
        filmed.setdefault(path, []).append(tid)
        try:
            data = t.read(path)
        except FileNotFoundError:
            out.append(f"{path}, filmed by {tid}, is missing")
            continue
        if path.endswith(".html.gz"):
            p = listed.get(path)
            if p is None:
                out.append(f"{path}, filmed by {tid}, is not listed in {PAGES}")
                continue
            if (sha(data), len(data)) != (p["gzip_sha256"], p["gzip_bytes"]):
                out.append(f"{path} (filmed by {tid}) differs from {PAGES}: gzip {sha(data)[:12]}, {len(data)} bytes")
                continue
            try:
                html = gzip.decompress(data)
            except (OSError, EOFError) as error:
                out.append(f"{path} does not decompress: {error}")
                continue
            if not (sha(html) == p["page_sha256"] == page["sha256"] and len(html) == p["page_bytes"] == page["bytes"]):
                out.append(f"the page in {path} differs from {PAGES} or from {tid}'s receipt")
        elif path.endswith(".html"):
            if (sha(data), len(data)) != (page["sha256"], page["bytes"]):
                out.append(f"{path} changed since {tid} filmed it")
        else:
            out.append(f"{tid} filmed {path}, neither .html nor .html.gz")
    files = 0
    for path, p in listed.items():
        r = reviewed.get(path, {})
        if ((r.get("gzip_sha256"), r.get("page_sha256"), r.get("page_bytes")) != (p["gzip_sha256"], p["page_sha256"], p["page_bytes"])
                or sorted(r.get("filmed_by", [])) != sorted(filmed.get(path, []))):
            out.append(f"{PAGES_REVIEW} differs from {PAGES} or from the takes for {path}")
        checks = p.get("checks", [])
        notes = r.get("browser_checks", [])
        if [(c["folder"], c["outcome"]) for c in checks] != [(c.get("folder"), c.get("outcome")) for c in notes]:
            out.append(f"{PAGES_REVIEW} records other browser checks than {PAGES} for {path}")
        for c, n in zip(checks, notes):
            receipt_page = t.json(c["folder"] + "/factory-control.json")["page"]
            checked = n.get("page_checked", {})
            if (n.get("receipt_page") != receipt_page or receipt_page["sha256"] != p["page_sha256"]
                    or (checked.get("file"), checked.get("page_sha256")) != (path, p["page_sha256"])
                    or n.get("script_sha256_lf") != c["script_sha256_lf"]):
                out.append(f"{PAGES_REVIEW}: the record of {c['folder']} differs from its receipt or from {PAGES}")
            transcript = n.get("reverified", {}).get("transcript")
            if not transcript or transcript not in t.listing(REVIEW):
                out.append(f"{PAGES_REVIEW}: the record of {c['folder']} names no kept transcript")
        for record in checks:
            for name, digest in record["files_sha256"].items():
                files += 1
                try:
                    ok = sha(t.read(record["folder"] + "/" + name)) == digest
                except FileNotFoundError:
                    ok = False
                if not ok:
                    out.append(f"{record['folder']}/{name} differs from {PAGES}")
    if report is not None:
        report.append(f"{len(rec['takes'])} take receipts; " + "; ".join(
            f"{path} ({len(tids)} takes" + (f": gzip {listed[path]['gzip_sha256'][:8]}, page {listed[path]['page_sha256'][:8]}" if path in listed else "") + ")"
            for path, tids in sorted(filmed.items())) + f"; {sum(len(p.get('checks', [])) for p in listed.values())} browser-check records hold their {files} files")
    return out


# ---- sums -----------------------------------------------------------------------------------------------------------------
def sums_listing(t, rel):
    folder = rel.rsplit("/", 1)[0]
    listed = {}
    for line in t.text(rel).splitlines():
        if line.strip():
            digest, name = line.split(None, 1)
            listed[folder + "/" + name.strip().lstrip("*")] = digest
    return listed


def check_sums(t, report=None):
    out, counts = [], []
    for sums, exempt in ((FILM + "/SHA256SUMS", (README, FILM + "/SHA256SUMS", REVIEW + "/")), (REVIEW + "/SHA256SUMS", (REVIEW + "/SHA256SUMS",))):
        folder = sums.rsplit("/", 1)[0]
        try:
            listed = sums_listing(t, sums)
        except FileNotFoundError:
            out.append(f"no {sums}")
            continue
        for rel, digest in listed.items():
            try:
                ok = sha(t.read(rel)) == digest
            except FileNotFoundError:
                ok = False
            if not ok:
                out.append(f"{rel} differs from {sums}")
        present = [p for p in t.listing(folder) if not any(p == e or (e.endswith("/") and p.startswith(e)) for e in exempt)]
        unlisted = sorted(set(present) - set(listed))
        if unlisted:
            out.append(f"{sums} does not list {', '.join(unlisted)}")
        counts.append(f"{sums} {len(listed)} files")
    if report is not None:
        report.append(", ".join(counts) + "; every file listed")
    return out


# ---- living documents -------------------------------------------------------------------------------------------------------
def edit_living(t):
    found = re.search(r"^LIVING = \((.*?)\)$", t.text(EDIT), re.M)
    return re.findall(r'"([^"]+)"', found[1]) if found else []


def check_living(t, report=None, provenance=False):
    out = []
    marker, rec = t.json(LIVING), t.json(RECEIPT)
    source = t.text(EDIT)
    living = edit_living(t)
    figures = {f["id"]: f for f in t.json(FIGURES)["figures"]}
    documents = {d["path"]: d for d in marker["documents"]}
    if not living or sorted(documents) != sorted(living):
        out.append(f"{LIVING} lists {sorted(documents)}, the edit's LIVING is {sorted(living)}")
    cited = {}
    for f in rec["figure_table"]:
        for src, digest in f["sources"].items():
            if src in living:
                cited.setdefault(src, {})[f["id"]] = digest
    states, phrases = [], 0
    for path, doc in documents.items():
        listed = {x["id"]: x for x in doc["figures"]}
        if doc.get("binding") != "content" or set(listed) != set(cited.get(path, {})):
            out.append(f"{LIVING}: {path} lists {sorted(listed)}, the film receipt's figures citing it are {sorted(cited.get(path, {}))}")
        for fid, digest in cited.get(path, {}).items():
            if not (digest == doc["build_sha256"] == figures.get(fid, {}).get("source_sha256", {}).get(path)):
                out.append(f"{fid}: the film receipt records {digest[:12]} for {path}, {LIVING} {doc['build_sha256'][:12]}")
        try:
            body = t.text(path)
        except FileNotFoundError:
            out.append(f"{path} is missing")
            continue
        for fid, x in listed.items():
            phrases += len(x["phrases"])
            for p in x["phrases"]:
                if p not in source:
                    out.append(f"{fid}: {p!r} is not a phrase of {EDIT}")
            if x.get("same_line"):
                if not any(all(p in s for p in x["phrases"]) for s in body.split("\n")):
                    out.append(f"{fid}: no line of {path} holds {x['phrases']}")
            else:
                missing = [p for p in x["phrases"] if p not in body]
                if missing:
                    out.append(f"{fid}: {path} no longer holds {missing}")
        now = sha(t.read(path))
        states.append(f"{path} {'unchanged since the build' if now == doc['build_sha256'] else 'changed since the build'}")
        if provenance:
            why = skip_provenance(t, doc["build_commit"])
            if why == "not in this clone":
                states[-1] += f" (commit {doc['build_commit'][:7]} not in this clone)"
            elif why:
                states[-1] += f" (provenance not checked: {why})"
            else:
                shown, failed = git(t, "show", f"{doc['build_commit']}:{path}")
                if failed or sha(shown) != doc["build_sha256"]:
                    out.append(f"{path} at {doc['build_commit'][:7]} is not {doc['build_sha256'][:12]}" + (f" ({failed})" if failed else ""))
    if report is not None:
        report.append(f"{len(documents)} documents bound by text, {sum(len(c) for c in cited.values())} figures, {phrases} phrases present; "
                      + "; ".join(states))
    return out


# ---- known limits -----------------------------------------------------------------------------------------------------------
# What results/lwfc/film/README.md ("Known limits kept in the film") states; each value is re-derived below.
LIMITS = {
    "runs": dict(cuts={"S1": [RUN_A], "S2": [RUN_A], "S3": [RUN_A], "S4": [RUN_A], "S5": [RUN_A], "S6": [RUN_A], "S7": [RUN_A], "S8": [],
                       "S9": [RUN_K], "S10": [RUN_K], "S11": [RUN_K], "S12": [RUN_K], "S13": [RUN_K], "S14": [], "S15": [RUN_A], "S16": [],
                       "S17": [RUN_A]},
                 tags={"S1": [RUN_A], "S2": [RUN_A], "S3": [RUN_A], "S5": [RUN_A], "S9": [RUN_K], "S13": [RUN_K, RUN_F], "S17": [RUN_A]},
                 forged_card=["S13"], shifts={RUN_A: "shift-a", RUN_K: "shift-f", RUN_F: "shift-f"},
                 orders={"shift-a": 12, "shift-f": 4}, estop_lines={"shift-a": 1, "shift-f": 0}, title_one_shift=True,
                 bridge=[True, True, True]),
    "fixed_priority": [True] * 6,
    "registered_senders": [True] * 5,
    "s4_tag": dict(names_host_or_plant=False, factor="slowed 2.5x", map_clip=True, step_ns=16000000),
    "s12_tag": dict(factor="slowed 8x", factor_in_tag=False, step_ns=5000000, clips=["cv2", "map", "term"]),
    "s8_label": dict(drawn=True, sync_only_with_w=True, writes=13006, syncs=41),
    "s11_chip": dict(chip=[900, 300, 990], procs_at=[900, 9], procs_size=[950, 348], overlap_y=[300, 357]),
    "captions": dict(cues=34, mid_sentence=[13, 21, 25, 29]),
    "chapters": dict(markers=17, titles=10, repeated={"Emergency stop": ["S5", "S6"], "Kill the traffic manager": ["S9", "S10", "S11", "S12"],
                                                     "Orders and leases": ["S3", "S4"], "Security and startup": ["S13", "S14"],
                                                     "Why QNX": ["S7", "S8"]}),
}
RUN_NAME = re.compile(r"shift-[af](?:-[a-z]+)*-\d{8}t\d{6}z")


def parse_srt(body):
    out = []
    for block in body.strip().replace("\r\n", "\n").split("\n\n"):
        rows = block.split("\n")
        out.append((int(rows[0]), " ".join(rows[2:])))
    return out


def observe_limits(t):
    rec, plan = t.json(RECEIPT), t.json(TAKES)
    cuts = {c["id"]: c for c in rec["cuts"]}
    page_run = {k: v["run"].rsplit("/", 1)[-1] for k, v in plan["pages"].items()}
    take_page = {x["id"]: x["page"] for x in plan["takes"]}
    takes = {x["id"]: x for x in plan["takes"]}
    has = lambda rel, s: s in t.text(rel)
    line = lambda rel, n: t.lines(rel)[n - 1]
    shift_lines = {s: [o["line"] for o in t.json(f"results/lwfc/{s}.json")["operator"]] for s in ("shift-a", "shift-f")}
    narration = {cid: c["narration"] for cid, c in cuts.items()}
    elements = {cid: [e["text"] for e in c["elements"]] for cid, c in cuts.items()}
    got = {}
    got["runs"] = dict(
        cuts={cid: sorted({page_run[take_page[x["take"]]] for x in c["takes"]}) for cid, c in cuts.items()},
        tags={cid: RUN_NAME.findall(c["tag"]) for cid, c in cuts.items() if RUN_NAME.search(c["tag"])},
        forged_card=[cid for cid, texts in elements.items() if any(RUN_F in s for s in texts)],
        shifts={r: t.json(f"results/lwfc/{r}/run.json")["shift"]["id"] for r in (RUN_A, RUN_K, RUN_F)},
        orders={s: sum(1 for x in v if x.startswith("ORDER ")) for s, v in shift_lines.items()},
        estop_lines={s: v.count("ESTOP") for s, v in shift_lines.items()},
        title_one_shift="one shift" in rec["title"],
        bridge=[narration["S5"].startswith("Mid-shift, ESTOP"), narration["S9"].startswith("Now, kill the traffic manager"),
                "All four orders finished" in narration["S12"]])
    statusd = t.text("runtime/lwfc/lwfc_statusd.cpp")
    got["fixed_priority"] = [
        "each at a fixed priority" in narration["S7"],
        "dispatch_create()" in statusd and "_NTO_CHF_FIXED_PRIORITY" not in statusd,
        has("runtime/lwfc/README.md", "Its channel has no fixed priority, so each request runs at the client's priority."),
        has("runtime/lwfc/lwfc_super.cpp", "ChannelCreate(_NTO_CHF_PRIVATE | _NTO_CHF_FIXED_PRIORITY)"),
        has("include/lwfc/qnx/qnx.hpp", "constexpr unsigned kServerFlags = _NTO_CHF_FIXED_PRIORITY | _NTO_CHF_DISCONNECT;"),
        "SPAWN lwfc_statusd" in line(f"results/lwfc/{RUN_A}/controller/super.ndjson", 14)
        and "policy=RR,priority=10" in line(f"results/lwfc/{RUN_A}/controller/super.ndjson", 14)]
    got["registered_senders"] = [
        "answers only registered senders" in narration["S13"],
        "(k == kControl ? 0200 : 0444)" in line("runtime/lwfc/lwfc_statusd.cpp", 227),
        "the sender's pid is the one the roster registered for that role" in line("runtime/lwfc/README.md", 248),
        "cat /dev/lwfc/*" in cuts["S6"]["tag"],
        any("the host runner writes each into /dev/lwfc/control from a guest shell" in s for s in elements["S3"])]
    seg4 = next(s for s in takes["T04-leases"]["segments"] if s["name"] == "slowed")
    got["s4_tag"] = dict(names_host_or_plant=bool(re.search(r"(?i)host|plant", cuts["S4"]["tag"])), factor=cuts["S4"]["factor"],
                         map_clip=any(x["take"] == "T04-leases" and x["clip"] == "map" for x in cuts["S4"]["takes"]), step_ns=seg4["step_ns"])
    seg11 = next(s for s in takes["T11-kill-d"]["segments"] if s["name"] == "slowed")
    got["s12_tag"] = dict(factor=cuts["S12"]["factor"], factor_in_tag="8x" in cuts["S12"]["tag"], step_ns=seg11["step_ns"],
                          clips=sorted(x["clip"] for x in cuts["S12"]["takes"]))
    journal = line(f"results/lwfc/{RUN_A}/controller/snapshot-t132500.txt", 31).split()
    got["s8_label"] = dict(drawn="journal: fdatasync before the reply" in elements["S8"],
                           sync_only_with_w="if (w && sync_) {" in line("runtime/lwfc/lwfc_traffic.cpp", 124)
                           and "fdatasync(fd_)" in line("runtime/lwfc/lwfc_traffic.cpp", 126),
                           writes=int(journal[4]) if journal[0] == "journal" else None, syncs=int(journal[5]) if journal[0] == "journal" else None)
    chip = re.search(r'layer\("clock", \(2\.0, 9\), \[chip\((\d+), (\d+), (\d+), "GUEST CLOCK_MONOTONIC"', t.text(EDIT))
    procs = next(x for x in cuts["S11"]["takes"] if x["clip"] == "procs")
    procs_size = t.json(f"{FILM}/screen/T10-kill-c.json")["outputs"]["procs"]["size"]
    chip_xyw = [int(v) for v in chip.groups()] if chip else None
    got["s11_chip"] = dict(chip=chip_xyw, procs_at=procs["at"], procs_size=procs_size,
                           overlap_y=[chip_xyw[1], procs["at"][1] + procs_size[1]] if chip_xyw and chip_xyw[1] < procs["at"][1] + procs_size[1]
                           and chip_xyw[0] < procs["at"][0] + procs_size[0] and procs["at"][0] < chip_xyw[0] + chip_xyw[2] else None)
    cues = parse_srt(t.text(SRT))
    got["captions"] = dict(cues=len(cues), mid_sentence=[n for n, s in cues if not s.rstrip().endswith((".", "?", "!"))])
    titles = {}
    for c in rec["cuts"]:
        titles.setdefault(c["chapter"], []).append(c["id"])
    got["chapters"] = dict(markers=len(rec["cuts"]), titles=len(titles), repeated={k: v for k, v in sorted(titles.items()) if len(v) > 1})
    return got


def check_limits(t, report=None):
    got = observe_limits(t)
    out = [f"known limit {name}: the film's record now gives {got.get(name)!r}, {README} states {want!r}"
           for name, want in LIMITS.items() if got.get(name) != want]
    if report is not None:
        report.append(f"{len(LIMITS)} known limits re-derived from the film's record and the files it cites")
    return out


CHECKS = (("pages", check_pages), ("sums", check_sums), ("living", check_living), ("limits", check_limits))


def describe(error):
    return f"{error.args[0]} is missing" if isinstance(error, Missing) else f"{type(error).__name__}: {error}"


def run_check(check, tree, report=None, **options):
    """The problems one check finds; a file it needs that is missing or unreadable is one problem, not a traceback."""
    try:
        return check(tree, report, **options)
    except (OSError, ValueError, KeyError, IndexError, TypeError, AttributeError, StopIteration) as error:
        return [describe(error)]


# ---- negative checks --------------------------------------------------------------------------------------------------------
def negatives(t):
    """(what, overrides, check) triples: each tampered copy must make its check fail."""
    plan = t.json(TAKES)
    gz_path = plan["pages"]["traffic-kill"]["gz"]
    html = gzip.decompress(t.read(gz_path))
    lwfc_readme = t.read("results/lwfc/README.md")
    marker = t.json(LIVING)
    marker["documents"][0]["build_sha256"] = "0" * 64
    srt = t.read(SRT)
    return [
        ("a forged film-source page", {gz_path: gzip.compress(b"<!doctype html><title>x</title>", mtime=0)}, check_pages),
        ("the film-source page recompressed", {gz_path: gzip.compress(html, compresslevel=1, mtime=0)}, check_pages),
        ("a changed reference frame", {FILM + "/reference/S01.png": t.read(FILM + "/reference/S01.png") + b"\0"}, check_sums),
        ("an unlisted file in the film folder", {FILM + "/screen/T99-extra.png": b"x"}, check_sums),
        ("an unlisted file in after-review/", {REVIEW + "/extra.txt": b"x"}, check_sums),
        ("a living document without its phrase",
         {"results/lwfc/README.md": lwfc_readme.replace(b"QNX grants every motion and handling permission", b"QNX grants motion")}, check_living),
        ("a living-document marker with another build digest", {LIVING: json.dumps(marker).encode()}, check_living),
        ("a caption cue that no longer ends mid-sentence",
         {SRT: srt.replace(b"timer reports no overruns; the", b"timer reports no overruns.")}, check_limits),
        ("a missing review record", {PAGES_REVIEW: None}, check_pages),
    ]


def run(tree, negative=False, provenance=True):
    """The report lines of every check (and, with negative, of each tampered copy) and whether anything failed."""
    lines, failed = [], False
    for name, check in CHECKS:
        report = []
        problems = run_check(check, tree, report, **({"provenance": provenance} if check is check_living else {}))
        lines.append(("PASS " if not problems else "FAIL ") + name + ": " + ("; ".join(report) if not problems else f"{len(problems)} problem(s)"))
        lines += ["  " + p for p in problems]
        failed |= bool(problems)
    if negative:
        try:
            cases = negatives(tree)
        except (OSError, ValueError, KeyError, IndexError, TypeError) as error:
            return lines + [f"FAIL negative: the tampered copies cannot be made: {describe(error)}"], True
        for what, overrides, check in cases:
            problems = run_check(check, Tree(tree.root, {**tree.overrides, **overrides}, tree.git))
            lines.append(("REJECTED " if problems else "NOT REJECTED ") + what + (": " + problems[0] if problems else ""))
            failed |= not problems
    return lines, failed


def main():
    cli = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    cli.add_argument("--check", action="store_true", help="check the film's record in this checkout")
    cli.add_argument("--negative", action="store_true", help="also require tampered in-memory copies to fail")
    args = cli.parse_args()
    if not args.check:
        cli.error("use --check")
    sys.stdout.reconfigure(errors="backslashreplace")      # a quoted line may hold characters the console cannot show
    lines, failed = run(Tree(), args.negative)
    print("\n".join(lines))
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
