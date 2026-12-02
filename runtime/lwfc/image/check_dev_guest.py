"""Check results/lwfc-dev-guest/, the records of one session on the LWFC policy development guest.

DEMONSTRATION, NOT REGISTERED. The folder holds the guest-session owner's redacted records of one session on
loadwise-lwfc-dev (runtime/lwfc/lwfc_image.py): seven pushes of a mutable QNX 8.0 security policy at runtime,
checkpoint A and three starts of the LWFC set. This program only reads them: it writes nothing outside a temporary
folder and contacts no guest.

  python runtime/lwfc/image/check_dev_guest.py --check [--sources-root DIR ...] [--require-compile]
  python runtime/lwfc/image/check_dev_guest.py --negative
  python runtime/lwfc/image/check_dev_guest.py --print-claims

--check verifies
  * SHA256SUMS: every file of the folder, and nothing else, with its raw SHA-256;
  * that no file (a .gz read decompressed) names an address (runtime/lwfc/guest.py has_address), a link-layer (MAC)
    address or a DUID or IAID that carries one, a workstation path, an SSH key fingerprint or key material;
  * manifest.json against the push records: file, bytes, SHA-256, policy id and its immutable bit, the mutable
    declaration, the read-back copy, the identity, the outcome and the policy ids before and after each push, chained
    along the recorded timeline: a boot or reboot leaves no policy, a push leaves its own, and every policy id the
    records show (secpol -Q over SSH, the console capture, the transcribed console lines) must be the one in force;
    the timeline must be complete (every push once, a console reading right after each push whose policy SSH could not
    read, the normal-use batches once, every command of every listed run once); host UTC stamps, one-second ones,
    must not go backwards along it;
  * the LF SHA-256 of every source text against the repository file the manifest names, and the policy floor's
    compile receipt against push 1. The policy floor's files (runtime/lwfc/policy/, results/lwfc-policy/) come from
    branch lwfc/policy-floor: they are read from this checkout or from --sources-root, and reported as not checked
    when neither has them;
  * the copies of the guest's files against the guest-file digests and the sizes the guest listed;
  * every figure of README.md: each claim of claims() is rendered from the files and must appear in the README word
    for word, and a digit outside every claim fails unless it belongs to a name (a file, a type, a run that the
    manifest lists, but no token that looks like a digest in either case), a commit or a product name; every push
    number of the README is part of a claim (the session list's headings among them), and a run name (smoke-N,
    control-N) that the manifest lacks fails;
  * the system message that lwfc_traffic refused in each of the registered runs of results/lwfc (no policy);
  * with the QNX SDP 8.0 secpolcompile installed (looked for in $QNX_HOST/usr/bin, on PATH, then in qnx800 in the home
    folder, as runtime/lwfc/policy/compile_policy.py does), each pushed policy compiled twice from LF copies of its
    sources in a temporary folder: both outputs must equal the record's bytes, SHA-256 and policy id. Without the SDP
    or a source text it says that it skipped the compile; --require-compile turns every skip into a failure.
--negative runs the checks on in-memory copies with one change each (a record, a source text, a README figure, a
missing file, ...) and requires each to fail for its own reason. --print-claims prints the README claims as rendered
from the files. Clocks are kept apart: host UTC stamps are only put in order, and no time of one clock is subtracted
from a time of another. Python 3.12 standard library only.
"""
import argparse
import collections
import gzip
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import zlib

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from runtime.lwfc import contract  # noqa: E402
from runtime.lwfc import guest as guest_mod  # noqa: E402
from runtime.lwfc import lwfc_image  # noqa: E402
from scripts.check_repo_hygiene import WORKSTATION_PATH  # noqa: E402

FOLDER = "results/lwfc-dev-guest"
SUMS = "SHA256SUMS"
SCHEMA = "loadwise-lwfc-dev-guest/1"
PUSH_SCHEMA = "loadwise-lwfc-policy-push/1"
REGISTERED = "results/lwfc/registered-runs.sha256"
BASE = ["default-permissive.secpol", "lwfc-single.secpol"]
# The add-ons in the order secpolcompile read them after the two base texts.
ADDON_ORDER = [("sshd-privsep.v1.secpol", "sshd-privsep.v2.secpol", "sshd-privsep.secpol"), ("lwfc-probes.secpol",),
               ("lwfc-gw-socket.secpol",)]
STEPS = ["identity", "copy", "read back", "policy before", "link", "push", "policy after"]
ROLES = ["lwfc_traffic", "lwfc_cell.door_f", "lwfc_cell.lift_w", "lwfc_cell.conveyor_b", "lwfc_gw", "lwfc_statusd"]
LICENCE_EXITS = range(129, 134)
FINGERPRINT = re.compile(r"SHA256:[A-Za-z0-9+/]{43}|MD5(?::[0-9a-f]{2}){16}")
# An OpenSSH public key (its algorithm, then base64 that starts with AAAA) or a PEM private key header.
KEY = re.compile(r"\b[a-z][a-z0-9-]+ AAAA[A-Za-z0-9+/]{40}|-----BEGIN [A-Z ]*PRIVATE" + r" KEY-----")
# A link-layer (MAC) address, or an identifier that carries one: six or more hex pairs joined by ':' or '-' (a DHCP
# DUID-LLT ends in the MAC), and dhcpcd's IAID, which repeats the MAC's last four bytes. A value masked with 'x' passes.
LINK_LAYER = re.compile(r"(?<![0-9A-Fa-f:-])[0-9A-Fa-f]{2}(?:[:-][0-9A-Fa-f]{2}){5,}(?![0-9A-Fa-f:-])|"
                        r"\bIAID [0-9A-Fa-f]{2}(?::[0-9A-Fa-f]{2}){3}\b")
MASKED = {"DUID": re.compile(r"\bDUID xx(?::xx)+\b"), "IAID": re.compile(r"\bIAID xx(?::xx){3}\b")}
LWFC_LINE = re.compile(r"LWFC1 (\w+) (\d+) (\w+) (\S+) (\d+)(?: (.*))?")
REJECTED = re.compile(r"check_ability: client pid=(\d+) rejected for ability=network/jailroot")
REFUSED = re.compile(r"refused a system message: type (0x[0-9a-f]+), (\d+) bytes from pid (\d+)")
PROBE_REFUSAL = "cat: /dev/lwfc/fleet: Operation not permitted"
TABLE_HEADER = "# id class node edge progress"
# README: a digit outside every claim is allowed only inside a name: a token that starts with a letter (a file, a run,
# a type such as x86pc) unless it looks like a digest in either case; these commits; and these product names. Every
# push number is part of a claim, and a run name (smoke-N, control-N) must be a run of the manifest.
NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*(?:[-./][A-Za-z0-9_]+)*")
HEXLIKE = re.compile(r"[0-9a-fA-F]{7,64}")
RUN_NAME = re.compile(r"\b(?:smoke|control)-\d+\b")
COMMITS = ("7c43863", "d320222")
PRODUCTS = ("QNX 8.0", "SDP 8.0", "Python 3.12")
NUMBER_WORDS = ("zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve")
ERRORS = (KeyError, IndexError, StopIteration, AttributeError, TypeError, ValueError, ZeroDivisionError)


class Bad(Exception):
    """A file that is missing or cannot be read the way the check needs it."""


def sha(data):
    return hashlib.sha256(data).hexdigest()


def lf(data):
    return data.replace(b"\r\n", b"\n")


def hex_id(value):
    return lwfc_image.hex_id(value)


def query_id(text):
    """The policy id that `secpol -Q` printed, read as lwfc_image.policy_id reads the SDP 8.0 format, or None."""
    return lwfc_image.policy_id(text)


def ranges(numbers):
    """1, 2, 3, 5, 6 -> '1 to 3, 5, 6'."""
    out, numbers = [], sorted(numbers)
    while numbers:
        first = last = numbers.pop(0)
        while numbers and numbers[0] == last + 1:
            last = numbers.pop(0)
        out.append(str(first) if first == last else "%d, %d" % (first, last) if last == first + 1 else
                   "%d to %d" % (first, last))
    return ", ".join(out)


def words(items):
    items = [str(item) for item in items]
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


def number(value):
    """A recorded number as the records print it: 375.0 -> '375', 5.8125 -> '5.8125'."""
    return str(int(value)) if float(value).is_integer() else repr(float(value))


# ------------------------------------------------------------------------------------------------- what is read
class Tree:
    """What the checks read: this checkout (read only), in-memory replacements for the negative cases (bytes, or None
    for a file taken away), and other checkouts that may hold the policy floor's files (--sources-root)."""

    def __init__(self, root=ROOT, changes=None, others=(), cache=None):
        self.root, self.changes, self.others = Path(root), dict(changes or {}), [Path(p) for p in others]
        self.cache = {} if cache is None else cache

    def changed(self, changes):
        return Tree(self.root, {**self.changes, **changes}, self.others, self.cache)

    def disk(self, path):
        key = str(path)
        if key not in self.cache:
            self.cache[key] = path.read_bytes() if path.is_file() else None
        return self.cache[key]

    def read(self, rel):
        return self.changes[rel] if rel in self.changes else self.disk(self.root / rel)

    def find(self, rel):
        """(bytes, where): this checkout first, then each --sources-root; (None, None) when none has the file."""
        data = self.read(rel)
        if data is not None:
            return data, "this checkout"
        for other in self.others:
            data = self.disk(other / rel)
            if data is not None:
                return data, "--sources-root"
        return None, None

    def listing(self, folder):
        base = self.root / folder
        found = {p.relative_to(base).as_posix() for p in base.rglob("*") if p.is_file()} if base.is_dir() else set()
        for rel, data in self.changes.items():
            if rel.startswith(folder + "/"):
                (found.discard if data is None else found.add)(rel[len(folder) + 1:])
        return sorted(found)


class Report:
    def __init__(self):
        self.failures, self.notes = [], []

    def fail(self, where, message):
        self.failures.append("%s: %s" % (where, message))

    def check(self, ok, where, message):
        if not ok:
            self.fail(where, message)
        return bool(ok)

    def note(self, message):
        self.notes.append(message)


class Folder:
    """The folder's files through a Tree: raw bytes, contents (a .gz decompressed), text, JSON, JSON lines."""

    def __init__(self, tree):
        self.tree = tree

    def raw(self, name):
        return self.tree.read(FOLDER + "/" + name)

    def content(self, name):
        data = self.raw(name)
        if data is None:
            raise Bad("%s is missing" % name)
        if name.endswith(".gz"):
            try:
                return gzip.decompress(data)
            except (OSError, EOFError, zlib.error):
                raise Bad("%s is not a gzip file" % name) from None
        return data

    def text(self, name):
        try:
            return self.content(name).decode("utf-8")
        except UnicodeDecodeError:
            raise Bad("%s is not UTF-8 text" % name) from None

    def json(self, name):
        try:
            return json.loads(self.text(name))
        except ValueError:
            raise Bad("%s is not JSON" % name) from None

    def jsonl(self, name):
        try:
            return [json.loads(line) for line in self.text(name).splitlines() if line.strip()]
        except ValueError:
            raise Bad("%s is not JSON lines" % name) from None


# ----------------------------------------------------------------------------------------------------- parsers
def lwfc_fields(raw):
    """k=v,k=v as the LWFC processes print it; a part without '=' continues the previous value (kept=a,b,c)."""
    found, key = {}, None
    for part in raw.split(",") if raw else []:
        if "=" in part:
            key, value = part.split("=", 1)
            found[key] = value
        elif key is not None:
            found[key] += "," + part
        else:
            found[part] = ""
    return found


def lwfc_lines(text):
    """The LWFC1 lines of a super.out: kind, guest CLOCK_MONOTONIC ms, event, name, pid, fields."""
    out = []
    for line in text.splitlines():
        m = LWFC_LINE.fullmatch(line)
        if m:
            out.append(dict(kind=m.group(1), ms=int(m.group(2)), event=m.group(3), name=m.group(4), pid=int(m.group(5)),
                            raw=m.group(6) or "", fields=lwfc_fields(m.group(6) or "")))
    return out


def pidin_tables(text):
    """The rows (pid, type, name) of every `pidin -f a_n` table in a command's output."""
    tables, rows = [], None
    for line in text.splitlines():
        if re.fullmatch(r"\s*pid\s+type\s+name\s*", line):
            rows = []
            tables.append(rows)
        elif rows is not None:
            m = re.fullmatch(r"\s*(\d+)\s+(\S+)\s+(\S+)\s*", line)
            if m:
                rows.append((int(m.group(1)), m.group(2), m.group(3)))
            else:
                rows = None
    return tables


def listed_sizes(command, stdout):
    """{guest path: size} from the `ls -l` of a command (one folder, or several with their headers)."""
    folders = re.search(r"\bls -l((?: /\S+)+)", command)
    folders = folders.group(1).split() if folders else []
    current, sizes = folders[0] if len(folders) == 1 else None, {}
    for line in stdout.splitlines():
        m = re.fullmatch(r"(/\S+):", line)
        if m:
            current = m.group(1)
            continue
        m = re.fullmatch(r"[-a-z][-rwxsStT]{9}\S*\s+\d+\s+\S+\s+\S+\s+(\d+)\s+\d{4}-\d\d-\d\d \d\d:\d\d (\S+)", line)
        if m and current:
            sizes[current + "/" + m.group(2)] = int(m.group(1))
    return sizes


def sections(stdout):
    """The '--- <label>:' sections of a probe command: [(label, lines, {exit/cat_exit: value})]."""
    found = []
    for line in stdout.splitlines():
        m = re.fullmatch(r"--- (.*):", line)
        if m:
            found.append((m.group(1), [], {}))
        elif found:
            m = re.fullmatch(r"(exit|cat_exit)=(\d+)", line)
            if m:
                found[-1][2][m.group(1)] = int(m.group(2))
            else:
                found[-1][1].append(line)
    return found


def names(push):
    """The source texts of a push, in compile order."""
    return [source.get("text") for source in push.get("sources", [])]


def registered_runs(tree):
    data = tree.read(REGISTERED)
    if data is None:
        raise Bad("%s is missing" % REGISTERED)
    return sorted({line.split()[1].split("/")[0] for line in data.decode("ascii").splitlines() if line.strip()})


# ------------------------------------------------------------------------------------------------ the checks
def check_sums(folder, report):
    data = folder.raw(SUMS)
    if data is None:
        report.fail(SUMS, "missing")
        return
    listed = {}
    for n, line in enumerate(data.decode("ascii", "replace").splitlines(), 1):
        m = re.fullmatch(r"([0-9a-f]{64})  (\S.*)", line)
        if not m:
            report.fail(SUMS, "line %d is not '<sha256>  <file>'" % n)
        elif m.group(2) in listed:
            report.fail(SUMS, "%s is listed twice" % m.group(2))
        else:
            listed[m.group(2)] = m.group(1)
    for name in folder.tree.listing(FOLDER):
        if name != SUMS and name not in listed:
            report.fail(SUMS, "%s is not listed" % name)
    for name, digest in listed.items():
        raw = folder.raw(name)
        if raw is None:
            report.fail(SUMS, "%s is listed but missing" % name)
        elif sha(raw) != digest:
            report.fail(SUMS, "%s: its SHA-256 is not the listed one" % name)
    report.check(list(listed) == sorted(listed), SUMS, "the lines are not sorted by file name")


def check_privacy(folder, report):
    for name in folder.tree.listing(FOLDER):
        try:
            text = folder.content(name).decode("utf-8", "replace")
        except Bad as exc:
            report.fail("privacy", str(exc))
            continue
        for what, found in (("an address", guest_mod.has_address(text)), ("a link-layer address", LINK_LAYER.search(text)),
                            ("a workstation path", WORKSTATION_PATH.search(text.encode("utf-8"))),
                            ("an SSH key fingerprint", FINGERPRINT.search(text)), ("key material", KEY.search(text))):
            report.check(not found, "privacy", "%s names %s" % (name, what))


def load_records(folder, manifest, report):
    records = {}
    for push in manifest.get("pushes", []):
        try:
            records[push["push"]] = folder.json(push["record"])
        except (Bad, KeyError) as exc:
            report.fail("push %s" % push.get("push"), str(exc))
    return records


def check_sources(tree, manifest, report):
    """Every source text against its repository file (LF SHA-256 and size); returns {name: LF bytes} of those read."""
    texts = {}
    for name, source in manifest.get("sources", {}).items():
        where = "source %s" % name
        if PurePosixPath(source.get("path", "")).name != name:
            report.fail(where, "its path %s does not end in its name" % source.get("path"))
        data, found_in = tree.find(source.get("path", ""))
        if data is None:
            if source.get("branch"):
                report.note("source %s: NOT CHECKED, %s is not in this checkout (it comes from branch %s) and no "
                            "--sources-root holds it" % (name, source["path"], source["branch"]))
            else:
                report.fail(where, "%s is missing" % source.get("path"))
            continue
        data = lf(data)
        texts[name] = data
        report.check((len(data), sha(data)) == (source.get("bytes_lf"), source.get("sha256_lf")), where,
                     "%s has %d LF bytes with SHA-256 %s, the manifest records %s and %s" % (
                         source["path"], len(data), sha(data), source.get("bytes_lf"), source.get("sha256_lf")))
        if found_in != "this checkout":
            report.note("source %s: read from %s" % (name, found_in))
    return texts


def check_receipt(tree, manifest, report):
    """Push 1 is the policy floor receipt's p1-single-mutable: same file, flags, argv and base texts."""
    spec = manifest.get("policy_floor_receipt", {})
    data, found_in = tree.find(spec.get("path", ""))
    if data is None:
        report.note("policy floor receipt: NOT CHECKED, %s is not in this checkout (branch %s) and no --sources-root "
                    "holds it" % (spec.get("path"), spec.get("branch")))
        return
    receipt = json.loads(data)
    variant = next((v for v in receipt.get("variants", []) if v.get("id") == spec.get("variant")), None)
    push = next((p for p in manifest.get("pushes", []) if p.get("policy_floor_variant") == spec.get("variant")), None)
    if not report.check(variant is not None and push is not None, "policy floor receipt",
                        "no variant %s, or no push names it" % spec.get("variant")):
        return
    report.check((variant.get("sha256"), variant.get("bytes"), variant.get("mutable"), variant.get("argv")) ==
                 (push["sha256"], push["bytes"], push["mutable"], push["argv"]), "policy floor receipt",
                 "its %s is not push %d's file (SHA-256, bytes, -m and argv)" % (spec["variant"], push["push"]))
    for name in BASE:
        source = manifest["sources"][name]
        recorded = receipt.get("sources", {}).get(source["path"], {})
        report.check(recorded.get("sha256_lf") == source["sha256_lf"], "policy floor receipt",
                     "it binds %s to %s, the manifest to %s" % (source["path"], recorded.get("sha256_lf"), source["sha256_lf"]))
    report.note("policy floor receipt: read from %s" % found_in)


def check_pushes(manifest, records, report):
    pushes = manifest.get("pushes", [])
    report.check([p.get("push") for p in pushes] == list(range(1, len(pushes) + 1)), "manifest",
                 "the pushes are not numbered 1 to %d in order" % len(pushes))
    images, started = set(), []
    for push in pushes:
        where, record = "push %s" % push.get("push"), records.get(push.get("push"))
        if record is None:
            continue
        policy, result = record.get("policy", {}), record.get("result", {})
        steps = {s.get("step"): s for s in record.get("steps", [])}
        value = int(push["policy_id"], 16)
        report.check((record.get("schema"), record.get("label"), record.get("hostname")) ==
                     (PUSH_SCHEMA, lwfc_image.LABEL, lwfc_image.HOSTNAME), where, "the record's schema, label or host name")
        for key in ("file", "bytes", "sha256", "policy_id"):
            report.check(policy.get(key) == push.get(key), where, "the record's %s %s differs from the manifest's %s" % (
                key, policy.get(key), push.get(key)))
        report.check(policy.get("immutable") == bool(value & lwfc_image.IMMUTABLE_BIT), where,
                     "immutable %s contradicts the top bit of %s" % (policy.get("immutable"), push["policy_id"]))
        report.check(push.get("mutable") is (not policy.get("immutable")) and policy.get("declared_mutable") is push.get("mutable"),
                     where, "the manifest's mutable %s, the record's immutable %s and its declaration %s disagree" % (
                         push.get("mutable"), policy.get("immutable"), policy.get("declared_mutable")))
        report.check(policy.get("roundtrip_sha256") == policy.get("sha256") and steps.get("read back", {}).get("equal") is True,
                     where, "the read-back copy differs from the file")
        report.check(policy.get("remote") == "/tmp/" + str(push.get("file")), where, "the guest copy is not /tmp/<file>")
        report.check([s.get("step") for s in record.get("steps", [])] == STEPS, where, "the steps are not %s" % STEPS)
        report.check(all(steps.get(name, {}).get("exit") == 0 for name in STEPS[:-1]), where,
                     "a step before 'policy after' did not exit 0")
        uname = steps.get("identity", {}).get("output", "").split()
        release = uname[1] if len(uname) == 4 else ""
        report.check(len(uname) == 4 and uname[0] == contract.GUEST_SYSTEM and uname[3] == lwfc_image.HOSTNAME and (
            release == contract.GUEST_RELEASE_PREFIX or release.startswith(contract.GUEST_RELEASE_PREFIX + ".")), where,
            "the guest did not identify as QNX %s %s" % (contract.GUEST_RELEASE_PREFIX, lwfc_image.HOSTNAME))
        for name, key in (("policy before", "policy_before"), ("policy after", "policy_after")):
            step = steps.get(name, {})
            seen = hex_id(query_id(step.get("output", ""))) if step.get("exit") == 0 else None
            report.check(step.get("policy_id") == seen == push.get(key), where, "%s: the record says %s, its output "
                         "reads %s, the manifest says %s" % (name, step.get("policy_id"), seen, push.get(key)))
        report.check(steps.get("policy after", {}).get("exit") == push.get("after_exit"), where,
                     "secpol -Q after the push exited %s, the manifest says %s" % (
                         steps.get("policy after", {}).get("exit"), push.get("after_exit")))
        report.check((result.get("outcome"), result.get("expected_policy_id"), result.get("policy_id")) ==
                     (push.get("outcome"), push.get("policy_id"), push.get("policy_after")), where,
                     "the record's outcome or ids differ from the manifest's")
        sources = names(push)
        for source in push.get("sources", []):
            known = manifest.get("sources", {}).get(source.get("text"), {})
            report.check((source.get("path"), source.get("sha256_lf")) == (known.get("path"), known.get("sha256_lf")), where,
                         "its source %s names %s and %s, the manifest's texts %s and %s" % (
                             source.get("text"), source.get("path"), source.get("sha256_lf"), known.get("path"),
                             known.get("sha256_lf")))
        argv = ["secpolcompile"] + (["-m"] if push.get("mutable") else []) + ["-o", push.get("file")] + sources
        report.check(push.get("argv") == argv, where, "argv %s is not %s" % (push.get("argv"), argv))
        report.check(sources[:2] == BASE and all(s in manifest.get("sources", {}) for s in sources), where,
                     "the sources do not start with %s or name a text the manifest lacks" % " and ".join(BASE))
        order = [next((i for i, group in enumerate(ADDON_ORDER) if s in group), None) for s in sources[2:]]
        report.check(None not in order and order == sorted(set(order)), where,
                     "the add-ons %s are not in the compile order of the session" % sources[2:])
        report.check(push.get("after_exit") == 0 or push.get("console") is not None, where,
                     "secpol -Q after the push failed and no console reading is recorded")
        images.add(json.dumps(record.get("image"), sort_keys=True))
        started.append(record.get("started_utc", ""))
    image = json.loads(images.pop()) if len(images) == 1 else {}
    report.check(image.get("autostart") is False, "push records", "they name different images, or one that starts "
                 "the set at boot")
    report.check(started == sorted(started) and len(set(started)) == len(started), "push records",
                 "their host UTC start times are not in push order")


def console_id(folder, push):
    """(policy id, 'file' or 'transcribed') of the console reading recorded for a push, or (None, None)."""
    console = push.get("console") or {}
    if console.get("file"):
        return query_id(folder.text(console["file"])), "file"
    if console.get("lines"):
        return query_id(console["lines"][0]), "transcribed"
    return None, None


def check_timeline(folder, manifest, records, report):
    """Walk the session: which policy was in force at each reading, and host UTC in order. The walk must be complete:
    every push once and in order, a console reading right after each push whose policy could not be read over SSH
    (before the next push or reboot), the normal-use batches once, and every command of every run's commands.jsonl
    that the manifest lists once, so that no reading of the records escapes the chain."""
    pushes = {p["push"]: p for p in manifest.get("pushes", [])}
    state = {"id": None, "pushed": None, "utc": "", "unread": None}
    seen_pushes, seen_commands, runs = [], collections.Counter(), {}
    seen_normal, consoles = [], collections.Counter()

    def order(stamp, what):
        report.check(stamp >= state["utc"], "timeline", "host UTC goes backwards at %s (%s after %s)" % (
            what, stamp, state["utc"]))
        state["utc"] = max(state["utc"], stamp)

    def observe(value, what):
        if state["id"] is None and state["pushed"] is not None:  # pushed but not read over SSH: the console must show it
            report.check(value == state["pushed"], "timeline", "%s reads %s, but %s was pushed" % (
                what, hex_id(value), hex_id(state["pushed"])))
            state["id"] = value
        else:
            report.check(value == state["id"], "timeline", "%s reads %s, but %s was in force" % (
                what, hex_id(value), hex_id(state["id"])))

    def unread_before(what):
        """The last push's policy could not be read over SSH: its console reading must come before `what`."""
        if state["unread"] is not None:
            report.fail("timeline", "push %s's policy could not be read over SSH, and no console reading follows it "
                        "before %s" % (state["unread"], what))
            state["unread"] = None

    for event in manifest.get("timeline", []):
        kind = event.get("event")
        if kind in ("boot", "reboot"):
            unread_before("the " + kind)
            state.update(id=0, pushed=None)
        elif kind == "push":
            unread_before("push %s" % event.get("push"))
            push, record = pushes.get(event.get("push")), records.get(event.get("push"))
            seen_pushes.append(event.get("push"))
            if push is None or record is None:
                report.fail("timeline", "push %s is not in the manifest" % event.get("push"))
                continue
            # The record's own readings, as secpol -Q printed them; the manifest is compared with them elsewhere.
            steps = {s.get("step"): s for s in record.get("steps", [])}
            before, after = steps.get("policy before", {}), steps.get("policy after", {})
            own = int(record.get("policy", {}).get("policy_id", "0"), 16)
            order(record.get("started_utc", ""), "push %d" % push["push"])
            if before.get("exit") == 0:
                observe(query_id(before.get("output", "")), "push %d: secpol -Q before" % push["push"])
            order(record.get("finished_utc", ""), "push %d" % push["push"])
            if after.get("exit") == 0:
                value = query_id(after.get("output", ""))
                report.check(value == own, "timeline", "push %d left %s in force, not its own %s" % (
                    push["push"], hex_id(value), hex_id(own)))
                state.update(id=value, pushed=None)
            else:
                state.update(id=None, pushed=own, unread=push["push"])
        elif kind == "console":
            number = event.get("push")
            consoles[number] += 1
            report.check(seen_pushes[-1:] == [number] and consoles[number] == 1, "timeline",
                         "the console reading of push %s is not the only one placed after that push" % number)
            value, how = console_id(folder, pushes.get(number, {}))
            if report.check(value is not None, "timeline", "push %s has no console reading" % number):
                observe(value, "the console after push %s (%s)" % (number, how))
            if state["unread"] == number:
                state["unread"] = None
        elif kind == "normal-use":
            seen_normal.append(event.get("file"))
            for row in folder.jsonl(event["file"]):
                observe(query_id(row.get("stdout", "").split("\n")[0]), "normal use batch %s" % row.get("batch"))
        elif kind == "run":
            run = event.get("run")
            if run not in runs:
                runs[run] = folder.jsonl(run + "/commands.jsonl")
            for index in event.get("commands", []):
                seen_commands[(run, index)] += 1
                if not report.check(0 <= index < len(runs[run]), "timeline", "%s has no command %s" % (run, index)):
                    continue
                entry = runs[run][index]
                order(entry.get("host_utc", ""), "%s command %d" % (run, index))
                if entry.get("command", "").startswith("secpol -Q"):
                    observe(query_id(entry.get("stdout", "").split("\n")[0]), "%s command %d: secpol -Q" % (run, index))
        elif kind != "elsewhere":
            report.fail("timeline", "unknown event %s" % kind)
    unread_before("the end of the timeline")
    report.check(seen_pushes == sorted(pushes), "timeline", "the pushes %s are not each named once in order" % seen_pushes)
    files = [e.get("file", "") for item in manifest.get("runs", []) for e in item.get("files", [])]
    normal = sorted(name for name in files if name.endswith("/normal-use.jsonl"))
    report.check(sorted(seen_normal) == normal, "timeline", "the normal-use batches %s are not each placed once (the "
                 "timeline names %s)" % (normal, seen_normal))
    # Every run whose commands.jsonl the manifest lists, not only the runs the timeline happens to name.
    listed = [item.get("run") for item in manifest.get("runs", []) if "%s/commands.jsonl" % item.get("run") in files]
    report.check(set(runs) <= set(listed), "timeline", "it names runs that the manifest does not list: %s" % sorted(
        set(runs) - set(listed)))
    for run in listed:
        if run not in runs:
            runs[run] = folder.jsonl(run + "/commands.jsonl")
        report.check(all(seen_commands[(run, i)] == 1 for i in range(len(runs[run]))), "timeline",
                     "the commands of %s are not each placed once" % run)
    placed, last, rebooted = [], None, False  # the reboots between pushes, as the timeline places them
    for event in manifest.get("timeline", []):
        if event.get("event") == "reboot":
            rebooted = True
        elif event.get("event") == "push":
            if rebooted:
                placed.append([last, event.get("push")])
            last, rebooted = event.get("push"), False
    listed = [[r.get("after_push"), r.get("before_push")] for r in manifest.get("reboots", [])]
    report.check(listed == placed, "manifest", "the reboots are listed between pushes %s, the timeline places them "
                 "between %s" % (listed, placed))


def check_runs(folder, manifest, report):
    """The run folders' files against the manifest, and the copies of the guest's files against the guest's."""
    for item in manifest.get("runs", []):
        run, entries = item.get("run"), item.get("files", [])
        report.check(item.get("folder") == "%s/" % run, run, "its folder is %s, not %s/" % (item.get("folder"), run))
        named = sorted(e.get("file", "") for e in entries)
        present = [run + "/" + n for n in folder.tree.listing(FOLDER + "/" + run)]
        report.check(named == present, run, "the manifest names %s, the folder holds %s" % (named, present))
        for entry in entries:
            name = where = entry.get("file", "")
            try:
                data = folder.content(name)
            except Bad as exc:
                report.fail(where, str(exc))
                continue
            report.check(entry.get("gzip") is name.endswith(".gz"), where, "gzip is not said for a .gz file only")
            report.check((len(data), sha(data)) == (entry.get("bytes"), entry.get("sha256")), where,
                         "%d bytes with SHA-256 %s, the manifest records %s and %s" % (
                             len(data), sha(data), entry.get("bytes"), entry.get("sha256")))
            if "masked_from_sha256" in entry:  # the filter's copy, before the link-layer identifiers were masked
                report.check(re.fullmatch(r"[0-9a-f]{64}", str(entry["masked_from_sha256"])) is not None and
                             entry["masked_from_sha256"] != sha(data), where,
                             "masked_from_sha256 %s is not the SHA-256 of another copy" % entry["masked_from_sha256"])
            if "guest_sha256" in entry:
                same = sha(data) == entry["guest_sha256"]
                report.check(entry.get("equal_to_guest") is same, where, "equal_to_guest %s, but the copy's SHA-256 is "
                             "%sthe guest file's" % (entry.get("equal_to_guest"), "" if same else "not "))
            if "guest_sha256_prefix" in entry:
                same = sha(data).startswith(entry["guest_sha256_prefix"])
                report.check(entry.get("prefix_equal") is same and entry.get("equal_to_guest") is (None if same else False),
                             where, "prefix_equal %s and equal_to_guest %s, but the copy's SHA-256 %s with %s" % (
                                 entry.get("prefix_equal"), entry.get("equal_to_guest"),
                                 "starts" if same else "does not start", entry["guest_sha256_prefix"]))
            if "guest_listing" in entry:
                listing = entry["guest_listing"]
                command = folder.jsonl(listing["file"])[listing["command"]]
                guest = "/tmp/lwfc-%s/%s" % (run, PurePosixPath(name).name.removesuffix(".gz"))
                size = listed_sizes(command.get("command", ""), command.get("stdout", "")).get(guest)
                report.check(size == entry.get("guest_bytes"), where, "the guest listed %s with %s bytes, the manifest "
                             "says %s" % (guest, size, entry.get("guest_bytes")))
                if entry.get("equal_to_guest"):
                    report.check(size == len(data), where, "equal to the guest file, but not of its size")


# ------------------------------------------------------------------------------------------- figures of the README
def gather(folder, tree, manifest, records):
    """Every figure the README states, computed from the files (a missing piece raises Bad or one of ERRORS)."""
    F = {"manifest": manifest}
    pushes = manifest["pushes"]
    F["n_pushes"] = len(pushes)
    unames = {" ".join(records[p["push"]]["steps"][0]["output"].split()) for p in pushes}
    F["uname"] = unames.pop() if len(unames) == 1 else "(differs between the records)"
    images = {json.dumps(records[p["push"]]["image"], sort_keys=True) for p in pushes}
    F["image"] = json.loads(images.pop()) if len(images) == 1 else None
    F["dates"] = (records[pushes[0]["push"]]["started_utc"][:10], records[pushes[-1]["push"]]["started_utc"][:10])
    rows = []
    for p in pushes:
        record = records[p["push"]]
        same = next((q["push"] for q in pushes if q["push"] < p["push"] and q["sha256"] == p["sha256"]), None)
        value, how = console_id(folder, p)
        before, after = record["steps"][3], record["steps"][-1]
        rows.append(dict(push=p["push"], record=PurePosixPath(p["record"]).name, addons=names(p)[2:], same_as=same,
                         bytes=record["policy"]["bytes"], id=record["policy"]["policy_id"], file=record["policy"]["file"],
                         sha256=record["policy"]["sha256"], roundtrip=record["policy"]["roundtrip_sha256"],
                         before=before["policy_id"], before_output=before["output"], after=after["policy_id"],
                         after_exit=after["exit"], after_output=after.get("output", ""), console=hex_id(value), how=how))
    F["pushes"] = rows
    # the session's order, from the timeline: the push in force when each run started, the pushes made while a run's
    # set ran, and the push before the normal-use batches
    in_force, places, current, normal_after = {}, collections.defaultdict(list), None, None
    for index, event in enumerate(manifest["timeline"]):
        kind = event.get("event")
        if kind in ("boot", "reboot"):
            current = None
        elif kind == "push":
            current = event["push"]
        elif kind == "run":
            in_force.setdefault(event["run"], current)
            places[event["run"]].append(index)
        elif kind == "normal-use":
            normal_after = current
    at = {index: e["push"] for index, e in enumerate(manifest["timeline"]) if e.get("event") == "push"}
    F["order"] = dict(in_force=in_force, normal_after=normal_after, during={
        run: [at[i] for i in sorted(at) if spots[0] < i < spots[-1]] for run, spots in places.items()})
    # checkpoint A: what the console saved after push 1
    F["saved_utc"] = folder.text("checkpoint-a/saved-utc.txt").rstrip("\n")
    F["console_line"] = folder.text("checkpoint-a/secpol-Q.txt").rstrip("\n")
    table = pidin_tables(folder.text("checkpoint-a/pidin-types.txt"))[0]
    F["cpA_pidin"] = (len(table), sum(1 for row in table if row[1] == "-"))
    F["cpA_fatal"] = [m.groups() for m in re.finditer(r"(?m)^\w{3} \d\d (\d\d:\d\d:\d\d\.\d{3})\s.*sshd-session\[[^\]]*\]: "
                                                      r"fatal: (.*)$", folder.text("checkpoint-a/slog2info.txt.gz"))]
    slogs = [folder.text(n) for n in ("checkpoint-a/slog2info.txt.gz", "smoke-2/slog2info.txt.gz")]
    F["iousb"] = tuple(text.count("IOUSB rw connect failed") for text in slogs)
    F["markers"] = (sum(t.count("<ipv4>") for t in slogs), sum(t.count("<fingerprint>") for t in slogs))
    F["masked"] = tuple(sum(len(MASKED[key].findall(t)) for t in slogs) for key in ("DUID", "IAID"))
    # checkpoint A: ten minutes of normal use
    batches = folder.jsonl("checkpoint-a/normal-use.jsonl")
    lines = [b["stdout"].split("\n") for b in batches]
    seconds = [b["host_ns_since_start"] / 1e9 for b in batches]
    spacing = round(statistics.median(b - a for a, b in zip(seconds, seconds[1:])))
    F["cpA"] = dict(
        n=len(batches), ssh_ok=sum(b["ssh_exit"] == 0 for b in batches),
        ssh_ms=(number(min(b["ssh_ms"] for b in batches)), number(max(b["ssh_ms"] for b in batches))),
        scp_equal=sum(b["scp_round_trip_equal"] is True for b in batches), stderr_empty=sum(b["stderr"] == "" for b in batches),
        first=collections.Counter(line[0] for line in lines).most_common(1)[0],
        fatal=collections.Counter(line[9] for line in lines).most_common(1)[0],
        dates=(lines[0][1], lines[-1][1]),
        boot=collections.Counter(re.search(r"BootTime:(.*)$", line[3]).group(1) for line in lines).most_common(1)[0],
        processor=sum([x.split(":")[0] for x in line if x.startswith("Processor")] == ["Processor1"] for line in lines),
        freemem=re.search(r"FreeMem:(\S+)", lines[0][3]).group(1),
        start=(seconds[0], seconds[-1]), spacing=spacing,
        deviation=max(abs(s - round(s / spacing) * spacing) for s in seconds),
        cpu=(batches[0]["vbox_cpu_s_before"], batches[-1]["vbox_cpu_s_after"]),
        cpu_monotone=all(b["vbox_cpu_s_before"] <= b["vbox_cpu_s_after"] for b in batches) and all(
            a["vbox_cpu_s_after"] <= b["vbox_cpu_s_before"] for a, b in zip(batches, batches[1:])))
    # the three starts of the set
    runs = {}
    for run in ("smoke-1", "smoke-2", "control-1"):
        commands = folder.jsonl(run + "/commands.jsonl")
        events = lwfc_lines(folder.text(run + "/super.out"))
        last = commands[-1]["stdout"].split("\n")
        after = last.index("---") if "---" in last else next(i for i, line in enumerate(last) if " END " in line)
        runs[run] = dict(
            commands=commands, events=events, left=last[after + 1],
            queries=[c["stdout"].split("\n")[0] for c in commands if c["command"].startswith("secpol -Q")],
            start=re.search(r"nohup ((?:on -T \S+ )?/system/bin/lwfc_super .*?--duration-s \d+)",
                            "\n".join(c["command"] for c in commands)).group(1),
            shell=re.search(r"SHELL_PID (\d+)", "\n".join(c["stdout"] for c in commands)),
            super_pid=next(e["pid"] for e in events if e["event"] == "START"),
            refused=next(e["fields"]["refused"] for e in events if e["event"] == "STOP" and e["kind"] == "TRAFFIC"),
            stopped=[e["name"] for e in events if e["kind"] == "SUPER" and e["event"] == "STOP"],
            exits=[e["fields"].get("status") for e in events if e["kind"] == "SUPER" and e["event"] == "EXIT"],
            ready=[e for e in events if e["event"] == "READY"])
    F["runs"] = runs
    s1, s2, c1 = runs["smoke-1"], runs["smoke-2"], runs["control-1"]
    reset = next(i for i, e in enumerate(s1["events"]) if e["event"] == "RESET")
    spawns = {e["pid"]: int(e["fields"]["attempt"]) for e in s1["events"] if e["event"] == "SPAWN" and e["name"] == "lwfc_gw"}
    errors = [(i, e["pid"]) for i, e in enumerate(s1["events"]) if e["event"] == "ERROR" and e["raw"] == "socket,errno=1"]
    s2_slog = folder.text("smoke-2/slog2info.txt.gz")
    F["s1"] = dict(
        lockdown=next(e["fields"] for e in s1["events"] if e["event"] == "LOCKDOWN"),
        ready=[e["name"] for e in s1["events"][:reset] if e["event"] == "READY"],
        errors_before=[spawns[pid] for i, pid in errors if i < reset], errors_after=[spawns[pid] for i, pid in errors if i > reset],
        out_of_service=[e["fields"].get("clear_with") for e in s1["events"] if e["event"] == "OUT_OF_SERVICE"],
        latches=s1["events"][reset]["fields"]["latches_cleared"],
        rejected_before={int(p) for p in REJECTED.findall(s1["commands"][1]["stdout"])} & {p for i, p in errors if i < reset},
        rejected_after={int(p) for p in REJECTED.findall(s2_slog)} & {p for i, p in errors if i > reset},
        pidin=pidin_tables(s1["commands"][2]["stdout"])[0])
    gw2 = next(e for e in s2["events"] if e["event"] == "READY" and e["name"] == "lwfc_gw")
    death = next(e for e in s2["events"] if e["event"] == "DEATH")
    respawn = next(e for e in s2["events"] if e["event"] == "SPAWN" and e["name"] == death["name"] and e["ms"] >= death["ms"])
    kill = re.search(r"kill -(\d+) (\d+)", s2["commands"][2]["command"])
    F["s2"] = dict(
        ready=[e["name"] for e in s2["events"] if e["event"] == "READY" and e["ms"] < death["ms"]], gw=gw2["fields"],
        gw_pid=gw2["pid"],
        pidin=pidin_tables(s2["commands"][0]["stdout"])[0], pidin_after=pidin_tables(s2["commands"][2]["stdout"])[0],
        gw_rejected=[p for p in REJECTED.findall(s2_slog + "\n" + s2["commands"][0]["stdout"]) if int(p) == gw2["pid"]],
        probes=sections(s2["commands"][1]["stdout"]), probe_refusals=s2["commands"][1]["stderr"].splitlines(),
        estop=dict(re.findall(r"(estop_exit|resume_exit)=(\d+)", s2["commands"][2]["stdout"])),
        ops=[(e["fields"].get("reason"), e["fields"].get("result")) for e in s2["events"] if e["event"] == "OP"],
        kill=(int(kill.group(1)), int(kill.group(2))), death=death, respawn=respawn,
        respawn_ready=any(e["event"] == "READY" and e["pid"] == respawn["pid"] for e in s2["events"]))
    F["c1"] = dict(ready_count=c1["commands"][1]["stdout"].split("\n")[1], pidin=pidin_tables(c1["commands"][1]["stdout"])[0],
                   probes=sections(c1["commands"][1]["stdout"]))
    F["ready_uid"] = collections.Counter(e["fields"].get("uid") for run in runs.values() for e in run["ready"])
    # the third sshd add-on's user and group
    v3 = lf(tree.read(manifest["sources"]["sshd-privsep.secpol"]["path"]) or b"").decode("ascii", "replace")
    F["v3"] = (re.findall(r"setgid: (\d+)", v3), re.findall(r"setuid: (\d+)", v3))
    # the registered runs of results/lwfc, which ran without a policy
    run_names, refusals = registered_runs(tree), {}
    for run in run_names:
        text = (tree.read("results/lwfc/%s/controller/slog2info.txt" % run) or b"").decode("utf-8", "replace")
        pid = re.search(r"lwfc_super (\d+) supervises run %s\b" % re.escape(run), text)
        refusals[run] = [(kind, size) for kind, size, sender in REFUSED.findall(text) if pid and sender == pid.group(1)]
    F["registered"] = dict(runs=len(run_names), refused=sum(bool(v) for v in refusals.values()),
                           kinds=sorted({k for v in refusals.values() for k in v}),
                           missing=[run for run, found in refusals.items() if not found])
    F["guest_files"] = [e for item in manifest["runs"] for e in item["files"] if "guest_sha256" in e or "guest_sha256_prefix" in e]
    return F


def claims(F):
    """[(name, text, error)] of every README claim, rendered from the figures; text is None when it cannot be."""
    out = []

    def claim(name):
        def render(function):
            try:
                out.append((name, function(), None))
            except ERRORS as exc:
                out.append((name, None, "%s: %s" % (type(exc).__name__, exc)))
            return function
        return render

    @claim("registered-runs")
    def _():
        return "the %d registered runs" % F["registered"]["runs"]

    @claim("identity")
    def _():
        return "`%s` before every push (`uname -s`, `-r`, `-m` and `-n` in all %d push records)" % (F["uname"], F["n_pushes"])

    @claim("pidin-info")
    def _():
        a = F["cpA"]
        return ("the first three lines of `pidin info`, all that each batch printed (`head -n 3`), named `Processor1` in "
                "%d of %d batches and reported `FreeMem:%s` at the first" % (a["processor"], a["n"], a["freemem"]))

    @claim("image")
    def _():
        image = F["image"]
        return ("all %d push records name the same preparation (`prepared_sha256` `%s`) and build receipt "
                "(`build_receipt_sha256` `%s`), with `autostart` %s" % (
                    F["n_pushes"], image["prepared_sha256"], image["build_receipt_sha256"], str(image["autostart"]).lower()))

    @claim("dates")
    def _():
        return "on %s and %s (host UTC)" % F["dates"]

    @claim("pushes-table")
    def _():
        lines = ["| Push | Record in `pushes/` | Add-ons after the two base texts | Bytes | Policy id | `secpol -Q` before "
                 "| After the push |", "|---:|---|---|---:|---|---|---|"]
        for p in F["pushes"]:
            addons = ("as push %d" % p["same_as"] if p["same_as"] else
                      ", ".join("`%s`" % a for a in p["addons"]) if p["addons"] else "none")
            after = ("`%s`" % p["after"] if p["after_exit"] == 0 else "ssh exit %s; console%s: `%s`" % (
                p["after_exit"], " (transcribed)" if p["how"] == "transcribed" else "", p["console"]))
            lines.append("| %d | `%s` | %s | %d | `%s` | `%s` | %s |" % (
                p["push"], p["record"], addons, p["bytes"], p["id"], p["before"], after))
        return "\n".join(lines)

    @claim("digests-table")
    def _():
        lines = ["| Push | File | SHA-256 of the file and of the copy read back from the guest |", "|---:|---|---|"]
        for p in F["pushes"]:
            digest = "`%s`" % p["sha256"] if p["roundtrip"] == p["sha256"] else "`%s`, read back `%s`" % (p["sha256"], p["roundtrip"])
            lines.append("| %d | `%s` | %s |" % (p["push"], p["file"], digest))
        return "\n".join(lines)

    @claim("sources-table")
    def _():
        lines = ["| Text | Repository path | LF bytes | LF SHA-256 | Pushes |", "|---|---|---:|---|---|"]
        for name, source in F["manifest"]["sources"].items():
            used = [p["push"] for p in F["manifest"]["pushes"] if name in names(p)]
            branch = " (branch %s)" % source["branch"] if source.get("branch") else ""
            lines.append("| `%s` | `%s`%s | %d | `%s` | %s |" % (
                name, source["path"], branch, source["bytes_lf"], source["sha256_lf"], ranges(used)))
        return "\n".join(lines)

    @claim("login-failed-pushes")
    def _():
        return "pushes %s" % ranges([p["push"] for p in F["pushes"] if p["after_exit"] == lwfc_image.SSH_FAILED])

    # Every push number of the README is part of a claim: the headings of the session list say what each push added
    # to the previous one's texts, and the phrases below name pushes from the timeline and the records.
    def heading(index):
        p, previous = F["pushes"][index], F["pushes"][index - 1]["addons"] if index else []
        if p["same_as"]:
            return "**Push %d**: the file of push %d once more" % (p["push"], p["same_as"])
        if not p["addons"]:
            return "**Push %d**, the two base texts alone" % p["push"]
        added = ", ".join("`%s`" % a for a in p["addons"] if a not in previous)
        return "**Push %d**, %s %s" % (p["push"], "with" if set(previous) - set(p["addons"]) else "adding", added)

    for index in range(len(F["pushes"])):
        claim("push-%d-heading" % F["pushes"][index]["push"])(lambda index=index: heading(index))

    @claim("floor-push")
    def _():
        variant = F["manifest"]["policy_floor_receipt"]["variant"]
        return "the file of push %d is that receipt's `%s`" % (
            next(p["push"] for p in F["manifest"]["pushes"] if p.get("policy_floor_variant") == variant), variant)

    @claim("push-5-replaced")
    def _():
        p = F["pushes"][4]
        if p["after"] != p["id"]:
            return "push %d did not read its own policy after it" % p["push"]
        return "`secpol -Q` read the policy of push %d before and the new one after" % [
            q["push"] for q in F["pushes"][:4] if q["id"] == p["before"]][-1]

    @claim("smoke-1-under")
    def _():
        return "the set started under the policy of push %d" % F["order"]["in_force"]["smoke-1"]

    @claim("smoke-1-type")
    def _():
        return "took its type under the policy of push %d" % F["order"]["in_force"]["smoke-1"]

    @claim("smoke-2-under")
    def _():
        return "a new set under the policy of push %d" % F["order"]["in_force"]["smoke-2"]

    @claim("push-while-run")
    def _():
        return "while the set of %s ran" % words(run for run, pushes in F["order"]["during"].items() if pushes)

    @claim("console-file")
    def _():
        return "what the console saved after push %d" % next(
            p["push"] for p in F["manifest"]["pushes"] if (p.get("console") or {}).get("file"))

    @claim("console-transcribed")
    def _():
        return "The console lines after %s are transcriptions" % words(
            "push %d" % p["push"] for p in F["manifest"]["pushes"] if (p.get("console") or {}).get("lines"))

    @claim("normal-use-after")
    def _():
        return "the normal-use batches after push %d" % F["order"]["normal_after"]

    @claim("push-1-before")
    def _():
        return "`secpol -Q` before the push read `%s`" % F["pushes"][0]["before_output"]

    @claim("push-1-after")
    def _():
        return "the next SSH login, `secpol -Q` after the push, exited %s" % F["pushes"][0]["after_exit"]

    @claim("saved-utc")
    def _():
        return "at `%s` guest UTC (`checkpoint-a/saved-utc.txt`)" % F["saved_utc"]

    @claim("console-capture")
    def _():
        return "`%s` (`checkpoint-a/secpol-Q.txt`)" % F["console_line"]

    @claim("checkpoint-a-pidin")
    def _():
        return "`pidin -f a_n` listed %d processes, %d of them without a type (`checkpoint-a/pidin-types.txt`)" % F["cpA_pidin"]

    @claim("sshd-fatal")
    def _():
        messages = {message for _, message in F["cpA_fatal"]}
        return "%d sshd-session lines `fatal: %s`, at %s guest UTC" % (
            len(F["cpA_fatal"]), messages.pop() if len(messages) == 1 else "(several messages)",
            words(t for t, _ in F["cpA_fatal"]))

    @claim("push-2-before")
    def _():
        return "push 2 read `%s` before it" % F["pushes"][1]["before_output"]

    @claim("console-2")
    def _():
        return "`%s` and `%s`" % tuple(F["manifest"]["pushes"][1]["console"]["lines"])

    @claim("console-3")
    def _():
        return "`%s` and `%s`" % tuple(F["manifest"]["pushes"][2]["console"]["lines"])

    @claim("v3-ability")
    def _():
        gid, uid = F["v3"]
        return "`setgid: %s` and `setuid: %s`" % (words(gid), words(uid))

    @claim("push-4-after")
    def _():
        return "`secpol -Q` after the push, over a new SSH login, read `%s`" % F["pushes"][3]["after_output"]

    @claim("normal-use-minutes")
    def _():
        minutes = round((F["cpA"]["start"][1] - F["cpA"]["start"][0]) / 60)  # host monotonic, first to last batch
        return "**Checkpoint A**, %s minutes of normal use" % (
            NUMBER_WORDS[minutes] if minutes < len(NUMBER_WORDS) else str(minutes))

    @claim("normal-use-batches")
    def _():
        a = F["cpA"]
        return ("%d batches, started at %.3f s to %.3f s on the host monotonic clock (`host_ns_since_start`), each within "
                "%.3f s of a multiple of %d s" % (a["n"], a["start"][0], a["start"][1], a["deviation"], a["spacing"]))

    @claim("normal-use-ssh")
    def _():
        a = F["cpA"]
        return "ssh exited 0 in %d of %d batches (%s to %s ms)" % (a["ssh_ok"], a["n"], a["ssh_ms"][0], a["ssh_ms"][1])

    @claim("normal-use-scp")
    def _():
        return "the copy came back equal in %d of %d" % (F["cpA"]["scp_equal"], F["cpA"]["n"])

    @claim("normal-use-stderr")
    def _():
        return "stderr was empty in %d of %d" % (F["cpA"]["stderr_empty"], F["cpA"]["n"])

    @claim("normal-use-policy")
    def _():
        line, count = F["cpA"]["first"]
        return "read `%s` in %d of %d" % (line, count, F["cpA"]["n"])

    @claim("normal-use-fatal")
    def _():
        value, count = F["cpA"]["fatal"]
        return "was `%s` in %d of %d" % (value, count, F["cpA"]["n"])

    @claim("normal-use-date")
    def _():
        return "from `%s` to `%s`" % F["cpA"]["dates"]

    @claim("normal-use-boot")
    def _():
        boot, count = F["cpA"]["boot"]
        return "`BootTime:%s` in %d of %d batches" % (boot, count, F["cpA"]["n"])

    @claim("normal-use-cpu")
    def _():
        before, after = F["cpA"]["cpu"]
        if not F["cpA"]["cpu_monotone"]:
            return "host CPU readings that go backwards"
        return "from %s s before the first batch to %s s after the last: %.1f s" % (number(before), number(after), after - before)

    @claim("smoke-1-policy")
    def _():
        queries = F["runs"]["smoke-1"]["queries"]
        return "`%s` before the start and again before push %d" % (queries[0], F["order"]["during"]["smoke-1"][0]) if (
            queries[1:] == queries[:1]) else "differing ids"

    @claim("smoke-1-start")
    def _():
        return "`%s`" % F["runs"]["smoke-1"]["start"]

    @claim("smoke-1-lockdown")
    def _():
        lockdown = F["s1"]["lockdown"]
        return "`denied_root_abilities=%s` and `result=%s`" % (lockdown["denied_root_abilities"], lockdown["result"])

    @claim("smoke-1-ready")
    def _():
        ready = F["s1"]["ready"]
        return "`READY` from %s, none from %s" % (words(r for r in ROLES if r in ready), words(r for r in ROLES if r not in ready))

    @claim("smoke-1-gw")
    def _():
        s = F["s1"]
        return "`ERROR lwfc_gw <pid> socket,errno=1` at attempts %s, then `OUT_OF_SERVICE` with `clear_with=%s`" % (
            words(s["errors_before"]), s["out_of_service"][0])

    @claim("smoke-1-rejected")
    def _():
        return "for each of those %d pids" % len(F["s1"]["rejected_before"])

    @claim("smoke-1-pidin")
    def _():
        rows = F["s1"]["pidin"]
        typed = [r for r in rows if r[1] == "lwfc_t"]
        gw = sum(r[2].endswith("lwfc_gw") for r in typed)
        return "listed %d processes of type `lwfc_t`, %s of them lwfc_gw, and %s without a type" % (
            len(typed), "none" if gw == 0 else gw, " and ".join("`%s`" % r[2] for r in rows if r[1] == "-"))

    @claim("smoke-1-reset")
    def _():
        return "`RESET` with `latches_cleared=%s`" % F["s1"]["latches"]

    @claim("smoke-1-respawn")
    def _():
        s = F["s1"]
        return "spawned again at attempts %s, and io-sock rejected each of those %d pids for network/jailroot again" % (
            words(s["errors_after"]), len(s["rejected_after"]))

    @claim("smoke-1-stop")
    def _():
        run = F["runs"]["smoke-1"]
        exits = "each with `EXIT` and `status=exit:0`" if set(run["exits"]) == {"exit:0"} else "with other exits"
        return "stopped %s in that order, %s, then `END`; `pidin -f a_n | grep -c lwfc_` printed `%s`" % (
            words(run["stopped"]), exits, run["left"])

    @claim("start-pids")
    def _():
        s1, s2 = F["runs"]["smoke-1"], F["runs"]["smoke-2"]
        return "%s and %d in smoke-1, %s and %d in smoke-2" % (
            s1["shell"].group(1), s1["super_pid"], s2["shell"].group(1), s2["super_pid"])

    @claim("smoke-2-policy")
    def _():
        return "`%s` before the start" % F["runs"]["smoke-2"]["queries"][0]

    @claim("smoke-2-duration")
    def _():
        return "`%s`" % re.search(r"--duration-s \d+", F["runs"]["smoke-2"]["start"]).group(0)

    @claim("smoke-2-ready")
    def _():
        ready = F["s2"]["ready"]
        return "`READY` from all %d children" % len(ready) if sorted(ready) == sorted(ROLES) else "`READY` from %s" % words(ready)

    @claim("smoke-2-gw")
    def _():
        return "`udp_port=%s,bind=%s`" % (F["s2"]["gw"]["udp_port"], F["s2"]["gw"]["bind"])

    @claim("smoke-2-pidin")
    def _():
        return "listed %d processes of type `lwfc_t`" % sum(r[1] == "lwfc_t" for r in F["s2"]["pidin"])

    @claim("smoke-2-gw-accepted")
    def _():
        found = len(F["s2"]["gw_rejected"])
        return "%s smoke-2's lwfc_gw (pid %d)" % (
            "no io-sock rejection names" if found == 0 else "%d io-sock rejections name" % found, F["s2"]["gw_pid"])

    @claim("smoke-2-probes")
    def _():
        parts = []
        for label, lines, codes in F["s2"]["probes"]:
            table = " with the table" if any(line.startswith(TABLE_HEADER) for line in lines) else ""
            parts.append("%s: `exit=%s`%s" % (label, codes.get("exit"), table))
        return "; ".join(parts)

    @claim("smoke-2-refusals")
    def _():
        refused = sum(codes.get("exit") == 1 for _, _, codes in F["s2"]["probes"])
        return "stderr holds %d lines `%s`, one for each of the %d probes that exited 1" % (
            sum(line == PROBE_REFUSAL for line in F["s2"]["probe_refusals"]), PROBE_REFUSAL, refused)

    @claim("smoke-2-estop")
    def _():
        e = F["s2"]["estop"]
        accepted = [reason for reason, result in F["s2"]["ops"] if result == "ACCEPTED"]
        return "(`estop_exit=%s`, `resume_exit=%s`): lwfc_traffic logged `OP` with `result=ACCEPTED` for %s" % (
            e.get("estop_exit"), e.get("resume_exit"), words(accepted))

    @claim("smoke-2-kill")
    def _():
        return "`kill -%d` of the door cell (pid %d)" % F["s2"]["kill"]

    @claim("smoke-2-respawn")
    def _():
        s = F["s2"]
        typed = [r for r in s["pidin_after"] if r[1] == "lwfc_t"]
        new = [r for r in typed if r[0] == s["respawn"]["pid"]]
        return ("`DEATH` of `%s` with `status=%s`, then `SPAWN` with `attempt=%s` and %s; `pidin -f a_n` listed the new "
                "pid %s as `lwfc_t`, %d processes of type `lwfc_t` in all" % (
                    s["death"]["name"], s["death"]["fields"].get("status"), s["respawn"]["fields"].get("attempt"),
                    "`READY`" if s["respawn_ready"] else "no `READY`", s["respawn"]["pid"] if new else "(none)", len(typed)))

    @claim("smoke-2-stop")
    def _():
        return "`END`, and `pidin -f a_n | grep -c lwfc_` printed `%s`" % F["runs"]["smoke-2"]["left"]

    @claim("control-1-policy")
    def _():
        return "`secpol -Q` read `%s`" % F["runs"]["control-1"]["queries"][0]

    @claim("control-1-start")
    def _():
        return "`%s`" % F["runs"]["control-1"]["start"]

    @claim("control-1-ready")
    def _():
        rows = F["c1"]["pidin"]
        return "`grep -c READY` counted %s, and `pidin -f a_n` listed %d LWFC processes, %d of them without a type" % (
            F["c1"]["ready_count"], sum("lwfc_" in r[2] for r in rows), sum("lwfc_" in r[2] and r[1] == "-" for r in rows))

    @claim("control-1-uid-732")
    def _():
        label, lines, codes = next(s for s in F["c1"]["probes"] if s[0].startswith("on -u 732:732"))
        return "`on -u 732:732 cat /dev/lwfc/fleet` exited %d (`cat_exit=%d`)" % (codes["cat_exit"], codes["cat_exit"])

    @claim("control-1-stop")
    def _():
        return "`END`, `%s` left" % F["runs"]["control-1"]["left"]

    @claim("refused-zero")
    def _():
        values = {F["runs"][run]["refused"] for run in ("smoke-1", "smoke-2", "control-1")}
        return "`refused=%s` in smoke-1, smoke-2 and control-1" % values.pop() if len(values) == 1 else "different counts"

    @claim("registered-refusal")
    def _():
        r = F["registered"]
        kind = r["kinds"][0] if len(r["kinds"]) == 1 else ("(several)", "(several)")
        return ("in `controller/slog2info.txt` of %d of the %d registered runs, each at least once: `refused a system "
                "message: type %s, %s bytes from pid <lwfc_super>`" % (r["refused"], r["runs"], kind[0], kind[1]))

    @claim("uid-0")
    def _():
        counts = F["ready_uid"]
        return "all %d `READY` lines of the three runs report `uid=%s`" % (
            sum(counts.values()), "0" if set(counts) == {"0"} else "(several)")

    @claim("iousb")
    def _():
        return "(%d in checkpoint A's slog2 capture, %d in smoke-2's)" % F["iousb"]

    @claim("redaction-table")
    def _():
        lines = ["| Committed copy | Bytes (uncompressed) | Raw SHA-256 of the guest's file | Equal to it |",
                 "|---|---:|---|---|"]
        for e in F["guest_files"]:
            if "guest_sha256" in e:
                digest, equal = "`%s`" % e["guest_sha256"], "yes" if e["equal_to_guest"] else "no: redacted"
            else:
                size = len(e["guest_sha256_prefix"])
                digest = "`%s` (only the first %d hex digits were noted)" % (e["guest_sha256_prefix"], size)
                equal = "the first %d hex digits are" % size if e["prefix_equal"] else "no: redacted"
            lines.append("| `%s` | %d | %s | %s |" % (e["file"], e["bytes"], digest, equal))
        return "\n".join(lines)

    @claim("redaction-size")
    def _():
        e = next(e for e in F["guest_files"] if e["file"] == "smoke-2/slog2info.txt.gz")
        return "was %d bytes on the guest (`ls -l` in `smoke-2/commands.jsonl`) and is %d bytes after redaction" % (
            e["guest_bytes"], e["bytes"])

    @claim("redaction-markers")
    def _():
        return "%d `<ipv4>` and %d `<fingerprint>` markers" % F["markers"]

    @claim("redaction-link-layer")
    def _():
        return "masked every hex digit of the %d `DUID` and %d `IAID` values as `x`" % F["masked"]

    return out


def check_readme(folder, rendered, runs, report):
    """Each claim word for word; no digit outside a claim, a name, a commit or a product name (a push number counts
    only inside a claim, and a token that looks like a digest in either case is no name); and every run name (smoke-N,
    control-N) a run of the manifest."""
    try:
        text = folder.text("README.md")
    except Bad as exc:
        report.fail("README", str(exc))
        return
    covered = bytearray(len(text))

    def cover(start, end):
        covered[start:end] = b"\x01" * (end - start)

    for name, claim, error in rendered:
        if claim is None:
            report.fail("README", "claim %s cannot be rendered from the files (%s)" % (name, error))
        elif claim not in text:
            report.fail("README", "claim %s is not in README.md: %r" % (name, claim))
        else:
            start = text.find(claim)
            while start >= 0:
                cover(start, start + len(claim))
                start = text.find(claim, start + 1)
    for phrase in PRODUCTS:
        for m in re.finditer(re.escape(phrase) + r"(?![0-9]|\.[0-9])", text):
            cover(m.start(), m.end())
    for m in RUN_NAME.finditer(text):
        report.check(m.group() in runs, "README", "line %d: %s is not a run of the manifest" % (
            text.count("\n", 0, m.start()) + 1, m.group()))
    for m in re.finditer(r"\b(?:%s)\b" % "|".join(COMMITS), text):
        cover(m.start(), m.end())
    for m in NAME.finditer(text):
        if not HEXLIKE.fullmatch(m.group()):
            cover(m.start(), m.end())
    for m in re.finditer(r"[0-9]+", text):
        if not all(covered[m.start():m.end()]):
            report.fail("README", "line %d: a figure outside every claim: %r" % (
                text.count("\n", 0, m.start()) + 1, text[max(0, m.start() - 30):m.end() + 10]))


# ---------------------------------------------------------------------------------------------------- compile
def find_tool():
    """(path, how it was found) of secpolcompile, or (None, None), looked for as compile_policy.py looks for it."""
    files = ("secpolcompile.exe", "secpolcompile")
    if os.environ.get("QNX_HOST"):
        for name in files:
            candidate = Path(os.environ["QNX_HOST"]) / "usr" / "bin" / name
            if candidate.is_file():
                return candidate, "QNX_HOST"
    on_path = shutil.which("secpolcompile")
    if on_path:
        return Path(on_path), "PATH"
    host = {"win32": "win64", "linux": "linux"}.get(sys.platform)
    if host:
        for name in files:
            candidate = Path.home() / "qnx800" / "host" / host / "x86_64" / "usr" / "bin" / name
            if candidate.is_file():
                return candidate, "the default SDP 8.0 folder in the home folder"
    return None, None


def recompile(manifest, records, texts, report, require):
    """Each pushed policy compiled twice from the source texts, in a temporary folder; compared with its record."""
    def skip(message):
        if require:
            report.fail("compile", message)
        else:
            report.note("compile: " + message)

    tool, found_by = find_tool()
    if tool is None:
        skip("SKIPPED, secpolcompile of the QNX SDP 8.0 was not found ($QNX_HOST/usr/bin, PATH, qnx800 in the home "
             "folder): the pushed policies were not compiled again")
        return
    missing = sorted({s for p in manifest["pushes"] for s in names(p)} - set(texts))
    if missing:
        skip("SKIPPED, %s could not be read (see the source lines): the pushed policies were not compiled again" %
             ", ".join(missing))
        return
    for push in manifest["pushes"]:
        where, record, argv, outputs = "compile push %d" % push["push"], records.get(push["push"]), push["argv"], []
        for _ in range(2):
            with tempfile.TemporaryDirectory(prefix="lwfc-dev-guest-") as tmp:
                for name in names(push):
                    (Path(tmp) / name).write_bytes(texts[name])
                done = subprocess.run([str(tool)] + argv[1:], cwd=tmp, stdin=subprocess.DEVNULL, capture_output=True,
                                      timeout=120)
                if done.returncode in LICENCE_EXITS:
                    skip("SKIPPED, secpolcompile stopped at its licence check (exit %d)" % done.returncode)
                    return
                out = Path(tmp) / argv[argv.index("-o") + 1]
                outputs.append(out.read_bytes() if done.returncode == 0 and out.is_file() else None)
        if not report.check(None not in outputs and outputs[0] == outputs[1], where, "the two compiles failed or differ"):
            continue
        found = (len(outputs[0]), sha(outputs[0]), hex_id(lwfc_image.compiled_policy_id(outputs[0])))
        want = (record["policy"]["bytes"], record["policy"]["sha256"], record["policy"]["policy_id"]) if record else None
        report.check(found == want, where, "compiled %d bytes, SHA-256 %s, policy id %s; the record has %s" % (found + (want,)))
    report.note("compile: %d pushed policies compiled twice each from the source texts with %s (found by %s) and "
                "compared with their records" % (len(manifest["pushes"]), tool.name, found_by))


# --------------------------------------------------------------------------------------------------------- main
def run_checks(tree, compile_=False, require=False):
    report, folder = Report(), Folder(tree)
    check_sums(folder, report)
    check_privacy(folder, report)
    try:
        manifest = folder.json("manifest.json")
    except Bad as exc:
        report.fail("manifest", str(exc))
        return report
    report.check((manifest.get("schema"), manifest.get("label")) == (SCHEMA, lwfc_image.LABEL), "manifest",
                 "schema or label is not %s, %r" % (SCHEMA, lwfc_image.LABEL))
    report.check(manifest.get("guest", {}).get("has_address") is False, "manifest", "guest.has_address must be false")
    records = load_records(folder, manifest, report)
    texts = check_sources(tree, manifest, report)
    for step in (lambda: check_receipt(tree, manifest, report), lambda: check_pushes(manifest, records, report),
                 lambda: check_timeline(folder, manifest, records, report), lambda: check_runs(folder, manifest, report)):
        try:
            step()
        except (Bad,) + ERRORS as exc:
            report.fail("manifest", "%s: %s" % (type(exc).__name__, exc))
    try:
        figures = gather(folder, tree, manifest, records)
    except (Bad,) + ERRORS as exc:
        report.fail("README", "the figures cannot be read from the files: %s: %s" % (type(exc).__name__, exc))
    else:
        check_readme(folder, claims(figures), {item.get("run") for item in manifest.get("runs", [])}, report)
        registered = figures["registered"]
        report.check(registered["runs"] > 0 and not registered["missing"], "registered runs",
                     "no refused 0x106 system message from lwfc_super in %s" % registered["missing"])
    if compile_:
        recompile(manifest, records, texts, report, require)
    return report


# ------------------------------------------------------------------------------------------------ the negatives
def resummed(tree, changes):
    """changes plus a SHA256SUMS that lists the changed folder, so that only the check aimed at can fail."""
    changed = tree.changed(changes)
    folder = Folder(changed)
    lines = ["%s  %s\n" % (sha(folder.raw(name)), name) for name in changed.listing(FOLDER) if name != SUMS]
    return {**changes, FOLDER + "/" + SUMS: "".join(lines).encode("ascii")}


def negative_cases(tree):
    """[(name, changes, the reason the check must name)]. Each change is made on an in-memory copy."""
    folder = Folder(tree)
    manifest = folder.json("manifest.json")
    records = {p["push"]: (p["record"], folder.json(p["record"])) for p in manifest["pushes"]}

    def path(name):
        return FOLDER + "/" + name

    def as_json(value):
        return (json.dumps(value, indent=1) + "\n").encode("utf-8")

    def record(number, edit):
        name, data = records[number]
        data = json.loads(json.dumps(data))
        edit(data)
        return resummed(tree, {path(name): as_json(data)})

    def changed_manifest(edit):
        data = json.loads(json.dumps(manifest))
        edit(data)
        return resummed(tree, {path("manifest.json"): as_json(data)})

    def text(name, old, new, sums=True):
        data = folder.raw(name).decode("utf-8")
        if old not in data:
            raise Bad("negative case: %r is not in %s" % (old, name))
        changes = {path(name): data.replace(old, new, 1).encode("utf-8")}
        return resummed(tree, changes) if sums else changes

    def gz(name, old, new):
        data = folder.text(name)
        if old not in data:
            raise Bad("negative case: %r is not in %s" % (old, name))
        return resummed(tree, {path(name): gzip.compress(data.replace(old, new, 1).encode("utf-8"), mtime=0)})

    def entry(m, name):
        return next(e for r in m["runs"] for e in r["files"] if e["file"] == name)

    def before_zero(r):
        r["steps"][3].update(output="policy id:0", policy_id="0x00000000")

    def smoke_2_slog_equal(m):
        entry(m, "smoke-2/slog2info.txt.gz")["equal_to_guest"] = True

    def masked_from_itself(m):
        found = entry(m, "checkpoint-a/slog2info.txt.gz")
        found["masked_from_sha256"] = found["sha256"]

    def push_3_source(m):
        m["pushes"][2]["sources"][2]["path"] = m["sources"]["sshd-privsep.secpol"]["path"]

    def console_2(m):
        m["pushes"][1]["console"]["lines"][0] = "policy id:1250f1ce"

    def push_5_late(m):
        m["timeline"].insert(13, m["timeline"].pop(12))

    def without(kind, **match):
        def edit(m):
            m["timeline"] = [e for e in m["timeline"] if not (e.get("event") == kind and all(
                e.get(key) == value for key, value in match.items()))]
        return edit

    def console_2_unplaced(m):
        console_2(m)
        without("console", push=2)(m)

    def console_1_twice(m):
        at = next(i for i, e in enumerate(m["timeline"]) if (e.get("event"), e.get("push")) == ("console", 1))
        m["timeline"].insert(at + 1, dict(m["timeline"][at]))

    def control_1_unlisted(m):
        m["runs"] = [r for r in m["runs"] if r["run"] != "control-1"]

    def jsonl(name, index, edit):
        rows = folder.jsonl(name)
        edit(rows[index])
        return resummed(tree, {path(name): "".join(json.dumps(row) + "\n" for row in rows).encode("utf-8")})

    def with_readme(changes, *pairs):
        new = readme
        for old, replacement in pairs:
            if old not in new:
                raise Bad("negative case: %r is not in README.md" % old)
            new = new.replace(old, replacement)
        return resummed(tree, {**changes, path("README.md"): new.encode("utf-8")})

    def policy_zero(row):
        row["stdout"] = "policy id:0\n" + row["stdout"].split("\n", 1)[1]

    def edited(name, edit):
        """A text file, or a .gz file's text, changed by edit(text); the change must change something."""
        data = folder.text(name)
        new = edit(data)
        if new == data:
            raise Bad("negative case: the edit of %s changes nothing" % name)
        new = new.encode("utf-8")
        return resummed(tree, {path(name): gzip.compress(new, mtime=0) if name.endswith(".gz") else new})

    def without_lines(needle):
        return lambda text: "\n".join(line for line in text.split("\n") if needle not in line)

    def first_line(test, change):
        """Change the first line for which test(line) holds."""
        def edit(text):
            lines = text.split("\n")
            at = next(i for i, line in enumerate(lines) if test(line))
            lines[at] = change(lines[at])
            return "\n".join(lines)
        return edit

    def in_field(field, edit):
        def change(row):
            row[field] = edit(row[field])
        return change

    def guest_bytes_of_copy(m):
        found = entry(m, "smoke-2/slog2info.txt.gz")
        found["guest_bytes"] = found["bytes"]

    def addons_swapped(m):
        push = m["pushes"][5]
        push["sources"][-2:] = push["sources"][-1:] + push["sources"][-2:-1]
        push["argv"][-2:] = push["argv"][-1:] + push["argv"][-2:-1]

    def unsorted_sums():
        lines = folder.raw(SUMS).decode("ascii").splitlines(True)
        return {path(SUMS): "".join(lines[1:2] + lines[:1] + lines[2:]).encode("ascii")}

    readme = folder.text("README.md")
    batch = folder.jsonl("checkpoint-a/normal-use.jsonl")[9]["batch"]
    smoke_1 = folder.jsonl("smoke-1/commands.jsonl")
    first_rejected = REJECTED.search(smoke_1[1]["stdout"]).group(1)  # an io-sock rejection of lwfc_gw before the RESET
    s2_slog = folder.text("smoke-2/slog2info.txt.gz")
    respawn_rejected = REJECTED.search(s2_slog).group(1)  # one after the RESET of smoke-1
    s2_events = lwfc_lines(folder.text("smoke-2/super.out"))
    gw_pid = next(e["pid"] for e in s2_events if e["event"] == "READY" and e["name"] == "lwfc_gw")
    death = next(e for e in s2_events if e["event"] == "DEATH")
    respawned = next(e["pid"] for e in s2_events if e["event"] == "SPAWN" and e["name"] == death["name"] and e["ms"] >= death["ms"])
    commands_1 = folder.raw("smoke-1/commands.jsonl")
    slog_entry = entry(manifest, "smoke-2/slog2info.txt.gz")
    secpol_q = entry(manifest, "checkpoint-a/secpol-Q.txt")
    fingerprint = "SHA256:" + "Q" * 43  # built here, so that no committed file names a fingerprint or a key
    md5 = "MD5" + ":5a" * 16
    public_key = "ssh-ed25519 " + "AAAA" + "C3NzaC1lZDI1NTE5" * 3
    private_key = "-----BEGIN OPENSSH " + "PRIVATE KEY-----"
    batches = re.search(r"ssh exited 0 in (\d+) of", readme).group(1)
    probes = manifest["sources"]["lwfc-probes.secpol"]["path"]
    first = registered_runs(tree)[0]
    slog = "results/lwfc/%s/controller/slog2info.txt" % first
    address = ".".join(("10", "0", "2", "15"))  # built here, so that no committed file names an address
    mac, iaid = ":".join(("52", "54", "00", "12", "34", "56")), ":".join(("00", "12", "34", "56"))  # likewise
    return [
        ("a record's policy id before the push", record(5, before_zero),
         "timeline: push 5: secpol -Q before reads 0x00000000, but 0x58b11708 was in force"),
        ("a record's bytes", record(4, lambda r: r["policy"].update(bytes=975)),
         "push 4: the record's bytes 975 differs from the manifest's 976"),
        ("a record's immutable bit", record(4, lambda r: r["policy"].update(immutable=True)),
         "push 4: immutable True contradicts the top bit"),
        ("a record's outcome", record(1, lambda r: r["result"].update(outcome="pushed")),
         "push 1: the record's outcome or ids differ"),
        ("an add-on text", {probes: tree.read(probes) + b"type extra_t;\n"},
         "source lwfc-probes.secpol: %s has" % probes),
        ("a text in policy-history", text("policy-history/sshd-privsep.v1.secpol", "type sshd_privsep_t;", "type sshd_t;"),
         "source sshd-privsep.v1.secpol: %s/policy-history/sshd-privsep.v1.secpol has" % FOLDER),
        ("a README figure", text("README.md", "ssh exited 0 in %s of" % batches, "ssh exited 0 in %d of" % (int(batches) - 1)),
         "README: claim normal-use-ssh is not in README.md"),
        ("a README figure no claim covers", text("README.md", "\n## ", "\nThe VM used 601.0 s.\n\n## "),
         "README: line"),
        ("an upper-case digest no claim covers", text("README.md", "\n## Files", "\nDigest `%s`.\n\n## Files" % (
            manifest["pushes"][3]["sha256"][:-1] + "0").upper()), "a figure outside every claim"),
        ("a push number no claim covers", text("README.md", "\n## Files", "\nSee push 3.\n\n## Files"),
         "a figure outside every claim"),
        ("a push heading renamed", text("README.md", "**Push 5**, adding", "**Push 6**, adding"),
         "README: claim push-5-heading is not in README.md"),
        ("the push a run started under", text("README.md", "the set started under the policy of push 5",
                                               "the set started under the policy of push 4"),
         "README: claim smoke-1-under is not in README.md"),
        ("the minutes of checkpoint A", text("README.md", "ten minutes of normal use", "twenty minutes of normal use"),
         "README: claim normal-use-minutes is not in README.md"),
        ("normal use that lasted longer", jsonl("checkpoint-a/normal-use.jsonl", -1, lambda row: row.update(
            host_ns_since_start=2 * row["host_ns_since_start"])), "README: claim normal-use-minutes is not in README.md"),
        ("a run that the manifest lacks", text("README.md", "In smoke-1 and smoke-2", "In smoke-3 and smoke-2"),
         "smoke-3 is not a run of the manifest"),
        ("a missing file", {path("smoke-2/super.out"): None}, "SHA256SUMS: smoke-2/super.out is listed but missing"),
        ("an unlisted file", {path("notes.txt"): b"a note\n"}, "SHA256SUMS: notes.txt is not listed"),
        ("a changed file", text("control-1/super.out", " END ", " End ", sums=False),
         "SHA256SUMS: control-1/super.out: its SHA-256 is not the listed one"),
        ("a guest digest said to be equal", changed_manifest(smoke_2_slog_equal),
         "smoke-2/slog2info.txt.gz: equal_to_guest True, but the copy's SHA-256 is not the guest file's"),
        ("an address", text("smoke-1/commands.jsonl", "--bind <ipv4>", "--bind " + address),
         "privacy: smoke-1/commands.jsonl names an address"),
        ("a link-layer address", resummed(tree, {path("notes.txt"): ("lladdr %s\n" % mac).encode("ascii")}),
         "privacy: notes.txt names a link-layer address"),
        ("an unmasked IAID inside a gzip file", gz("smoke-2/slog2info.txt.gz", "IAID xx:xx:xx:xx", "IAID " + iaid),
         "privacy: smoke-2/slog2info.txt.gz names a link-layer address"),
        ("a masked copy said to be the filter's", changed_manifest(masked_from_itself),
         "checkpoint-a/slog2info.txt.gz: masked_from_sha256"),
        ("one more masked DUID", gz("smoke-2/slog2info.txt.gz", "IAID xx:xx:xx:xx", "IAID xx:xx:xx:xx\nDUID xx:xx:xx:xx:xx:xx"),
         "README: claim redaction-link-layer is not in README.md"),
        ("a reboot left out", changed_manifest(lambda m: m["timeline"].pop(3)),
         "timeline: push 2: secpol -Q before reads 0x00000000, but 0x78e57ccd was in force"),
        ("a reboot listed that the timeline does not show", changed_manifest(lambda m: m["reboots"].pop()),
         "manifest: the reboots are listed between pushes"),
        ("a push's source that is not the text of the table", changed_manifest(push_3_source),
         "push 3: its source sshd-privsep.v2.secpol names runtime/lwfc/image/policy/sshd-privsep.secpol"),
        ("a transcribed console id", changed_manifest(console_2),
         "timeline: the console after push 2 (transcribed) reads 0x1250f1ce, but 0x1250f1cf was pushed"),
        ("a push out of time order", changed_manifest(push_5_late), "timeline: host UTC goes backwards at push 5"),
        # The timeline must be complete: nothing that the records show may be left out of the chain.
        ("a console reading left out", changed_manifest(without("console", push=1)),
         "timeline: push 1's policy could not be read over SSH, and no console reading follows it before the reboot"),
        ("a contradicting console id left out with its reading",
         with_readme(changed_manifest(console_2_unplaced), ("`policy id:1250f1cf` and", "`policy id:1250f1ce` and"),
                     ("console (transcribed): `0x1250f1cf`", "console (transcribed): `0x1250f1ce`")),
         "timeline: push 2's policy could not be read over SSH, and no console reading follows it before the reboot"),
        ("a console reading placed twice", changed_manifest(console_1_twice),
         "timeline: the console reading of push 1 is not the only one placed after that push"),
        ("the normal-use batches left out", changed_manifest(without("normal-use")),
         "timeline: the normal-use batches ['checkpoint-a/normal-use.jsonl'] are not each placed once"),
        ("a normal-use batch that read another policy", jsonl("checkpoint-a/normal-use.jsonl", 9, policy_zero),
         "timeline: normal use batch %s reads 0x00000000, but 0x58b11708 was in force" % batch),
        ("a run's commands left out", changed_manifest(without("run", run="smoke-1")),
         "timeline: the commands of smoke-1 are not each placed once"),
        ("the only event of a run left out", changed_manifest(without("run", run="control-1")),
         "timeline: the commands of control-1 are not each placed once"),
        ("a run the manifest does not list", changed_manifest(control_1_unlisted),
         "timeline: it names runs that the manifest does not list: ['control-1']"),
        ("a push left out", changed_manifest(without("push", push=7)),
         "timeline: the pushes [1, 2, 3, 4, 5, 6] are not each named once in order"),
        # One case for each remaining guard, so that none can be dropped or weakened unnoticed.
        ("an SSH key fingerprint", resummed(tree, {path("notes.txt"): ("host key %s\n" % fingerprint).encode("ascii")}),
         "privacy: notes.txt names an SSH key fingerprint"),
        ("an MD5 key fingerprint", resummed(tree, {path("notes.txt"): ("host key %s\n" % md5).encode("ascii")}),
         "privacy: notes.txt names an SSH key fingerprint"),
        ("a public key", resummed(tree, {path("notes.txt"): ("%s operator\n" % public_key).encode("ascii")}),
         "privacy: notes.txt names key material"),
        ("a private key header", resummed(tree, {path("notes.txt"): ("%s\n" % private_key).encode("ascii")}),
         "privacy: notes.txt names key material"),
        ("the manifest's policy id before a push", changed_manifest(lambda m: m["pushes"][4].update(policy_before="0x00000000")),
         "push 5: policy before: the record says 0x58b11708, its output reads 0x58b11708, the manifest says 0x00000000"),
        ("the manifest's exit of secpol -Q after a push", changed_manifest(lambda m: m["pushes"][0].update(after_exit=1)),
         "push 1: secpol -Q after the push exited 255, the manifest says 1"),
        ("the manifest's argv", changed_manifest(lambda m: m["pushes"][3]["argv"].remove("-m")), "push 4: argv"),
        ("add-ons out of the session's order", changed_manifest(addons_swapped), "push 6: the add-ons"),
        ("a failed step before secpol -Q after", record(4, lambda r: r["steps"][4].update(exit=1)),
         "push 4: a step before 'policy after' did not exit 0"),
        ("a record's declaration", record(4, lambda r: r["policy"].update(declared_mutable=False)),
         "push 4: the manifest's mutable True, the record's immutable False and its declaration False disagree"),
        ("a record's read-back copy", record(4, lambda r: r["steps"][2].update(equal=False)),
         "push 4: the read-back copy differs from the file"),
        ("a failed read after a push without a console reading",
         changed_manifest(lambda m: (m["pushes"][1].pop("console"), without("console", push=2)(m))),
         "push 2: secpol -Q after the push failed and no console reading is recorded"),
        ("a record's host name", record(3, lambda r: r.update(hostname="loadwise-rover")),
         "push 3: the record's schema, label or host name"),
        ("a record's guest copy", record(4, lambda r: r["policy"].update(remote="/tmp/other.bin")),
         "push 4: the guest copy is not /tmp/<file>"),
        ("an extra file in a run folder", resummed(tree, {path("smoke-1/notes.txt"): b"a note\n"}),
         "smoke-1: the manifest names"),
        ("a run file's digest in the manifest", changed_manifest(lambda m: entry(m, "smoke-1/commands.jsonl").update(sha256="0" * 64)),
         "smoke-1/commands.jsonl: %d bytes with SHA-256 %s, the manifest records" % (len(commands_1), sha(commands_1))),
        ("a noted guest digest said not to match", changed_manifest(
            lambda m: entry(m, "checkpoint-a/secpol-Q.txt").update(prefix_equal=False, equal_to_guest=False)),
         "checkpoint-a/secpol-Q.txt: prefix_equal False and equal_to_guest False, but the copy's SHA-256 starts with %s" %
         secpol_q["guest_sha256_prefix"]),
        ("the guest's listed size", with_readme(changed_manifest(guest_bytes_of_copy), (
            "was %d bytes on the guest" % slog_entry["guest_bytes"], "was %d bytes on the guest" % slog_entry["bytes"])),
         "smoke-2/slog2info.txt.gz: the guest listed /tmp/lwfc-smoke-2/slog2info.txt with %d bytes, the manifest says %d" % (
             slog_entry["guest_bytes"], slog_entry["bytes"])),
        ("an io-sock rejection of smoke-1 removed", jsonl("smoke-1/commands.jsonl", 1, in_field(
            "stdout", without_lines("client pid=%s rejected" % first_rejected))),
         "README: claim smoke-1-rejected is not in README.md"),
        ("an io-sock rejection after the RESET removed", edited("smoke-2/slog2info.txt.gz", without_lines(
            "client pid=%s rejected" % respawn_rejected)), "README: claim smoke-1-respawn is not in README.md"),
        ("an io-sock rejection of smoke-2's lwfc_gw added", edited("smoke-2/slog2info.txt.gz", lambda text: text + (
            "Dec 02 00:20:00.000  io_sock.188432  main_buffer  28  check_ability: client pid=%d rejected for "
            "ability=network/jailroot\n" % gw_pid)), "README: claim smoke-2-gw-accepted is not in README.md"),
        ("a refused system message in a run", edited("smoke-2/super.out", first_line(
            lambda line: line.startswith("LWFC1 TRAFFIC ") and " STOP " in line, lambda line: line.replace("refused=0", "refused=1")
        )), "README: claim refused-zero is not in README.md"),
        ("a READY line of another uid", edited("control-1/super.out", first_line(
            lambda line: " READY " in line, lambda line: line.replace("uid=0", "uid=732"))),
         "README: claim uid-0 is not in README.md"),
        ("a probe refusal removed from stderr", jsonl("smoke-2/commands.jsonl", 1, in_field(
            "stderr", lambda text: text.replace(PROBE_REFUSAL + "\n", "", 1))),
         "README: claim smoke-2-refusals is not in README.md"),
        ("a typed process in control-1", jsonl("control-1/commands.jsonl", 1, in_field("stdout", first_line(
            lambda line: re.fullmatch(r"\s*\d+\s+-\s+\S*lwfc_\S*\s*", line), lambda line: line.replace(" - ", " lwfc_t ", 1)))),
         "README: claim control-1-ready is not in README.md"),
        ("the respawned door cell missing from pidin", jsonl("smoke-2/commands.jsonl", 2, in_field("stdout", first_line(
            lambda line: re.fullmatch(r"\s*%d\s+lwfc_t\s+\S+\s*" % respawned, line),
            lambda line: line.replace(str(respawned), str(respawned + 1), 1)))),
         "README: claim smoke-2-respawn is not in README.md"),
        ("a host CPU reading that goes backwards", jsonl("checkpoint-a/normal-use.jsonl", 10, lambda row: row.update(
            vbox_cpu_s_before=0.0)), "README: claim normal-use-cpu is not in README.md"),
        ("an unsorted SHA256SUMS", unsorted_sums(), "SHA256SUMS: the lines are not sorted by file name"),
        ("an address said to be in the manifest", changed_manifest(lambda m: m["guest"].update(has_address=True)),
         "manifest: guest.has_address must be false"),
        ("the uid 732 control", text("control-1/commands.jsonl", "cat_exit=0", "cat_exit=1"),
         "README: claim control-1-uid-732 is not in README.md"),
        ("a broken gzip file", resummed(tree, {path("smoke-1/traffic.journal.gz"): folder.raw("smoke-1/traffic.journal.gz")[:-9]}),
         "smoke-1/traffic.journal.gz: smoke-1/traffic.journal.gz is not a gzip file"),
        ("a registered run without the refusal",
         {slog: tree.read(slog).replace(b"refused a system message", b"refused a message")},
         "registered runs: no refused 0x106 system message from lwfc_super in ['%s']" % first),
    ]


def negative(tree):
    base = run_checks(tree)
    if base.failures:
        print("the unchanged folder fails, so the negative cases would prove nothing:")
        for line in base.failures:
            print("FAIL " + line)
        return 1
    missed = 0
    for name, changes, reason in negative_cases(tree):
        report = run_checks(tree.changed(changes))
        hit = [line for line in report.failures if reason in line]
        print("%-4s %s: %s" % ("ok" if hit else "MISS", name, hit[0] if hit else "did not fail for: " + reason))
        if not hit:
            missed += 1
            for line in report.failures[:5]:
                print("       instead: " + line)
    print("negative: %s" % ("every changed copy failed for its own reason" if not missed else "%d case(s) not caught" % missed))
    return 1 if missed else 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true", help="check the folder against its files, manifest and README")
    mode.add_argument("--negative", action="store_true", help="require each changed in-memory copy to fail")
    mode.add_argument("--print-claims", action="store_true", help="print the README claims rendered from the files")
    parser.add_argument("--sources-root", action="append", default=[], type=Path,
                        help="another checkout holding the policy floor's files (branch lwfc/policy-floor)")
    parser.add_argument("--require-compile", action="store_true",
                        help="fail instead of skipping when secpolcompile or a source text is missing")
    args = parser.parse_args(argv)
    tree = Tree(ROOT, others=args.sources_root)
    if args.negative:
        return negative(tree)
    if args.print_claims:
        folder = Folder(tree)
        manifest = folder.json("manifest.json")
        for name, claim, error in claims(gather(folder, tree, manifest, load_records(folder, manifest, Report()))):
            print("== %s\n%s\n" % (name, claim if claim is not None else "CANNOT RENDER: " + error))
        return 0
    report = run_checks(tree, compile_=True, require=args.require_compile)
    for line in report.notes:
        print("note: " + line)
    for line in report.failures:
        print("FAIL " + line)
    print("%s (%s): %s" % (FOLDER, lwfc_image.LABEL, "FAIL, %d problem(s)" % len(report.failures) if report.failures else
                           "OK, the records, manifest, source texts and README figures agree"))
    return 1 if report.failures else 0


if __name__ == "__main__":
    sys.exit(main())
