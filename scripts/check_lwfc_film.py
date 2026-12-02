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
  limits  the known limits that results/lwfc/film/README.md lists for the film, and its paragraph on the cut tags,
          re-derived from the film's record and the files it cites: runs per cut, the narrated generalisations, the S4 and
          S12 tags, the S8 label, the S11 chip, captions and chapters; what the tags name (the vocabulary, RECORDED, the
          run, the batch) and the batch-1 FAIL as the cards show and the narration says it. An item runs from its "N. "
          line to the next item, continuation lines included, and the items must be numbered 1, 2, ... in order, each
          number once. Each item and the tag paragraph must state the text derived here (counts, cut ids, quotations, tags,
          the chip's opacity and frame, and the cited lines, found in their files by content), and a number (digits, or a
          cardinal, plural, ordinal, fraction or multiplicative number word) or a quotation in them that no derived text
          covers fails.
  records the after-review records source-pages.json and check-traffic-kill-reverify.txt: the lines and stack positions
          they cite in operator_ui/check_factory_control.mjs (found by content), the committed check's digest and the
          deduplicated copy's (re-derived from the kept diff), the page's size and digests, and for each re-verification
          its exit status, rows, plant times and the raw-file lists of the assertion (re-derived from the run's files).

With git, a repository and the build commit in this clone, living also compares each living document at the build commit
with the build digest, and limits reads that commit's subject. Without git, without a repository (an extracted kit) or
without the commit (a shallow clone) those two steps are skipped and the report says why. A file that a check needs and
that is missing or unreadable (not a whole gzip, not UTF-8, not JSON, or a value the check cannot use), and any other
error a check meets, is a FAIL line of that check, not a traceback; each check's lines are printed as soon as it finishes.

  python -m scripts.check_lwfc_film --check [--negative]
      --negative also tampers with in-memory copies (a forged or recompressed film-source page, a changed reference frame,
      unlisted files, a living document without its phrase, a wrong build digest, a caption that no longer breaks
      mid-sentence, known limits with a misstated count, cited line or tag, with a number the check does not derive (also
      in a continuation line, or as a number word), with an item repeated under its number or with a quotation the check
      does not derive, a tag paragraph naming another cut or misstating a batch-1 figure, a cited source whose lines moved,
      a missing review record, an unreadable plant log, a moved check_factory_control.mjs, another exit status, a record
      citing another line) and requires the check that covers each to fail. Nothing on disk is changed.
"""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import traceback
import zlib

from scripts import lwfc_evidence as evidence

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
TRANSCRIPT = REVIEW + "/check-traffic-kill-reverify.txt"
README = FILM + "/README.md"
EDIT = "scripts/capture_lwfc_edit.py"
CFC = "operator_ui/check_factory_control.mjs"
DEDUP_DIFF = FILM + "/source/check-traffic-kill-dedup/check_factory_control.dedup.diff"
RUNTIME_README = "runtime/lwfc/README.md"
STATUSD = "runtime/lwfc/lwfc_statusd.cpp"
TRAFFIC = "runtime/lwfc/lwfc_traffic.cpp"
RUN_A = "shift-a-20261201t124203z"
RUN_K = "shift-f-traffic-kill-20261201t130124z"
RUN_F = "shift-f-forged-20261201t131342z"
PLANT_A = f"results/lwfc/{RUN_A}/plant.ndjson.gz"


def sha(data):
    return hashlib.sha256(data).hexdigest()


class Missing(FileNotFoundError):
    """A file of the record that is not there; its argument is the path relative to the checkout."""


class Unreadable(ValueError):
    """A file of the record that is there but cannot be read as a check needs it; its arguments are the path relative to
    the checkout and why (not a whole gzip, not UTF-8, not JSON, or a value the check cannot use)."""


class Tree:
    """The checkout as files. overrides replace a file's bytes (or remove it, with None) in memory only; git is the git
    executable that the provenance steps run."""

    def __init__(self, root=ROOT, overrides=None, git="git"):
        self.root = Path(root)
        self.overrides = dict(overrides or {})
        self.git = git
        self.index = evidence.evidence_index(self.root)

    def matches_captured(self, path, data, expected):
        row = self.index["files"].get(path)
        if row is None:
            return sha(data) == expected
        # Check both independent commitments. The public bytes have their own digest.
        return sha(data) == row["public_sha256"] and expected == row["original_sha256"]

    def read(self, rel):
        if rel in self.overrides:
            if self.overrides[rel] is None:
                raise Missing(rel)
            return self.overrides[rel]
        try:
            return (self.root / rel).read_bytes()
        except FileNotFoundError:
            raise Missing(rel) from None
        except OSError as error:
            raise Unreadable(rel, error.strerror or type(error).__name__) from None

    def exists(self, rel):
        if rel in self.overrides:
            return self.overrides[rel] is not None
        return (self.root / rel).exists()

    def json(self, rel):
        data = self.read(rel)
        try:
            return json.loads(data)
        except ValueError as error:          # not UTF-8, or not JSON
            raise Unreadable(rel, f"not JSON: {error}") from None

    def text(self, rel):
        data = self.read(rel)
        try:
            return data.decode("utf-8")
        except UnicodeDecodeError as error:
            raise Unreadable(rel, f"not UTF-8: {error}") from None

    def gunzip(self, rel, text=False):
        """The decompressed bytes of a gzip file of the record (with text, decoded as UTF-8)."""
        data = self.read(rel)
        try:
            data = gzip.decompress(data)
        except (OSError, EOFError, zlib.error) as error:
            raise Unreadable(rel, f"not a whole gzip: {error}") from None
        try:
            return data.decode("utf-8") if text else data
        except UnicodeDecodeError as error:
            raise Unreadable(rel, f"not UTF-8 inside the gzip: {error}") from None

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


def line_of(t, rel, needle):
    """The number of the one line of rel that holds needle; None when no line or more than one line holds it."""
    hits = [n for n, s in enumerate(t.lines(rel), 1) if needle in s]
    return hits[0] if len(hits) == 1 else None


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
        if not t.matches_captured(take["receipt"], body, take["receipt_sha256"]):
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
            except (OSError, EOFError, zlib.error) as error:
                out.append(f"{path} does not decompress: {error}")
                continue
            if not (sha(html) == p["page_sha256"] == page["sha256"] and len(html) == p["page_bytes"] == page["bytes"]):
                out.append(f"the page in {path} differs from {PAGES} or from {tid}'s receipt")
        elif path.endswith(".html"):
            if path == evidence.PAGE:
                data = evidence.filmed_page(data, t.index)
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
                ok = t.matches_captured(rel, t.read(rel), digest)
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
        report.append(", ".join(counts) + "; every file listed; public takes verified against their separate release index")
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
CARDINALS = ("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen "
             "eighteen nineteen twenty thirty forty fifty sixty seventy eighty ninety hundred thousand million billion").split()
# Number words a known limit may hold only inside a derived text: cardinals, their plurals, ordinals, fractions and
# multiplicatives.
NUMBER_WORDS = CARDINALS + (
    "zeros zeroes tens dozen dozens hundreds thousands millions billions "
    "first second third fourth fifth sixth seventh eighth ninth tenth eleventh twelfth thirteenth fourteenth fifteenth "
    "sixteenth seventeenth eighteenth nineteenth twentieth thirtieth fortieth fiftieth sixtieth seventieth eightieth "
    "ninetieth hundredth thousandth millionth half halves quarter quarters thirds once twice thrice single double triple "
    "quadruple twofold threefold pair pairs couple both dual").split()
# A number in a known limit: digits (with thousands separators and decimals), a fraction or super- or subscript digit, or a
# number word.
NUMBER = re.compile(r"\d+(?:[.,]\d+)*|[²³¹¼-¾⁰-⁹₀-₉⅐-⅞]|\b(?:"
                    + "|".join(NUMBER_WORDS) + r")\b", re.I)
# A quotation in a known limit: straight or curly double quotes, or single quotes that open after a space or a bracket and
# close before one (an apostrophe, as in "S4's" or "fdatasync'd", sits between letters and opens or closes nothing).
QUOTATION = re.compile(r'"[^"]*"|“[^”]*”|(?<![\w\'])\'(?=\S)[^\'\n]*?(?<=\S)\'(?![\w\'])|‘[^’]*’')
PRONOUNS = ("where one is drawn", "subtracted from one another")       # "one" as a pronoun, not a number
ORDINALS = {1: "first", 2: "second", 3: "third"}
TAG_PARAGRAPH = "Each cut carries one tag"          # how the README's paragraph on the cut tags starts


def word(n):
    return CARDINALS[n] if isinstance(n, int) and 0 <= n <= 12 else str(n)


def cut_list(ids, last=" and "):
    """Cut ids as the README writes them: three or more consecutive cuts as S9–S13, the rest one by one."""
    nums = sorted(int(c[1:]) for c in ids)
    groups = []
    for n in nums:
        if groups and n == groups[-1][-1] + 1:
            groups[-1].append(n)
        else:
            groups.append([n])
    parts = []
    for g in groups:
        parts += [f"S{g[0]}–S{g[-1]}"] if len(g) >= 3 else [f"S{n}" for n in g]
    return "" if not parts else parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + last + parts[-1]


def number_list(values):
    values = [str(v) for v in values]
    return "" if not values else values[0] if len(values) == 1 else ", ".join(values[:-1]) + " and " + values[-1]


def link(rel, label=None):
    """A link to a repository file as results/lwfc/film/README.md writes it."""
    return f"[`{label or rel}`](../../../{rel})"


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
    statusd = t.text(STATUSD)
    got["fixed_priority"] = [
        "each at a fixed priority" in narration["S7"],
        "dispatch_create()" in statusd and "_NTO_CHF_FIXED_PRIORITY" not in statusd,
        has(RUNTIME_README, "Its channel has no fixed priority, so each request runs at the client's priority."),
        has("runtime/lwfc/lwfc_super.cpp", "ChannelCreate(_NTO_CHF_PRIVATE | _NTO_CHF_FIXED_PRIORITY)"),
        has("include/lwfc/qnx/qnx.hpp", "constexpr unsigned kServerFlags = _NTO_CHF_FIXED_PRIORITY | _NTO_CHF_DISCONNECT;"),
        "SPAWN lwfc_statusd" in line(f"results/lwfc/{RUN_A}/controller/super.ndjson", 14)
        and "policy=RR,priority=10" in line(f"results/lwfc/{RUN_A}/controller/super.ndjson", 14)]
    got["registered_senders"] = [
        "answers only registered senders" in narration["S13"],
        "(k == kControl ? 0200 : 0444)" in line(STATUSD, 227),
        "the sender's pid is the one the roster registered for that role" in line(RUNTIME_README, 248),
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
                           sync_only_with_w="if (w && sync_) {" in line(TRAFFIC, 124)
                           and "fdatasync(fd_)" in line(TRAFFIC, 126),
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


def limit_claims(t):
    """What each known limit must say, derived from the film's record and the files it cites.

    Returns (claims, notes): claims are (item, text, holds, why) with the exact text the README item must contain and
    whether the facts behind it hold; notes say which provenance step was skipped and why."""
    rec, plan, edit = t.json(RECEIPT), t.json(TAKES), t.text(EDIT)
    figs = {f["id"]: f for f in t.json(FIGURES)["figures"]}
    order = [c["id"] for c in rec["cuts"]]
    cuts = {c["id"]: c for c in rec["cuts"]}
    narration = {cid: c["narration"] for cid, c in cuts.items()}
    elements = {cid: [e["text"] for e in c["elements"]] for cid, c in cuts.items()}
    takes = {x["id"]: x for x in plan["takes"]}
    run_of_page = {k: v["run"].rsplit("/", 1)[-1] for k, v in plan["pages"].items()}
    rate = rec.get("frame_rate")
    if isinstance(rate, bool) or not isinstance(rate, (int, float)) or not rate > 0:
        raise Unreadable(RECEIPT, f"frame_rate {rate!r} is not a positive number")
    frame_ms = 1000 / rate
    width = int(re.match(r"(\d+)x\d+ ", rec["format"])[1])
    claims, notes = [], []

    def claim(item, text, holds=True, why=None):
        claims.append((item, text, bool(holds), why or f"the film's record and the files it cites no longer give {text!r}"))

    def said(quote):
        ids = [cid for cid in order if quote in narration[cid]]
        return ids[0] if len(ids) == 1 else None

    def slowed(tid):
        seg = next(s for s in takes[tid]["segments"] if s["name"] == "slowed")
        return seg["step_ns"] / 1e6

    # 1. Three runs, narrated as one shift.
    shown = {}
    for cid in order:
        for x in cuts[cid]["takes"]:
            shown.setdefault(run_of_page[takes[x["take"]]["page"]], [])
            if cid not in shown[run_of_page[takes[x["take"]]["page"]]]:
                shown[run_of_page[takes[x["take"]]["page"]]].append(cid)
    cards = {}
    for cid in order:
        for name in RUN_NAME.findall(" ".join(elements[cid])):
            if name not in shown:
                cards.setdefault(name, []).append(cid)
    runs = list(shown) + [r for r in cards if r not in shown]
    shift_of = {r: t.json(f"results/lwfc/{r}/run.json")["shift"]["id"] for r in runs}
    lines = {s: [o["line"] for o in t.json(f"results/lwfc/{s}.json")["operator"]] for s in set(shift_of.values())}
    orders = {s: sum(1 for x in v if x.startswith("ORDER ")) for s, v in lines.items()}
    estops = {s: v.count("ESTOP") for s, v in lines.items()}
    batch = {}
    for f in figs.values():
        if f["locator"].startswith("registered batch of the run"):
            batch.update({s.split("/")[-2]: f["expect"] for s in f["sources"] if s.endswith("/run.json")})
    batches = {batch.get(r) for r in runs}
    one_batch = batches.pop() if len(batches) == 1 else None
    title = rec["title"].split(": ", 1)[-1]
    q5, q9 = "Mid-shift, ESTOP goes into the control file", "Now, kill the traffic manager outright"
    sa, sk, sf = shift_of.get(RUN_A), shift_of.get(RUN_K), shift_of.get(RUN_F)
    q12 = f"All {word(orders.get(sk))} orders finished"
    bridged = said(q5) in shown.get(RUN_A, []) and said(q9) == shown.get(RUN_K, [None])[0] and said(q12) in shown.get(RUN_K, [])
    claim(1, f"**{word(len(runs)).capitalize()} runs, narrated as one shift.**", bridged and "one shift" in title)
    claim(1, f"The film joins {word(len(runs))} registered batch-{one_batch} runs of {word(len(set(shift_of.values())))} shifts.",
          one_batch is not None and set(runs) == {RUN_A, RUN_K, RUN_F})
    claim(1, f"{cut_list(shown.get(RUN_A, []))} show `{RUN_A}` ({sa}: {orders.get(sa)} orders and an ESTOP line)", estops.get(sa) == 1)
    claim(1, f"{cut_list(shown.get(RUN_K, []))} show `{RUN_K}` ({sk}: {orders.get(sk)} orders and no ESTOP)", estops.get(sk) == 0)
    claim(1, f"the {cut_list(cards.get(RUN_F, []))} card shows `{RUN_F}` ({sf})", RUN_F in cards)
    tagged = [cid for cid in shown.get(RUN_K, []) if RUN_K in cuts[cid]["tag"]]
    claim(1, f"Of {cut_list(shown.get(RUN_K, []))}, only the band tags of {cut_list(tagged)} name the run.", tagged)
    claim(1, "The narration bridges the runs as one shift:", bridged)
    claim(1, f'"{q5}" ({said(q5)})', said(q5) in shown.get(RUN_A, []))
    claim(1, f'"{q9}" ({said(q9)})', said(q9) == shown.get(RUN_K, [None])[0])
    super_a = t.lines(f"results/lwfc/{RUN_A}/controller/super.ndjson")
    ordered = {}
    for tid, x in takes.items():
        rows = [r for r in x.get("expect", []) if r["k"] == "S"]
        found = [re.search(r"line=ORDER_(O\d+)_", super_a[r["line"] - 1]) for r in rows] if run_of_page[x["page"]] == RUN_A else []
        if rows and found and all(found):
            seen = t.json(f"{FILM}/screen/{tid}.json")["expected_rows"]
            if all(r.get("current_or_past_and_shown_from_frame") is not None for r in seen):
                ordered[x["cut"]] = [m[1] for m in found]
    (o_cut, o_ids), = ordered.items() if len(ordered) == 1 else ((None, ["?"]),)
    first_orders = [s.split()[1] for s in lines.get(sa, []) if s.startswith("ORDER ")][:len(o_ids)]
    claim(1, f'"{q12}" ({said(q12)}, the {word(orders.get(sk))} orders of {sk}, after {o_cut} showed {sa}\'s orders {o_ids[0]}–{o_ids[-1]})',
          said(q12) in shown.get(RUN_K, []) and o_ids == first_orders)
    claim(1, f'The receipt\'s title ("{title}")', "one shift" in title)
    commits = {d["build_commit"] for d in t.json(LIVING)["documents"]}
    commit = commits.pop() if len(commits) == 1 else ""
    why = skip_provenance(t, commit) if commit else "no single build commit"
    subject = b"one registered shift"         # what the subject must say; read from git where this clone has the commit
    if why:
        notes.append(f"the subject of commit {commit[:7]} not checked: {why}")
    else:
        subject = git(t, "log", "-1", "--format=%s", commit)[0] or b""
    docstring = edit.split('"""', 2)[1]
    claim(1, f"the edit's docstring and the subject of commit `{commit[:7]}` also say one shift",
          commit and "one registered factory shift" in docstring and b"one registered shift" in subject)
    position = runs.index(RUN_K) + 1 if RUN_K in runs else None
    claim(1, f'say at {said(q9)}: "In a {ORDINALS.get(position)} registered run, of the {word(orders.get(sk))}-order {sk}, '
             f'{q9.split(", ", 1)[1]}."', said(q9) == shown.get(RUN_K, [None])[0])

    # 2. "Ours are seven more, each at a fixed priority" (S7).
    q7 = f"Ours are {word(figs['seven_processes']['expect'])} more, each at a fixed priority"
    claim(2, f'**"{q7}" ({said(q7)}).**', said(q7))
    n_super = line_of(t, "runtime/lwfc/lwfc_super.cpp", "ChannelCreate(_NTO_CHF_PRIVATE | _NTO_CHF_FIXED_PRIORITY)")
    n_flags = line_of(t, "include/lwfc/qnx/qnx.hpp", "constexpr unsigned kServerFlags = _NTO_CHF_FIXED_PRIORITY")
    claim(2, f"({link('runtime/lwfc/lwfc_super.cpp', 'lwfc_super.cpp')} line {n_super}; `kServerFlags` in "
             f"{link('include/lwfc/qnx/qnx.hpp', 'qnx.hpp')} line {n_flags})", n_super and n_flags)
    gw = t.text("runtime/lwfc/lwfc_gw.cpp")
    claim(2, "and `lwfc_gw` has no channel", not any(s in gw for s in ("ChannelCreate", "dispatch_create", "name_attach")))
    spawns = [s for s in super_a if "SPAWN lwfc_statusd " in s]
    rr = re.search(r"policy=RR,priority=(\d+)", spawns[0]) if len(spawns) == 1 else None
    priority = rr[1] if rr else None
    claim(2, f"`lwfc_statusd` starts at SCHED_RR {priority}", rr)
    a = line_of(t, STATUSD, "its channel has no fixed")
    b = line_of(t, STATUSD, "priority, so every request is served at the priority of the client that sent it")
    n_rm = line_of(t, RUNTIME_README, "Its channel has no fixed priority, so each request runs at the client's priority.")
    claim(2, f"({link(STATUSD, 'lwfc_statusd.cpp')} lines {a}–{b}; {link(RUNTIME_README)} line {n_rm})",
          a and b == a + 1 and n_rm and "| `lwfc_statusd` |" in t.lines(RUNTIME_README)[n_rm - 1]
          and "dispatch_create()" in t.text(STATUSD) and "_NTO_CHF_FIXED_PRIORITY" not in t.text(STATUSD))
    chip7 = [cid for cid in order if any(f"lwfc_statusd {priority}r" in s for s in elements[cid])]
    diagram = [cid for cid in order if f"lwfc_statusd · RR{priority}" in elements[cid]]
    claim(2, f"The {cut_list(chip7)} chip and the {cut_list(diagram)} diagram show the base priorities.", len(chip7) == len(diagram) == 1)
    starts = [s for s in super_a if " START lwfc_super " in s]
    spawned = [s for s in super_a if " SPAWN " in s]
    claim(2, 'A remake would say "each started at its own SCHED_RR priority".',
          len(starts) == 1 and "sched=RR" in starts[0] and spawned and all("policy=RR," in s for s in spawned))

    # 3. "answers only registered senders" (S13).
    q13 = "answers only registered senders"
    claim(3, f'**"{q13}" ({said(q13)}).**', said(q13))
    rule = "the sender's pid is the one the roster registered for that role"
    n_rule = line_of(t, RUNTIME_README, rule)
    claim(3, f"registered for its role ({link(RUNTIME_README)} line {n_rule})", n_rule)
    statusd = t.text(STATUSD)
    modes = re.search(r"\(k == kControl \? (0\d+) : (0\d+)\)", statusd)
    paths = '{"/dev/lwfc/fleet", "/dev/lwfc/cells", "/dev/lwfc/orders", "/dev/lwfc/control"}' in statusd
    claim(3, f"`/dev/lwfc/fleet`, `cells` and `orders` (mode {modes and modes[2]}) and `/dev/lwfc/control` (mode {modes and modes[1]})",
          modes and paths)
    n_modes = line_of(t, STATUSD, "iofunc_attr_init(&attrs[k], S_IFNAM | (k == kControl ?")
    claim(3, f"with no roster check ({link(STATUSD, 'lwfc_statusd.cpp')} line {n_modes})", n_modes and "roster" not in statusd)
    shell = [cid for cid in order if "cat /dev/lwfc/*" in cuts[cid]["tag"] and cuts[cid]["tag"].startswith("QNX 8.0.0 GUEST OUTPUT")]
    claim(3, f"{cut_list(shell)} reads `cat /dev/lwfc/*` from a guest shell", len(shell) == 1)
    runner = [cid for cid in order if any("the host runner writes each into /dev/lwfc/control from a guest shell" in s for s in elements[cid])]
    claim(3, f"and {cut_list(runner)} says the host runner writes the operator lines into `/dev/lwfc/control` from a guest shell", len(runner) == 1)
    located = re.fullmatch(r'line (\d+) contains "(.+)"', figs["c_registered_senders"]["locator"])
    claim(3, f"The figure `c_registered_senders` only checks that line {located and located[1]} holds the roster rule",
          located and int(located[1]) == n_rule and located[2] == rule and figs["c_registered_senders"]["sources"] == [RUNTIME_README])
    claim(3, 'A remake would say "the traffic manager and the cells answer only senders the supervisor registered".',
          n_rule and "include/lwfc/qnx/msg.hpp" in t.lines(RUNTIME_README)[n_rule - 1])

    # 4. The S4 tag does not name the host plant.
    c4, tag4, ms4 = takes["T04-leases"]["cut"], cuts[takes["T04-leases"]["cut"]]["tag"], slowed("T04-leases")
    factor4 = f"slowed {frame_ms / ms4:g}x"
    claim(4, f"**The {c4} tag does not name the host plant.**", not re.search(r"(?i)host|plant", tag4))
    claim(4, f'{c4}\'s tag reads "{tag4}"', tag4.endswith(" · " + factor4) and cuts[c4]["factor"] == factor4)
    receipt4 = t.json(f"{FILM}/screen/T04-leases.json")
    out4 = receipt4["outputs"]
    mx, mw = out4["map"]["at"][0], out4["map"]["size"][0]
    left = mx + mw / 2 < width / 2 and all(o["at"][0] >= mx + mw for k, o in out4.items() if k != "map")
    seg4 = next(s for s in receipt4["segments"] if s["name"] == "slowed")
    lo, hi = seg4["start_ns"] / 1e6, seg4["end_ns"] / 1e6     # plant time is in ms after the shift start
    movers = set()
    for k, s in enumerate(t.gunzip(PLANT_A, text=True).split("\n"), 1):
        if '"kind":"veh"' in s:
            try:
                d = json.loads(s)
            except ValueError:
                raise Unreadable(PLANT_A, f"line {k} is not JSON") from None
            if lo <= d["t"] <= hi and d["v"] > 0:
                movers.add(d["id"])
    mover = movers.pop() if len(movers) == 1 else None
    claim(4, f"The left half of the picture is the host kinematic plant's map, with {mover} driving",
          left and mover and receipt4["marks"].get(mover, {}).get("clip") == "map")
    claim(4, f"(take {'T04-leases'.split('-')[0]}: {ms4:g} ms of plant time per {frame_ms:g} ms frame)")
    vocabulary = re.search(r"^VOCABULARY = \((.*?)\)\n", edit, re.M | re.S)
    labels = re.findall(r'"([^"]+)"', vocabulary[1]) if vocabulary else []
    retag = "HOST KINEMATIC PLANT UNDER QNX DECISIONS + QNX DECISIONS, RECORDED"
    claim(4, f'A remake would tag it "{retag}", with the factor next to the plant.', all(s in labels for s in retag.split(" + ")))

    # 5. S12 does not state its slow-down.
    c5, ms5 = takes["T11-kill-d"]["cut"], slowed("T11-kill-d")
    tag5, factor5 = cuts[c5]["tag"], f"slowed {frame_ms / ms5:g}x"
    bare = not re.search(r"\d(?:\.\d+)?x\b", tag5)
    claim(5, f"**{c5} does not state its slow-down.**", bare)
    claim(5, f"{c5} replays the host plant {frame_ms / ms5:g}x slowed (take {'T11-kill-d'.split('-')[0]}: {ms5:g} ms of plant time per "
             f"{frame_ms:g} ms frame)",
          cuts[c5]["factor"] == factor5 and any(x["take"] == "T11-kill-d" and x["clip"] == "map" for x in cuts[c5]["takes"]))
    claim(5, f'but its tag, "{tag5}", gives no factor, and no clock clip is on screen',
          bare and all(x["clip"] != "clock" for x in cuts[c5]["takes"]))
    claim(5, f'A remake would add "{cuts[c5]["factor"]}" to the tag.')

    # 6. The S8 journal label.
    label = [cid for cid in order if "journal: fdatasync before the reply" in elements[cid]]
    claim(6, f"**The {cut_list(label)} journal label.**", len(label) == 1)
    claim(6, 'The diagram labels `lwfc_traffic` "journal: fdatasync before the reply".', len(label) == 1)
    a6, b6 = line_of(t, TRAFFIC, "if (w && sync_) {"), line_of(t, TRAFFIC, "int r = fdatasync(fd_);")
    n_sync = line_of(t, RUNTIME_README, "a batch with a W record is `fdatasync()`ed first (`--sync w`, the default)")
    written = bool(n_sync) and "every record is written before the reply it covers" in t.lines(RUNTIME_README)[n_sync - 1]
    claim(6, f"only a batch that holds a W record is `fdatasync()`ed first (`--sync w`; {link(TRAFFIC, 'lwfc_traffic.cpp')} "
             f"lines {a6}–{b6}; {link(RUNTIME_README)} line {n_sync})",
          a6 and b6 == a6 + 2 and written and len(starts) == 1 and ",sync=w," in starts[0])
    claim(6, "A remake would label it \"journal written before the reply; W batches fdatasync'd\".", written)
    snap = f"results/lwfc/{RUN_A}/controller/snapshot-t132500.txt"
    rows = t.lines(snap)
    head = [n for n, s in enumerate(rows, 1) if s.startswith("# journal ")]
    data = [n for n, s in enumerate(rows, 1) if s.startswith("journal ")]
    cols = rows[head[0] - 1][2:].split() if len(head) == 1 else []
    vals = rows[data[0] - 1].split() if len(data) == 1 else []
    counted = len(cols) == len(vals) > 0 and "writes" in cols and "syncs" in cols and data[0] == head[0] + 1
    writes = f"{int(vals[cols.index('writes')]):,}" if counted else "?"
    syncs = vals[cols.index("syncs")] if counted else "?"
    claim(6, f"In the {sa} run, `{snap.split('/', 3)[3]}` line {data[0] if counted else '?'} reports {writes} journal writes and {syncs} syncs.",
          counted)

    # 7. The S11 chip covers a table row.
    c7 = takes["T10-kill-c"]["cut"]
    chip = re.search(r'layer\("clock", \([\d.]+, [\d.]+\), \[chip\((\d+), (\d+), (\d+), "([^"]+)"', edit)
    fill = re.search(r"def chip\(self, op.*?rounded_rectangle\(\(x, y, x \+ w, y \+ h\), \d+, fill=\(\d+, \d+, \d+, (\d+)\)", edit, re.S)
    procs = next(x for x in cuts[c7]["takes"] if x["clip"] == "procs")
    (px, py), (pw, ph) = procs["at"], t.json(f"{FILM}/screen/T10-kill-c.json")["outputs"]["procs"]["size"]
    cx, cy, cw = (int(v) for v in chip.groups()[:3]) if chip else (0, 0, 0)
    overlap = bool(chip) and py < cy < py + ph and cx < px + pw and px < cx + cw
    claim(7, f"**The {c7} chip covers a table row.**", overlap)
    claim(7, f"The {chip and chip[4]} chip starts at y = {cy} px and overlaps the bottom of the process-table clip "
             f"(y = {py} to {py + ph} px)", overlap)
    alpha = int(fill[1]) if fill else 255
    when = cuts[c7]["reference"]["time_s"]
    frame = round(when * rec["frame_rate"])
    clock = next((layer["t"] for layer in cuts[c7]["layers"] if layer["name"] == "clock"), [0, 0])
    start, end = cuts[c7]["start_s"], cuts[c7]["end_s"]
    on_screen = (start <= when < end and start + clock[0] <= when < start + clock[1] and start + procs["t"][0] <= when < start + procs["t"][1]
                 and abs(frame / rec["frame_rate"] - when) < 1e-6)
    claim(7, f"the `lwfc_statusd` row shows through the {round(100 * alpha / 255)} % opaque chip as a ghosted line (frame {frame}, {when:.2f} s)",
          alpha < 255 and on_screen)
    claim(7, f"A remake would place the chip below the process table (below y = {py + ph} px) or make it opaque.")

    # 8. Captions break inside sentences.
    doc = re.search(r'def cue_texts\(narration\):\n    """Cues of at most (\w+) lines of about (\d+) characters', edit)
    widths = set(re.findall(r"len\(sentence\) / (\d+)", edit)) | {w for w, _ in re.findall(r"1 if len\(q\) <= (\d+) else (\d+)", edit)}
    pairs = set(re.findall(r"rows\[i:i \+ (\d+)\]", edit)) | {n for _, n in re.findall(r"1 if len\(q\) <= (\d+) else (\d+)", edit)}
    blocks = t.text(SRT).strip().replace("\r\n", "\n").split("\n\n")
    cues = parse_srt(t.text(SRT))
    mid = [n for n, s in cues if not s.rstrip().endswith((".", "?", "!"))]
    rows_most = max(len(b.split("\n")) - 2 for b in blocks)
    two = bool(doc) and widths == {doc[2]} and pairs == {"2"} and doc[1] == word(2) and rows_most <= 2
    claim(8, f"where a sentence fits {doc and doc[1]} lines of about {doc and doc[2]} characters, and between words otherwise, so cues "
             f"{number_list(mid)} of the {len(cues)} end mid-sentence", two and mid)

    # 9. Chapter titles repeat.
    chapters = {}
    for c in rec["cuts"]:
        chapters.setdefault(c["chapter"], []).append(c["id"])
    markers = re.search(r"/ (\d+) chapters$", rec["format"])
    repeated = [f'"{k}" ({cut_list(v, ", ")})' for k, v in chapters.items() if len(v) > 1]
    claim(9, f"The film has {markers and markers[1]} chapter markers, one per cut, under {len(chapters)} titles: "
             f"{', '.join(repeated[:-1])} and {repeated[-1] if repeated else ''} each mark more than one cut",
          markers and int(markers[1]) == len(rec["cuts"]) and repeated)

    # The paragraph on the cut tags ("What is on screen"): what the tags say, where they fall short, and the batch-1 FAIL.
    guest = next((s for s in labels if s.endswith(" GUEST OUTPUT")), "")
    kinds = {f"{guest[:-len(' GUEST OUTPUT')]} guest output": {guest}, "a host runner command": {"HOST RUNNER COMMAND"},
             "the host kinematic plant": {"HOST KINEMATIC PLANT UNDER QNX DECISIONS", "HOST KINEMATIC PLANT", "HOST PLANT"},
             "QNX decisions": {"HOST KINEMATIC PLANT UNDER QNX DECISIONS", "QNX DECISIONS, RECORDED"},
             "the independent checker (host)": {"INDEPENDENT CHECKER (host clock)", "INDEPENDENT CHECKER (host)", "INDEPENDENT CHECKER"},
             "controller-reported tables": {"CONTROLLER-REPORTED"}, "a diagram": {"DIAGRAM"},
             "the separate image": {"SEPARATE QNX 8.0.0 IMAGE"}, "the limits": {"LIMITS"}}
    known = set().union(*kinds.values())
    heads = {cid: re.split(r" \+ |, then ", cuts[cid]["tag"].split(" · ")[0]) for cid in order}     # as the edit splits a tag
    claim("tags", f"Each cut carries one tag that says what it shows: {', '.join(list(kinds)[:-1])}, or {list(kinds)[-1]}.",
          guest and known <= set(labels) and all(set(heads[cid]) <= known for cid in order)
          and all(any(s in cuts[cid]["tag"] for s in kind for cid in order) for kind in kinds.values()))
    tagged = [cid for cid in order if guest in heads[cid]]
    recorded = [cid for cid in tagged if "RECORDED" in cuts[cid]["tag"].split(" · ")]
    named = [cid for cid in tagged if RUN_NAME.search(cuts[cid]["tag"])]
    batched = [cid for cid in tagged if re.search(r"\(batch \d+\)", cuts[cid]["tag"])]
    claim("tags", f"of the {word(len(tagged))} cuts tagged as guest output, {word(len(recorded))} say RECORDED, {cut_list(named)} "
                  f"name a run and only {cut_list(batched)}'s gives its batch", len(batched) == 1 and len(recorded) > 1 and len(named) > 1)
    i4 = [item for item, said, _, _ in claims if said == f"**The {c4} tag does not name the host plant.**"]
    i5 = [item for item, said, _, _ in claims if said == f"**{c5} does not state its slow-down.**"]
    claim("tags", f"{c4}'s tag does not name the host plant, and {c5}'s does not give its slow-motion factor "
                  f"([known limits](#known-limits-kept-in-the-film), items {number_list(i4 + i5)})",
          len(i4) == len(i5) == 1 and not re.search(r"(?i)host|plant", tag4) and bare)
    fail = figs["gwkill_b1_fail"]["expect"]           # verdict, measured ms, limit ms, replies after the kill before READY
    verdict = figs["gwkill_b1_verdict"]["expect"]     # verdict, batch
    check_cut = [cid for cid in order if cuts[cid]["chapter"] == "Independent check"]
    limits_cut = [cid for cid in order if cuts[cid]["chapter"] == "Limits"]
    card = " ".join(elements[check_cut[0]]) if len(check_cut) == 1 else ""
    spoken = narration[check_cut[0]] if len(check_cut) == 1 else ""
    tick = re.search(r"a tie on the runner's ([\d.]+) ms host-clock tick", card)
    sizes = {k: re.findall(rf"sized\({k}, (\d+)\)", edit) for k in ("b1", "b2")}     # the totals card's batch rows
    claim("tags", f"The batch-{verdict[1]} gw-kill FAIL ({fail[1]:g} ms against a {fail[2]:g} ms limit, {fail[3]} replies before "
                  f"READY, a tie on the runner's {tick and tick[1]} ms host-clock tick) is spoken in the independent-check cut and "
                  "shown there and on the limits card, in the same type size as the passes.",
          fail[0] == verdict[0] == "FAIL" and tick and tick[1] in figs["tick_15625"]["tokens"]
          and f"gw-kill FAIL: {fail[1]:g} ms counted against a {fail[2]:g} ms limit, {fail[3]} replies before READY: a tie" in card
          and re.search(rf"\bBatch {word(verdict[1])}\b[^.]*\bfailure\b", spoken)
          and len(limits_cut) == 1 and any(f"batch-{verdict[1]} gw-kill FAIL" in s for s in elements[limits_cut[0]])
          and len(sizes["b1"]) == len(sizes["b2"]) == 1 and sizes["b1"] == sizes["b2"])
    return claims, notes


def known_limits(t):
    """The items of the README's "Known limits kept in the film" as [(number, text)] in the README's order; None without
    that section. An item runs from its "N. " line to the next item or the end of the section, continuation lines and
    paragraphs included, with its whitespace collapsed to single spaces."""
    body = t.text(README)
    head = "\n## Known limits kept in the film\n"
    if head not in body:
        return None
    section = body.split(head, 1)[1].split("\n## ", 1)[0]
    starts = list(re.finditer(r"^(\d+)\. ", section, re.M))
    ends = [m.start() for m in starts[1:]] + [len(section)]
    return [(int(m[1]), " ".join(section[m.start():end].split())) for m, end in zip(starts, ends)]


def tag_paragraph(t):
    """The README's paragraph on the cut tags (the one paragraph that starts with TAG_PARAGRAPH), whitespace collapsed;
    None without it, or with more than one."""
    found = [s for s in re.split(r"\n\s*\n", t.text(README)) if s.startswith(TAG_PARAGRAPH)]
    return " ".join(found[0].split()) if len(found) == 1 else None


def numbers_in(text, start=0):
    """The numbers of a README text (digits or number words) from start on, except a pronoun "one"."""
    exempt = [(m.start(), m.end()) for p in PRONOUNS for m in re.finditer(re.escape(p), text)]
    return [m for m in NUMBER.finditer(text) if m.start() >= start and not any(a <= m.start() and m.end() <= b for a, b in exempt)]


def text_problems(label, text, statements, start=0):
    """Each derived statement must be in text, and every number (from start on) and every quotation in it must lie inside
    one of them."""
    out, covered = [], []
    for said in statements:
        found = [m.start() for m in re.finditer(re.escape(said), text)]
        if not found:
            out.append(f"{README} {label} does not say {said!r}")
        covered += [(at, at + len(said)) for at in found]
    for m in numbers_in(text, start):
        if not any(a <= m.start() and m.end() <= b for a, b in covered):
            out.append(f"{README} {label}: {m[0]!r} in {text[max(0, m.start() - 40):m.end() + 40]!r} is not derived by this check")
    for m in QUOTATION.finditer(text):
        if not any(a <= m.start() and m.end() <= b for a, b in covered):
            out.append(f"{README} {label}: the quotation {m[0]!r} is not derived by this check")
    return out


def readme_problems(items, claims):
    """The items must be numbered 1, 2, ... in order, each number once; each must contain the text derived for it, and
    every number and quotation in it must lie inside such a text."""
    if items is None:
        return [f"{README} has no section 'Known limits kept in the film'"]
    out = []
    numbers = [n for n, _ in items]
    if numbers != list(range(1, len(LIMITS) + 1)):
        out.append(f"{README} numbers its known limits {numbers}; this check derives items 1-{len(LIMITS)}, each once and in order")
    for n, text in items:
        out += text_problems(f"known limit {n}", text, [said for item, said, holds, _ in claims if item == n and holds], len(f"{n}. "))
    return out


def paragraph_problems(paragraph, claims):
    """The paragraph on the cut tags must contain the text derived for it, and every number and quotation in it must lie
    inside such a text."""
    if paragraph is None:
        return [f"{README} has no one paragraph that starts {TAG_PARAGRAPH!r}"]
    return text_problems("tag paragraph", paragraph, [said for item, said, holds, _ in claims if item == "tags" and holds])


def check_limits(t, report=None):
    got = observe_limits(t)
    out = [f"known limit {name}: the film's record now gives {got.get(name)!r}, {README} states {want!r}"
           for name, want in LIMITS.items() if got.get(name) != want]
    claims, notes = limit_claims(t)
    out += [f"{'the tag paragraph' if item == 'tags' else f'known limit {item}'}: {why}" for item, _, holds, why in claims if not holds]
    items, paragraph = known_limits(t), tag_paragraph(t)
    out += readme_problems(items, claims) + paragraph_problems(paragraph, claims)
    if report is not None:
        texts = [(text, len(f"{n}. ")) for n, text in items or []] + ([(paragraph, 0)] if paragraph else [])
        numbers = sum(len(numbers_in(text, start)) for text, start in texts)
        quotations = sum(len(QUOTATION.findall(text)) for text, _ in texts)
        report.append(f"{len(LIMITS)} known limits and the tag paragraph re-derived from the film's record and the files it cites; "
                      f"{len(claims)} derived statements in the README, which cover its {numbers} numbers and {quotations} quotations"
                      + "".join("; " + s for s in notes))
    return out


# ---- after-review records ---------------------------------------------------------------------------------------------------
def dedup_script(script, diff):
    """The committed check with the kept diff's one changed line applied: (text, line number), or None."""
    rows = diff.split("\n")
    heads = [i for i, r in enumerate(rows) if r.startswith("@@ ")]
    if len(heads) != 1:
        return None
    body = rows[heads[0] + 1:]
    removed = [r[1:] for r in body if r.startswith("-")]
    added = [r[1:] for r in body if r.startswith("+")]
    if len(removed) != 1 or len(added) != 1:
        return None
    n = int(re.match(r"@@ -(\d+)", rows[heads[0]])[1]) + next(i for i, r in enumerate(body) if r.startswith("-"))
    lines = script.split("\n")
    if not 0 < n <= len(lines) or lines[n - 1] != removed[0]:
        return None
    lines[n - 1] = added[0]
    return "\n".join(lines), n


def quoted_list(section, name):
    found = re.search(r"^  " + name + r": \[\n(.*?)\n  \],?$", section, re.M | re.S)
    return re.findall(r"'([^']+)'", found[1]) if found else None


def check_records(t, report=None):
    out = []
    review, index, plan = t.json(PAGES_REVIEW), t.json(PAGES), t.json(TAKES)
    script = t.read(CFC).replace(b"\r\n", b"\n")
    lines = script.decode("utf-8").split("\n")

    def at(needle):
        hits = [n for n, s in enumerate(lines, 1) if needle in s]
        return hits[0] if len(hits) == 1 else None

    n_receipt = at('const receiptPath = path.join(out, "factory-control.json");')
    n_page = at('const pagePath = "submission/Factory-Control.html";')
    n_extra = at('const extra = ["run.json", "check.json", "fault.json"]')
    n_raw = at("rawFiles: [...Object.keys(run.files_sha256), ...extra]")
    n_assert = at('assert.deepEqual(view.raw_links, x.rawFiles, name + " raw-file links");')
    n_call = at("const r = await verify(JSON.parse(await readFile(receiptPath")
    n_write = at('await writeFile(receiptPath, JSON.stringify(receipt, null, 1) + "\\n");')
    n_verify = at("await verify(receipt);")
    found = (n_receipt, n_page, n_extra, n_raw, n_assert, n_call, n_write, n_verify)
    if None in found or not n_receipt < n_write < n_verify or not n_extra < n_raw:
        return out + [f"{CFC} no longer holds, once each and in order, the lines the review records cite"]
    stack = {(n_assert, lines[n_assert - 1].index("deepEqual") + 1), (n_call, lines[n_call - 1].index("await") + 1)}
    cited = {n_page, n_raw, n_write, n_verify}
    checks = {c["folder"]: c for p in index["pages"] for c in p.get("checks", [])}
    fail = [f for f, c in checks.items() if c["outcome"] == "FAIL" and c.get("script_equals_tree")]
    passed = [f for f, c in checks.items() if c["outcome"] == "PASS" and not c.get("script_equals_tree")]
    if len(fail) != 1 or len(passed) != 1:
        return out + [f"{PAGES} does not hold one FAIL record of the committed check and one PASS record of the deduplicated copy"]
    fail, passed = fail[0], passed[0]
    # submission/Factory-Control.html embeds this check's digest, and nine takes filmed that page, which the edit's --check
    # requires unchanged: while the film stands, the committed check is the one the records cite.
    if sha(script) != checks[fail]["script_sha256_lf"]:
        return out + [f"{CFC} (LF {sha(script)[:12]}) is not the check that {fail} records ({checks[fail]['script_sha256_lf'][:12]}); "
                      "the lines the review records cite are lines of that check"]
    copy = dedup_script(script.decode("utf-8"), t.text(DEDUP_DIFF))
    if not copy or copy[1] != n_raw or sha(copy[0].encode("utf-8")) != checks[passed]["script_sha256_lf"]:
        out.append(f"{DEDUP_DIFF} applied to {CFC} does not give the deduplicated check {passed} records")
    receipts = {f: t.json(f + "/factory-control.json") for f in (fail, passed)}
    folder = receipts[fail]["run"]["folder"]
    names = list(receipts[fail]["run"]["files_sha256"])
    if sorted(names) != sorted(t.json(folder + "/run.json")["files_sha256"]):
        out.append(f"{fail}: the receipt's raw files differ from {folder}/run.json")
    expected = sorted(f"{folder}/{n}" for n in names + [n for n in ("run.json", "check.json", "fault.json") if t.exists(f"{folder}/{n}")])
    unique = sorted(set(expected))
    if len(expected) == len(unique) or any(v["raw_links"] != unique for r in receipts.values() for v in r["views"].values()):
        out.append(f"{fail}: the page's raw-file links are not the committed check's list ({len(expected)} names) without its duplicate")

    # The transcript of the re-verification.
    text = t.text(TRANSCRIPT)
    flat = " ".join(text.split())
    sections = re.split(r"^== \d+\. .*$", text, flags=re.M)[1:]
    runs = {}
    for s in sections:
        command = re.search(r"^\$ node <(scratch|scratch-dedup)>/operator_ui/check_factory_control\.mjs --check (\S+)$", s, re.M)
        status = re.search(r"^\[exit status (\d+)\]$", s, re.M)
        if not command or not status:
            out.append(f"{TRANSCRIPT}: a section without its command or exit status")
            continue
        runs[command[1], command[2]] = int(status[1])
        if command[2] not in receipts:
            out.append(f"{TRANSCRIPT}: {command[2]} is not a kept browser-check record")
            continue
        r = receipts[command[2]]
        if command[1] == "scratch":
            positions = {(int(a), int(b)) for a, b in re.findall(r"check_factory_control\.mjs:(\d+):(\d+)", s)}
            if (int(status[1]) != 1 or "AssertionError [ERR_ASSERTION]: desktop raw-file links" not in s or positions != stack
                    or quoted_list(s, "actual") != unique or quoted_list(s, "expected") != expected):
                out.append(f"{TRANSCRIPT}: the committed check on {command[2]} does not fail as derived (exit 1, the raw-file "
                           f"assertion at lines {sorted(stack)}, the page's {len(unique)} links against the check's {len(expected)})")
        elif (int(status[1]) != 0 or f"PASS saved factory-control check: {r['expected']['rows']} rows and {len(r['samples_ns'])} sampled "
              f"plant times on desktop and phone match run {r['run']['id']}" not in s):
            out.append(f"{TRANSCRIPT}: the deduplicated check on {command[2]} does not pass with the receipt's rows and plant times")
    if sorted(runs) != sorted((s, f) for s in ("scratch", "scratch-dedup") for f in (fail, passed)):
        out.append(f"{TRANSCRIPT} does not run both checks on both records")
    page = {p["file"]: p for p in index["pages"]}
    reviewed = review["pages"]
    committed = [v for v in plan["pages"].values() if v.get("path") == receipts[fail]["page"]["path"]]
    node = re.search(r"Node (v[\d.]+) and", flat)
    dates = {n.get("reverified", {}).get("utc_date") for p in reviewed for n in p.get("browser_checks", [])}
    rows, samples = receipts[fail]["expected"]["rows"], len(receipts[fail]["samples_ns"])
    p0 = page.get(reviewed[0]["file"], {}) if reviewed else {}
    statements = [
        f"Recorded on {dates and sorted(dates)[0]} UTC",
        f"wrote Factory-Control.html {p0.get('page_bytes')} bytes {p0.get('page_sha256')}",
        f"(pagePath, line {n_page})",
        f"with the film-source page's digest {str(p0.get('page_sha256'))[:8]}..., not the committed page's "
        f"{committed and committed[0]['sha256'][:8]}....",
        f"The check writes factory-control.json (line {n_write}) before it verifies it (line {n_verify})",
        f"in which line {n_raw} of {CFC} was replaced by the line of {DEDUP_DIFF}",
        f"Its LF SHA-256 is {checks[passed]['script_sha256_lf']}, the digest pages.json records for the dedup check",
        f"The unchanged check's is {sha(script)}, as committed.",
        f"(line {n_raw} joins run.json files_sha256, which lists fault.json, with the extra names run.json, check.json and fault.json)",
        f"({rows} rows and {samples} plant times on desktop and phone)",
    ]
    out += [f"{TRANSCRIPT} does not say {s!r}" for s in statements if s not in flat]
    if len(dates) != 1 or len(committed) != 1 or not node or set(re.findall(r"Node\.js (v[\d.]+)", text)) != {node[1]}:
        out.append(f"{TRANSCRIPT} and {PAGES_REVIEW} disagree on the date, the committed page or the Node version")
    out += [f"{TRANSCRIPT} cites line {n} of {CFC}, which is not a line this check found" for n in re.findall(r"\bline (\d+)", flat)
            if int(n) not in cited]

    # The record of each browser check in source-pages.json.
    committed_page = {"path": committed[0]["path"], "sha256": committed[0]["sha256"]} if len(committed) == 1 else None
    for p in reviewed:
        if p.get("run") != page.get(p["file"], {}).get("run"):
            out.append(f"{PAGES_REVIEW}: {p['file']} names another run than {PAGES}")
        for n in p.get("browser_checks", []):
            where = f"{PAGES_REVIEW}: the record of {n.get('folder')}"
            again = n.get("reverified", {})
            strings = " ".join(" ".join(str(v).split()) for v in (n.get("receipt_failures"), n.get("failure"), n.get("reverify"),
                                                                  again.get("also")) if v)
            mine = "scratch" if n.get("folder") == fail else "scratch-dedup"
            if n.get("committed_page_at_that_path") != committed_page:
                out.append(f"{where} names another committed page than the take plan")
            if again.get("exit_status") != runs.get((mine, n.get("folder"))) or again.get("transcript") != TRANSCRIPT:
                out.append(f"{where} gives another exit status than {TRANSCRIPT}")
            out += [f"{where} cites line {k} of {CFC}, which is not a line this check found"
                    for k in re.findall(r"\bline (\d+)", strings) if int(k) not in cited]
            if n.get("folder") == fail:
                want = [f"[] in the receipt: the check writes factory-control.json (line {n_write}) before it verifies it (line {n_verify})",
                        f"The expected list (line {n_raw}) joins run.json files_sha256, which lists fault.json",
                        f"so it holds {folder}/fault.json twice; the page links it once"]
                if receipts[fail]["failures"] != [] or "fault.json" not in names:
                    out.append(f"{where}: the receipt lists failures, or the run lists no fault.json")
            else:
                want = [f"line {n_raw} of the check replaced as check_factory_control.dedup.diff shows",
                        f"the deduplicated check also passes the kept FAIL receipt (exit {runs.get(('scratch-dedup', fail))})",
                        f"the unchanged check fails this receipt with the same assertion (exit {runs.get(('scratch', passed))})"]
            out += [f"{where} does not say {s!r}" for s in want if s not in strings]
    if report is not None:
        report.append(f"{CFC} lines {n_page}, {n_raw}, {n_write} and {n_verify} and stack positions "
                      + " and ".join(f"{a}:{b}" for a, b in sorted(stack)) + f" found by content; committed check {sha(script)[:8]}, "
                      f"deduplicated copy {checks[passed]['script_sha256_lf'][:8]} re-derived from the diff; {len(runs)} re-verifications "
                      f"agree with the receipts ({rows} rows, {samples} plant times, {len(unique)} links against {len(expected)})")
    return out


CHECKS = (("pages", check_pages), ("sums", check_sums), ("living", check_living), ("limits", check_limits), ("records", check_records))


def describe(error):
    """One FAIL line for an error a check met: the file, for a missing or unreadable one; otherwise the error and where in
    this script it arose."""
    if isinstance(error, Missing):
        return f"{error.args[0]} is missing"
    if isinstance(error, Unreadable):
        return f"{error.args[0]} is unreadable: {error.args[1]}"
    frames = traceback.extract_tb(error.__traceback__)
    here = [f for f in frames if Path(f.filename).name == Path(__file__).name] or frames     # the last line of this script
    return f"{type(error).__name__}: {error}" + (f" ({Path(here[-1].filename).name} line {here[-1].lineno})" if here else "")


def run_check(check, tree, report=None, **options):
    """The problems one check finds. A file it needs that is missing or unreadable, or any other error it meets, is one
    problem (a FAIL line of that check), not a traceback."""
    try:
        return check(tree, report, **options)
    except Exception as error:          # reported, never swallowed: the check fails with this line
        return [describe(error)]


# ---- negative checks --------------------------------------------------------------------------------------------------------
def swap(data, old, new):
    if old not in data:
        raise ValueError(f"a tampered copy needs {old!r}, which the file no longer holds")
    return data.replace(old, new, 1)


def bad_deflate(data):
    """data, a gzip member, with its first deflate block set to the reserved block type (RFC 1951), so that it no longer
    decompresses."""
    if data[:3] != b"\x1f\x8b\x08":
        raise ValueError("a tampered copy needs a gzip member")
    flags, at = data[3], 10
    if flags & 4:                       # FEXTRA
        at += 2 + int.from_bytes(data[at:at + 2], "little")
    for bit in (8, 16):                 # FNAME, FCOMMENT
        if flags & bit:
            at = data.index(b"\0", at) + 1
    if flags & 2:                       # FHCRC
        at += 2
    return data[:at] + bytes([data[at] | 0x06]) + data[at + 1:]


def negatives(t):
    """(what, overrides, check) triples: each tampered copy must make its check fail."""
    plan = t.json(TAKES)
    gz_path = plan["pages"]["traffic-kill"]["gz"]
    html = t.gunzip(gz_path)
    lwfc_readme = t.read("results/lwfc/README.md")
    marker = t.json(LIVING)
    marker["documents"][0]["build_sha256"] = "0" * 64
    srt, readme, statusd = t.read(SRT), t.read(README), t.read(STATUSD)
    cfc, transcript, review = t.read(CFC), t.read(TRANSCRIPT), t.read(PAGES_REVIEW)
    item7 = next(s for s in readme.split(b"\n## Known limits kept in the film\n", 1)[1].split(b"\n") if s.startswith(b"7. "))
    return [
        ("a forged film-source page", {gz_path: gzip.compress(b"<!doctype html><title>x</title>", mtime=0)}, check_pages),
        ("the film-source page recompressed", {gz_path: gzip.compress(html, compresslevel=1, mtime=0)}, check_pages),
        ("a changed reference frame", {FILM + "/reference/S01.png": t.read(FILM + "/reference/S01.png") + b"\0"}, check_sums),
        ("an unlisted file in the film folder", {FILM + "/screen/T99-extra.png": b"x"}, check_sums),
        ("an unlisted file in after-review/", {REVIEW + "/extra.txt": b"x"}, check_sums),
        ("a living document without its phrase",
         {"results/lwfc/README.md": swap(lwfc_readme, b"QNX grants every motion and handling permission", b"QNX grants motion")}, check_living),
        ("a living-document marker with another build digest", {LIVING: json.dumps(marker).encode()}, check_living),
        ("a caption cue that no longer ends mid-sentence",
         {SRT: swap(srt, b"timer reports no overruns; the", b"timer reports no overruns.")}, check_limits),
        ("a known limit with a misstated count", {README: swap(readme, b"13,006 journal writes", b"13,060 journal writes")}, check_limits),
        ("a known limit citing another line", {README: swap(readme, b"lwfc_super.cpp) line 159", b"lwfc_super.cpp) line 158")}, check_limits),
        ("a known limit quoting another tag", {README: swap(readme, b"2,831,893 ms", b"2,831,839 ms")}, check_limits),
        ("a known limit with a number the check does not derive",
         {README: swap(readme, b"The chip's own figures are unaffected.", b"The chip's own 3 figures are unaffected.")}, check_limits),
        ("a known limit with a continuation line holding a number the check does not derive",
         {README: swap(readme, item7, item7 + b"\n   The chip is 7 px too high.")}, check_limits),
        ("a known limit repeated under its number", {README: swap(readme, item7, item7 + b"\n" + item7)}, check_limits),
        ("a known limit with a number word the check does not derive",
         {README: swap(readme, b"The chip's own figures are unaffected.", b"The chip's own figures are unaffected in hundreds of frames.")},
         check_limits),
        ("a known limit with a quotation the check does not derive",
         {README: swap(readme, b"serve any local process that the file modes allow", b'serve "only the supervisor"')}, check_limits),
        ("a tag paragraph naming another cut", {README: swap(readme, b"and S12's does not give its slow-motion factor",
                                                             b"and S13's does not give its slow-motion factor")}, check_limits),
        ("a tag paragraph with a misstated batch-1 figure", {README: swap(readme, b"(894 ms against a 500 ms limit", b"(849 ms against a 500 ms limit")},
         check_limits),
        ("a cited source whose lines moved", {STATUSD: b"\n" + statusd}, check_limits),
        ("a missing review record", {PAGES_REVIEW: None}, check_pages),
        ("an unreadable plant log", {PLANT_A: bad_deflate(t.read(PLANT_A))}, check_limits),
        ("check_factory_control.mjs with its cited lines moved", {CFC: b"\n" + cfc}, check_records),
        ("a re-verification with another exit status", {TRANSCRIPT: swap(transcript, b"[exit status 0]", b"[exit status 2]")}, check_records),
        ("a review record citing another line", {PAGES_REVIEW: swap(review, b"(line 558)", b"(line 557)")}, check_records),
    ]


def run(tree, negative=False, provenance=True, emit=None):
    """The report lines of every check (and, with negative, of each tampered copy) and whether anything failed. emit, when
    given, receives each line as soon as the check or tampered copy that made it has finished."""
    lines, failed = [], False

    def say(*new):
        lines.extend(new)
        for line in new if emit else ():
            emit(line)

    for name, check in CHECKS:
        report = []
        problems = run_check(check, tree, report, **({"provenance": provenance} if check is check_living else {}))
        say(("PASS " if not problems else "FAIL ") + name + ": " + ("; ".join(report) if not problems else f"{len(problems)} problem(s)"),
            *["  " + p for p in problems])
        failed |= bool(problems)
    if negative:
        try:
            cases = negatives(tree)
        except Exception as error:      # reported as a FAIL line, as in run_check
            say(f"FAIL negative: the tampered copies cannot be made: {describe(error)}")
            return lines, True
        for what, overrides, check in cases:
            problems = run_check(check, Tree(tree.root, {**tree.overrides, **overrides}, tree.git))
            say(("REJECTED " if problems else "NOT REJECTED ") + what + (": " + problems[0] if problems else ""))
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
    _, failed = run(Tree(), args.negative, emit=lambda line: print(line, flush=True))
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
