"""Build and drive a separate QNX 8.0 development guest for a kernel-enforced security policy of the LWFC processes.

DEMONSTRATION, NOT REGISTERED EVIDENCE. Nothing this program builds, boots, pushes or records is a registered LWFC
run: the 18 registered runs of results/lwfc/plan.json ran on another guest without a policy and remain the evidence for
control behaviour. The guest made here is new and separate (the owner approved the folder
%LOCALAPPDATA%/LoadWise/qnx-vm/lwfc-policy-dev-v1 and the host name loadwise-lwfc-dev). The program refuses the folders
and host names of the guests that hold evidence: rover-8.0.6-v1 (loadwise-rover, the native and LWFC evidence) and
scout-service-v1 (loadwise-scout, results/scout-boot). It also refuses an image folder that holds another VM's folder in
local/vbox_files (check_image) and, in push, any owner configuration other than the one pin wrote for this session
(check_owner). It is modelled on runtime/scout_image.py.

    python runtime/lwfc/lwfc_image.py --session DIR prepare --public-key KEY.pub [--policy FILE ...]
                                      [--autostart [--super-type TYPE] [--run-id demo-...] [--duration-s S]]
    python runtime/lwfc/lwfc_image.py --session DIR build [--policy-in-image] [--dry-run]
    python runtime/lwfc/lwfc_image.py --session DIR run [--dry-run]          boot the guest without a window
    python runtime/lwfc/lwfc_image.py --session DIR pin --identity KEY [--dry-run]
    python runtime/lwfc/lwfc_image.py --session DIR push --identity KEY --policy-bin FILE (--mutable | --immutable)
                                      --out FILE [--dry-run]
    python runtime/lwfc/lwfc_image.py --session DIR info
    python runtime/lwfc/lwfc_image.py --session DIR stop [--dry-run]

prepare checks that the five ELFs of the bundle run_shift.py deploys (build/gcc_ntox86_64/lwfc) have exactly the
SHA-256 digests of results/lwfc/plan.json registered_build.elf_sha256, copies them into image/local/loadwise/ and writes
the snippets of runtime/lwfc/image/ into image/local/snippets/: ifs_files.custom (secpol and secpolpush into the IFS,
which an image built with --secpol=no leaves out), system_files.custom (the five ELFs in /system/bin) and, with
--autostart only, post_start.custom (secpolpush at the end of boot, then `on -T TYPE /system/bin/lwfc_super ...` with a
demonstration run id and its output in a file). image/local/loadwise/prepared.json records every digest.

build runs mkqnximage with --secpol=no only (an image built with --secpol=open hung on this host, results/scout-boot;
--secpol=secure needs a policy for every system service) and --policy=none, or the policy text of prepare compiled into
the image with --policy-in-image, then checks the generated build files. run, stop and pin call mkqnximage --run=-h,
--stop and --getip. pin pairs the address with the per-image host key of the image's public
local/misc_files/ssh_host_ed25519_key.pub as a hashed entry in identity/known_hosts and writes the owner configuration
DIR/operator-local.json in the format of runtime/lwfc/guest.py's loader. It names the identity file given with
--identity, which this program never opens or copies. The owner configuration is the only file that holds the guest's
address; nothing printed names it. run_shift.py --owner-config reads the same format, but it files a run without
--pilot in results/lwfc as a registered guest run: with this guest's configuration it may run only with --pilot (output
build/lwfc-dev/<run>/), as pin prints. push reads the policy id that secpolcompile wrote into the compiled policy
and refuses a declaration (--mutable or --immutable) that its most significant bit contradicts. It then copies the file
into the guest's /tmp, reads it back, links it to /proc/boot/secpol.bin, pushes it with secpolpush and queries it with
secpol -Q, which must report exactly that id, recording every command and its redacted output in the file --out names.
An ssh or scp exit 255 (OpenSSH: the connection or the login failed) stops the push at that step as a failed SSH login;
after secpolpush it is recorded as a push whose policy could not be read back because the next login failed.
Every guest-facing subcommand first prints what it will run and runs nothing with --dry-run.

DIR is a private folder outside Git. Clocks: host UTC wall-clock time in the receipts and, in push records, host
monotonic ns (time.monotonic_ns) of this process. Guest times stay in the guest's own files and are never subtracted
from host times; no plant runs here. Python 3.12 standard library only.
"""
import argparse
import base64
import datetime
import hashlib
import hmac
import ipaddress
import json
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from runtime.lwfc import contract  # noqa: E402
from runtime.lwfc import guest as guest_mod  # noqa: E402

HOSTNAME = "loadwise-lwfc-dev"
# The guests that hold evidence: runtime/scout_image.py protects the first, results/scout-boot records the second.
PROTECTED_FOLDERS = ("rover-8.0.6-v1", "scout-service-v1")
PROTECTED_HOSTS = ("loadwise-rover", "loadwise-scout")
LABEL = "demonstration, not registered"
PURPOSE = ("development guest " + HOSTNAME + " for a demonstration of a kernel-enforced QNX security policy for the LWFC "
           "processes; not registered evidence")
PLAN = ROOT / "results/lwfc/plan.json"
BUNDLE = ROOT / "build/gcc_ntox86_64/lwfc"
REGISTERED_STUDY = ROOT / "results/lwfc"
SNIPPETS = ROOT / "runtime/lwfc/image"
IFS_SNIPPET, SYSTEM_SNIPPET, POST_SNIPPET = "ifs_files.custom", "system_files.custom", "post_start.custom"
OUR_SNIPPET = b"LoadWise LWFC development guest"
# The IFS lines that opt_scripts/opt_secpol of the SDP 8.0 mkqnximage (configure_secpol_files) writes for every --secpol
# value other than no; ifs_files.custom carries the same two. The image's search path finds them in the SDP target tree.
IFS_TOOLS = ("bin/secpol", "bin/secpolpush")
SDP_TARGET_TOOLS = ("target/qnx/x86_64/bin/secpol", "target/qnx/x86_64/bin/secpolpush")
BIN_DIR = "/system/bin"  # where system_files.custom installs the five ELFs
OWNER_CONFIG = "operator-local.json"
# run_shift.py, which this branch must not change, files every run without --pilot in results/lwfc as a "registered guest
# run", and its guest check tests uname -s and -r only, not the host name. pin prints this after it writes OWNER_CONFIG.
RUN_SHIFT_NOTE = ("use %s with run_shift.py only together with --pilot (output build/lwfc-dev/<run>/, a development "
                  "pilot): without --pilot run_shift.py files the run in results/lwfc as a registered guest run, and no run "
                  "on %s is registered evidence" % (OWNER_CONFIG, HOSTNAME))
# What the tool and mkqnximage read and write in the image folder: never a link to another folder or file.
IMAGE_PATHS = ("local", "output", "local/options", "local/vbox_files", "local/loadwise", "local/snippets", "local/misc_files")
DEFAULT_SDP_CALL = r'call "%USERPROFILE%\qnx800\qnxsdp-env.bat" >nul'
BUILD_OPTIONS = ("--type=vbox --arch=x86_64 --hostname=" + HOSTNAME +
                 " --ssh-ident=../identity/operator.pub --sshd-pregen=yes --secpol=no")
IMAGE_POLICY = "local/loadwise/policy"
SUPER_TYPE = "lwfc_super_t"
# lwfc_super --duration-s for a boot-started set. The registered shift grew the journal by 4,568,135 bytes in 600 s
# with a plant connected, and /tmp (on /data) had 49,796 KB free (results/lwfc/plan.json, dev-2021d3).
DURATION_S, DURATION_RANGE = 3600, (60, 5400)
TIMEOUTS = dict(build=1800, run=300, stop=120, getip=180, ssh=30, scp=60)
OPTION_KEYS = ("TYPE", "ARCH", "HOSTNAME", "SECPOL", "POLICY", "IP", "SSHD_PREGEN", "SSH_IDENT", "CPU", "RAM", "UNION")
POLICY_BIN_LIMIT = 1048576
IMMUTABLE_BIT = 0x80000000  # secpol -Q: a 32-bit policy id whose most significant bit marks an immutable policy
# What secpol -Q of the SDP 8.0 prints (target/qnx/x86_64/bin/secpol, read with objdump, not run): on success
# printf("policy id:%x%s\n", id, id < 0 ? " (immutable)" : ""), the id in hex without 0x and " (immutable)" when its most
# significant bit is set; when the query fails, "Failed to query policy id:<strerror>" on stderr and exit 1.
POLICY_QUERY = re.compile(r"^policy id:([0-9A-Fa-f]{1,8})( \(immutable\))?\r?$", re.M)
# OpenSSH's ssh and scp exit 255 when the connection or the login fails (ssh also passes on a remote command's own exit
# status 255). On the development guest a pushed policy that sshd's privilege separation child could not use turned every
# new login into ssh exit 255 while secpolpush itself had exited 0 (results/lwfc-dev-guest/README.md).
SSH_FAILED = 255
LOGIN_FAILED = "SSH login failed (exit %d)" % SSH_FAILED
AFTER_LOGIN_FAILED = ("pushed; the next SSH login failed (ssh exit %d), so the policy now in force could not be read "
                      "over SSH" % SSH_FAILED)
PUSH_LOGIN_FAILED = "stopped at push: " + LOGIN_FAILED
CONSOLE_HINT = ("read secpol -Q on the guest's console. The image carries no policy of its own (push refuses one built "
                "with --policy-in-image), so `stop` and then `run` boot it again without a policy")
NEWLINE = "\n"


# ---------------------------------------------------------------------------------------------------------- basics
def refuse(message):
    raise SystemExit("lwfc_image: " + message)


def say(text=""):
    print(guest_mod.redact(str(text)), flush=True)


def utc():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def lf(path):
    return Path(path).read_bytes().replace(b"\r\n", b"\n")


def write_text(path, text, owner=False):
    """Write one of this program's files. Only the owner configuration may hold the guest's address."""
    if not owner and guest_mod.has_address(text):
        refuse("refusing to write an address into " + Path(path).name)
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(text, encoding="utf-8", newline=NEWLINE)


def write_json(path, value):
    write_text(path, json.dumps(value, indent=1) + NEWLINE)


def label(path):
    """A repository path, or only the file name of a file outside the checkout (no workstation path in a record)."""
    path = Path(path).resolve()
    try:
        return path.relative_to(ROOT).as_posix()
    except ValueError:
        return path.name


def inside(path, folder):
    path, folder = Path(path).resolve(), Path(folder).resolve()
    return path == folder or folder in path.parents


def tail(text, lines):
    return NEWLINE.join(text.splitlines()[-lines:])


def load(path, missing):
    if not Path(path).is_file():
        refuse(missing)
    return json.loads(Path(path).read_bytes())


# --------------------------------------------------------------------------------------- protected guests and paths
def protected(path, names):
    text = str(Path(path).resolve()).casefold()
    return next((name for name in names if name.casefold() in text), None)


def check_path(path, what):
    """A file or folder outside the session: never one of a guest that holds evidence."""
    found = protected(path, PROTECTED_FOLDERS)
    if found:
        refuse("%s lies in %s, the folder of a guest that holds evidence; choose another" % (what, found))
    return Path(path).resolve()


def session_dirs(session):
    """DIR, DIR/image (the mkqnximage folder) and DIR/identity, after refusing the protected guests' folders."""
    session = Path(session).resolve()
    if inside(session, ROOT):
        refuse("the session folder must lie outside the repository checkout")
    found = protected(session, PROTECTED_FOLDERS + PROTECTED_HOSTS)
    if found:
        refuse("%s belongs to a guest that holds evidence (%s); choose another session folder" % (session, found))
    image, identity = session / "image", session / "identity"
    for folder in (image, identity):
        if folder.exists() and (folder.is_symlink() or folder.resolve() != folder):
            refuse("%s is a link; the session's folders must be real folders" % folder.name)
    return session, image, identity


def image_options(image):
    """The OPT_ assignments mkqnximage keeps in local/options (none before the first build)."""
    path = image / "local/options"
    options = {}
    if path.is_file():
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            m = re.fullmatch(r"\s*(OPT_[A-Z0-9_]+)='([^']*)'\s*", line)
            if m:
                options[m.group(1)] = m.group(2)
    return options


def check_image(image, booting=False):
    """The image folder must be this guest's. local/options, which mkqnximage saves before it builds, must name
    loadwise-lwfc-dev, and local/vbox_files may hold no other VM: the SDP's vbox/vbox_postbuild takes the VM name from the
    first local/vbox_files/*/*.vbox and runs VBoxManage modifyvm on that name (and renames it to the host name), and
    vbox/stopimage powers off the VM whose settings file it finds there. A VM folder copied from another guest's image
    would change or stop that guest's registered VM."""
    for name in IMAGE_PATHS:
        path = image / name
        if (path.exists() or path.is_symlink()) and path.resolve() != path:
            refuse("image/%s is a link; the image's folders and files must be real ones" % name)
    options = image_options(image)
    host = options.get("OPT_HOSTNAME")
    if host is not None and host != HOSTNAME:
        refuse("the image folder was generated for the guest %s%s, not %s" % (
            host, " (a guest that holds evidence)" if host in PROTECTED_HOSTS else "", HOSTNAME))
    generated = [name for name in ("output", "local/vbox_files") if (image / name).exists()]
    if generated and not (image / "local/options").is_file():
        refuse("image/%s exists but image/local/options does not: mkqnximage did not generate this folder for %s, or its "
               "first build stopped before it saved the options; remove image/%s and build again"
               % (generated[0], HOSTNAME, " and image/".join(generated)))
    vbox = image / "local/vbox_files"
    for entry in sorted(vbox.iterdir()) if vbox.is_dir() else []:
        if not (entry.is_dir() or entry.is_symlink()):
            continue  # qnx.params and vbox-disk.db of vbox_postbuild
        if entry.name != HOSTNAME or entry.resolve() != entry:
            refuse("image/local/vbox_files/%s is not the VM folder of %s%s: the SDP's vbox_postbuild and stopimage would "
                   "act on the VM it names; remove it" % (
                       entry.name, HOSTNAME, " (a guest that holds evidence)" if entry.name in PROTECTED_HOSTS else ""))
        others = sorted(p.name for p in entry.iterdir() if p.suffix.lower() == ".vbox" and p.name != HOSTNAME + ".vbox")
        if others:
            refuse("image/local/vbox_files/%s holds the settings %s of another VM%s: the SDP's vbox_postbuild and stopimage "
                   "would act on it; remove it" % (entry.name, ", ".join(others), " (a guest that holds evidence)" if any(
                       Path(name).stem in PROTECTED_HOSTS for name in others) else ""))
    if booting and options.get("OPT_SECPOL", "no") != "no":
        refuse("the image was generated with --secpol=%s; this program boots --secpol=no images only" % options["OPT_SECPOL"])
    return options


def check_identity(path):
    """The private key that ssh -i takes. It is never opened here: only its existence is checked."""
    key = check_path(path, "--identity")
    if inside(key, ROOT):
        refuse("--identity lies inside the repository checkout; keep keys outside Git")
    if key.suffix.lower() == ".pub":
        refuse("--identity takes the private key file for ssh -i, not the .pub file")
    if not key.is_file():
        refuse("--identity names no file")
    return key


# ---------------------------------------------------------------------------------------------------------- mkqnximage
def sdp_call(args):
    return DEFAULT_SDP_CALL if args.sdp is None else 'call "%s" >nul' % (Path(args.sdp) / "qnxsdp-env.bat")


def sdp_root(args):
    return Path(args.sdp) if args.sdp is not None else Path(os.environ.get("USERPROFILE") or Path.home()) / "qnx800"


def mkqnximage(args, image, arguments, timeout):
    """Run mkqnximage in the image folder with the SDP environment (cmd.exe, as runtime/scout_image.py does). Prints the
    command first; with --dry-run nothing runs and None is returned. The output is returned, not echoed; it is not yet
    redacted (pin needs the address once), so callers print it with say() and store it redacted."""
    command = "%s && mkqnximage %s" % (sdp_call(args), arguments)
    say("in %s" % image)
    say("  " + command)
    if args.dry_run:
        say("dry run: nothing was run")
        return None
    done = subprocess.run(command, shell=True, cwd=image, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout)
    return done.returncode, ((done.stdout or "") + (done.stderr or "")).replace("\r\n", NEWLINE)


def log_action(image, action, command, code):
    path = image / "local/loadwise/runs.ndjson"
    entry = dict(host_utc=utc(), action=action, command=command, exit=code, label=LABEL)
    previous = path.read_text(encoding="utf-8") if path.is_file() else ""
    write_text(path, previous + json.dumps(entry, separators=(",", ":")) + NEWLINE)


# -------------------------------------------------------------------------------------------------------------- prepare
def checked_bundle(bundle, plan_path):
    """The five ELFs must be byte for byte those of registered_build. Returns (plan digest, ELF digests, receipt)."""
    plan_raw = Path(plan_path).read_bytes()
    registered = json.loads(plan_raw).get("registered_build") or {}
    expected = registered.get("elf_sha256") or {}
    if sorted(expected) != sorted(contract.QNX_BINARIES):
        refuse("%s registers other ELFs than %s" % (label(plan_path), ", ".join(contract.QNX_BINARIES)))
    found, problems = {}, []
    for name in contract.QNX_BINARIES:
        path = Path(bundle) / name
        if not path.is_file():
            problems.append(name + " is missing")
            continue
        found[name] = guest_mod.sha256(path)
        if found[name] != expected[name]:
            problems.append("%s is %s..., registered %s..." % (name, found[name][:12], expected[name][:12]))
    if problems:
        refuse("the bundle is not the registered build of %s: %s" % (label(plan_path), "; ".join(problems)))
    receipt = Path(bundle) / "build.json"
    build = None
    if receipt.is_file():
        digest = guest_mod.sha256(receipt)
        build = dict(sha256=digest, equal_to_registered=digest == registered.get("build_receipt_sha256"))
    return sha(plan_raw), found, build


def policy_text(files):
    """The policy text files, LF, concatenated in the order given (secpolcompile also concatenates its inputs)."""
    parts, sources = [], []
    for name in files:
        path = check_path(name, "--policy")
        if not path.is_file():
            refuse("--policy names no file: " + label(path))
        data = lf(path)
        try:
            data.decode("ascii")
        except UnicodeDecodeError:
            refuse("--policy %s is not ASCII text" % label(path))
        if not data.strip() or len(data) > 262144:
            refuse("--policy %s is empty or larger than 256 KiB" % label(path))
        sources.append(dict(file=label(path), sha256_lf=sha(data), bytes_lf=len(data)))
        parts.append(data if data.endswith(b"\n") else data + b"\n")
    return b"".join(parts), sources


def uncommented(text):
    return re.sub(r"#[^\n]*", "", text)


def declared_types(text):
    return set(re.findall(r"\btype\s+([A-Za-z_][A-Za-z0-9_]*)\s*[,;]", uncommented(text)))


def autostart_values(super_type, run_id, duration_s):
    return {"@SUPER_TYPE@": super_type, "@RUN_ID@": run_id, "@RUN_DIR@": contract.REMOTE_DIR.format(run=run_id),
            "@BIN_DIR@": BIN_DIR, "@PORT@": str(contract.UDP_PORT), "@DURATION_S@": str(duration_s)}


def render_post_start(super_type, run_id, duration_s):
    text = lf(SNIPPETS / POST_SNIPPET).decode("ascii")
    for key, value in autostart_values(super_type, run_id, duration_s).items():
        text = text.replace(key, value)
    if re.search(r"@[A-Z_]+@", text):
        refuse("post_start.custom has a placeholder this program does not fill")
    return text


def super_command(super_type, run_id, duration_s):
    """The start line of the autostart snippet as it stands in the generated post_startup.sh."""
    return ("on -T {t} {b}/lwfc_super --run-id {r} --bin-dir {b} --run-dir $LWFC_DIR --port {p} --duration-s {d}"
            .format(t=super_type, b=BIN_DIR, r=run_id, p=contract.UDP_PORT, d=duration_s))


def public_key_line(path):
    key = check_path(path, "--public-key")
    if not key.is_file():
        refuse("--public-key names no file")
    fields = key.read_bytes().decode("utf-8", "replace").split()
    if len(fields) < 2 or fields[0] not in ("ssh-ed25519", "ssh-rsa") or not re.fullmatch(r"[A-Za-z0-9+/]+={0,2}", fields[1]):
        refuse("--public-key is not one OpenSSH ed25519 or RSA public key")
    return fields[0] + " " + fields[1] + NEWLINE  # the comment (often user@host) stays out of the image


def autostart_plan(args, policy):
    if policy is None:
        refuse("--autostart pushes the policy compiled into the image: give its text with --policy")
    text = policy.decode("ascii")
    super_type = args.super_type or SUPER_TYPE
    run_id = args.run_id or "demo-boot-" + datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dt%H%M%Sz")
    duration_s = DURATION_S if args.duration_s is None else args.duration_s
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,63}", super_type) or super_type == "default":
        refuse("--super-type must name a security type of the policy (not default)")
    if super_type not in declared_types(text):
        refuse("the policy declares no type %s, so on -T %s would fail at boot" % (super_type, super_type))
    if not re.fullmatch(r"demo-[a-z0-9][a-z0-9-]{0,42}", run_id):
        refuse("--run-id must start with demo- and use lower-case letters, digits and '-' (48 characters at most)")
    if not DURATION_RANGE[0] <= duration_s <= DURATION_RANGE[1]:
        refuse("--duration-s must lie in %d..%d" % DURATION_RANGE)
    warnings = []
    if re.search(r"\bderive_type\s+%s\s" % re.escape(super_type), uncommented(text)):
        warnings.append("the policy derives child types from %s, but the registered lwfc_super spawns its children "
                        "without a type: they inherit %s and the derive_type rules stay unused" % (super_type, super_type))
    run_dir = contract.REMOTE_DIR.format(run=run_id)
    plan = dict(super_type=super_type, run_id=run_id, run_dir=run_dir, bin_dir=BIN_DIR, port=contract.UDP_PORT,
                duration_s=duration_s, bind="every interface (the lwfc_super default): no address is known at boot",
                command=super_command(super_type, run_id, duration_s).replace("$LWFC_DIR", run_dir),
                output=run_dir + "/super.out", records=["boot.txt", "secpolpush.txt", "super.out", contract.JOURNAL],
                clock="lwfc_super lines carry the guest's CLOCK_MONOTONIC in ms and boot.txt the guest's UTC; neither "
                      "is compared with a host clock")
    return plan, render_post_start(super_type, run_id, duration_s), warnings


def prepare(args):
    session, image, identity = session_dirs(args.session)
    check_image(image)
    autostart_only = [name for name, value in (("--super-type", args.super_type), ("--run-id", args.run_id),
                                               ("--duration-s", args.duration_s)) if value is not None]
    if autostart_only and not args.autostart:
        refuse("%s only go with --autostart" % ", ".join(autostart_only))
    # Everything is checked before anything is written.
    key_line = public_key_line(args.public_key) if args.public_key else None
    if key_line is None and not (identity / "operator.pub").is_file():
        refuse("give the operator's public key once with --public-key")
    plan_sha, elf_sha, build = checked_bundle(check_path(args.bundle, "--bundle"), check_path(args.plan, "--plan"))
    policy, sources = policy_text(args.policy) if args.policy else (None, [])
    autostart, post_text, warnings = autostart_plan(args, policy) if args.autostart else (None, None, [])

    snippets_dir, loadwise = image / "local/snippets", image / "local/loadwise"
    for folder in (snippets_dir, loadwise, identity):
        folder.mkdir(parents=True, exist_ok=True)
    for name in contract.QNX_BINARIES:
        shutil.copyfile(Path(args.bundle) / name, loadwise / name)
        if guest_mod.sha256(loadwise / name) != elf_sha[name]:
            refuse("the copy of %s differs from the bundle" % name)
    snippets = {}
    for name in (IFS_SNIPPET, SYSTEM_SNIPPET):
        data = lf(SNIPPETS / name)
        (snippets_dir / name).write_bytes(data)
        snippets[name] = dict(source=label(SNIPPETS / name), source_sha256_lf=sha(data), image_sha256=sha(data))
    ours = snippets_dir / POST_SNIPPET
    if autostart:
        write_text(ours, post_text)
        snippets[POST_SNIPPET] = dict(source=label(SNIPPETS / POST_SNIPPET), source_sha256_lf=sha(lf(SNIPPETS / POST_SNIPPET)),
                                      image_sha256=sha(post_text.encode("ascii")), rendered=True)
    elif ours.is_file() and OUR_SNIPPET in ours.read_bytes():
        ours.unlink()  # left by an earlier --autostart; mkqnximage puts back its own comment-only template
    if policy is not None:
        (loadwise / "policy").write_bytes(policy)
    elif (loadwise / "policy").is_file():
        (loadwise / "policy").unlink()
    if key_line:
        write_text(identity / "operator.pub", key_line)
    receipt = dict(
        schema="loadwise-lwfc-image-prepared/1", label=LABEL, purpose=PURPOSE, prepared_utc=utc(),
        clock="host UTC wall clock of this workstation; no QNX or plant time here", hostname=HOSTNAME,
        registered_build=dict(plan=label(args.plan), plan_sha256=plan_sha, elf_sha256_equal_to_plan=True, build_receipt=build),
        elf_sha256=elf_sha, installed_as={name: BIN_DIR + "/" + name for name in contract.QNX_BINARIES},
        ifs_additions=dict(lines=list(IFS_TOOLS), installed_as=["/proc/boot/secpol", "/proc/boot/secpolpush"],
                           as_in="opt_scripts/opt_secpol (configure_secpol_files) of the QNX SDP 8.0 mkqnximage"),
        snippets=snippets,
        policy=dict(sources=sources, file=IMAGE_POLICY, sha256=sha(policy), bytes=len(policy),
                    declared_types=sorted(declared_types(policy.decode("ascii")))) if policy is not None else None,
        autostart=autostart, warnings=warnings,
        public_key=dict(file="identity/operator.pub", algorithm=(identity / "operator.pub").read_text(encoding="ascii").split()[0]),
        tool=dict(file=label(__file__), sha256_lf=sha(lf(__file__))))
    write_json(loadwise / "prepared.json", receipt)
    say(json.dumps(receipt, indent=1))
    for warning in warnings:
        say("WARNING: " + warning)
    return 0


def load_prepared(image):
    return load(image / "local/loadwise/prepared.json", "run prepare first")


def check_prepared(image, prepared):
    """The files prepare wrote must still be the ones prepared.json records."""
    loadwise, snippets_dir = image / "local/loadwise", image / "local/snippets"
    problems = [name for name in contract.QNX_BINARIES
                if not (loadwise / name).is_file() or guest_mod.sha256(loadwise / name) != prepared["elf_sha256"][name]]
    problems += [name for name, entry in prepared["snippets"].items()
                 if not (snippets_dir / name).is_file() or guest_mod.sha256(snippets_dir / name) != entry["image_sha256"]]
    if prepared.get("policy") and (not (loadwise / "policy").is_file()
                                   or guest_mod.sha256(loadwise / "policy") != prepared["policy"]["sha256"]):
        problems.append("policy")
    post = snippets_dir / POST_SNIPPET
    if not prepared.get("autostart") and post.is_file() and OUR_SNIPPET in post.read_bytes():
        problems.append(POST_SNIPPET + " (an autostart snippet that prepared.json does not record)")
    if problems:
        refuse("changed since prepare: %s; run prepare again" % ", ".join(problems))


# ---------------------------------------------------------------------------------------------------------------- build
def generated_checks(image, prepared, policy_in_image):
    """What mkqnximage generated must hold the snippets: the IFS and system build files, post_startup.sh, options."""
    out = image / "output/build"

    def lines(name):
        path = out / name
        return [line.strip() for line in path.read_text(encoding="utf-8", errors="replace").splitlines()] if path.is_file() else []

    ifs, system, post = lines("ifs.build"), lines("system.build"), lines("post_startup.sh")
    options = image_options(image)
    checks = {
        "ifs.build adds bin/secpol and bin/secpolpush": all(tool in ifs for tool in IFS_TOOLS),
        "system.build installs the five registered ELFs": all(
            any("bin/%s=local/loadwise/%s" % (name, name) in line for line in system) for name in contract.QNX_BINARIES),
        "local/options: vbox, the host name, --secpol=no and the policy": (
            options.get("OPT_TYPE") == "vbox" and options.get("OPT_HOSTNAME") == HOSTNAME and options.get("OPT_SECPOL") == "no"
            and options.get("OPT_POLICY") == (IMAGE_POLICY if policy_in_image else "none")),
    }
    auto = prepared.get("autostart")
    if auto:
        start = super_command(auto["super_type"], auto["run_id"], auto["duration_s"])
        checks["post_startup.sh pushes the policy, then starts lwfc_super under its type"] = (
            "secpolpush > $LWFC_DIR/secpolpush.txt 2>&1" in post and any(line.startswith(start) for line in post))
    else:
        checks["post_startup.sh starts no LWFC process"] = bool(post) and not any("lwfc_super" in line for line in post)
    if policy_in_image:
        checks["ifs.build carries the compiled policy as secpol.bin"] = (
            any(line.endswith("secpol.bin=output/build/secpol.bin") for line in ifs) and (out / "secpol.bin").is_file())
    else:
        checks["no compiled policy in the IFS"] = not any("secpol.bin=" in line for line in ifs)
    return checks, options


def build(args):
    session, image, identity = session_dirs(args.session)
    check_image(image)
    prepared = load_prepared(image)
    check_prepared(image, prepared)
    if prepared.get("autostart") and not args.policy_in_image:
        refuse("this preparation starts the set at boot after secpolpush: build it with --policy-in-image")
    if args.policy_in_image and not prepared.get("policy"):
        refuse("--policy-in-image needs a policy text: prepare --policy FILE ...")
    if not (identity / "operator.pub").is_file():
        refuse("identity/operator.pub is missing; prepare --public-key KEY.pub")
    missing = [tool for tool in SDP_TARGET_TOOLS if not (sdp_root(args) / tool).is_file()]
    if missing:
        refuse("the SDP has no %s (the image search path would leave it out silently); is --sdp right?" % ", ".join(missing))
    arguments = BUILD_OPTIONS + (" --policy=" + IMAGE_POLICY if args.policy_in_image else " --policy=none") + " --noprompt --build"
    receipt_path, log_path = image / "local/loadwise/build.json", image / "local/loadwise/build.log"
    receipt = dict(
        schema="loadwise-lwfc-image-build/1", label=LABEL, purpose=PURPOSE, hostname=HOSTNAME, status="started",
        started_utc=utc(), finished_utc=None, clock="host UTC wall clock of this workstation",
        command="mkqnximage " + arguments, exit=None, policy_in_image=bool(args.policy_in_image),
        prepared_sha256=guest_mod.sha256(image / "local/loadwise/prepared.json"), image_options=[], checks={},
        compiled_policy_sha256=None, log=None)
    if not args.dry_run:
        # mkqnximage rewrites local/options and output/ before it builds. A build that dies (a timeout, Ctrl-C, a closed
        # window) therefore leaves this receipt, never the previous one: built() accepts only a finished, checked build.
        # The previous build's log goes with its receipt, so that info never shows it under this one.
        write_json(receipt_path, receipt)
        log_path.unlink(missing_ok=True)
    try:
        result = mkqnximage(args, image, arguments, TIMEOUTS["build"])
    except subprocess.TimeoutExpired as exc:
        result = None, process_output(exc) + "(lwfc_image: no exit within %d s)" % TIMEOUTS["build"] + NEWLINE
    if result is None:
        return 0
    code, text = result
    write_text(log_path, guest_mod.redact(text))
    checks, options = generated_checks(image, prepared, args.policy_in_image) if code == 0 else ({}, image_options(image))
    compiled = image / "output/build/secpol.bin"
    receipt.update(
        status="finished" if code is not None else "timed out after %d s" % TIMEOUTS["build"], finished_utc=utc(),
        exit=code, image_options=sorted(guest_mod.redact("%s='%s'" % (k, v)) for k, v in options.items() if k[4:] in OPTION_KEYS),
        checks=checks,
        compiled_policy_sha256=guest_mod.sha256(compiled) if args.policy_in_image and compiled.is_file() else None,
        log="local/loadwise/build.log")
    write_json(receipt_path, receipt)
    say(tail(text, 12))
    say("mkqnximage %s" % ("exit %d" % code if code is not None else receipt["status"]))
    for name, ok in checks.items():
        say("%-4s %s" % ("ok" if ok else "FAIL", name))
    return 0 if code == 0 and checks and all(checks.values()) else 1


def process_output(exc):
    """What a process that timed out wrote (on POSIX, TimeoutExpired carries bytes even in text mode)."""
    parts = [part.decode("utf-8", "replace") if isinstance(part, bytes) else part or "" for part in (exc.stdout, exc.stderr)]
    return "".join(parts).replace("\r\n", NEWLINE)


def built(image):
    """The image that boots must be the one the build receipt records: a finished build of the current preparation
    whose checks passed. local/options must still hold the host name, --secpol and --policy of that build: mkqnximage
    rewrites it before it builds, so a build that died, or a manual mkqnximage call, can leave other options."""
    receipt = load(image / "local/loadwise/build.json", "no build receipt: run build first")
    if receipt.get("exit") != 0 or not receipt.get("checks") or not all(receipt["checks"].values()):
        refuse("the last build did not finish, or it or its checks failed (local/loadwise/build.json, %s); build again"
               % receipt.get("status", "exit %s" % receipt.get("exit")))
    if receipt.get("prepared_sha256") != guest_mod.sha256(image / "local/loadwise/prepared.json"):
        refuse("prepare ran after the last build; build again")
    options, recorded = image_options(image), set(receipt.get("image_options") or [])
    wanted = dict(OPT_HOSTNAME=HOSTNAME, OPT_SECPOL="no", OPT_POLICY=IMAGE_POLICY if receipt.get("policy_in_image") else "none")
    changed = [key for key, value in wanted.items() if options.get(key) != value or "%s='%s'" % (key, value) not in recorded]
    if changed:
        refuse("local/options (%s) is not what the last build receipt records; build again" % ", ".join(changed))
    return receipt


# ------------------------------------------------------------------------------------------------------ run, stop, pin
def run(args):
    session, image, _ = session_dirs(args.session)
    check_image(image, booting=True)
    load_prepared(image)
    built(image)
    result = mkqnximage(args, image, "--run=-h", TIMEOUTS["run"])
    if result is None:
        return 0
    code, text = result
    log_action(image, "run", "mkqnximage --run=-h", code)
    say(tail(text, 6))
    return code


def stop(args):
    session, image, _ = session_dirs(args.session)
    check_image(image)
    if not (image / "local/options").is_file():
        refuse("the session has no generated image; nothing to stop")
    result = mkqnximage(args, image, "--stop", TIMEOUTS["stop"])
    if result is None:
        return 0
    code, text = result
    log_action(image, "stop", "mkqnximage --stop", code)
    say(tail(text, 4))
    return code


def hashed_host(host, salt=None):
    """An OpenSSH hashed known_hosts name, |1|salt|HMAC-SHA1(salt, host), so that the file names no address."""
    salt = os.urandom(20) if salt is None else salt
    digest = hmac.new(salt, host.encode("ascii"), hashlib.sha1).digest()
    return "|1|%s|%s" % (base64.b64encode(salt).decode("ascii"), base64.b64encode(digest).decode("ascii"))


def image_host_key(image):
    """The base64 blob of the ed25519 host key that mkqnximage --sshd-pregen=yes generated for the image."""
    host_key = image / "local/misc_files/ssh_host_ed25519_key.pub"
    if not host_key.is_file():
        refuse("the image has no local/misc_files/ssh_host_ed25519_key.pub (built with --sshd-pregen=yes?)")
    fields = host_key.read_bytes().decode("utf-8", "replace").split()
    if len(fields) < 2 or fields[0] != "ssh-ed25519" or not re.fullmatch(r"[A-Za-z0-9+/]+={0,2}", fields[1]):
        refuse("local/misc_files/ssh_host_ed25519_key.pub is not one ed25519 public key")
    return fields[1]


def pinned(known, address, blob):
    """True when known_hosts holds exactly one entry: the hashed name of this address with the image's ed25519 key."""
    try:
        lines = [line for line in Path(known).read_text(encoding="ascii").splitlines() if line.strip()]
    except (OSError, UnicodeDecodeError):
        return False
    fields = lines[0].split() if len(lines) == 1 else []
    m = re.fullmatch(r"\|1\|([A-Za-z0-9+/]+={0,2})\|[A-Za-z0-9+/]+={0,2}", fields[0]) if len(fields) == 3 else None
    if not m or fields[1:] != ["ssh-ed25519", blob] or not isinstance(address, str):
        return False
    try:
        return hmac.compare_digest(hashed_host(address, base64.b64decode(m.group(1))), fields[0])
    except (UnicodeEncodeError, ValueError):
        return False


def check_owner(owner, image, identity):
    """push talks only to the guest that pin found for this session: root on port 22, through this session's
    identity/known_hosts, whose one hashed entry pins the image's own host key for exactly the configured address. A
    configuration copied from another guest's folder, or edited since pin, is refused before any ssh or scp runs."""
    problems = []
    if owner.get("hostname") != HOSTNAME or owner.get("label") != LABEL:
        problems.append("it does not carry the host name %s and the label '%s'" % (HOSTNAME, LABEL))
    if owner.get("user") != "root" or owner.get("ssh_port") != 22:
        problems.append("it does not name root on port 22")
    known = identity / "known_hosts"
    if not isinstance(owner.get("known_hosts"), str) or Path(owner["known_hosts"]).resolve() != known.resolve():
        problems.append("its known_hosts is not this session's identity/known_hosts")
    elif not pinned(known, owner.get("guest"), image_host_key(image)):
        problems.append("identity/known_hosts does not pin the image's host key for its address")
    if not (identity / "pin.json").is_file():
        problems.append("identity/pin.json is missing")
    if problems:
        refuse("%s is not the owner configuration that pin wrote for this session: %s; run pin again"
               % (OWNER_CONFIG, "; ".join(problems)))


def guest_address(text):
    """The last private IPv4 address mkqnximage --getip printed (it prints the address alone on success)."""
    for candidate in reversed(re.findall(r"(?<![0-9.])(?:[0-9]{1,3}\.){3}[0-9]{1,3}(?![0-9.])", text)):
        try:
            address = ipaddress.IPv4Address(candidate)
        except ValueError:
            continue
        if address.is_private and not (address.is_loopback or address.is_link_local or address.is_unspecified
                                       or address.is_multicast):
            return str(address)
    return None


def pin(args):
    """Find the guest's address and pin the host key generated with the image (nothing is trusted on first use)."""
    session, image, identity = session_dirs(args.session)
    check_image(image, booting=True)
    key = check_identity(args.identity)
    built(image)
    blob = image_host_key(image)
    known, owner_path = identity / "known_hosts", session / OWNER_CONFIG
    result = mkqnximage(args, image, "--getip", TIMEOUTS["getip"])
    if result is None:
        say("would write %s (a hashed host entry), %s (the owner configuration, the only file holding the address) "
            "and %s" % (known, owner_path, identity / "pin.json"))
        return 0
    code, text = result
    address = guest_address(text) if code == 0 else None  # used here only: never printed, kept in the owner config
    if address is None:
        refuse("mkqnximage --getip found no private IPv4 address; is the guest running?")
    write_text(known, "%s ssh-ed25519 %s" % (hashed_host(address), blob) + NEWLINE)
    # guest.Guest reads the first five keys and ignores the others; push requires all seven (check_owner).
    owner = dict(guest=address, user="root", ssh_port=22, identity_file=str(key), known_hosts=str(known),
                 hostname=HOSTNAME, label=LABEL)
    fresh = session / (OWNER_CONFIG + ".new")
    write_text(fresh, json.dumps(owner, indent=1) + NEWLINE, owner=True)
    try:
        guest_mod.Guest(fresh)  # the loader of runtime/lwfc/guest.py, which push uses too
    except (ValueError, KeyError, OSError) as exc:
        fresh.unlink()
        refuse("the owner configuration does not load: " + guest_mod.safe_error(exc))
    os.replace(fresh, owner_path)
    write_json(identity / "pin.json", dict(
        schema="loadwise-lwfc-image-pin/1", label=LABEL, hostname=HOSTNAME, pinned_utc=utc(),
        host_key=dict(algorithm="ssh-ed25519", source="image/local/misc_files/ssh_host_ed25519_key.pub"),
        known_hosts="identity/known_hosts (one hashed host entry)", owner_config=OWNER_CONFIG,
        address="only in %s; never printed or recorded elsewhere" % OWNER_CONFIG))
    say("address found and host key pinned (identity/known_hosts, hashed); owner configuration: %s" % owner_path)
    say(RUN_SHIFT_NOTE)
    return 0


# ---------------------------------------------------------------------------------------------------------------- push
def policy_id(text):
    """The policy id secpol -Q printed (POLICY_QUERY), or None: the output must hold exactly one such line, and its
    " (immutable)" suffix must agree with the id's most significant bit, as the SDP 8.0 secpol prints it."""
    found = POLICY_QUERY.findall(text)
    if len(found) != 1:
        return None
    value = int(found[0][0], 16)
    return value if bool(found[0][1]) == bool(value & IMMUTABLE_BIT) else None


def compiled_policy_id(data):
    """The policy id that secpolcompile wrote into a compiled policy, or None when the bytes are not one.

    A policy compiled by the SDP 8.0 secpolcompile is a container: the magic SECP, its version (1) and the number of
    blobs, then one entry (magic, offset, size) of little-endian 32-bit words per blob. Each blob starts with its own
    magic; in the PMA1 blob the next word is the policy id, which secpol prints as policy_id with 'immutable' when its
    most significant bit is set (dump_pma_rules), as secpol -Q does for the policy in force. Found in the SDP's secpol
    binary and in policies compiled with and without -m, where the PMR1 and DRVT blobs carry the same id."""
    if len(data) < 12 or data[:4] != b"SECP":
        return None
    version, count = struct.unpack_from("<II", data, 4)
    if version != 1 or not 0 < count <= 64 or 12 + 12 * count > len(data):
        return None
    found = [(offset, size) for magic, offset, size in struct.iter_unpack("<4sII", data[12:12 + 12 * count])
             if magic == b"PMA1"]
    if len(found) != 1:
        return None
    offset, size = found[0]
    if size < 8 or offset < 12 + 12 * count or offset + size > len(data) or data[offset:offset + 4] != b"PMA1":
        return None
    return struct.unpack_from("<I", data, offset + 4)[0]


def hex_id(value):
    return None if value is None else "0x%08x" % value


def push_steps(remote):
    """(name, kind, guest command, stops the push when it fails)."""
    return [("identity", "ssh", "uname -s && uname -r && uname -m && uname -n", True),
            ("copy", "scp-put", remote, True),
            ("read back", "scp-get", remote, True),
            ("policy before", "ssh", "secpol -Q", False),
            ("link", "ssh", "ln -sPf %s /proc/boot/secpol.bin" % remote, True),
            ("push", "ssh", "secpolpush", True),
            ("policy after", "ssh", "secpol -Q", False)]


def step_failure(entry):
    """Why a recorded push step failed, or None when it exited 0. An exit 255 of ssh or scp is a failed SSH login."""
    code = entry.get("exit")
    if code == 0:
        return None
    if code == SSH_FAILED:
        return LOGIN_FAILED
    return entry.get("error") or "exit %s" % code


def push_outcome(steps, want):
    """The outcome of a push whose steps all ran, read from its last step, secpol -Q after the push. Only an answer
    that exited 0 without a policy id in the SDP 8.0 format is called a format mismatch."""
    after = next(step for step in steps if step["step"] == "policy after")
    failure = step_failure(after)
    if failure == LOGIN_FAILED:
        return AFTER_LOGIN_FAILED
    if failure is not None:
        return "pushed; secpol -Q after the push failed (%s), so it reported no policy id" % failure
    if after.get("policy_id") is None:
        return "pushed; secpol -Q reported no policy id in the SDP 8.0 format"
    if after["policy_id"] != want:
        return "pushed; secpol -Q reports policy id %s, not the file's %s" % (after["policy_id"], want)
    return "pushed"


def push(args):
    session, image, identity = session_dirs(args.session)
    check_image(image, booting=True)
    key = check_identity(args.identity)
    owner_path = session / OWNER_CONFIG
    owner = load(owner_path, "no owner configuration: run pin --identity KEY first")
    if not isinstance(owner, dict):
        refuse("%s is not a JSON object; run pin again" % OWNER_CONFIG)
    if not isinstance(owner.get("identity_file"), str) or Path(owner["identity_file"]).resolve() != key:
        refuse("--identity differs from the identity file of the owner configuration (pin --identity)")
    prepared, receipt = load_prepared(image), built(image)
    check_owner(owner, image, identity)
    if receipt.get("policy_in_image"):
        refuse("this image carries a policy compiled in by mkqnximage (immutable); push serves images built without one")
    policy = check_path(args.policy_bin, "--policy-bin")
    if not policy.is_file() or not 0 < policy.stat().st_size <= POLICY_BIN_LIMIT:
        refuse("--policy-bin must name a compiled policy of 1 byte to 1 MiB")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}", policy.name):
        refuse("--policy-bin needs a plain file name (letters, digits, '_', '.', '-')")
    data = policy.read_bytes()
    expected = compiled_policy_id(data)
    if expected is None:
        refuse("--policy-bin is not a policy compiled by the SDP 8.0 secpolcompile (no SECP container with one PMA1 blob)")
    if not expected & ~IMMUTABLE_BIT:
        refuse("--policy-bin holds policy id %s (secpolcompile -p 0: loaded without appearing to be), so secpol -Q could "
               "not confirm the push; compile it without -p 0" % hex_id(expected))
    file_immutable = bool(expected & IMMUTABLE_BIT)
    if file_immutable != bool(args.immutable):
        refuse("--policy-bin holds policy id %s, %s; declare it with %s" % (
            hex_id(expected), "an immutable policy (compiled without secpolcompile -m: once pushed it stays in force until "
            "the guest reboots)" if file_immutable else "a mutable policy (compiled with secpolcompile -m)",
            "--immutable" if file_immutable else "--mutable"))
    out = check_path(args.out, "--out")
    if out.exists():
        refuse("--out %s exists; every push gets a new record" % label(out))
    if inside(out, REGISTERED_STUDY):
        refuse("--out lies in results/lwfc, the registered study; a demonstration record goes elsewhere")
    remote = "/tmp/" + policy.name
    try:
        guest = guest_mod.Guest(owner_path)
    except (ValueError, KeyError, OSError) as exc:
        refuse("the owner configuration does not load: " + guest_mod.safe_error(exc))
    steps = push_steps(remote)

    say("push (%s) of %s, %d bytes, SHA-256 %s, policy id %s, %s as declared" % (
        LABEL, policy.name, len(data), sha(data), hex_id(expected), "immutable" if file_immutable else "mutable (-m)"))
    say("every ssh call:  " + " ".join(guest.ssh("<command>")))
    say("every scp call:  " + " ".join(["scp", "-q", "-B", *guest.options, "-P", str(guest.port), "<source>", "<destination>"]))
    for number, (name, kind, command, _) in enumerate(steps, 1):
        what = {"ssh": command, "scp-put": "%s -> <guest>:%s" % (policy.name, command),
                "scp-get": "<guest>:%s -> a temporary folder; the SHA-256 must be equal" % command}[kind]
        say("  %d %-13s %-7s %s" % (number, name, kind.split("-")[0], what))
    say("secpol -Q must then report policy id %s" % hex_id(expected))
    if file_immutable:
        say("an immutable policy stays in force until the guest reboots; nothing can be pushed after it")
    if args.dry_run:
        say("dry run: nothing was run or written")
        return 0

    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "x", encoding="utf-8"):
        pass  # claim the name: a second push never overwrites a record
    t0 = time.monotonic_ns()
    record = dict(schema="loadwise-lwfc-policy-push/1", label=LABEL, purpose=PURPOSE, hostname=HOSTNAME, started_utc=utc(),
                  finished_utc=None,
                  clock="started_utc/finished_utc: host UTC wall clock; sent_ns/done_ns: host monotonic ns of this process "
                        "after the first step (time.monotonic_ns); no guest or plant time is recorded",
                  policy=dict(file=policy.name, bytes=len(data), sha256=sha(data), policy_id=hex_id(expected),
                              immutable=file_immutable, declared_mutable=bool(args.mutable), remote=remote,
                              roundtrip_sha256=None),
                  image=dict(prepared_sha256=guest_mod.sha256(image / "local/loadwise/prepared.json"),
                             build_receipt_sha256=guest_mod.sha256(image / "local/loadwise/build.json"),
                             autostart=bool(prepared.get("autostart"))),
                  steps=[], result=None)

    def save():
        write_json(out, record)

    outcome = None
    with tempfile.TemporaryDirectory(prefix="lwfc-policy-") as scratch:
        for name, kind, command, gate in steps:
            entry = dict(step=name, via=kind.split("-")[0], command=command if kind == "ssh" else
                         {"scp-put": "%s -> %s" % (policy.name, command), "scp-get": "%s -> host" % command}[kind],
                         sent_ns=time.monotonic_ns() - t0)
            try:
                if kind == "ssh":
                    r = guest.run(command, timeout=TIMEOUTS["ssh"], check=False)
                    entry.update(exit=r.returncode, output=guest_mod.redact((r.stdout or "") + (r.stderr or "")).rstrip(NEWLINE))
                elif kind == "scp-put":
                    guest.put(policy, command)
                    entry.update(exit=0)
                else:
                    back = Path(scratch) / policy.name
                    guest.get(command, back)
                    record["policy"]["roundtrip_sha256"] = guest_mod.sha256(back)
                    entry.update(exit=0, equal=record["policy"]["roundtrip_sha256"] == sha(data))
            except subprocess.TimeoutExpired:
                entry.update(exit=None, error="no answer within the timeout")
            except (subprocess.CalledProcessError, OSError) as exc:
                entry.update(exit=getattr(exc, "returncode", None), error=guest_mod.safe_error(exc))
            entry["done_ns"] = time.monotonic_ns() - t0
            failure = step_failure(entry)
            if failure == LOGIN_FAILED:
                entry["error"] = LOGIN_FAILED  # for scp in place of the exception's generic description
            elif failure is None and name == "identity":
                words = entry["output"].split()
                if (len(words) != 4 or words[0] != contract.GUEST_SYSTEM
                        or not (words[1] == contract.GUEST_RELEASE_PREFIX or words[1].startswith(contract.GUEST_RELEASE_PREFIX + "."))):
                    failure = "the guest does not identify as QNX %s" % contract.GUEST_RELEASE_PREFIX
                elif words[3] != HOSTNAME:
                    failure = "the guest is %s, not %s" % (words[3], HOSTNAME)
            elif failure is None and name == "read back" and not entry["equal"]:
                failure = "the copy on the guest differs from the policy file"
            if name.startswith("policy "):
                value = policy_id(entry.get("output", "")) if entry.get("exit") == 0 else None
                entry.update(policy_id=hex_id(value), immutable=None if value is None else bool(value & IMMUTABLE_BIT))
            record["steps"].append(entry)
            say("%-13s exit %s%s" % (name, entry.get("exit"), "" if failure is None else ": " + failure))
            if entry.get("output"):
                say("    " + entry["output"].replace(NEWLINE, NEWLINE + "    "))
            save()
            # A failed SSH login stops the push at every step before secpolpush has run; after it, push_outcome says so.
            if failure and (gate or (failure == LOGIN_FAILED and name != "policy after")):
                outcome = "stopped at %s: %s" % (name, failure)
                break
    reported = {s["step"]: s.get("policy_id") for s in record["steps"] if s["step"].startswith("policy ")}
    after, before, want = reported.get("policy after"), reported.get("policy before"), hex_id(expected)
    if outcome is None:
        outcome = push_outcome(record["steps"], want)
    immutable = None if after is None else bool(int(after, 16) & IMMUTABLE_BIT)
    record["result"] = dict(outcome=outcome, policy_id=after, expected_policy_id=want,
                            matches_file=None if after is None else after == want, immutable=immutable,
                            matches_declaration=None if immutable is None else immutable == bool(args.immutable),
                            in_force_before=None if before is None else before == want)
    record["finished_utc"] = utc()
    save()
    say("result: %s" % outcome)
    if outcome == AFTER_LOGIN_FAILED:
        say("secpolpush exited 0, but no SSH login succeeded after it: " + CONSOLE_HINT)
    elif outcome == PUSH_LOGIN_FAILED:
        say("ssh exited %d at secpolpush: the connection or the login failed, before or while secpolpush ran, so the "
            "policy may already be in force: %s" % (SSH_FAILED, CONSOLE_HINT))
    if after is not None:
        say("secpol -Q after the push: policy id %s, %s; the file holds %s%s" % (
            after, "immutable" if immutable else "mutable", want, "" if after == want else " (DIFFERENT)"))
    say("record: %s" % out)
    return 0 if outcome == "pushed" else 1


# ---------------------------------------------------------------------------------------------------------------- info
def info(args):
    """The session's preparation, image options, build receipt and log tail, and which files exist. No address."""
    session, image, identity = session_dirs(args.session)
    check_image(image)
    loadwise = image / "local/loadwise"
    say("session %s (%s; %s)" % (session, HOSTNAME, LABEL))
    prepared = loadwise / "prepared.json"
    say("== prepared.json")
    say(prepared.read_text(encoding="utf-8").rstrip(NEWLINE) if prepared.is_file() else "(not prepared)")
    options = image_options(image)
    say("== image options (local/options)")
    say(NEWLINE.join("%s='%s'" % (k, v) for k, v in sorted(options.items()) if k[4:] in OPTION_KEYS) or "(none yet: not built)")
    receipt = loadwise / "build.json"
    say("== build receipt")
    if receipt.is_file():
        build = json.loads(receipt.read_bytes())
        say("%s, %s exit %s, %s to %s, policy in image: %s" % (
            build.get("status", "finished"), build["command"], build["exit"], build["started_utc"], build["finished_utc"],
            build["policy_in_image"]))
        for name, ok in build["checks"].items():
            say("%-4s %s" % ("ok" if ok else "FAIL", name))
        if build.get("compiled_policy_sha256"):
            say("compiled policy SHA-256 " + build["compiled_policy_sha256"])
    else:
        say("(not built)")
    log = loadwise / "build.log"
    say("== build log, last 20 lines")
    say(tail(log.read_text(encoding="utf-8"), 20) if log.is_file() else "(none)")
    runs = loadwise / "runs.ndjson"
    say("== run and stop, last 5")
    say(tail(runs.read_text(encoding="utf-8"), 5) if runs.is_file() else "(none)")
    say("== access")
    for path, what in ((identity / "operator.pub", "operator public key (in the image)"),
                       (identity / "known_hosts", "pinned host key (hashed entry)"),
                       (session / OWNER_CONFIG, "owner configuration (holds the address; not printed)")):
        say("%-8s %s: %s" % ("present" if path.is_file() else "missing", what, path))
    return 0


# ---------------------------------------------------------------------------------------------------------------- main
def parser():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--session", type=Path, required=True, help="private session folder outside Git")
    p.add_argument("--bundle", type=Path, default=BUNDLE, help="the QNX build of the five ELFs (run_shift.py's bundle)")
    p.add_argument("--plan", type=Path, default=PLAN, help="the plan whose registered_build binds the ELFs")
    p.add_argument("--sdp", type=Path, help=r"QNX SDP 8.0 folder holding qnxsdp-env.bat (default %%USERPROFILE%%\qnx800)")
    commands = p.add_subparsers(dest="command", required=True)
    one = commands.add_parser("prepare", help="check and copy the registered ELFs, write the snippets and prepared.json")
    one.add_argument("--public-key", type=Path, help="the operator's OpenSSH public key (root login to the guest)")
    one.add_argument("--policy", type=Path, nargs="+", help="security policy text file(s), concatenated in this order")
    one.add_argument("--autostart", action="store_true", help="at boot: secpolpush, then start the set under --super-type")
    one.add_argument("--super-type", help="security type of lwfc_super with --autostart (default %s)" % SUPER_TYPE)
    one.add_argument("--run-id", help="demonstration run id of the boot-started set (default demo-boot-<UTC>)")
    one.add_argument("--duration-s", type=int, help="lwfc_super --duration-s of the boot-started set (default %d)" % DURATION_S)
    two = commands.add_parser("build", help="mkqnximage --secpol=no with --policy=none or the policy text compiled in")
    two.add_argument("--policy-in-image", action="store_true", help="compile local/loadwise/policy into the image")
    for name, text in (("run", "boot the guest without a window"), ("stop", "power the guest off")):
        commands.add_parser(name, help=text).add_argument("--dry-run", action="store_true")
    two.add_argument("--dry-run", action="store_true")
    four = commands.add_parser("pin", help="pin the image's host key and write the owner configuration")
    four.add_argument("--identity", type=Path, required=True, help="the private key for ssh -i (never opened here)")
    four.add_argument("--dry-run", action="store_true")
    five = commands.add_parser("push", help="copy a compiled policy to the guest, link it to /proc/boot/secpol.bin, push it")
    five.add_argument("--identity", type=Path, required=True, help="the private key named in the owner configuration")
    five.add_argument("--policy-bin", type=Path, required=True, help="a policy compiled with secpolcompile")
    declared = five.add_mutually_exclusive_group(required=True)
    declared.add_argument("--mutable", action="store_true",
                          help="the policy was compiled with secpolcompile -m (checked against the file's policy id)")
    declared.add_argument("--immutable", action="store_true",
                          help="the policy was compiled without -m and stays in force until the guest reboots (checked)")
    five.add_argument("--out", type=Path, required=True, help="new JSON file for the record of every command and output")
    five.add_argument("--dry-run", action="store_true")
    commands.add_parser("info", help="print the preparation, image options and build log tail (no address)")
    return p


def main(argv=None):
    args = parser().parse_args(argv)
    if not hasattr(args, "dry_run"):
        args.dry_run = False
    return {"prepare": prepare, "build": build, "run": run, "stop": stop, "pin": pin, "push": push,
            "info": info}[args.command](args)


if __name__ == "__main__":
    sys.exit(main())
