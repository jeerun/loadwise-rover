"""Check results/lwfc-policy-shift/: three LWFC development pilots under a QNX security policy.

DEMONSTRATION, DEVELOPMENT PILOT UNDER A SECURITY POLICY, NOT REGISTERED. The folder holds the records of one session on
the policy development guest loadwise-lwfc-dev as the guest-session owner staged them: one push of a mutable QNX 8.0
security policy (runtime/lwfc/lwfc_image.py push) and three shifts of runtime/lwfc/run_shift.py, unchanged, run through
runtime/lwfc/policy_shift.py with lwfc_super under the security type lwfc_t. Each run folder is run_shift.py's own
output plus policy_shift.py's policy.json, byte for byte. The registered runs of results/lwfc are not part of it: this
program reads only results/lwfc/plan.json, registered-runs.sha256, faults.json and the shift files there. It contacts no
guest and writes nothing outside a temporary folder.

  python runtime/lwfc/check_policy_shifts.py --check
  python runtime/lwfc/check_policy_shifts.py --recheck [--host-build build/lwfc-host-8a62ad5]
  python runtime/lwfc/check_policy_shifts.py --negative [--recheck [--host-build DIR]]
  python runtime/lwfc/check_policy_shifts.py --print-claims

--check verifies
  * SHA256SUMS: every file of the folder, and nothing else, with its raw SHA-256, sorted by name;
  * that no file (a .gz read decompressed) names an address or an e-mail address (runtime/lwfc/guest.py has_address),
    a link-layer (MAC) address, a workstation path, an SSH key fingerprint or key material;
  * manifest.json: schema, label, guest.has_address false, its runs against the run folders, each run's policy_shift.py
    arguments against the run's records, the push record, and the tool's LF SHA-256 against this checkout;
  * the push record: identity, steps, outcome, policy id 0 before the push and the file's id after it, a mutable policy,
    the copy read back equal, and the file, bytes, SHA-256 and policy id of every push of the policy development guest's
    session (results/lwfc-dev-guest/manifest.json) that has this file, whose push records also name the same image;
  * each run.json: a --pilot run (purpose "guest development pilot (not registered evidence)"), mode qnx-guest, status
    completed, the full duration; the shift file and fault case with their digests as run_shift.py records them, equal
    to the run folder's copies, to the files of this checkout and, where results/lwfc/plan.json binds them, to the plan;
    files_sha256 and the fetched journal's digest against the folder; the runner's sources (sources_sha256_lf) against
    this checkout; controller/qnx-build.json and the ELF digests, before deployment and after the guest round trip,
    against plan.json registered_build;
  * each check.json: verdict PASS with every check ok, for this run, mode, shift and fault case;
  * each policy.json: schema, label, type lwfc_t, the development guest, the digests of run.json and check.json, the
    policy id before and after the shift equal to the expected one, which is the pushed one; the start command changed
    by on -T alone; the LWFC_SUPER_PID marker pid equal to lwfc_super's START pid, both lines equal to the first such
    lines of controller/super.ndjson; the type snapshot read from pidin's own lines: 7 of 7 LWFC processes of type
    lwfc_t, each the first process lwfc_super spawned for its role, after every READY, and no other row (every line a
    pidin row, each pid once); no problem; policy_shift.py's own clocks, note and pids.source texts; and the LF
    SHA-256 of runtime/lwfc/policy_shift.py in this checkout;
  * host UTC stamps (push record, policy.json, run.json, check.json) in order along the session, and nothing more;
  * the policy texts that the push compiled: each against the session's manifest, and the policy floor's two texts
    against its compile receipt (results/lwfc-policy/compile-receipt.json);
  * every figure of README.md: each claim of claims() is rendered from the files (this folder's, the policy floor's
    receipt and texts, and results/lwfc-dev-guest's records as check_dev_guest.py reads them) and must appear word for
    word. Outside every claim a digit fails unless it belongs to commit 8a62ad5, to QNX 8.0, SDP 8.0 or Python 3.12, or
    to a name (no token that looks like a digest in either case) that is a file or folder of this checkout, the name of
    a file of this folder, a word of the JSON records the README describes or a tool of TOOLS; a run name of
    results/lwfc-dev-guest (smoke-N, control-N) fails; and a number word (three, six, both, once, first, ...) fails
    unless it is part of such a name (lwfc-single.secpol).
--recheck copies each run folder into a temporary folder (without policy.json, which check_lwfc.py does not read and
run.json's files_sha256 does not list) and runs runtime/lwfc/check_lwfc.py on the copy, as the evidence job's re-check
of the registered runs does (scripts/recheck_lwfc_pilots.py, whose functions it reuses unchanged), with the host replay
build of the registered build's core: build/lwfc-host-8a62ad5, from
`python runtime/lwfc/build_lwfc.py --replay-core results/lwfc/replay-cores/8a62ad5`. Each copy must be intact against
its run.json, pass, and reproduce its committed check.json: the same verdict, every check's status and every number.
Only the fields of recheck_lwfc_pilots.LEGITIMATE may differ (when the check ran, and the replay build's path and
digest, which must be the one the build's build.json records); the replay provenance must hold, the build's core must
be the run's, and the committed folders must be unchanged afterwards.
The replay binds the journal's records to what the core makes of its input records, not the journal's guest
CLOCK_MONOTONIC times as such: every line 1 ms later replays equal, and only the digests (run.json, policy.json's digest
of run.json, SHA256SUMS) and Git bind those times.
--negative runs the checks of --check on in-memory copies with one change each and requires each to fail for its own
reason. With --recheck it also re-checks tampered copies in a temporary folder (check_lwfc.py's own cases on each run, a
journal decision changed and a decision 1 ms later, each with run.json's digests made to fit, and a committed check.json
that the copy does not reproduce) and requires each to be rejected; and it requires a copy whose every journal line is
1 ms later, digests made to fit, to be reproduced by the re-check and rejected by --check (policy.json's digest of
run.json). --print-claims prints the README claims as rendered from the files.
Clocks are kept apart: host UTC stamps are only put in order; the host monotonic, plant and guest CLOCK_MONOTONIC times
of the records are neither compared with each other nor quoted as results. Python 3.12 standard library and repository
modules only.
"""
import argparse
import gzip
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import shutil
import sys
import tempfile
import zlib

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from runtime.lwfc import check_lwfc  # noqa: E402
from runtime.lwfc import contract  # noqa: E402
from runtime.lwfc import guest as guest_mod  # noqa: E402
from runtime.lwfc import lwfc_image  # noqa: E402
from runtime.lwfc import policy_shift  # noqa: E402
from runtime.lwfc import run_shift  # noqa: E402
from runtime.lwfc.image import check_dev_guest as dev_guest  # noqa: E402
from scripts import recheck_lwfc_pilots as recheck  # noqa: E402
from scripts.check_repo_hygiene import WORKSTATION_PATH  # noqa: E402

FOLDER = "results/lwfc-policy-shift"
SUMS = "SHA256SUMS"
SCHEMA = "loadwise-lwfc-policy-shifts/1"
LABEL = "demonstration, development pilot under a security policy, not registered"
PLAN = "results/lwfc/plan.json"
FAULTS = "results/lwfc/faults.json"
DEV_FOLDER = "results/lwfc-dev-guest"
DEV_MANIFEST = DEV_FOLDER + "/manifest.json"
FLOOR_RECEIPT = "results/lwfc-policy/compile-receipt.json"
TOOL = "runtime/lwfc/policy_shift.py"
POLICY = "policy.json"
# run_shift.py lists every file of its run folder in run.json files_sha256 except these: run.json and check.json are
# written after the list, and policy.json, policy_shift.py's record, after both.
UNLISTED = ("run.json", "check.json", POLICY)
RUN_SCHEMA = run_shift.SCHEMA
PILOT_PURPOSE = "guest development pilot (not registered evidence)"
MODE = "qnx-guest"
TYPE = policy_shift.DEFAULT_TYPE
OWNER_CONFIG = "<the dev guest's operator-local.json>"
PILOT_FOLDER = "build/lwfc-dev/"
HOST_BUILD = "build/lwfc-host-8a62ad5"
REPLAY_CORE = "results/lwfc/replay-cores/8a62ad5"
JAILROOT = "network/jailroot"
UNTYPED = "-"  # how pidin -f a_n prints a process without a type
PROCESSES = (contract.SUPER,) + tuple(contract.ROLES)
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
UTC = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ")
TYPE_DECLARATION = re.compile(r"(?m)^\s*type\s+([A-Za-z_][A-Za-z0-9_]*)\s*;")
ABILITY_DECLARATION = re.compile(r"(?m)^\s*ability\s+([A-Za-z_][A-Za-z0-9_/]*)\s*;")
DERIVE_TYPE = re.compile(r"(?m)^\s*derive_type\s+(\S+)\s+(\S+)\s+(\S+)\s*;")
TRAFFIC = "lwfc_traffic"
# README: a digit outside every claim is allowed only in commit 8a62ad5 (the registered build's commit), in these
# product names, and in a name (a token that starts with a letter, unless it looks like a digest in either case) that
# is a file or folder of this checkout, the name of a file of this folder, a word of the JSON records the README
# describes, or one of these tools. A run name of results/lwfc-dev-guest (smoke-N, control-N) is allowed only inside a
# claim, which binds what the README says of that run to the session's records.
NAME, HEXLIKE, RUN_NAME = dev_guest.NAME, dev_guest.HEXLIKE, dev_guest.RUN_NAME
COMMITS = ("8a62ad5",)
PRODUCTS = ("QNX 8.0", "SDP 8.0", "Python 3.12")
TOOLS = ("sha256sum",)
NUMBER_WORDS = dev_guest.NUMBER_WORDS
# README: a number word, too, is allowed only inside a claim or inside such a name (lwfc-single.secpol): the cardinals,
# ordinals, multiplicatives and the like that scripts/check_lwfc_film.py counts in the film's README.
CARDINALS = ("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "
             "seventeen eighteen nineteen twenty thirty forty fifty sixty seventy eighty ninety hundred thousand million "
             "billion").split()
README_NUMBER_WORDS = CARDINALS + (
    "zeros zeroes tens dozen dozens hundreds thousands millions billions first second third fourth fifth sixth seventh "
    "eighth ninth tenth eleventh twelfth half halves quarter quarters thirds once twice thrice single double triple "
    "quadruple twofold threefold pair pairs couple both dual").split()
NUMBER_WORD = re.compile(r"(?i)\b(?:%s)\b" % "|".join(README_NUMBER_WORDS))
ERRORS = dev_guest.ERRORS
Bad = dev_guest.Bad
Report = dev_guest.Report


class Tree(dev_guest.Tree):
    """check_dev_guest.py's Tree (this checkout read only, with in-memory changes), whose listings read the disk once:
    like the files themselves, the folders are taken not to change while the checks run."""

    def changed(self, changes):
        return Tree(self.root, {**self.changes, **changes}, self.others, self.cache)

    def listing(self, folder):
        key = ("listing", folder)
        if key not in self.cache:
            base = self.root / folder
            self.cache[key] = frozenset(p.relative_to(base).as_posix() for p in base.rglob("*") if p.is_file()) \
                if base.is_dir() else frozenset()
        found = set(self.cache[key])
        for rel, data in self.changes.items():
            if rel.startswith(folder + "/"):
                (found.discard if data is None else found.add)(rel[len(folder) + 1:])
        return sorted(found)
_SCANS = {}  # privacy findings and decompressed digests by the raw SHA-256 of a file: the negative cases re-read it


def sha(data):
    return hashlib.sha256(data).hexdigest()


def lf_sha(data):
    return sha(data.replace(b"\r\n", b"\n"))


def hex_id(value):
    return lwfc_image.hex_id(value)


def words(items):
    return dev_guest.words(items)


def count_word(n):
    return NUMBER_WORDS[n] if 0 <= n < len(NUMBER_WORDS) else str(n)


def all_of(n):
    """'both' for two, 'all three' for three, and so on."""
    return "both" if n == 2 else "all %s" % count_word(n)


def number(value):
    return dev_guest.number(value)


class Folder(dev_guest.Folder):
    """The folder's files through a Tree: raw bytes, contents (a .gz decompressed), text, JSON, JSON lines."""

    def raw(self, name):
        return self.tree.read(FOLDER + "/" + name)


def read(tree, rel):
    data = tree.read(rel)
    if data is None:
        raise Bad("%s is missing" % rel)
    return data


def read_json(tree, rel):
    try:
        return json.loads(read(tree, rel))
    except ValueError:
        raise Bad("%s is not JSON" % rel) from None


def decompressed(name, raw):
    """A file's contents (a .gz decompressed), cached by its raw digest."""
    if not name.endswith(".gz"):
        return raw
    key = ("gz", sha(raw))
    if key not in _SCANS:
        try:
            _SCANS[key] = gzip.decompress(raw)
        except (OSError, EOFError, zlib.error):
            raise Bad("%s is not a gzip file" % name) from None
    return _SCANS[key]


def run_names(folder):
    """The run folders under runs/, by name."""
    return sorted({name.split("/")[1] for name in folder.tree.listing(FOLDER) if name.startswith("runs/") and
                   name.count("/") >= 2})


def snapshot_rows(lines):
    """{pid: (type, path)} of the type snapshot's lines, as policy_shift.py reads `pidin -f a_n | grep lwfc_`."""
    rows = {}
    for line in lines:
        m = policy_shift.TYPE_ROW.fullmatch(line)
        if m:
            rows[int(m.group(1))] = (m.group(2), m.group(3))
    return rows


def snapshot_table(lines):
    """([(pid, type, path)] of every line that is a pidin row, in order, and the number of lines that are not)."""
    table, other = [], 0
    for line in lines:
        m = policy_shift.TYPE_ROW.fullmatch(line)
        if m:
            table.append((int(m.group(1)), m.group(2), m.group(3)))
        else:
            other += 1
    return table, other


def snapshot_problem(lines, wanted):
    """Why the type snapshot's lines are not exactly one pidin row for each pid of wanted, or None."""
    table, other = snapshot_table(lines)
    pids = [pid for pid, _, _ in table]
    want = [pid for _, pid in wanted]
    extra, missing = sorted(set(pids) - set(want)), sorted(set(want) - set(pids))
    twice = sorted({pid for pid in pids if pids.count(pid) > 1})
    if not (extra or missing or twice or other):
        return None
    return "other pids %s, missing %s, pids listed twice %s, %d lines that are not pidin rows" % (extra, missing, twice, other)


def is_start(line):
    """lwfc_super's START line, as policy_shift.py reads it from lwfc_super's stdout."""
    m = policy_shift.EVENT.fullmatch(line or "")
    return bool(m) and (m.group(1), m.group(2), m.group(3)) == ("SUPER", "START", contract.SUPER)


def first_spawns(events):
    """{role: pid} of the first SPAWN (attempt=1) lwfc_super printed for each role."""
    found = {}
    for e in events:
        if e["kind"] == "SUPER" and e["event"] == "SPAWN" and e["fields"].get("attempt") == "1":
            found.setdefault(e["name"], e["pid"])
    return found


def expected_argv(item, policy_id):
    return (["--owner-config", OWNER_CONFIG, "--shift", item.get("shift")] +
            (["--fault", item["fault"]] if item.get("fault") else []) + ["--expect-policy-id", policy_id[2:]])


def fault_case(raw, case_id):
    """Case case_id of faults.json as run_shift.load_fault returns it (and writes it to fault.json), or None."""
    data = json.loads(raw)
    for case in data["cases"]:
        if case["id"] == case_id:
            return dict(case, common_expect=data["common_expect"], base_shift=data["base_shift"], faults_sha256=sha(raw))
    return None


# ----------------------------------------------------------------------------------------------------- the checks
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


def privacy_findings(name, raw):
    key = ("privacy", name.endswith(".gz"), sha(raw))
    if key not in _SCANS:
        text = decompressed(name, raw).decode("utf-8", "replace")
        found = []
        for what, hit in (("an address", guest_mod.has_address(text)), ("an e-mail address", EMAIL.search(text)),
                          ("a link-layer address", dev_guest.LINK_LAYER.search(text)),
                          ("a workstation path", WORKSTATION_PATH.search(text.encode("utf-8"))),
                          ("an SSH key fingerprint", dev_guest.FINGERPRINT.search(text)),
                          ("key material", dev_guest.KEY.search(text))):
            if hit:
                found.append(what)
        _SCANS[key] = found
    return _SCANS[key]


def check_privacy(folder, report):
    for name in folder.tree.listing(FOLDER):
        try:
            found = privacy_findings(name, folder.raw(name))
        except Bad as exc:
            report.fail("privacy", str(exc))
            continue
        for what in found:
            report.fail("privacy", "%s names %s" % (name, what))


def check_manifest(folder, tree, manifest, report):
    where = "manifest"
    report.check((manifest.get("schema"), manifest.get("label")) == (SCHEMA, LABEL), where,
                 "schema or label is not %s, %r" % (SCHEMA, LABEL))
    guest = manifest.get("guest", {})
    report.check(guest.get("has_address") is False, where, "guest.has_address must be false")
    report.check(guest.get("hostname") == lwfc_image.HOSTNAME, where, "guest.hostname is not %s" % lwfc_image.HOSTNAME)
    listed = [item.get("run") for item in manifest.get("runs", [])]
    present = run_names(folder)
    report.check(sorted(listed) == present and len(set(listed)) == len(listed), where,
                 "the manifest lists the runs %s, the folder holds %s" % (sorted(listed), present))
    push = manifest.get("push", {})
    for item in manifest.get("runs", []):
        report.check(item.get("folder") == "runs/%s/" % item.get("run"), where, "run %s: its folder is %s, not runs/%s/" % (
            item.get("run"), item.get("folder"), item.get("run")))
        want = expected_argv(item, str(push.get("policy_id", "0x")))
        report.check(item.get("argv") == want, where, "run %s: argv %s is not %s" % (item.get("run"), item.get("argv"), want))
    pushes = sorted(name for name in folder.tree.listing(FOLDER) if name.startswith("push/"))
    report.check(pushes == [push.get("record")], where, "push/ holds %s, the manifest names %s" % (pushes, push.get("record")))
    tool = manifest.get("tool", {})
    data = tree.read(TOOL)
    report.check((tool.get("file"), tool.get("sha256_lf")) == (TOOL, lf_sha(data) if data is not None else None), where,
                 "tool: %s with LF SHA-256 %s, but %s in this checkout has %s" % (
                     tool.get("file"), tool.get("sha256_lf"), TOOL, lf_sha(data) if data is not None else "(missing)"))


def check_push(folder, tree, manifest, report):
    where, spec = "push", manifest.get("push", {})
    record = folder.json(spec.get("record", ""))
    policy, result = record.get("policy", {}), record.get("result", {})
    steps = {s.get("step"): s for s in record.get("steps", [])}
    report.check((record.get("schema"), record.get("label"), record.get("hostname")) ==
                 (dev_guest.PUSH_SCHEMA, lwfc_image.LABEL, lwfc_image.HOSTNAME), where,
                 "the record's schema, label or host name is not %s, %r, %s" % (
                     dev_guest.PUSH_SCHEMA, lwfc_image.LABEL, lwfc_image.HOSTNAME))
    report.check([s.get("step") for s in record.get("steps", [])] == dev_guest.STEPS and
                 all(s.get("exit") == 0 for s in record.get("steps", [])), where,
                 "the steps are not %s, each with exit 0" % ", ".join(dev_guest.STEPS))
    uname = steps.get("identity", {}).get("output", "").split()
    report.check(len(uname) == 4 and uname[0] == contract.GUEST_SYSTEM and uname[3] == lwfc_image.HOSTNAME and (
        uname[1] == contract.GUEST_RELEASE_PREFIX or uname[1].startswith(contract.GUEST_RELEASE_PREFIX + ".")), where,
        "the guest did not identify as QNX %s %s" % (contract.GUEST_RELEASE_PREFIX, lwfc_image.HOSTNAME))
    before = lwfc_image.policy_id(steps.get("policy before", {}).get("output", ""))
    after = lwfc_image.policy_id(steps.get("policy after", {}).get("output", ""))
    report.check(before == 0 and steps.get("policy before", {}).get("policy_id") == hex_id(0), where,
                 "secpol -Q before the push read %s (recorded %s), not policy id 0" % (
                     hex_id(before), steps.get("policy before", {}).get("policy_id")))
    report.check(hex_id(after) == steps.get("policy after", {}).get("policy_id") == policy.get("policy_id") ==
                 result.get("policy_id") == result.get("expected_policy_id") == spec.get("policy_id"), where,
                 "secpol -Q after the push read %s; the step records %s, the file %s, the result %s and %s, the manifest %s"
                 % (hex_id(after), steps.get("policy after", {}).get("policy_id"), policy.get("policy_id"),
                    result.get("policy_id"), result.get("expected_policy_id"), spec.get("policy_id")))
    report.check(result.get("outcome") == "pushed", where, "the outcome is %r, not 'pushed'" % result.get("outcome"))
    value = int(str(policy.get("policy_id", "0")), 16)
    report.check(policy.get("immutable") is False and policy.get("declared_mutable") is True and spec.get("mutable") is True
                 and not value & lwfc_image.IMMUTABLE_BIT, where, "the policy is not a mutable one by its id, its record "
                 "and the manifest")
    report.check(policy.get("roundtrip_sha256") == policy.get("sha256") and steps.get("read back", {}).get("equal") is True,
                 where, "the read-back copy differs from the file")
    report.check(policy.get("remote") == "/tmp/" + str(policy.get("file")), where, "the guest copy is not /tmp/<file>")
    for key in ("file", "bytes", "sha256", "policy_id"):
        report.check(policy.get(key) == spec.get(key), where, "the record's %s %s differs from the manifest's %s" % (
            key, policy.get(key), spec.get(key)))
    dev = read_json(tree, DEV_MANIFEST)
    same = [p for p in dev.get("pushes", []) if p.get("sha256") == policy.get("sha256")]
    report.check([p.get("push") for p in same] == spec.get("same_file_as_pushes") and same, where,
                 "results/lwfc-dev-guest pushes %s have this file's SHA-256, the manifest names %s" % (
                     [p.get("push") for p in same], spec.get("same_file_as_pushes")))
    for p in same:
        report.check((p.get("file"), p.get("bytes"), p.get("policy_id"), p.get("mutable")) ==
                     (policy.get("file"), policy.get("bytes"), policy.get("policy_id"), True), where,
                     "the record's file differs from push %s of %s (file, bytes, policy id, mutable)" % (p.get("push"), DEV_MANIFEST))
        report.check(p.get("argv") == ["secpolcompile", "-m", "-o", policy.get("file")] + dev_guest.names(p), where,
                     "push %s of %s was not compiled with secpolcompile -m from its texts in order" % (p.get("push"), DEV_MANIFEST))
    report.check(len({json.dumps(dev_guest.names(p)) for p in same}) == 1, where,
                 "the pushes of results/lwfc-dev-guest with this file name different source texts")
    images = [read_json(tree, "results/lwfc-dev-guest/" + p["record"]).get("image") for p in dev.get("pushes", [])]
    report.check(images and all(image == record.get("image") for image in images) and
                 (record.get("image") or {}).get("autostart") is False, where,
                 "the record's image is not the one of every push record of results/lwfc-dev-guest, or it starts the set "
                 "at boot")


def check_texts(tree, manifest, report):
    """The texts the push compiled against the session's manifest, and the floor's two texts against its receipt."""
    dev = read_json(tree, DEV_MANIFEST)
    same = [p for p in dev.get("pushes", []) if p.get("sha256") == manifest.get("push", {}).get("sha256")]
    if not report.check(same, "policy texts", "no push of results/lwfc-dev-guest has the pushed file"):
        return
    receipt = read_json(tree, FLOOR_RECEIPT).get("sources", {})
    for source in same[0].get("sources", []):
        where, path = "policy texts", source.get("path", "")
        data = tree.read(path)
        if not report.check(data is not None, where, "%s is missing" % path):
            continue
        report.check(lf_sha(data) == source.get("sha256_lf") == dev.get("sources", {}).get(source.get("text"), {}).get("sha256_lf"),
                     where, "%s has LF SHA-256 %s; the session's manifest records %s" % (path, lf_sha(data), source.get("sha256_lf")))
        if source.get("text") in dev_guest.BASE:
            report.check(receipt.get(path, {}).get("sha256_lf") == lf_sha(data), where,
                         "the policy floor's %s has LF SHA-256 %s, its compile receipt binds %s" % (
                             path, lf_sha(data), receipt.get(path, {}).get("sha256_lf")))


def check_files(folder, base, receipt, report, where):
    """run.json files_sha256 and guest_files against the run folder, as recheck_lwfc_pilots.intact() reads them."""
    listed = receipt.get("files_sha256") or {}
    present = [name[len(base):] for name in folder.tree.listing(FOLDER) if name.startswith(base)]
    for name in present:
        if name in UNLISTED:
            continue
        if name not in listed:
            report.fail(where, "run.json files_sha256: %s is not listed" % name)
        elif sha(folder.raw(base + name)) != listed[name]:
            report.fail(where, "run.json files_sha256: %s does not match the file" % name)
    for name in listed:
        if name not in present:
            report.fail(where, "run.json files_sha256: %s is listed but missing" % name)
    for name, rec in ((receipt.get("controller") or {}).get("guest_files") or {}).items():
        stored = "controller/guest/" + rec.get("stored_as", name)
        raw = folder.raw(base + stored)
        data = decompressed(stored, raw) if raw is not None else None
        report.check(data is not None and sha(data) == rec.get("sha256"), where,
                     "%s does not hold the guest's %s as run.json records it" % (stored, name))


def check_run(folder, tree, manifest, item, plan, report):
    run = where = item.get("run")
    base = "runs/%s/" % run
    receipt, check = folder.json(base + "run.json"), folder.json(base + "check.json")
    policy = folder.json(base + POLICY)
    shift_raw = folder.raw(base + "shift.json")
    if shift_raw is None:
        raise Bad("%sshift.json is missing" % base)
    lines = [row.get("line", "") for row in folder.jsonl(base + "controller/super.ndjson")]
    events = dev_guest.lwfc_lines("\n".join(lines))
    controller = receipt.get("controller") or {}
    identity = controller.get("identity") or {}
    registered = plan.get("registered_sha256", {})
    # ---- run.json, as run_shift.py wrote it for a --pilot run on the guest
    report.check((receipt.get("schema"), receipt.get("run_id"), receipt.get("status"), receipt.get("mode"),
                  receipt.get("purpose")) == (RUN_SCHEMA, run, "completed", MODE, PILOT_PURPOSE), where,
                 "run.json: schema, run id, status, mode or purpose is not %s, %s, completed, %s, %r" % (
                     RUN_SCHEMA, run, MODE, PILOT_PURPOSE))
    release = identity.get("release", "")
    report.check(identity.get("system") == contract.GUEST_SYSTEM and controller.get("kind") == "QNX guest" and (
        release == contract.GUEST_RELEASE_PREFIX or release.startswith(contract.GUEST_RELEASE_PREFIX + ".")) and
        receipt.get("label") == run_shift.GUEST_LABEL % release, where,
        "run.json: the controller is not a QNX %s guest with run_shift.py's label" % contract.GUEST_RELEASE_PREFIX)
    push = folder.json(manifest.get("push", {}).get("record", ""))
    uname = next((s.get("output", "") for s in push.get("steps", []) if s.get("step") == "identity"), "").split()
    report.check([identity.get(key) for key in ("system", "release", "machine")] == uname[:3], where,
                 "run.json: the controller's system, release and machine %s are not the push record's %s" % (
                     [identity.get(key) for key in ("system", "release", "machine")], uname[:3]))
    report.check("k*%d ms" % run_shift.STEP_MS in (receipt.get("clocks") or {}).get("host", ""), where,
                 "run.json: the host clock does not step the plant every %d ms" % run_shift.STEP_MS)
    shift = receipt.get("shift") or {}
    steps = (receipt.get("plant") or {}).get("steps")
    report.check(shift.get("duration_s") == shift.get("registered_duration_s") and
                 steps == int(round(shift.get("duration_s", 0) * 1000 / run_shift.STEP_MS)) + 1, where,
                 "run.json: %s plant steps for %s s of the shift's %s s: not the full shift" % (
                     steps, shift.get("duration_s"), shift.get("registered_duration_s")))
    # ---- the shift file and the fault case, with their digests as run_shift.py records them
    repo = tree.read(item.get("shift", ""))
    digests = (shift.get("sha256"), sha(shift_raw), sha(repo) if repo is not None else None)
    bound = registered.get(item.get("shift"))
    report.check(shift.get("path") == item.get("shift") and len(set(digests)) == 1 and bound in (None, digests[0]), where,
                 "the shift file: run.json names %s with SHA-256 %s; the run folder's shift.json has %s, %s in this "
                 "checkout %s, plan.json binds %s" % ((shift.get("path"),) + digests + (item.get("shift"), bound)))
    shift_json = json.loads(shift_raw)
    report.check(shift.get("id") == shift_json.get("id") and shift.get("registered_duration_s") == shift_json.get("duration_s"),
                 where, "run.json: the shift's id or duration is not shift.json's")
    fault_raw = folder.raw(base + "fault.json")
    if item.get("fault"):
        faults = read(tree, FAULTS)
        case = fault_case(faults, item["fault"])
        recorded = receipt.get("fault") or {}
        report.check((recorded.get("id"), recorded.get("faults_sha256")) == (item["fault"], sha(faults)) and
                     registered.get(FAULTS) == sha(faults), where,
                     "the fault case: run.json names %s with faults.json SHA-256 %s; %s in this checkout has %s, plan.json "
                     "binds %s" % (recorded.get("id"), recorded.get("faults_sha256"), FAULTS, sha(faults), registered.get(FAULTS)))
        report.check(fault_raw is not None and case is not None and json.loads(fault_raw) == case and
                     case.get("base_shift") == item.get("shift"), where,
                     "fault.json is not case %s of %s on %s, as run_shift.py's load_fault() reads it" % (
                         item["fault"], FAULTS, item.get("shift")))
    else:
        report.check(receipt.get("fault") is None and fault_raw is None, where, "run.json or fault.json names a fault case")
    check_files(folder, base, receipt, report, where)
    for path, digest in (receipt.get("sources_sha256_lf") or {}).items():
        data = tree.read(path)
        report.check(data is not None and lf_sha(data) == digest, where,
                     "run.json sources_sha256_lf: %s ran with LF SHA-256 %s, this checkout's has %s" % (
                         path, digest, lf_sha(data) if data is not None else "(missing)"))
    # ---- the registered QNX build, deployed
    build = plan.get("registered_build") or {}
    elf = build.get("elf_sha256") or {}
    qnx_raw = folder.raw(base + "controller/qnx-build.json")
    qnx = json.loads(qnx_raw) if qnx_raw is not None else {}
    report.check(qnx_raw is not None and sha(qnx_raw) == build.get("build_receipt_sha256") ==
                 controller.get("build_receipt_sha256"), where,
                 "controller/qnx-build.json has SHA-256 %s and run.json names %s, not the build receipt plan.json "
                 "registered_build names (%s)" % (sha(qnx_raw) if qnx_raw is not None else None,
                                                  controller.get("build_receipt_sha256"), build.get("build_receipt_sha256")))
    report.check(qnx.get("elf_sha256") == elf and sorted(elf) == sorted(contract.QNX_BINARIES), where,
                 "controller/qnx-build.json's elf_sha256 is not plan.json registered_build's")
    binaries = controller.get("binaries") or {}
    for name in contract.QNX_BINARIES:
        got = binaries.get(name) or {}
        report.check(elf.get(name) and got.get("local_sha256") == elf.get(name) == got.get("guest_roundtrip_sha256"), where,
                     "run.json: %s was deployed as %s and read back as %s, plan.json registered_build has %s" % (
                         name, got.get("local_sha256"), got.get("guest_roundtrip_sha256"), elf.get(name)))
    core = recheck.core_digests(qnx.get("source_sha256_lf") or {})
    report.check(core and controller.get("core_sources_sha256_lf") == core, where,
                 "run.json core_sources_sha256_lf is not the core of controller/qnx-build.json")
    # ---- check.json, written by check_lwfc.py when the run ended
    report.check((check.get("schema"), check.get("run_id"), check.get("mode"), check.get("label"), check.get("run_status"),
                  check.get("shift"), check.get("fault")) ==
                 (check_lwfc.SCHEMA, run, MODE, receipt.get("label"), "completed", shift.get("id"), item.get("fault")), where,
                 "check.json: not the check of this run, mode, shift and fault case")
    failing = recheck.failing_checks(check)
    report.check(check.get("verdict") == "PASS" and not failing and check.get("checks"), where,
                 "check.json: verdict %s, failing %s" % (check.get("verdict"), ", ".join(failing) or "none"))
    check_policy_record(folder, base, item, manifest, receipt, check, policy, lines, events, report)


def check_policy_record(folder, base, item, manifest, receipt, check, policy, lines, events, report):
    run = where = item.get("run")
    where_p = "%s: policy.json" % where
    report.check((policy.get("schema"), policy.get("label"), policy.get("purpose"), policy.get("type")) ==
                 (policy_shift.SCHEMA, policy_shift.LABEL, policy_shift.PURPOSE, TYPE), where_p,
                 "schema, label, purpose or type is not policy_shift.py's (%s, %r, type %s)" % (
                     policy_shift.SCHEMA, policy_shift.LABEL, TYPE))
    guest = policy.get("guest") or {}
    report.check((guest.get("hostname"), guest.get("owner_config_folder"), guest.get("owner_config_label"),
                  guest.get("address")) == (policy_shift.DEV_HOSTNAME, policy_shift.DEV_FOLDER, policy_shift.DEV_LABEL,
                                            "from the owner configuration (not recorded)"), where_p,
                 "the guest is not the policy development guest of policy_shift.py")
    r = policy.get("run") or {}
    report.check((r.get("run_id"), r.get("folder"), r.get("run_shift_exit"), r.get("run_shift_error")) ==
                 (run, PILOT_FOLDER + run, 0, None), where_p, "run: not run_shift.py's exit 0 for build/lwfc-dev/%s" % run)
    report.check((r.get("status"), r.get("purpose"), r.get("label")) ==
                 (receipt.get("status"), receipt.get("purpose"), receipt.get("label")), where_p,
                 "run: the status, purpose or label differs from run.json's")
    report.check(r.get("sha256") == sha(folder.raw(base + "run.json")), where_p, "it names run.json SHA-256 %s, run.json "
                 "has %s" % (r.get("sha256"), sha(folder.raw(base + "run.json"))))
    report.check(r.get("check_sha256") == sha(folder.raw(base + "check.json")) and r.get("check_verdict") == check.get("verdict"),
                 where_p, "it names check.json SHA-256 %s and verdict %s, check.json has %s and %s" % (
                     r.get("check_sha256"), r.get("check_verdict"), sha(folder.raw(base + "check.json")), check.get("verdict")))
    # ---- the policy in force before and after the shift: the pushed one
    pushed = manifest.get("push", {}).get("policy_id")
    pol = policy.get("policy") or {}
    report.check(pol.get("expected_id") == pushed, where_p, "the expected id %s is not the pushed %s" % (pol.get("expected_id"), pushed))
    for when in ("before", "after"):
        q = pol.get(when) or {}
        found = policy_shift.policy_id(q.get("policy_line") or "")
        read_id = hex_id(found[0]) if found else None
        report.check((q.get("command"), q.get("exit"), q.get("hostname"), q.get("hostname_matches")) ==
                     (policy_shift.POLICY_COMMAND, 0, policy_shift.DEV_HOSTNAME, True), where_p,
                     "the query %s the shift is not `%s` with exit 0 on %s" % (when, policy_shift.POLICY_COMMAND, policy_shift.DEV_HOSTNAME))
        report.check(read_id == q.get("policy_id") == pushed and found and q.get("immutable") is found[1] is False, where_p,
                     "secpol -Q %s the shift read %s (recorded %s, immutable %s), expected %s" % (
                         when, read_id, q.get("policy_id"), q.get("immutable"), pushed))
    report.check(pol.get("unchanged") is True, where_p, "the policy is not recorded as unchanged")
    # ---- the start command: run_shift.py's, with on -T <type> and nothing else changed
    sc = policy.get("start_command") or {}
    # policy_shift.py recorded both commands with the guest's address replaced by its placeholder, which the pattern of
    # the command it matched before the replacement does not admit: match with a plain token in its place.
    original, sent = sc.get("run_shift") or "", sc.get("sent") or ""
    m = policy_shift.START_COMMAND.fullmatch(original.replace(policy_shift.ADDRESS, "ADDRESS"))
    remote = contract.REMOTE_DIR.format(run=run)
    report.check(m is not None and m.group("remote") == remote and sc.get("rewrites") == 1 and
                 sent.replace(policy_shift.ADDRESS, "ADDRESS") ==
                 policy_shift.TYPED_START % (remote, TYPE, contract.SUPER, m.group("args")) and
                 sent.replace("on -T %s " % TYPE, "", 1) == original, where_p,
                 "the start command sent is not run_shift.py's for %s with on -T %s alone added, once" % (remote, TYPE))
    report.check(original.count(policy_shift.ADDRESS) == sent.count(policy_shift.ADDRESS) == 1, where_p,
                 "the start commands do not carry the address placeholder once each")
    report.check("-U" not in sent.split() and "-U" not in original.split(), where_p,
                 "lwfc_super was started with -U, which the README says was not exercised")
    # ---- the pids: the marker the shell printed before exec, lwfc_super's START line, controller/super.ndjson
    pids = policy.get("pids") or {}
    marker, start = pids.get("marker_pid"), pids.get("start_pid")
    report.check(marker is not None and marker == start and pids.get("equal") is True, where_p,
                 "the LWFC_SUPER_PID marker pid %s is not lwfc_super's START pid %s" % (marker, start))
    plines = pids.get("lines") or []
    mm = policy_shift.MARKER.fullmatch(plines[0]) if plines else None
    ms = policy_shift.EVENT.fullmatch(plines[1]) if len(plines) > 1 else None
    report.check(len(plines) == 2 and mm and int(mm.group(1)) == marker and ms and ms.group(1) == "SUPER" and
                 ms.group(2) == "START" and ms.group(3) == contract.SUPER and int(ms.group(4)) == start, where_p,
                 "its two lines do not give the marker pid %s and the START pid %s" % (marker, start))
    file_marker = next((line for line in lines if policy_shift.MARKER.fullmatch(line)), None)
    file_start = next((line for line in lines if is_start(line)), None)
    report.check(plines[:1] == [file_marker], where_p, "its marker line is not the first LWFC_SUPER_PID line of "
                 "controller/super.ndjson (%r)" % file_marker)
    report.check(plines[1:2] == [file_start], where_p, "its START line is not the first START line of controller/super.ndjson")
    report.check((receipt.get("controller") or {}).get("super_pid") == marker, where_p,
                 "run.json controller.super_pid %s is not the marker pid %s" % ((receipt.get("controller") or {}).get("super_pid"), marker))
    # ---- the type snapshot, read from pidin's own lines
    types = policy.get("types") or {}
    rows = snapshot_rows(types.get("lines") or [])
    spawned = first_spawns(events)
    wanted = [(contract.SUPER, start)] + [(role, spawned.get(role)) for role in contract.ROLES]
    when = ("after lwfc_super and its %d children printed READY, after GuestController.prepare() and before the plant "
            "paired" % len(contract.ROLES))  # what policy_shift.py writes when every READY came before the snapshot
    report.check((types.get("command"), types.get("exit"), types.get("all_ready"), types.get("when")) ==
                 (policy_shift.TYPES_COMMAND, 0, True, when), where_p,
                 "the type snapshot is not `%s` with exit 0 after every READY (all_ready) and before the plant paired" %
                 policy_shift.TYPES_COMMAND)
    ready = {(e["name"], e["pid"]) for e in events if e["event"] == "READY"}
    report.check(all(pid is not None for _, pid in wanted) and all((role, pid) in ready for role, pid in wanted[1:]), where_p,
                 "controller/super.ndjson lacks the first SPAWN or its READY for a role")
    typed = sum(1 for _, pid in wanted if rows.get(pid, ("",))[0] == TYPE)
    report.check(typed == len(wanted) == len(PROCESSES), where_p,
                 "the type snapshot shows %d of %d LWFC processes of type %s" % (typed, len(wanted), TYPE))
    # `grep lwfc_` keeps only lines that name an LWFC binary: they must be the rows of these pids and nothing else, so that
    # the README's counts of rows are counts of the LWFC processes
    problem = snapshot_problem(types.get("lines") or [], wanted)
    report.check(problem is None, where_p, "the type snapshot's rows are not exactly those of lwfc_super's START pid and "
                 "the first pid of each role: %s" % problem)
    names = [PurePosixPath(rows.get(pid, ("", ""))[1]).name for _, pid in wanted]
    report.check(names == [name.split(".")[0] for name, _ in wanted], where_p,
                 "the snapshot's rows name %s, not the binaries of the roles" % names)
    listed = [(p.get("process"), p.get("pid"), p.get("type")) for p in types.get("processes") or []]
    report.check(listed == [(name, pid, rows.get(pid, (None,))[0]) for name, pid in wanted] and
                 types.get("of_type") == typed and types.get("all_of_type") is (typed == len(wanted)), where_p,
                 "the processes it lists are not pidin's lines for lwfc_super's START pid and the first pid of each role")
    report.check((policy.get("stopped"), policy.get("problems"), policy.get("ok")) == (None, [], True), where_p,
                 "it records a stop or problems %s" % policy.get("problems"))
    # the fixed texts that policy_shift.py writes into every record (the tool's digest is checked below)
    report.check((policy.get("clocks"), policy.get("note"), pids.get("source")) ==
                 (policy_shift.CLOCKS, policy_shift.NOTE, policy_shift.PIDS_SOURCE), where_p,
                 "its clocks, note or pids.source text is not policy_shift.py's")
    tool = policy.get("tool") or {}
    data = folder.tree.read(TOOL)
    report.check((tool.get("file"), tool.get("sha256_lf")) == (TOOL, lf_sha(data) if data is not None else None), where_p,
                 "tool: %s with LF SHA-256 %s; %s in this checkout has %s" % (
                     tool.get("file"), tool.get("sha256_lf"), TOOL, lf_sha(data) if data is not None else "(missing)"))


def check_order(folder, manifest, report):
    """Host UTC stamps (one-second, one clock) in order: the push, then each run's queries around its run."""
    stamps = []
    record = folder.json(manifest.get("push", {}).get("record", ""))
    stamps += [("push started", record.get("started_utc")), ("push finished", record.get("finished_utc"))]
    for item in manifest.get("runs", []):
        base, run = "runs/%s/" % item.get("run"), item.get("run")
        receipt, check, policy = folder.json(base + "run.json"), folder.json(base + "check.json"), folder.json(base + POLICY)
        pol = policy.get("policy") or {}
        stamps += [("%s policy.json started_utc" % run, policy.get("started_utc")),
                   ("%s secpol -Q before" % run, (pol.get("before") or {}).get("host_utc")),
                   ("%s run.json started_utc" % run, receipt.get("started_utc")),
                   ("%s type snapshot" % run, (policy.get("types") or {}).get("host_utc")),
                   ("%s run.json finished_utc" % run, receipt.get("finished_utc")),
                   ("%s check.json checked_utc" % run, check.get("checked_utc")),
                   ("%s secpol -Q after" % run, (pol.get("after") or {}).get("host_utc")),
                   ("%s policy.json finished_utc" % run, policy.get("finished_utc"))]
    last, last_what = "", None
    for what, stamp in stamps:
        if not report.check(isinstance(stamp, str) and UTC.fullmatch(stamp), "host UTC", "%s is not a UTC stamp" % what):
            continue
        report.check(stamp >= last, "host UTC", "host UTC goes backwards at %s (%s after %s at %s)" % (what, stamp, last_what, last))
        last, last_what = max(last, stamp), what


# ------------------------------------------------------------------------------------------- figures of the README
def gather(folder, tree, manifest):
    """Every figure the README states, computed from the files (a missing piece raises Bad or one of ERRORS)."""
    F = {"manifest": manifest, "label": manifest["label"]}
    record = folder.json(manifest["push"]["record"])
    steps = {s["step"]: s for s in record["steps"]}
    F["push"] = dict(identity=" ".join(steps["identity"]["output"].split()), before=steps["policy before"]["output"],
                     after=steps["policy after"]["output"], policy=record["policy"], image=record["image"])
    dev = read_json(tree, DEV_MANIFEST)
    F["dev_pushes"] = len(dev["pushes"])
    F["dev_same_image"] = sum(read_json(tree, "results/lwfc-dev-guest/" + p["record"])["image"] == record["image"]
                              for p in dev["pushes"])
    same = [p for p in dev["pushes"] if p["sha256"] == record["policy"]["sha256"]]
    F["same"] = [p["push"] for p in same]
    F["sources"] = [(s["text"], s["path"]) for s in same[0]["sources"]]
    F["compiler"] = same[0]["argv"][:same[0]["argv"].index("-o")]
    F["texts"] = {text: (tree.read(path) or b"").replace(b"\r\n", b"\n").decode("utf-8", "replace") for text, path in F["sources"]}
    # the policy floor: every text that its compile receipt binds (runtime/lwfc/policy/), with its LF text and whether
    # its LF SHA-256 is the bound one
    F["floor"] = [(path, lf_sha(tree.read(path) or b"") == source.get("sha256_lf"),
                   (tree.read(path) or b"").replace(b"\r\n", b"\n").decode("utf-8", "replace"))
                  for path, source in read_json(tree, FLOOR_RECEIPT)["sources"].items()]
    # the session of results/lwfc-dev-guest, read by its own checker: the push in force at each run, smoke-1's io-sock
    # rejections, smoke-2's probes and every pidin table
    dev_folder = dev_guest.Folder(tree)
    F["dev_manifest"] = dev
    F["dev"] = dev_guest.gather(dev_folder, tree, dev, dev_guest.load_records(dev_folder, dev, Report()))
    F["dev_tables"] = [table for run in F["dev"]["runs"].values() for command in run["commands"]
                       for table in dev_guest.pidin_tables(command.get("stdout", ""))]
    F["dev_tables"] += dev_guest.pidin_tables(dev_folder.text("checkpoint-a/pidin-types.txt"))
    F["n_push_records"] = len([name for name in folder.tree.listing(FOLDER) if name.startswith("push/")])
    plan = read_json(tree, PLAN)
    F["plan"] = plan
    F["registered"] = len(dev_guest.registered_runs(tree))
    F["fault_cases"] = [c["id"] for c in read_json(tree, FAULTS)["cases"]]
    F["dates"] = {record["started_utc"][:10], record["finished_utc"][:10]}
    runs = []
    for item in manifest["runs"]:
        base = "runs/%s/" % item["run"]
        receipt, check, policy = folder.json(base + "run.json"), folder.json(base + "check.json"), folder.json(base + POLICY)
        lines = [row["line"] for row in folder.jsonl(base + "controller/super.ndjson")]
        events = dev_guest.lwfc_lines("\n".join(lines))
        spawned = first_spawns(events)
        ready = {(e["name"], e["pid"]) for e in events if e["event"] == "READY"}
        wanted = [(contract.SUPER, policy["pids"]["start_pid"])] + [(role, spawned.get(role)) for role in contract.ROLES]
        runs.append(dict(item=item, receipt=receipt, check=check, policy=policy, events=events,
                         rows=snapshot_rows(policy["types"]["lines"]), table=snapshot_table(policy["types"]["lines"])[0],
                         first_marker=next((line for line in lines if policy_shift.MARKER.fullmatch(line)), None),
                         first_start=next((line for line in lines if is_start(line)), None),
                         ready_ok=all(role in spawned and (role, spawned[role]) in ready for role in contract.ROLES),
                         snapshot_problem=snapshot_problem(policy["types"]["lines"], wanted),
                         slog=folder.text(base + "controller/slog2info.txt"),
                         own_headers=[pidin_header(folder.text(name)) for name in folder.tree.listing(FOLDER) if
                                      name.startswith(base + "controller/snapshot-") and name.endswith(".txt")]))
        F["dates"] |= {policy["started_utc"][:10], policy["finished_utc"][:10]}
    F["runs"] = runs
    F["known"] = record_words(folder, tree, manifest)
    return F


def pidin_header(text):
    """The column names of the `pidin` section of one of run_shift.py's snapshot-*.txt, or None without one."""
    rows = text.split("\n")
    at = rows.index("# --- pidin") if "# --- pidin" in rows else None
    return rows[at + 1].split() if at is not None and at + 1 < len(rows) else None


def record_words(folder, tree, manifest):
    """The names (NAME tokens) of the JSON records the README describes: this folder's manifest.json, push record, and
    each run's run.json and policy.json, results/lwfc/plan.json and results/lwfc-dev-guest/manifest.json."""
    found = set()
    raws = [folder.raw("manifest.json"), folder.raw(manifest["push"]["record"]), tree.read(PLAN), tree.read(DEV_MANIFEST)]
    for item in manifest["runs"]:
        raws += [folder.raw("runs/%s/run.json" % item["run"]), folder.raw("runs/%s/%s" % (item["run"], POLICY))]
    for raw in raws:
        if raw is not None:
            found.update(NAME.findall(raw.decode("utf-8", "replace")))
    return found


def known_name(tree, words_, token):
    """A name that the README may hold outside every claim although it has a digit: a word of the records (words_), a
    tool of TOOLS, a file or folder of this checkout (from the repository root, from results/ or from this folder) or
    the name of a file of this folder."""
    if token in words_ or token in TOOLS:
        return True
    rel = token.rstrip("/")
    for candidate in (rel, "results/" + rel, FOLDER + "/" + rel):
        if tree.read(candidate) is not None or (tree.root / candidate).is_dir():
            return True
    return any(PurePosixPath(name).name == rel for name in tree.listing(FOLDER))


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

    runs, push = F["runs"], F["push"]

    @claim("label")
    def _():
        return F["label"]

    @claim("title")
    def _():
        return "%s development pilots under a QNX security policy" % count_word(len(runs))

    @claim("session")
    def _():
        n = F["n_push_records"]
        return "it pushed %s security polic%s, then ran %s shift%s of" % (
            count_word(n), "y" if n == 1 else "ies", count_word(len(runs)), "" if len(runs) == 1 else "s")

    @claim("registered-runs")
    def _():
        return "the %d registered runs of results/lwfc" % F["registered"]

    @claim("shared")
    def _():
        # what the pilots share with the registered runs: the plan-bound shift and fault files, and the registered build
        bound, build = F["plan"]["registered_sha256"], F["plan"]["registered_build"]
        files = [r for r in runs if bound.get(r["receipt"]["shift"]["path"]) == r["receipt"]["shift"]["sha256"] and (
            not r["receipt"]["fault"] or bound.get(FAULTS) == r["receipt"]["fault"]["faults_sha256"])]
        deployed = [r for r in runs if r["receipt"]["controller"]["build_receipt_sha256"] == build["build_receipt_sha256"]
                    and sorted(r["receipt"]["controller"]["binaries"]) == sorted(build["elf_sha256"]) and all(
                        b["local_sha256"] == b["guest_roundtrip_sha256"] == build["elf_sha256"][name]
                        for name, b in r["receipt"]["controller"]["binaries"].items())]
        return ("%s of the pilots ran the shift and fault files that those runs ran, and %s deployed the QNX build that "
                "results/lwfc/plan.json registered for those runs" % (
                    count_word(len(files)).capitalize(),
                    all_of(len(runs)) if len(deployed) == len(runs) else "%s of them" % count_word(len(deployed))))

    @claim("date")
    def _():
        dates = sorted(F["dates"])
        return "on %s (host UTC)" % dates[0] if len(dates) == 1 else "from %s to %s (host UTC)" % (dates[0], dates[-1])

    @claim("identity")
    def _():
        return "identified itself as `%s`" % push["identity"]

    @claim("image")
    def _():
        image = push["image"]
        same = ("all %d push records" % F["dev_pushes"] if F["dev_same_image"] == F["dev_pushes"] else
                "%d of the %d push records" % (F["dev_same_image"], F["dev_pushes"]))
        return ("the same preparation (`prepared_sha256` `%s`) and build receipt (`build_receipt_sha256` `%s`) as %s of "
                "results/lwfc-dev-guest, with `autostart` %s" % (image["prepared_sha256"], image["build_receipt_sha256"],
                                                                  same, str(image["autostart"]).lower()))

    @claim("push-ids")
    def _():
        return "`secpol -Q` read `%s` before the push and `%s` after it" % (push["before"], push["after"])

    @claim("policy-id")
    def _():
        return "`%s`" % push["policy"]["policy_id"]

    @claim("push-file")
    def _():
        p = push["policy"]
        back = "equal" if p["roundtrip_sha256"] == p["sha256"] else "different (`%s`)" % p["roundtrip_sha256"]
        kind = "immutable" if p["immutable"] else "mutable"
        return "`%s`, %d bytes, SHA-256 `%s`, policy id `%s`, %s; the copy read back from the guest was %s" % (
            p["file"], p["bytes"], p["sha256"], p["policy_id"], kind, back)

    @claim("same-pushes")
    def _():
        if not F["same"]:
            return "a file that no push of results/lwfc-dev-guest had"
        return "the file of push%s %s of results/lwfc-dev-guest" % ("es" if len(F["same"]) > 1 else "", words(F["same"]))

    @claim("push-sources")
    def _():
        texts = [text for text, _ in F["sources"]]
        base = [t for t in texts if t in dev_guest.BASE]
        return "compiled with `%s` from %s, then the add-ons %s, in that order" % (
            " ".join(F["compiler"]), " and ".join("`%s`" % t for t in base),
            words("`%s`" % t for t in texts if t not in dev_guest.BASE))

    @claim("command")
    def _():
        ids = {item["argv"][item["argv"].index("--expect-policy-id") + 1] for item in F["manifest"]["runs"]}
        return ("`python -B -m runtime.lwfc.policy_shift --owner-config %s --shift <shift file> [--fault <case>] "
                "--expect-policy-id %s`" % (OWNER_CONFIG, ids.pop() if len(ids) == 1 else "(differs between the runs)"))

    @claim("host-clock")
    def _():
        clocks = {json.dumps(r["receipt"]["host_clock"], sort_keys=True) for r in runs}
        if len(clocks) != 1:
            return "host clocks that differ between the runs"
        clock = json.loads(clocks.pop())
        return "CPython %s with the host monotonic clock `%s` (resolution %s s)" % (
            clock["python"], clock["implementation"], repr(float(clock["resolution_s"])))

    @claim("build")
    def _():
        build = F["plan"]["registered_build"]
        return ("the build receipt that results/lwfc/plan.json `registered_build` names (SHA-256 `%s`), and run.json "
                "records the %d ELFs with the plan's digests" % (build["build_receipt_sha256"], len(build["elf_sha256"])))

    @claim("build-source")
    def _():
        m = re.match(r"(\S+) at ([0-9a-f]{7})[0-9a-f]{33}\b", F["plan"]["registered_build"]["source"])
        return "the ELFs of %s %s, as `registered_build` `source` gives it" % (m.group(1), m.group(2))

    @claim("runs-table")
    def _():
        lines = ["| Run (`runs/<run>/`) | Shift file | Fault case | Plant steps of %d ms | `secpol -Q` before and after "
                 "the shift | lwfc_super pid (marker and `START`) | Rows of type `%s` in the type snapshot |" % (
                     run_shift.STEP_MS, TYPE), "|---|---|---|---:|---|---:|---|"]
        for r in runs:
            pol, pids = r["policy"]["policy"], r["policy"]["pids"]
            pid = ("%d" % pids["marker_pid"] if pids["marker_pid"] == pids["start_pid"] else
                   "%s and %s" % (pids["marker_pid"], pids["start_pid"]))
            typed = sum(1 for _, kind, _ in r["table"] if kind == TYPE)  # every row of pidin's lines, counted as listed
            lines.append("| `%s` | `%s` | %s | %d | `%s`, `%s` | %s | %d of %d |" % (
                r["item"]["run"], r["receipt"]["shift"]["path"], "`%s`" % r["item"]["fault"] if r["item"]["fault"] else "none",
                r["receipt"]["plant"]["steps"], pol["before"]["policy_id"], pol["after"]["policy_id"], pid, typed, len(r["table"])))
        return "\n".join(lines)

    @claim("pids")
    def _():
        equal = all(r["policy"]["pids"]["marker_pid"] == r["policy"]["pids"]["start_pid"] for r in runs)
        first = all(r["policy"]["pids"]["lines"] == [r["first_marker"], r["first_start"]] for r in runs)
        if equal and first:
            return ("They are equal in every run, so `on -T` ran `lwfc_super` in place, and both lines are the first such "
                    "lines of `controller/super.ndjson`")
        return "They are %sequal in every run, and the lines are %sthe first such lines of `controller/super.ndjson`" % (
            "" if equal else "not ", "" if first else "not ")

    @claim("snapshot-when")
    def _():
        if all(r["ready_ok"] and r["first_start"] and r["policy"]["types"]["all_ready"] is True and
               r["policy"]["types"]["when"].endswith("before the plant paired") for r in runs):
            return ("taken in each run after `lwfc_super`'s `START` line and the `READY` line of each of its %s children, "
                    "and before the plant paired" % count_word(len(contract.ROLES)))
        return "not taken in every run after the `READY` line of each child and before the plant paired"

    @claim("snapshot-rows")
    def _():
        if all(r["snapshot_problem"] is None for r in runs):
            return ("Its rows are those of `lwfc_super` and of the first process that `lwfc_super` spawned for each role, "
                    "and no other")
        return "Its rows are not just those of `lwfc_super` and of the first process that `lwfc_super` spawned for each role"

    @claim("when-text")
    def _():
        texts = {r["policy"]["types"]["when"] for r in runs}
        return "`%s`" % texts.pop() if len(texts) == 1 else "texts that differ between the runs"

    @claim("super-ready")
    def _():
        n = sum(1 for r in runs for e in r["events"] if e["event"] == "READY" and e["name"] == contract.SUPER)
        if n == 0 and all(r["first_start"] for r in runs):
            return ("`lwfc_super` itself prints a `START` line, and no `controller/super.ndjson` of the %s runs holds a "
                    "`READY` line of `lwfc_super`" % count_word(len(runs)))
        return "%d `READY` lines of `lwfc_super` are in the runs' `controller/super.ndjson`" % n

    @claim("list-only")
    def _():
        return ("the type snapshots list only the LWFC processes" if all(r["snapshot_problem"] is None for r in runs) else
                "the type snapshots list more than the LWFC processes")

    @claim("files-table")
    def _():
        bound = F["plan"]["registered_sha256"]
        lines = ["| File | Raw SHA-256, as run.json records it | Bound by results/lwfc/plan.json |", "|---|---|---|"]
        seen = []
        for r in runs:
            shift = r["receipt"]["shift"]
            if shift["path"] not in seen:
                seen.append(shift["path"])
                lines.append("| `%s` | `%s` | %s |" % (shift["path"], shift["sha256"], "yes" if bound.get(shift["path"]) ==
                                                         shift["sha256"] else "no" if shift["path"] not in bound else "no: another digest"))
            fault = r["receipt"]["fault"]
            if fault and FAULTS not in seen:
                seen.append(FAULTS)
                lines.append("| `%s` (case `%s`) | `%s` | %s |" % (FAULTS, fault["id"], fault["faults_sha256"], "yes" if bound.get(
                    FAULTS) == fault["faults_sha256"] else "no"))
        return "\n".join(lines)

    @claim("checks-table")
    def _():
        lines = ["| Run | Verdict | Orders done | Lease, permit, interlock and separation violations | Minimum disc gap | "
                 "Replies compared with the journal | Journal lines replayed | Journal incarnations | Plant re-simulation |",
                 "|---|---|---:|---|---:|---|---|---:|---|"]
        for r in runs:
            c = r["check"]["checks"]
            interlocks = sum(v["violations"] for k, v in c["interlocks"].items() if isinstance(v, dict))
            replay = c["replay"]
            lines.append("| `%s` | %s | %d of %d | %d, %d, %d, %d | %s m | %d, %d mismatched | %d, %d mismatches, `%s` | %d | %s |" % (
                r["item"]["run"], r["check"]["verdict"], c["orders"]["done"], c["orders"]["orders"], c["leases"]["violations"],
                c["permits"]["violations"], interlocks, c["separation"]["violations"], number(c["separation"]["min_gap_m"]),
                c["wire_vs_journal"]["compared"], c["wire_vs_journal"]["mismatched"], replay["compared"], replay["mismatches"],
                replay["result"], c["journal"]["incarnations"],
                "no difference" if c["plant_replay"]["first_difference"] is None else "a difference"))
        return "\n".join(lines)

    @claim("counts-table")
    def _():
        keys = ("door_f_crossings", "conveyor_b_pickups", "lift_w_deliveries", "lift_w_raised")
        lines = ["| Run | %s |" % " | ".join("`%s`" % k for k in keys), "|---|" + "---:|" * len(keys)]
        for r in runs:
            lines.append("| `%s` | %s |" % (r["item"]["run"], " | ".join("%d" % r["check"]["counts"][k] for k in keys)))
        return "\n".join(lines)

    for index in range(len(runs)):
        def checks_of(index=index):
            r = runs[index]
            names = list(r["check"]["checks"])
            state = "all ok" if all(v.get("ok") for v in r["check"]["checks"].values()) else "not all ok"
            return "`%s`: the %d checks of its `check.json`, %s: %s" % (
                r["item"]["run"], len(names), state, words("`%s`" % n for n in names))
        claim("checks-%s" % runs[index]["item"]["run"])(checks_of)

    @claim("fault")
    def _():
        r = next(r for r in runs if r["item"]["fault"])
        death = next(e for e in r["events"] if e["event"] == "DEATH")
        respawn = next(e for e in r["events"] if e["event"] == "SPAWN" and e["name"] == death["name"] and e["pid"] != death["pid"])
        ready = next((e for e in r["events"] if e["event"] == "READY" and e["pid"] == respawn["pid"]), None)
        return ("`DEATH` of `%s` pid %d with `status=%s`, then `SPAWN` of pid %d with `attempt=%s`%s" % (
            death["name"], death["pid"], death["fields"].get("status"), respawn["pid"], respawn["fields"].get("attempt"),
            " and its `READY` with `incarnation=%s`" % ready["fields"].get("incarnation") if ready else ", without a `READY`"))

    @claim("snapshot-fault")
    def _():
        r = next(r for r in runs if r["item"]["fault"])
        death = next(e for e in r["events"] if e["event"] == "DEATH")
        respawn = next(e for e in r["events"] if e["event"] == "SPAWN" and e["name"] == death["name"] and e["pid"] != death["pid"])
        killed_in = death["pid"] in r["rows"] and r["rows"][death["pid"]][1].endswith(death["name"].split(".")[0])
        new_in = any(respawn["pid"] in x["rows"] for x in runs)
        return "the snapshot's `%s` is pid %d, %s; its successor, pid %d, is %s" % (
            death["name"], death["pid"], "the process the fault killed" if killed_in else "not the process the fault killed",
            respawn["pid"], "in a snapshot" if new_in else "in no snapshot")

    @claim("own-snapshots")
    def _():
        headers = [h for r in runs for h in r["own_headers"]]
        if headers and all(h and "pid" in h and "type" not in h for h in headers):
            return "run_shift.py's own `pidin` snapshots (`controller/snapshot-*.txt`) print no types"
        return "run_shift.py's own `pidin` snapshots (`controller/snapshot-*.txt`) do not all lack a type column"

    @claim("uid")
    def _():
        ready = [e for r in runs for e in r["events"] if e["event"] == "READY"]
        start = [e for r in runs for e in r["events"] if e["event"] == "START" and e["kind"] == "SUPER"]
        uid0 = sum(e["fields"].get("uid") == "0" for e in ready)
        root = sum(e["fields"].get("user") == "root" for e in start)
        return "%s %d `READY` lines of the %s runs' `controller/super.ndjson` report `uid=0`, and %s %d `START` lines `user=root`" % (
            "all" if uid0 == len(ready) else "%d of the" % uid0, len(ready), count_word(len(runs)),
            "all" if root == len(start) else "%d of the" % root, len(start))

    @claim("single-type")
    def _():
        declared = TYPE_DECLARATION.findall(F["texts"]["lwfc-single.secpol"])
        # both counts from the rows themselves; check_policy_record requires the rows to be the LWFC processes
        processes = sum(len(r["table"]) for r in runs)
        typed = sum(1 for r in runs for _, t, _ in r["table"] if t == TYPE)
        what = ("declares one type, `%s`" % declared[0] if len(declared) == 1 else "declares the types %s" % words(
            "`%s`" % t for t in declared))
        return "`lwfc-single.secpol` %s, and %s %d LWFC processes of the %s type snapshots are of type `%s`" % (
            what, "all" if typed == processes else "%d of the" % typed, processes, count_word(len(runs)), TYPE)

    @claim("incarnations")
    def _():
        r = next(r for r in runs if r["item"]["fault"])
        c = r["check"]["checks"]
        n, m = c["journal"]["incarnations"], c["replay"]["incarnations"]
        ready = sum(1 for e in r["events"] if e["event"] == "READY" and e["name"] == TRAFFIC)
        if n == m == ready == 2 and c["replay"]["result"] == "MATCH":
            return "The journal holds both incarnations, and both replay"
        return "The journal holds %s incarnations of the %s that printed `READY`, and the replay ran %s with `%s`" % (
            count_word(n), count_word(ready), count_word(m), c["replay"]["result"])

    @claim("refusal")
    def _():
        rejections = sum(r["slog"].count("check_ability") for r in runs)
        errors = sum(1 for r in runs for e in r["events"] if e["event"] == "ERROR")
        if not rejections and not errors:
            return ("The runs do not show a refusal by the policy: no `controller/slog2info.txt` holds a `check_ability` "
                    "line, and no `controller/super.ndjson` an `ERROR` line")
        return "The runs' records hold %d `check_ability` and %d `ERROR` lines" % (rejections, errors)

    @claim("sshd-type")
    def _():
        rules = [(text, m.groups()) for text, _ in F["sources"] for m in DERIVE_TYPE.finditer(F["texts"][text])]
        if len(rules) == 1 and rules[0][1][1] == "privsep":
            text, (source, name, new) = rules[0]
            return ("of the pushed texts only `%s` has a `derive_type` rule, `derive_type %s %s %s;`, by which sshd's "
                    "privilege separation child takes the type `%s` at each SSH login" % (text, source, name, new, new))
        return "the pushed texts hold %d `derive_type` rules" % len(rules)

    @claim("dev-untyped")
    def _():
        rows = [row for table in F["dev_tables"] for row in table if "lwfc_" not in row[2]]
        if rows and all(row[1] == UNTYPED for row in rows):
            return "in every `pidin` capture of results/lwfc-dev-guest the processes outside the LWFC set had no type"
        return "in the `pidin` captures of results/lwfc-dev-guest %d processes outside the LWFC set had a type" % sum(
            1 for row in rows if row[1] != UNTYPED)

    @claim("smoke-2")
    def _():
        dev = F["dev"]
        number_ = dev["order"]["in_force"]["smoke-2"]
        same = next(p for p in F["dev_manifest"]["pushes"] if p["push"] == number_)["sha256"] == push["policy"]["sha256"]
        _, lines, codes = next(s for s in dev["s2"]["probes"] if s[0] == "untyped root shell")
        read = any(line.startswith(dev_guest.TABLE_HEADER) for line in lines) and codes.get("exit") == 0
        return "push %d of results/lwfc-dev-guest, %s, the untyped root shell of smoke-2 %s `/dev/lwfc/fleet` (`exit=%s`)" % (
            number_, "the file of this push" if same else "another file than this push's", "read" if read else
            "did not read", codes.get("exit"))

    @claim("smoke-1")
    def _():
        dev = F["dev"]
        number_ = dev["order"]["in_force"]["smoke-1"]
        p = next(q for q in F["dev_manifest"]["pushes"] if q["push"] == number_)
        texts = dev_guest.names(p)
        base = [t for t in texts if t in dev_guest.BASE]
        addons = [t for t in texts if t not in dev_guest.BASE]
        without = [t for t, _ in F["sources"] if t not in texts]
        return ("push %d of results/lwfc-dev-guest (`%s`: the floor's %s with the add-ons %s, without %s), io-sock %s "
                "lwfc_gw `%s` (smoke-1)" % (
                    number_, p["policy_id"], " and ".join("`%s`" % t for t in base), words("`%s`" % t for t in addons),
                    words("`%s`" % t for t in without) if without else "none of this push's texts",
                    "refused" if dev["s1"]["rejected_before"] else "did not refuse", JAILROOT))

    @claim("floor-texts")
    def _():
        return "Its receipt-bound texts are %s" % words("`%s`" % PurePosixPath(path).name for path, _, _ in F["floor"])

    @claim("floor-bound")
    def _():
        bound = sum(1 for _, ok, _ in F["floor"] if ok)
        if bound == len(F["floor"]):
            return "%s have the LF SHA-256 that results/lwfc-policy/compile-receipt.json binds" % all_of(bound)
        return "%d of the %d have the LF SHA-256 that results/lwfc-policy/compile-receipt.json binds" % (bound, len(F["floor"]))

    @claim("jailroot")
    def _():
        floor = [PurePosixPath(path).name for path, _, _ in F["floor"]]
        naming = [PurePosixPath(path).name for path, _, text in F["floor"] if JAILROOT in text]
        pushed = [t for t, _ in F["sources"] if t in floor]
        other = [t for t in floor if t not in pushed]
        gw = F["texts"].get("lwfc-gw-socket.secpol", "")
        declares = JAILROOT in ABILITY_DECLARATION.findall(gw)
        grants = bool(re.search(r"allow\s+%s\s+self:ability\s*\{[^}]*%s" % (TYPE, re.escape(JAILROOT)), gw))
        # Each outcome in its own words, so that no rendering is part of another (the claim is found as a substring).
        found = ("none of them names `%s`" % JAILROOT if not naming else
                 "%s of them, %s, name `%s`" % (count_word(len(naming)), words("`%s`" % t for t in naming), JAILROOT))
        return "%s; this push compiled %s of them, not %s, and `lwfc-gw-socket.secpol` %s" % (
            found, " and ".join("`%s`" % t for t in pushed), words("`%s`" % t for t in other) if other else "every one",
            "declares it and grants it to `%s`" % TYPE if declares and grants else "does not both declare and grant it")

    @claim("addons-not-floor")
    def _():
        floor = {path for path, _, _ in F["floor"]}
        inside = [path for text, path in F["sources"] if text not in dev_guest.BASE and path in floor]
        return ("They are not part of the policy floor: results/lwfc-policy/compile-receipt.json binds none of them" if not
                inside else "results/lwfc-policy/compile-receipt.json binds %s" % words(inside))

    @claim("kinds")
    def _():
        kinds = ["`%s`%s" % (r["check"]["shift"], " with fault case `%s`" % r["item"]["fault"] if r["item"]["fault"] else "")
                 for r in runs]
        ran = {r["item"]["fault"] for r in runs if r["item"]["fault"]}
        return "one run each of %s: the other %d of the %d fault cases of results/lwfc/faults.json did not run under the policy" % (
            words(kinds), len([c for c in F["fault_cases"] if c not in ran]), len(F["fault_cases"]))

    return out


def check_readme(folder, rendered, report, known=lambda token: False):
    """Each claim word for word. Outside every claim: a run name of results/lwfc-dev-guest fails; a digit fails unless it
    belongs to commit 8a62ad5, a product name or a name that known() accepts (a token that looks like a digest in either
    case is no name); and a number word fails unless it lies inside such a name."""
    try:
        text = folder.text("README.md")
    except Bad as exc:
        report.fail("README", str(exc))
        return
    covered = bytearray(len(text))

    def cover(start, end):
        covered[start:end] = b"\x01" * (end - start)

    def line(at):
        return text.count("\n", 0, at) + 1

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
    for m in re.finditer(r"\b(?:%s)\b" % "|".join(COMMITS), text):
        cover(m.start(), m.end())
    # a run of results/lwfc-dev-guest only inside a claim, which binds what is said of it to that session's records
    for m in RUN_NAME.finditer(text):
        if not all(covered[m.start():m.end()]):
            report.fail("README", "line %d: %s names a run of results/lwfc-dev-guest outside every claim" % (
                line(m.start()), m.group()))
            cover(m.start(), m.end())
    # a name whose digits no claim, commit or product covers must be a path, a file of this folder, a record's word or a tool
    names_ = [m for m in NAME.finditer(text) if not HEXLIKE.fullmatch(m.group())]
    for m in names_:
        if any(text[i].isdigit() and not covered[i] for i in range(m.start(), m.end())):
            if not known(m.group()):
                report.fail("README", "line %d: the name %r is neither a path of this checkout nor a word of the records "
                            "it describes" % (line(m.start()), m.group()))
            cover(m.start(), m.end())
    for m in re.finditer(r"[0-9]+", text):
        if not all(covered[m.start():m.end()]):
            report.fail("README", "line %d: a figure outside every claim: %r" % (
                line(m.start()), text[max(0, m.start() - 30):m.end() + 10]))
    # a number word only inside a claim, or inside a longer name that known() accepts (lwfc-single.secpol)
    for m in NUMBER_WORD.finditer(text):
        if all(covered[m.start():m.end()]):
            continue
        inside = next((n for n in names_ if n.start() <= m.start() and m.end() <= n.end() and n.group() != m.group()), None)
        if inside is None or not known(inside.group()):
            report.fail("README", "line %d: a number word outside every claim: %r" % (
                line(m.start()), text[max(0, m.start() - 30):m.end() + 10]))


# --------------------------------------------------------------------------------------------------------- --check
def run_checks(tree):
    report, folder = Report(), Folder(tree)
    check_sums(folder, report)
    check_privacy(folder, report)
    try:
        manifest = folder.json("manifest.json")
    except Bad as exc:
        report.fail("manifest", str(exc))
        return report
    try:
        plan = read_json(tree, PLAN)
    except Bad as exc:
        report.fail("plan", str(exc))
        return report
    for where, step in (("manifest", lambda: check_manifest(folder, tree, manifest, report)),
                        ("push", lambda: check_push(folder, tree, manifest, report)),
                        ("policy texts", lambda: check_texts(tree, manifest, report)),
                        ("host UTC", lambda: check_order(folder, manifest, report))):
        try:
            step()
        except (Bad,) + ERRORS as exc:
            report.fail(where, "%s: %s" % (type(exc).__name__, exc))
    for item in manifest.get("runs", []):
        try:
            check_run(folder, tree, manifest, item, plan, report)
        except (Bad,) + ERRORS as exc:
            report.fail(str(item.get("run")), "%s: %s" % (type(exc).__name__, exc))
    try:
        figures = gather(folder, tree, manifest)
    except (Bad,) + ERRORS as exc:
        report.fail("README", "the figures cannot be read from the files: %s: %s" % (type(exc).__name__, exc))
    else:
        check_readme(folder, claims(figures), report, lambda token: known_name(tree, figures["known"], token))
    return report


# ------------------------------------------------------------------------------------------------------- --recheck
def build_folder(host_build):
    path = Path(host_build)
    path = path if path.is_absolute() else ROOT / path
    path = path.resolve()
    if ROOT.resolve() not in path.parents:
        raise SystemExit("check_policy_shifts: --host-build must be a folder inside this checkout (check_lwfc.py names "
                         "its replay executable relative to the checkout)")
    return path


def assess(recorded, rechecked, retained, host_receipt):
    """(problems, explained) for the re-check of a copy of one run: rechecked is the check.json that check_lwfc.py wrote
    into the copy, recorded the committed one, retained the committed run folder, host_receipt the replay build's
    build.json. Reuses scripts/recheck_lwfc_pilots.py: differences, LEGITIMATE, failing_checks and core_digests."""
    problems, explained = [], []
    was, now = recorded.get("verdict"), rechecked.get("verdict")
    if not (was == now == "PASS"):
        problems.append("verdict %s, recorded %s: a policy shift pilot here must pass, as recorded" % (now, was))
    failing, recorded_failing = recheck.failing_checks(rechecked), recheck.failing_checks(recorded)
    if failing or recorded_failing:
        problems.append("failing checks %s; recorded %s" % (", ".join(failing) or "none", ", ".join(recorded_failing) or "none"))
    for path, old, new in recheck.differences(recorded, rechecked):
        if path in recheck.LEGITIMATE:
            explained.append((path, old, new, recheck.LEGITIMATE[path]))
        else:
            problems.append("%s: recorded %s, re-check %s" % (path, old if old is not None else "(absent)",
                                                             new if new is not None else "(absent)"))
    replay = (rechecked.get("checks") or {}).get("replay") or {}
    if (replay.get("provenance") or {}).get("ok") is not True:
        problems.append("replay provenance: the replay build's core is not the one the run's controller was built from")
    exe = replay.get("executable") or ""
    if not exe or replay.get("executable_sha256") != (host_receipt.get("output_sha256") or {}).get(PurePosixPath(exe).name):
        problems.append("the replay executable %s is not the one the replay build's build.json records" % (exe or "(none)"))
    receipt_path = Path(retained) / "controller" / "qnx-build.json"
    guest = recheck.core_digests(json.loads(receipt_path.read_text(encoding="utf-8")).get("source_sha256_lf") or {}) if \
        receipt_path.is_file() else {}
    host = recheck.core_digests(host_receipt.get("source_sha256_lf") or {})
    if not guest or guest != host:
        differ = sorted(k for k in set(guest) | set(host) if guest.get(k) != host.get(k))
        problems.append("the replay build's core differs from the run's build receipt: %s" % (", ".join(differ) or "no core files"))
    return problems, explained


def recheck_run(retained, tmp, host_receipt, say):
    """Re-check a copy of one run folder in tmp: (accepted, problems, explained)."""
    retained = Path(retained)
    before = recheck.digests(retained)
    copy = Path(tmp) / retained.name
    shutil.copytree(retained, copy, ignore=shutil.ignore_patterns(POLICY))
    problems = ["the copy against its run.json: " + p for p in recheck.intact(copy)]
    result = check_lwfc.check(copy)
    say(check_lwfc.summary_text(result))
    rechecked = json.loads((copy / "check.json").read_text(encoding="utf-8"))  # as written, compared as JSON
    recorded = json.loads((retained / "check.json").read_text(encoding="utf-8"))
    more, explained = assess(recorded, rechecked, retained, host_receipt)
    problems += more
    if recheck.digests(retained) != before:
        problems.append("the committed folder changed during the re-check")
    return not problems, problems, explained


def with_host_build(host_build, action):
    """Run action(host_receipt) with check_lwfc.HOST_BUILD set to the replay build; returns its result, or None."""
    folder = build_folder(host_build)
    receipt_path = folder / "build.json"
    if not receipt_path.is_file():
        print("RECHECK FAIL: %s/build.json is missing; build it with python runtime/lwfc/build_lwfc.py --replay-core %s" % (
            folder.relative_to(ROOT.resolve()).as_posix(), REPLAY_CORE))
        return None
    saved = check_lwfc.HOST_BUILD
    check_lwfc.HOST_BUILD = folder
    try:
        return action(json.loads(receipt_path.read_text(encoding="utf-8")))
    finally:
        check_lwfc.HOST_BUILD = saved


def recheck_all(host_build=HOST_BUILD, runs=None, root=ROOT, say=print):
    """Re-check copies of the run folders; returns the number of runs not accepted (1 when the build is missing)."""
    folder = Path(root) / FOLDER / "runs"
    names = runs or sorted(p.name for p in folder.iterdir() if p.is_dir())

    def action(host_receipt):
        failures, why = 0, {}
        say("replay build: %s (%s)" % (host_build, host_receipt.get("core")))
        with tempfile.TemporaryDirectory(prefix="lwfc-policy-shift-") as tmp:
            for name in names:
                accepted, problems, explained = recheck_run(folder / name, tmp, host_receipt, say)
                say("RECHECK %s %s: %s" % ("PASS" if accepted else "FAIL", name, "PASS as recorded, every check and number "
                    "equal; %d fields differ, each explained" % len(explained) if accepted else "not reproduced"))
                for path, old, new, reason in explained:
                    say("  differs: %s: recorded %s, re-check %s" % (path, old, new))
                    why[path] = reason
                for problem in problems:
                    say("  - " + problem)
                failures += not accepted
        if why:
            say("Fields that differ from a committed check.json, and why they may (no other field may differ):")
            for path, reason in why.items():
                say("  %s: %s" % (path, reason))
        say("%d of %d policy shift pilots re-checked as recorded" % (len(names) - failures, len(names)))
        return failures

    result = with_host_build(host_build, action)
    return 1 if result is None else result


# ------------------------------------------------------------------------------------------------- the negatives
def resummed(tree, changes):
    """changes plus a SHA256SUMS that lists the changed folder, so that only the check aimed at can fail."""
    changed = tree.changed(changes)
    folder = Folder(changed)
    lines = ["%s  %s\n" % (sha(folder.raw(name)), name) for name in changed.listing(FOLDER) if name != SUMS]
    return {**changes, FOLDER + "/" + SUMS: "".join(lines).encode("ascii")}


def refitted(tree, run, run_edit=None, check_edit=None, files=None, policy_edit=None):
    """Changes that edit a run's files, run.json, check.json or policy.json and make run.json files_sha256, policy.json's
    digests of run.json and check.json and SHA256SUMS fit them, so that only the check aimed at can fail (with no edit,
    the changes only re-serialise the three JSON records, and the folder still passes)."""
    folder, base = Folder(tree), "runs/%s/" % run
    changes = {}
    receipt = json.loads(json.dumps(folder.json(base + "run.json")))
    for name, edit in (files or {}).items():
        new = edit(folder.raw(base + name))
        changes[FOLDER + "/" + base + name] = new
        if new is not None and name in receipt.get("files_sha256", {}):
            receipt["files_sha256"][name] = sha(new)
    if run_edit:
        run_edit(receipt)
    run_raw = (json.dumps(receipt, indent=2) + "\n").encode("utf-8")
    check = json.loads(json.dumps(folder.json(base + "check.json")))
    if check_edit:
        check_edit(check)
    check_raw = (json.dumps(check, indent=2) + "\n").encode("utf-8")
    record = json.loads(json.dumps(folder.json(base + POLICY)))
    if policy_edit:
        policy_edit(record)
    record["run"].update(sha256=sha(run_raw), check_sha256=sha(check_raw))
    changes.update({FOLDER + "/" + base + "run.json": run_raw, FOLDER + "/" + base + "check.json": check_raw,
                    FOLDER + "/" + base + POLICY: (json.dumps(record, indent=1) + "\n").encode("utf-8")})
    return resummed(tree, changes)


def negative_cases(tree):
    """[(name, changes, the reason the check must name)]. Each change is made on an in-memory copy."""
    folder = Folder(tree)
    manifest = folder.json("manifest.json")
    items = manifest["runs"]
    smoke = next(i["run"] for i in items if not i["fault"] and "smoke" in i["shift"])
    full = next(i["run"] for i in items if not i["fault"] and i["run"] != smoke)
    faulted = next(i["run"] for i in items if i["fault"])

    def path(name):
        return FOLDER + "/" + name

    def as_json(value):
        return (json.dumps(value, indent=1) + "\n").encode("utf-8")

    def edited_json(name, edit):
        data = json.loads(json.dumps(folder.json(name)))
        edit(data)
        return resummed(tree, {path(name): as_json(data)})

    def text(name, old, new, sums=True):
        data = folder.raw(name).decode("utf-8")
        if old not in data:
            raise Bad("negative case: %r is not in %s" % (old, name))
        changes = {path(name): data.replace(old, new, 1).encode("utf-8")}
        return resummed(tree, changes) if sums else changes

    def gz(name, edit):
        data = folder.text(name)
        new = edit(data)
        if new == data:
            raise Bad("negative case: the edit of %s changes nothing" % name)
        return resummed(tree, {path(name): gzip.compress(new.encode("utf-8"), mtime=0)})

    def note(content):
        return resummed(tree, {path("notes.txt"): content.encode("utf-8")})

    def policy(run):
        return "runs/%s/%s" % (run, POLICY)

    def after_id(p):
        p["policy"]["after"].update(policy_line="policy id:2e60b299", policy_id="0x2e60b299")

    def before_zero(p):
        p["policy"]["before"].update(policy_line="policy id:0", policy_id="0x00000000")

    def untyped(p, keep_processes=False):
        t = p["types"]
        t["lines"][3] = t["lines"][3].replace(" %s " % TYPE, " %s%s " % (UNTYPED, " " * (len(TYPE) - 1)), 1)
        if not keep_processes:
            t["processes"][3]["type"] = UNTYPED
            t.update(of_type=t["of_type"] - 1, all_of_type=False)

    def start_mismatch(p):
        pids = p["pids"]
        other = pids["marker_pid"] + 1
        pids["lines"][1] = pids["lines"][1].replace(" %d " % pids["start_pid"], " %d " % other, 1)
        pids["start_pid"] = other
        p["types"]["processes"][0]["pid"] = other

    def start_line(p):
        p["pids"]["lines"][1] = p["pids"]["lines"][1].replace("sched=RR30", "sched=RR29", 1)

    def sent(p):
        p["start_command"]["sent"] = p["start_command"]["sent"].replace("--port 47210", "--port 47211", 1)

    def with_user(p):
        for key in ("run_shift", "sent"):
            p["start_command"][key] = p["start_command"][key].replace(" --port ", " -U 732:732 --port ", 1)

    def respawned_in_snapshot(p):
        p["types"]["lines"].append(" %d %s           tmp/lwfc-%s/lwfc_traffic" % (respawn_pid, TYPE, faulted))

    def extra_row(kind, path_):
        """A row that `grep lwfc_` would keep, for a pid that is neither lwfc_super's nor a first spawn."""
        def edit(p):
            p["types"]["lines"].append(" 4000000 %-16s %s" % (kind, path_))
        return edit

    def fitted(run, **edits):
        return refitted(tree, run, **edits)

    def insert_after(test, new_row):
        def edit(raw):
            rows = raw.decode("utf-8").split("\n")
            at = next(i for i, row in enumerate(rows) if test(row))
            return "\n".join(rows[:at + 1] + [new_row(rows[at])] + rows[at + 1:]).encode("utf-8")
        return edit

    def super_ready(row):
        """lwfc_super's START line as a READY line of lwfc_super."""
        data = json.loads(row)
        data["line"] = re.sub(r" START (lwfc_super \d+) .*", r" READY \1 uid=0", data["line"])
        return json.dumps(data)

    def pidin_type_column(raw):
        rows = raw.decode("utf-8").split("\n")
        at = rows.index("# --- pidin") + 1
        rows[at] = rows[at].replace(" tid ", " type ", 1)
        return "\n".join(rows).encode("utf-8")

    def dev_file(name, edit):
        """A file of results/lwfc-dev-guest changed in memory (its own SHA256SUMS is check_dev_guest.py's business)."""
        return {DEV_FOLDER + "/" + name: edit(tree.read(DEV_FOLDER + "/" + name))}

    def dev_jsonl(name, index, edit):
        def change(raw):
            rows = [json.loads(row) for row in raw.decode("utf-8").splitlines() if row.strip()]
            edit(rows[index])
            return "".join(json.dumps(row) + "\n" for row in rows).encode("utf-8")
        return dev_file(name, change)

    def dev_manifest(edit):
        def change(raw):
            data = json.loads(raw)
            edit(data)
            return (json.dumps(data, indent=1) + "\n").encode("utf-8")
        return dev_file("manifest.json", change)

    def smoke_1_after(m):
        """The timeline with push 4 in force when smoke-1 started."""
        at = next(i for i, e in enumerate(m["timeline"]) if e.get("event") == "run" and e.get("run") == "smoke-1")
        m["timeline"][at - 1] = {"event": "push", "push": 4}

    def session_push(number_, edit):
        def change(m):
            edit(next(p for p in m["pushes"] if p["push"] == number_))
        return change

    def other_order(p):
        """Two add-ons in the other order, with argv to match: a push that secpolcompile would accept as it reads it."""
        p["sources"][2], p["sources"][3] = p["sources"][3], p["sources"][2]
        p["argv"] = p["argv"][:4] + [source["text"] for source in p["sources"]]

    def another_file(m):
        for p in m["pushes"]:
            if p["sha256"] == digest:
                p["sha256"] = "0" * 64

    def receipt_digest(raw):
        data = json.loads(raw)
        data["sources"][single]["sha256_lf"] = "0" * 64
        return (json.dumps(data, indent=2) + "\n").encode("utf-8")

    def plan_edit(edit):
        """results/lwfc/plan.json changed in memory."""
        data = json.loads(tree.read(PLAN))
        edit(data)
        return (json.dumps(data, indent=2) + "\n").encode("utf-8")

    def drop_ready(role):
        def edit(raw):
            return "\n".join(row for row in raw.decode("utf-8").split("\n") if " READY %s " % role not in row).encode("utf-8")
        return edit

    def no_placeholder(p):
        for key in ("run_shift", "sent"):
            p["start_command"][key] = p["start_command"][key].replace(policy_shift.ADDRESS, "ADDRESS")

    def gw_row_names_cell(p):
        lines_ = p["types"]["lines"]
        at = next(i for i, row in enumerate(lines_) if row.endswith("/lwfc_gw"))
        lines_[at] = lines_[at][:-len("lwfc_gw")] + "lwfc_cell"

    def sums_with(rows):
        return {path(SUMS): "".join(rows).encode("ascii")}

    def unordered(p):
        p["policy"]["after"]["host_utc"] = "2026-01-01T00:00:00Z"

    def argv(m):
        m["runs"][0]["argv"][3] = "results/lwfc/shift-a.json"

    def first_line(name, test, change):
        rows = folder.raw(name).decode("utf-8").split("\n")
        at = next(i for i, row in enumerate(rows) if test(row))
        rows[at] = change(rows[at])
        return resummed(tree, {path(name): "\n".join(rows).encode("utf-8")})

    def journal_decision(content):
        rows = content.split("\n")
        at = next(i for i, row in enumerate(rows) if " D PERMIT " in row and " GO " in row)
        body = rows[at][:rows[at].rfind(" *")].replace(" GO ", " HOLD ", 1)
        rows[at] = body + " *%08x" % check_lwfc.fnv1a(body.encode("ascii"))
        return "\n".join(rows)

    def unsorted_sums():
        lines = folder.raw(SUMS).decode("ascii").splitlines(True)
        return {path(SUMS): "".join(lines[1:2] + lines[:1] + lines[2:]).encode("ascii")}

    def fitted_journal():
        """The journal changed, and run.json's files_sha256 and guest_files made to fit it: only policy.json's digest
        of run.json (and, on --recheck, the replay) can see it."""
        name = "runs/%s/controller/guest/traffic.journal.gz" % smoke
        plain = journal_decision(folder.text(name)).encode("ascii")
        packed = gzip.compress(plain, mtime=0)
        receipt = json.loads(json.dumps(folder.json("runs/%s/run.json" % smoke)))
        receipt["files_sha256"]["controller/guest/traffic.journal.gz"] = sha(packed)
        receipt["controller"]["guest_files"]["traffic.journal"]["sha256"] = sha(plain)
        return resummed(tree, {path(name): packed, path("runs/%s/run.json" % smoke): as_json(receipt)})

    events = dev_guest.lwfc_lines("\n".join(row["line"] for row in folder.jsonl("runs/%s/controller/super.ndjson" % faulted)))
    death = next(e for e in events if e["event"] == "DEATH")
    respawn_pid = next(e["pid"] for e in events if e["event"] == "SPAWN" and e["name"] == death["name"] and e["pid"] != death["pid"])
    steps = folder.json("runs/%s/run.json" % smoke)["plant"]["steps"]
    sums_rows = folder.raw(SUMS).decode("ascii").splitlines(True)
    record = manifest["push"]["record"]
    digest = manifest["push"]["sha256"]
    address = ".".join(("10", "0", "2", "15"))  # built here, so that no committed file names an address
    mail = "operator" + "@" + "example.org"
    mac = ":".join(("52", "54", "00", "12", "34", "56"))
    home = "C:" + "\\" + "Users" + "\\" + "operator" + "\\" + "run.json"
    fingerprint = "SHA256:" + "Q" * 43
    public_key = "ssh-ed25519 " + "AAAA" + "C3NzaC1lZDI1NTE5" * 3
    single = "runtime/lwfc/policy/lwfc-single.secpol"
    return [
        # the files and their digests
        ("a changed file", {path("runs/%s/host-load.ndjson" % smoke): folder.raw("runs/%s/host-load.ndjson" % smoke) + b"\n"},
         "SHA256SUMS: runs/%s/host-load.ndjson: its SHA-256 is not the listed one" % smoke),
        ("an unlisted file", {path("notes.txt"): b"a note\n"}, "SHA256SUMS: notes.txt is not listed"),
        ("a missing file", {path("runs/%s/controller/pidin-info.txt" % smoke): None},
         "SHA256SUMS: runs/%s/controller/pidin-info.txt is listed but missing" % smoke),
        ("an unsorted SHA256SUMS", unsorted_sums(), "SHA256SUMS: the lines are not sorted by file name"),
        ("a missing run", resummed(tree, {path(name): None for name in tree.listing(FOLDER) if name.startswith("runs/%s/" % faulted)}),
         "manifest: the manifest lists the runs"),
        ("a run the manifest does not list", edited_json("manifest.json", lambda m: m["runs"].pop()),
         "manifest: the manifest lists the runs"),
        ("a file of a run that run.json does not list", resummed(tree, {path("runs/%s/notes.txt" % smoke): b"a note\n"}),
         "%s: run.json files_sha256: notes.txt is not listed" % smoke),
        ("a changed journal", gz("runs/%s/controller/guest/traffic.journal.gz" % smoke, journal_decision),
         "%s: run.json files_sha256: controller/guest/traffic.journal.gz does not match the file" % smoke),
        ("a changed journal with run.json's digests made to fit", fitted_journal(),
         "%s: policy.json: it names run.json SHA-256" % smoke),
        # privacy
        ("an address", text("runs/%s/controller/slog2info.txt" % smoke, "\n", "\nbind %s\n" % address),
         "privacy: runs/%s/controller/slog2info.txt names an address" % smoke),
        ("an address inside a gzip file", gz("runs/%s/frames.ndjson.gz" % smoke, lambda t: t + '{"note":"%s"}\n' % address),
         "privacy: runs/%s/frames.ndjson.gz names an address" % smoke),
        ("an e-mail address", note("contact %s\n" % mail), "privacy: notes.txt names an e-mail address"),
        ("a link-layer address", note("lladdr %s\n" % mac), "privacy: notes.txt names a link-layer address"),
        ("a workstation path", note("%s\n" % home), "privacy: notes.txt names a workstation path"),
        ("an SSH key fingerprint", note("host key %s\n" % fingerprint), "privacy: notes.txt names an SSH key fingerprint"),
        ("key material", note("%s operator\n" % public_key), "privacy: notes.txt names key material"),
        ("an address said to be in the manifest", edited_json("manifest.json", lambda m: m["guest"].update(has_address=True)),
         "manifest: guest.has_address must be false"),
        # the manifest and the push
        ("an argv that is not the run's", edited_json("manifest.json", argv), "manifest: run %s: argv" % items[0]["run"]),
        ("the session's pushes named wrong", edited_json("manifest.json", lambda m: m["push"].update(same_file_as_pushes=[7])),
         "push: results/lwfc-dev-guest pushes [6, 7] have this file's SHA-256, the manifest names [7]"),
        ("a push record with another outcome", edited_json(record, lambda r: r["result"].update(outcome="stopped at push")),
         "push: the outcome is 'stopped at push'"),
        ("a push record of another file", edited_json(record, lambda r: r["policy"].update(bytes=1217)),
         "push: the record's bytes 1217 differs from the manifest's 1216"),
        ("a push onto a policy in force", edited_json(record, lambda r: r["steps"][3].update(
            output="policy id:5a15c85e", policy_id="0x5a15c85e")), "push: secpol -Q before the push read 0x5a15c85e"),
        ("a push record of another image", edited_json(record, lambda r: r["image"].update(prepared_sha256="0" * 64)),
         "push: the record's image is not the one of every push record of results/lwfc-dev-guest"),
        ("a push record whose copy read back differed", edited_json(record, lambda r: r["steps"][2].update(equal=False)),
         "push: the read-back copy differs from the file"),
        # run.json, check.json and the build
        ("a run.json of a registered run", edited_json("runs/%s/run.json" % full, lambda r: r.update(purpose="registered guest run")),
         "%s: run.json: schema, run id, status, mode or purpose" % full),
        ("a run.json of the host stand-in", edited_json("runs/%s/run.json" % smoke, lambda r: r.update(mode="host-stand-in")),
         "%s: run.json: schema, run id, status, mode or purpose" % smoke),
        ("a shortened run", edited_json("runs/%s/run.json" % smoke, lambda r: r["plant"].update(steps=steps - 1)),
         "%s: run.json: %d plant steps" % (smoke, steps - 1)),
        ("a shift file that is not the plan's", text("runs/%s/shift.json" % full, '"id"', '"id" ', sums=True),
         "%s: the shift file: run.json names results/lwfc/shift-a.json" % full),
        ("a fault case that is not faults.json's", edited_json("runs/%s/fault.json" % faulted, lambda f: f["expect"].update(
            journal_incarnations_min=1)), "%s: fault.json is not case traffic-kill" % faulted),
        ("another build receipt", text("runs/%s/controller/qnx-build.json" % smoke, "{", "{ ", sums=True),
         "%s: controller/qnx-build.json has SHA-256" % smoke),
        ("an ELF the plan does not bind", edited_json("runs/%s/run.json" % smoke, lambda r: r["controller"]["binaries"][
            "lwfc_gw"].update(guest_roundtrip_sha256="0" * 64)), "%s: run.json: lwfc_gw was deployed as" % smoke),
        ("a check.json that failed", edited_json("runs/%s/check.json" % full, lambda c: c.update(verdict="FAIL")),
         "%s: check.json: verdict FAIL" % full),
        ("a runner that differs from this checkout", {"runtime/lwfc/plant.py": tree.read("runtime/lwfc/plant.py") + b"# x\n"},
         "run.json sources_sha256_lf: runtime/lwfc/plant.py ran with LF SHA-256"),
        # policy.json
        ("a wrong policy id after the shift", edited_json(policy(full), after_id),
         "%s: policy.json: secpol -Q after the shift read 0x2e60b299" % full),
        ("no policy before the shift", edited_json(policy(smoke), before_zero),
         "%s: policy.json: secpol -Q before the shift read 0x00000000" % smoke),
        ("an expected id that is not the pushed one", edited_json(policy(smoke), lambda p: p["policy"].update(
            expected_id="0x5a15c85e")), "%s: policy.json: the expected id 0x5a15c85e is not the pushed 0x2e60b298" % smoke),
        ("a type snapshot with one process untyped", edited_json(policy(faulted), untyped),
         "%s: policy.json: the type snapshot shows 6 of 7 LWFC processes of type %s" % (faulted, TYPE)),
        ("a type snapshot whose lines disagree with its processes", edited_json(policy(smoke), lambda p: untyped(p, True)),
         "%s: policy.json: the processes it lists are not pidin's lines" % smoke),
        ("a type snapshot taken before every READY", edited_json(policy(smoke), lambda p: p["types"].update(all_ready=False)),
         "%s: policy.json: the type snapshot is not" % smoke),
        ("a type snapshot taken after the plant paired", edited_json(policy(full), lambda p: p["types"].update(
            when="after the plant paired")), "%s: policy.json: the type snapshot is not" % full),
        ("an extra untyped LWFC row in the type snapshot", edited_json(policy(smoke), extra_row(
            UNTYPED, "tmp/lwfc-%s/lwfc_traffic" % smoke)), "%s: policy.json: the type snapshot's rows are not exactly" % smoke),
        ("an extra lwfc_probe_t row in the type snapshot", edited_json(policy(smoke), extra_row("lwfc_probe_t", "proc/boot/cat")),
         "%s: policy.json: the type snapshot's rows are not exactly" % smoke),
        ("an extra lwfc_t row in the type snapshot", edited_json(policy(full), extra_row(TYPE, "tmp/lwfc-%s/lwfc_gw" % full)),
         "%s: policy.json: the type snapshot's rows are not exactly" % full),
        ("a type snapshot row listed twice", edited_json(policy(full), lambda p: p["types"]["lines"].append(
            p["types"]["lines"][1])), "%s: policy.json: the type snapshot's rows are not exactly" % full),
        ("a type snapshot line that is not a pidin row", edited_json(policy(smoke), lambda p: p["types"]["lines"].append(
            "grep: write error")), "%s: policy.json: the type snapshot's rows are not exactly" % smoke),
        ("a start with -U", edited_json(policy(smoke), with_user),
         "%s: policy.json: lwfc_super was started with -U" % smoke),
        ("a run.json of another machine", edited_json("runs/%s/run.json" % full, lambda r: r["controller"]["identity"].update(
            machine="aarch64le")), "%s: run.json: the controller's system, release and machine" % full),
        ("the respawned process in the snapshot", edited_json(policy(faulted), respawned_in_snapshot),
         "README: claim snapshot-fault is not in README.md"),
        ("a marker/START mismatch", edited_json(policy(full), start_mismatch),
         "%s: policy.json: the LWFC_SUPER_PID marker pid" % full),
        ("a START line that super.ndjson does not hold", edited_json(policy(smoke), start_line),
         "%s: policy.json: its START line is not the first START line of controller/super.ndjson" % smoke),
        ("a marker in super.ndjson that is not policy.json's", first_line(
            "runs/%s/controller/super.ndjson" % smoke, lambda row: "LWFC_SUPER_PID" in row,
            lambda row: re.sub(r"LWFC_SUPER_PID (\d+)", lambda m: "LWFC_SUPER_PID %d" % (int(m.group(1)) + 1), row)),
         "%s: policy.json: its marker line is not the first LWFC_SUPER_PID line" % smoke),
        ("a start command changed beyond on -T", edited_json(policy(smoke), sent),
         "%s: policy.json: the start command sent is not run_shift.py's" % smoke),
        ("a problem recorded", edited_json(policy(smoke), lambda p: p.update(problems=["x"], ok=False)),
         "%s: policy.json: it records a stop or problems" % smoke),
        ("a policy.json note that is not policy_shift.py's", edited_json(policy(smoke), lambda p: p.update(note="edited")),
         "%s: policy.json: its clocks, note or pids.source text is not policy_shift.py's" % smoke),
        ("a policy.json clocks text that is not policy_shift.py's", edited_json(policy(faulted), lambda p: p.update(
            clocks=p["clocks"].replace("No guest time is compared with a host time. ", ""))),
         "%s: policy.json: its clocks, note or pids.source text is not policy_shift.py's" % faulted),
        ("another version of the tool", edited_json(policy(smoke), lambda p: p["tool"].update(sha256_lf="0" * 64)),
         "%s: policy.json: tool: runtime/lwfc/policy_shift.py with LF SHA-256 %s" % (smoke, "0" * 64)),
        ("a tool that differs from this checkout", {TOOL: tree.read(TOOL) + b"# x\n"},
         "manifest: tool: runtime/lwfc/policy_shift.py with LF SHA-256"),
        ("a run.json that policy.json does not name", edited_json("runs/%s/run.json" % smoke, lambda r: r["host_load"].update(
            p50=0.0)), "%s: policy.json: it names run.json SHA-256" % smoke),
        ("a check.json that policy.json does not name", edited_json("runs/%s/check.json" % smoke, lambda c: c.update(
            checked_utc=c["checked_utc"].replace("Z", "Z "))), "%s: policy.json: it names check.json SHA-256" % smoke),
        ("host UTC out of order", edited_json(policy(smoke), unordered), "host UTC: host UTC goes backwards"),
        # the policy texts
        ("a floor text that names network/jailroot", {single: tree.read(single) + b"allow lwfc_t self:ability { network/jailroot };\n"},
         "README: claim jailroot is not in README.md"),
        ("a floor text that the session's manifest does not bind", {single: tree.read(single) + b"\n"},
         "policy texts: runtime/lwfc/policy/lwfc-single.secpol has LF SHA-256"),
        ("a floor text that the session's manifest binds and its compile receipt does not", {
            FLOOR_RECEIPT: receipt_digest(tree.read(FLOOR_RECEIPT))}, "its compile receipt binds"),
        ("a pushed text missing", {"runtime/lwfc/image/policy/lwfc-probes.secpol": None},
         "policy texts: runtime/lwfc/image/policy/lwfc-probes.secpol is missing"),
        ("no push of the session with this file", dev_manifest(another_file),
         "policy texts: no push of results/lwfc-dev-guest has the pushed file"),
        # the README
        ("a README figure changed", text("README.md", "| %d |" % steps, "| %d |" % (steps + 1)),
         "README: claim runs-table is not in README.md"),
        ("a README figure no claim covers", text("README.md", "\n## ", "\nThe shift took 601.0 s.\n\n## "),
         "a figure outside every claim"),
        ("an upper-case digest no claim covers", text("README.md", "\n## ", "\nDigest `%s`.\n\n## " % (digest[:-1] + "0").upper()),
         "a figure outside every claim"),
        ("a READY line of another uid", first_line("runs/%s/controller/super.ndjson" % smoke, lambda row: " READY " in row,
                                                   lambda row: row.replace("uid=0", "uid=732", 1)),
         "README: claim uid is not in README.md"),
        ("a README without its label", text("README.md", LABEL, LABEL.replace("not registered", "registered")),
         "README: claim label is not in README.md"),
        # number words, names with digits and the runs of results/lwfc-dev-guest in the README
        ("a number word outside every claim", text("README.md", "The `-U` path of `lwfc_super` was not exercised.",
                                                   "The `-U` path of `lwfc_super` was not exercised; the set started twice."),
         "a number word outside every claim"),
        ("a README count written as a word changed", text("README.md", "each of its six children", "each of its five children"),
         "README: claim snapshot-when is not in README.md"),
        ("a run of results/lwfc-dev-guest named outside every claim", text(
            "README.md", "keep root's default abilities", "keep root's default abilities (smoke-2)"),
         "smoke-2 names a run of results/lwfc-dev-guest outside every claim"),
        ("a guest name that no path or record holds", text("README.md", "rover-8.0.6-v1", "rover-8.0.7-v1"),
         "the name 'rover-8.0.7-v1' is neither a path of this checkout nor a word of the records"),
        ("a schema that no record holds", text("README.md", "loadwise-lwfc-policy-push/1", "loadwise-lwfc-policy-push/2"),
         "the name 'loadwise-lwfc-policy-push/2' is neither a path of this checkout nor a word of the records"),
        # the statements of the README that the claims bind to the records
        ("a pilot that deployed another build", fitted(full, run_edit=lambda r: r["controller"]["binaries"]["lwfc_gw"].update(
            local_sha256="0" * 64)), "README: claim shared is not in README.md"),
        ("a READY line of lwfc_super", fitted(smoke, files={"controller/super.ndjson": insert_after(
            lambda row: " START lwfc_super " in row, super_ready)}), "README: claim super-ready is not in README.md"),
        ("a journal of one incarnation", fitted(faulted, check_edit=lambda c: c["checks"]["journal"].update(incarnations=1)),
         "README: claim incarnations is not in README.md"),
        ("a check_ability line in a run's slog2", fitted(full, files={"controller/slog2info.txt": lambda raw: raw + (
            b"Dec 02 06:20:00.000 io_sock check_ability: client pid=2297890 rejected for ability=network/jailroot\n")}),
         "README: claim refusal is not in README.md"),
        ("a run_shift.py snapshot with a type column", fitted(full, files={"controller/snapshot-t000500.txt": pidin_type_column}),
         "README: claim own-snapshots is not in README.md"),
        ("a derive_type rule in another pushed text", {
            "runtime/lwfc/image/policy/lwfc-probes.secpol": tree.read("runtime/lwfc/image/policy/lwfc-probes.secpol") +
            b"derive_type default probe lwfc_probe_t;\n"}, "README: claim sshd-type is not in README.md"),
        ("the per-role floor text names network/jailroot", {"runtime/lwfc/policy/lwfc.secpol": tree.read(
            "runtime/lwfc/policy/lwfc.secpol") + b"allow lwfc_gw_t self:ability { network/jailroot };\n"},
         "README: claim jailroot is not in README.md"),
        ("smoke-1 under another push", dev_manifest(smoke_1_after), "README: claim smoke-1 is not in README.md"),
        ("smoke-2's untyped root shell refused", dev_jsonl("smoke-2/commands.jsonl", 1, lambda c: c.update(
            stdout=c["stdout"].replace("exit=0", "exit=1", 1))), "README: claim smoke-2 is not in README.md"),
        ("a typed system process in a pidin capture of results/lwfc-dev-guest", dev_file(
            "checkpoint-a/pidin-types.txt", lambda raw: raw.replace(b" -                /proc/boot/procnto",
                                                                    b" sshd_privsep_t   /proc/boot/procnto", 1)),
         "README: claim dev-untyped is not in README.md"),
        # every other guard of the checks, each case aimed at one guard (the other digests made to fit where they bind it)
        ("no SHA256SUMS", {path(SUMS): None}, "SHA256SUMS: missing"),
        ("a SHA256SUMS line that is not a digest and a name", sums_with(sums_rows + ["not a digest line\n"]),
         "is not '<sha256>  <file>'"),
        ("a file listed twice in SHA256SUMS", sums_with(sums_rows[:1] + sums_rows), ".gitattributes is listed twice"),
        ("a .gz file that is not gzip", resummed(tree, {path("runs/%s/frames.ndjson.gz" % smoke): b"not gzip\n"}),
         "privacy: runs/%s/frames.ndjson.gz is not a gzip file" % smoke),
        ("a manifest that is not JSON", resummed(tree, {path("manifest.json"): b"{\n"}), "manifest: manifest.json is not JSON"),
        ("a manifest of another schema", edited_json("manifest.json", lambda m: m.update(schema=SCHEMA[:-1] + "2")),
         "manifest: schema or label is not"),
        ("a manifest of another guest", edited_json("manifest.json", lambda m: m["guest"].update(hostname="loadwise-rover")),
         "manifest: guest.hostname is not loadwise-lwfc-dev"),
        ("a run folder that the manifest misnames", edited_json("manifest.json", lambda m: m["runs"][0].update(
            folder="runs/elsewhere/")), "manifest: run %s: its folder is runs/elsewhere/" % items[0]["run"]),
        ("a second file in push/", resummed(tree, {path("push/notes.json"): b"{}\n"}), "manifest: push/ holds"),
        ("a push record of another host", edited_json(record, lambda r: r.update(hostname="loadwise-rover")),
         "push: the record's schema, label or host name"),
        ("a push step that failed", edited_json(record, lambda r: r["steps"][4].update(exit=1)), "push: the steps are not"),
        ("a push to another guest", edited_json(record, lambda r: r["steps"][0].update(output="QNX\n8.0.0\nx86pc\nloadwise-rover")),
         "push: the guest did not identify as"),
        ("a push result of another policy id", edited_json(record, lambda r: r["result"].update(policy_id="0x2e60b299")),
         "push: secpol -Q after the push read"),
        ("an immutable policy", edited_json(record, lambda r: r["policy"].update(immutable=True)),
         "push: the policy is not a mutable one"),
        ("a guest copy outside /tmp", edited_json(record, lambda r: r["policy"].update(remote="/data/" + r["policy"]["file"])),
         "push: the guest copy is not /tmp/<file>"),
        ("a session push of this file with another size", dev_manifest(session_push(6, lambda p: p.update(bytes=1217))),
         "push: the record's file differs from push 6 of results/lwfc-dev-guest/manifest.json"),
        ("a session push of this file compiled without -m", dev_manifest(session_push(6, lambda p: p["argv"].remove("-m"))),
         "push: push 6 of results/lwfc-dev-guest/manifest.json was not compiled with secpolcompile -m"),
        ("session pushes of this file from texts in another order", dev_manifest(session_push(7, other_order)),
         "push: the pushes of results/lwfc-dev-guest with this file name different source texts"),
        ("a run file listed in run.json but missing", resummed(tree, {path("runs/%s/controller/pidin-info.txt" % smoke): None}),
         "%s: run.json files_sha256: controller/pidin-info.txt is listed but missing" % smoke),
        ("run.json's journal digest not the journal's", fitted(smoke, run_edit=lambda r: r["controller"]["guest_files"][
            "traffic.journal"].update(sha256="0" * 64)),
         "%s: controller/guest/traffic.journal.gz does not hold the guest's traffic.journal" % smoke),
        ("a run.json with another label", fitted(smoke, run_edit=lambda r: r.update(label="QNX 8.0.0 guest: another label")),
         "%s: run.json: the controller is not a QNX 8.0 guest with run_shift.py's label" % smoke),
        ("a run.json whose plant steps on another clock", fitted(smoke, run_edit=lambda r: r["clocks"].update(
            host=r["clocks"]["host"].replace("k*20 ms", "k*25 ms"))), "%s: run.json: the host clock does not step" % smoke),
        ("a run.json of another shift", fitted(full, run_edit=lambda r: r["shift"].update(id="shift-x")),
         "%s: run.json: the shift's id or duration is not shift.json's" % full),
        ("a run.json of another faults.json", fitted(faulted, run_edit=lambda r: r["fault"].update(faults_sha256="0" * 64)),
         "%s: the fault case: run.json names traffic-kill with faults.json SHA-256" % faulted),
        ("a fault in the run.json of a fault-free run", fitted(smoke, run_edit=lambda r: r.update(fault={"id": "traffic-kill"})),
         "%s: run.json or fault.json names a fault case" % smoke),
        ("a plan that binds another ELF", {PLAN: plan_edit(lambda p: p["registered_build"]["elf_sha256"].update(
            lwfc_probe="0" * 64))},
         "%s: controller/qnx-build.json's elf_sha256 is not plan.json registered_build's" % smoke),
        ("run.json core digests that are not the build receipt's", fitted(smoke, run_edit=lambda r: r["controller"][
            "core_sources_sha256_lf"].update({"include/lwfc/core.hpp": "0" * 64})),
         "%s: run.json core_sources_sha256_lf is not the core of controller/qnx-build.json" % smoke),
        ("a check.json of another run", fitted(smoke, check_edit=lambda c: c.update(run_id=full)),
         "%s: check.json: not the check of this run, mode, shift and fault case" % smoke),
        ("a policy.json of another purpose", edited_json(policy(full), lambda p: p.update(purpose="registered evidence")),
         "%s: policy.json: schema, label, purpose or type is not policy_shift.py's" % full),
        ("a policy.json of another guest", edited_json(policy(full), lambda p: p["guest"].update(hostname="loadwise-rover")),
         "%s: policy.json: the guest is not the policy development guest" % full),
        ("a run_shift.py that exited 1", edited_json(policy(full), lambda p: p["run"].update(run_shift_exit=1)),
         "%s: policy.json: run: not run_shift.py's exit 0" % full),
        ("a run status that is not run.json's", edited_json(policy(full), lambda p: p["run"].update(status="stopped")),
         "%s: policy.json: run: the status, purpose or label differs from run.json's" % full),
        ("a policy query on another host", edited_json(policy(smoke), lambda p: p["policy"]["before"].update(
            hostname_matches=False)), "%s: policy.json: the query before the shift is not" % smoke),
        ("a policy not recorded as unchanged", edited_json(policy(smoke), lambda p: p["policy"].update(unchanged=False)),
         "%s: policy.json: the policy is not recorded as unchanged" % smoke),
        ("start commands without the address placeholder", edited_json(policy(smoke), no_placeholder),
         "%s: policy.json: the start commands do not carry the address placeholder once each" % smoke),
        ("a third line among the pid lines", edited_json(policy(smoke), lambda p: p["pids"]["lines"].append("LWFC_SUPER_PID 1")),
         "%s: policy.json: its two lines do not give the marker pid" % smoke),
        ("a run.json super_pid that is not the marker's", fitted(smoke, run_edit=lambda r: r["controller"].update(super_pid=1)),
         "%s: policy.json: run.json controller.super_pid 1 is not the marker pid" % smoke),
        ("a super.ndjson without lwfc_gw's READY", fitted(smoke, files={"controller/super.ndjson": drop_ready("lwfc_gw")}),
         "%s: policy.json: controller/super.ndjson lacks the first SPAWN or its READY for a role" % smoke),
        ("a snapshot row of another binary", edited_json(policy(smoke), gw_row_names_cell),
         "%s: policy.json: the snapshot's rows name" % smoke),
        ("a host UTC stamp in another form", edited_json(policy(smoke), lambda p: p.update(started_utc="2026-12-02 06:13:34")),
         "host UTC: %s policy.json started_utc is not a UTC stamp" % smoke),
        ("no README", resummed(tree, {path("README.md"): None}), "README: README.md is missing"),
        ("a claim that cannot be rendered", {PLAN: plan_edit(lambda p: p["registered_build"].update(source="unknown"))},
         "README: claim build-source cannot be rendered from the files"),
        ("no plan", {PLAN: None}, "plan: results/lwfc/plan.json is missing"),
        ("no push record", resummed(tree, {path(record): None}), "push: Bad: %s is missing" % record),
        ("no run.json", resummed(tree, {path("runs/%s/run.json" % full): None}), "%s: Bad: runs/%s/run.json is missing" % (full, full)),
        ("figures that cannot be read", edited_json(policy(smoke), lambda p: p.pop("started_utc")),
         "README: the figures cannot be read from the files: KeyError"),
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


def journal_row(row, change):
    """A journal line `LWJ1 <seq> <ms> <class> ... *<fnv1a>` with its fields changed by change(fields), and its checksum
    recomputed as the guest's lwfc_traffic writes it."""
    fields = row[:row.rfind(" *")].split(" ")
    change(fields)
    body = " ".join(fields)
    return body + " *%08x" % check_lwfc.fnv1a(body.encode("ascii"))


def later(delta_ms):
    """A change of a journal line's guest CLOCK_MONOTONIC ms (its third field) by delta_ms."""
    def change(fields):
        fields[2] = str(int(fields[2]) + delta_ms)
    return change


def recheck_negatives(host_build=HOST_BUILD, runs=None, root=ROOT, say=print):
    """Tampered copies in a temporary folder, each of which the re-check must reject: check_lwfc.py's own negative
    cases on a copy of each run (or of the runs named); in a copy of the smoke run whose run.json digests are made to fit
    the journal, so that only the replay can see the change, a journal decision changed and a decision made 1 ms later;
    and a committed check.json that a copy of the smoke run does not reproduce. One more copy shows where the replay
    stops binding the journal: every journal line 1 ms later, digests made to fit, must be reproduced by the re-check,
    and --check must reject the same copy by policy.json's digest of run.json (the README says so). Returns the number of
    cases not as required (1 without the build)."""
    folder = Path(root) / FOLDER / "runs"
    every = sorted(p.name for p in folder.iterdir() if p.is_dir())
    names = runs or every
    smoke = next(n for n in every if "smoke" in n)

    def tampered(tmp, label, edit):
        """A copy of the smoke run with its journal's lines edited (edit(rows) -> rows) and run.json's digests of the
        journal made to fit: (the copy's folder, the changes that make the same tamper in memory for --check)."""
        retained = Path(tmp) / label / smoke
        shutil.copytree(folder / smoke, retained)
        journal = retained / "controller" / "guest" / "traffic.journal.gz"
        plain = "\n".join(edit(gzip.decompress(journal.read_bytes()).decode("ascii").split("\n"))).encode("ascii")
        packed = gzip.compress(plain, mtime=0)
        journal.write_bytes(packed)
        receipt = json.loads((retained / "run.json").read_text(encoding="utf-8"))
        receipt["files_sha256"]["controller/guest/traffic.journal.gz"] = sha(packed)
        receipt["controller"]["guest_files"]["traffic.journal"]["sha256"] = sha(plain)
        raw = (json.dumps(receipt, indent=2) + "\n").encode("utf-8")
        (retained / "run.json").write_bytes(raw)
        base = "%s/runs/%s/" % (FOLDER, smoke)
        tree = Tree(Path(root))
        return retained, resummed(tree, {base + "controller/guest/traffic.journal.gz": packed, base + "run.json": raw})

    def first(test, change):
        def edit(rows):
            at = next(i for i, row in enumerate(rows) if test(row))
            return rows[:at] + [journal_row(rows[at], change)] + rows[at + 1:]
        return edit

    def every_line(change):
        return lambda rows: [journal_row(row, change) if row else row for row in rows]

    def hold(fields):
        fields[fields.index("GO")] = "HOLD"

    def action(host_receipt):
        missed = 0
        with tempfile.TemporaryDirectory(prefix="lwfc-policy-shift-negative-") as tmp:
            for name in names:
                copy = Path(tmp) / "check_lwfc" / name
                shutil.copytree(folder / name, copy, ignore=shutil.ignore_patterns(POLICY))
                cases = check_lwfc.negative(copy)
                for case in cases:
                    say("  negative: %-38s %s %s" % (case["case"], "rejected" if case["ok"] else "NOT REJECTED",
                                                     case.get("failed_checks", case.get("error"))))
                rejected = sum(1 for case in cases if case["ok"])
                say("%-4s %s: %d of %d of check_lwfc.py's tampered copies rejected" % (
                    "ok" if cases and rejected == len(cases) else "MISS", name, rejected, len(cases)))
                missed += not (cases and rejected == len(cases))
            # journal changes with run.json's digests of the journal made to fit: the replay must reject them
            for label, what, edit in (
                    ("fitted", "a journal decision changed", first(lambda row: " D PERMIT " in row and " GO " in row, hold)),
                    ("later-decision", "a journal decision 1 ms later", first(lambda row: " D PERMIT " in row, later(1)))):
                retained, _ = tampered(tmp, label, edit)
                accepted, problems, _ = recheck_run(retained, Path(tmp) / (label + "-copy"), host_receipt, lambda line: None)
                intact = not [p for p in problems if p.startswith("the copy against its run.json")]
                hit = not accepted and intact and any(p.startswith("verdict FAIL, recorded PASS") for p in problems)
                say("%-4s %s, run.json's digests made to fit: %s" % (
                    "ok" if hit else "MISS", what, "; ".join(problems[:3]) if problems else "accepted"))
                missed += not hit
            # where the replay stops: the journal's times as such (README, Check); the digests must reject the copy
            retained, changes = tampered(tmp, "later-everything", every_line(later(1)))
            accepted, problems, _ = recheck_run(retained, Path(tmp) / "later-everything-copy", host_receipt, lambda line: None)
            failures = run_checks(Tree(Path(root)).changed(changes)).failures
            digest = [line for line in failures if line.startswith("%s: policy.json: it names run.json SHA-256" % smoke)]
            hit = accepted and bool(digest)
            say("%-4s every journal line 1 ms later, run.json's digests made to fit: the re-check %s; --check %s" % (
                "ok" if hit else "MISS", "reproduces check.json (the replay does not bind the journal's times as such)" if
                accepted else "rejects it: " + "; ".join(problems[:2]),
                "rejects it: " + digest[0] if digest else "does not reject it by policy.json's digest of run.json"))
            missed += not hit
            # a committed check.json that the copy does not reproduce
            retained = Path(tmp) / "recorded" / smoke
            shutil.copytree(folder / smoke, retained)
            recorded = json.loads((retained / "check.json").read_text(encoding="utf-8"))
            recorded["checks"]["wire_vs_journal"]["compared"] += 1
            (retained / "check.json").write_text(json.dumps(recorded, indent=2) + "\n", encoding="utf-8", newline="\n")
            accepted, problems, _ = recheck_run(retained, Path(tmp) / "recorded-copy", host_receipt, lambda line: None)
            hit = not accepted and any(p.startswith("checks.wire_vs_journal.compared: recorded") for p in problems)
            say("%-4s a committed check.json the copy does not reproduce: %s" % (
                "ok" if hit else "MISS", "; ".join(problems[:3]) if problems else "accepted"))
            missed += not hit
        say("recheck negative: %s" % ("every tampered copy was rejected" if not missed else "%d case(s) not rejected" % missed))
        return missed

    result = with_host_build(host_build, action)
    return 1 if result is None else result


# ---------------------------------------------------------------------------------------------------------- main
def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--check", action="store_true", help="check the folder against its files, manifest and README")
    parser.add_argument("--recheck", action="store_true",
                        help="re-check copies of the run folders with check_lwfc.py and the replay build of the registered core")
    parser.add_argument("--negative", action="store_true",
                        help="require each changed in-memory copy to fail; with --recheck also each tampered re-check copy")
    parser.add_argument("--print-claims", action="store_true", help="print the README claims rendered from the files")
    parser.add_argument("--host-build", default=HOST_BUILD,
                        help="the replay build for --recheck, inside this checkout (default %(default)s, from "
                             "python runtime/lwfc/build_lwfc.py --replay-core " + REPLAY_CORE + ")")
    args = parser.parse_args(argv)
    if not (args.check or args.recheck or args.negative or args.print_claims):
        parser.error("select --check, --recheck, --negative or --print-claims")
    tree = Tree(ROOT)
    code = 0
    if args.print_claims:
        folder = Folder(tree)
        for name, claim, error in claims(gather(folder, tree, folder.json("manifest.json"))):
            print("== %s\n%s\n" % (name, claim if claim is not None else "CANNOT RENDER: " + error))
    if args.check:
        report = run_checks(tree)
        for line in report.failures:
            print("FAIL " + line)
        print("%s (%s): %s" % (FOLDER, LABEL, "FAIL, %d problem(s)" % len(report.failures) if report.failures else
                               "OK, the records, manifest, push, runs, policy texts and README figures agree"))
        code |= bool(report.failures)
    if args.recheck:
        code |= bool(recheck_all(args.host_build))
    if args.negative:
        code |= bool(negative(tree))
        if args.recheck:
            code |= bool(recheck_negatives(args.host_build))
    return 1 if code else 0


if __name__ == "__main__":
    sys.exit(main())
