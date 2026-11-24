"""Build and inspect a QNX 8.0 guest image that starts the scout status service at boot.

The image is a second, separate VirtualBox guest. It never touches the guest that holds the native
evidence: this program refuses that guest's directory and its name.

    python runtime/scout_image.py --session DIR prepare --public-key KEY.pub [--policy FILE]
    python runtime/scout_image.py --session DIR build [--secpol open|secure] [--policy-in-image]
    python runtime/scout_image.py --session DIR run          start the guest without a window
    python runtime/scout_image.py --session DIR pin          find its address and pin its host key
    python runtime/scout_image.py --session DIR capture --identity KEY --out results/scout-boot/NAME [--negative]
    python runtime/scout_image.py --session DIR policy --identity KEY --out FILE     only with --secpol open
    python runtime/scout_image.py --session DIR stop

DIR is a private folder outside Git, for example %LOCALAPPDATA%/LoadWise/qnx-vm/scout-service-v1.
It receives `image` (the mkqnximage directory) and `identity` (public key and host pin).
"""
import argparse
import datetime
import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from runtime.build_scout import SERVICE_SOURCES, TOOLS
from scripts.provenance import source_sha256

HOSTNAME = "loadwise-scout"
PROTECTED = ("loadwise-rover", "rover-8.0.6-v1")
BINARIES = ("scout_balance", *TOOLS)
SNIPPETS = ("system_files.custom", "post_start.custom")
IMAGE_FILES = ROOT / "runtime/image"
SDP_ENV = r'call "%USERPROFILE%\qnx800\qnxsdp-env.bat" >nul'
STATUS_ID, GOVERNOR_ID, CLIENT_ID = 730, 731, 732   # Users of the status server, the governor and an ordinary client.
NEWLINE = "\n"


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def utc():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def session_dirs(session):
    session = session.resolve()
    if any(name in str(session) for name in PROTECTED):
        sys.exit("That directory belongs to the guest that holds the native evidence. Choose another.")
    return session / "image", session / "identity"


def image_mode(image):
    options = (image / "local/options").read_text(encoding="utf-8", errors="replace")
    return re.search(r"OPT_SECPOL='([a-z]+)'", options).group(1)


def mkqnximage(image, arguments, timeout=1200):
    """Run mkqnximage in the image directory with the SDP environment. Its output is returned, not echoed."""
    options = image / "local/options"
    if options.is_file() and f"OPT_HOSTNAME='{HOSTNAME}'" not in options.read_text(encoding="utf-8", errors="replace"):
        sys.exit("The image directory was generated for another guest name.")
    done = subprocess.run(f"{SDP_ENV} && mkqnximage {arguments}", shell=True, cwd=image, capture_output=True, text=True, timeout=timeout)
    return done.returncode, (done.stdout + done.stderr).replace("\r\n", NEWLINE)


def checked_build(bundle):
    build = json.loads((bundle / "scout-build.json").read_bytes())
    digests = dict(scout_balance=build["binary_sha256"], **build.get("tools_sha256", {}))
    if (build["target"] != "gcc_ntox86_64" or build.get("service_source_lf_sha256") != {name: source_sha256(ROOT / name) for name in SERVICE_SOURCES}
            or digests != {name: sha(bundle / name) for name in BINARIES}):
        sys.exit("Build receipt does not match the QNX binaries and the current sources: run runtime/build_scout.py --qnx-target gcc_ntox86_64")
    return build, digests


def prepare(args):
    image, identity = session_dirs(args.session)
    build, digests = checked_build(args.bundle)
    (image / "local/snippets").mkdir(parents=True, exist_ok=True)
    (image / "local/loadwise").mkdir(parents=True, exist_ok=True)
    identity.mkdir(parents=True, exist_ok=True)
    for name in BINARIES:
        shutil.copyfile(args.bundle / name, image / "local/loadwise" / name)
    for name in SNIPPETS:
        (image / "local/snippets" / name).write_bytes((IMAGE_FILES / name).read_bytes().replace(b"\r\n", b"\n"))
    receipt = dict(prepared_utc=utc(), hostname=HOSTNAME, binaries_sha256=digests,
                   snippets_lf_sha256={name: source_sha256(IMAGE_FILES / name) for name in SNIPPETS},
                   build={key: build[key] for key in ("compiler_version", "flags", "target", "service_source_lf_sha256")})
    if args.policy:
        (image / "local/loadwise/policy").write_bytes(args.policy.read_bytes().replace(b"\r\n", b"\n"))
        receipt["policy_lf_sha256"] = source_sha256(args.policy)
    key = identity / "operator.pub"
    if args.public_key:
        text = args.public_key.read_text(encoding="ascii").strip()
        if not re.fullmatch(r"ssh-(ed25519|rsa) [A-Za-z0-9+/=]+( .*)?", text):
            sys.exit("--public-key is not one OpenSSH public key")
        key.write_text(text + NEWLINE, encoding="ascii", newline=NEWLINE)
    if not key.is_file():
        sys.exit("Give the operator's public key once with --public-key")
    (image / "local/loadwise/prepared.json").write_text(json.dumps(receipt, indent=1) + NEWLINE, encoding="utf-8", newline=NEWLINE)
    print(json.dumps(receipt, indent=1))


def build(args):
    image, _ = session_dirs(args.session)
    if not (image / "local/loadwise/prepared.json").is_file():
        sys.exit("Run prepare first")
    command = f"--type=vbox --arch=x86_64 --hostname={HOSTNAME} --ssh-ident=../identity/operator.pub --sshd-pregen=yes --secpol={args.secpol}"
    command += " --policy=local/loadwise/policy" if args.policy_in_image else " --policy=none"
    code, text = mkqnximage(image, command + " --noprompt --build")
    (image / "local/loadwise/build.log").write_text(text, encoding="utf-8", newline=NEWLINE)
    print(NEWLINE.join(text.splitlines()[-12:]))
    print("mkqnximage exit", code)
    sys.exit(code)


def run(args):
    image, _ = session_dirs(args.session)
    code, text = mkqnximage(image, "--run=-h", timeout=300)
    print(NEWLINE.join(text.splitlines()[-6:]))
    sys.exit(code)


def stop(args):
    image, _ = session_dirs(args.session)
    code, text = mkqnximage(image, "--stop", timeout=120)
    print(NEWLINE.join(text.splitlines()[-4:]))
    sys.exit(code)


def pin(args):
    """Find the guest's address and pin the host key that was generated with the image. Nothing is trusted on first use."""
    image, identity = session_dirs(args.session)
    code, text = mkqnximage(image, "--getip", timeout=180)
    found = re.findall(r"\b(?:\d{1,3}\.){3}\d{1,3}\b", text)
    if code != 0 or not found:
        sys.exit("mkqnximage --getip found no address. Is the guest running?")
    address = found[-1]
    fields = (image / "local/misc_files/ssh_host_ed25519_key.pub").read_text(encoding="ascii").split()
    (identity / "known_hosts").write_text(f"{address} {fields[0]} {fields[1]}" + NEWLINE, encoding="ascii", newline=NEWLINE)
    (identity / "address").write_text(address + NEWLINE, encoding="ascii", newline=NEWLINE)
    print("address found and host key pinned")


class Guest:
    def __init__(self, session, identity_file):
        _, identity = session_dirs(session)
        self.address = (identity / "address").read_text(encoding="ascii").strip()
        pin_file = (identity / "known_hosts").resolve().as_posix()
        self.options = ["-F", os.devnull, "-i", str(identity_file.resolve()), "-o", "IdentitiesOnly=yes", "-o", "BatchMode=yes",
                        "-o", "StrictHostKeyChecking=yes", "-o", f'UserKnownHostsFile="{pin_file}"', "-o", "GlobalKnownHostsFile=none",
                        "-o", "UpdateHostKeys=no", "-o", "Ciphers=aes256-ctr", "-o", "MACs=hmac-sha2-256-etm@openssh.com",
                        "-o", "ConnectTimeout=6", "-o", "LogLevel=ERROR"]
        self.destination = "root@" + self.address

    def scrub(self, text):
        return text.replace(self.destination, "<guest>").replace(self.address, "<guest>")

    def run(self, command, timeout=120, data=None):
        done = subprocess.run(["ssh", "-T", *self.options, "-p", "22", self.destination, command], capture_output=True, timeout=timeout,
                              input=data, stdin=None if data is not None else subprocess.DEVNULL)
        return done.returncode, self.scrub((done.stdout + done.stderr).decode("utf-8", "replace").replace("\r\n", NEWLINE))

    def copy(self, sources, destination, timeout=120):
        subprocess.run(["scp", "-q", "-B", *self.options, "-P", "22", *sources, destination], capture_output=True, check=True, timeout=timeout)


def boot_commands(typed):
    commands = [
        ("identity", "uname -sr -m; pidin info | head -2"),
        ("installed by the image", "ls -l /system/bin/scout_balance /system/bin/scout_statusd /system/bin/scout_probe"),
        ("started by the image", "grep -n post_startup /proc/boot/startup.sh; grep -n scout_ /system/etc/startup/post_startup.sh"),
        ("device", "ls -l /dev/loadwise/scout"),
        ("server", 'pidin -F "%a %b %N %p %J %B" | grep -E "scout_|pid"; pidin -p scout_statusd -F "%a %N %U %V"'),
    ]
    if typed:
        commands.append(("security types", "pidin -f an_ | grep -E 'scout_|slogger2|sshd|devb-|io-sock|pipe'; ls /proc/boot/secpol.bin /dev/secpolgenerate 2>&1"))
    commands += [
        ("status before any governor", "cat /dev/loadwise/scout; scout_probe status"),
        ("log", "slog2info -b loadwise_status"),
        ("clock", "date -u '+%Y-%m-%d %H:%M:%S UTC'"),
    ]
    return commands


def replay_script(typed, negative):
    """The shell script that replays one recorded trial on the guest. It arrives on standard input of `sh -s`."""
    # Without a policy the governor starts as root, sets itself up and then gives up root with -U.
    governor = f"on -T loadwise_governor_t -u {GOVERNOR_ID}:{GOVERNOR_ID} " if typed else ""
    unrooted = "" if typed else f"-U {GOVERNOR_ID}:{GOVERNOR_ID} "
    client = f"on -T loadwise_client_t -u {CLIENT_ID}:{CLIENT_ID} " if typed else f"on -u {CLIENT_ID}:{CLIENT_ID} "
    aside = [f"{client}cat /dev/loadwise/scout > during.txt 2>&1", 'pidin -F "%a %N %U %V" | grep scout_ > users.txt 2>&1',
             f"{client}scout_probe read 8 4 0 2000 > clients.txt 2>&1"]
    if negative:
        aside += ["GOV=$(scout_probe status | sed 's/.*governor=//; s/ .*//')",
                  f"echo '$ {client}scout_probe poke <governor> 1' > poke.txt", f"{client}scout_probe poke $GOV 1 >> poke.txt 2>&1"]
    lines = ["cd /tmp/lw-boot || exit 1",
             "(sleep 7; " + "; ".join(aside) + ") &",
             f"{governor}scout_balance {unrooted}--period-us 10000 --high-resolution < session.txt > replay.txt",
             'echo "exit $?"',
             "wait",
             "echo '===== during ====='; cat during.txt",
             "echo '===== users of the three processes ====='; cat users.txt",
             "echo '===== clients ====='; cat clients.txt"]
    if negative:
        lines.append("echo '===== a stranger connects to the governor ====='; cat poke.txt")
    lines += ["echo '===== after ====='; cat /dev/loadwise/scout",
              "echo '===== governor log ====='; slog2info -b loadwise_scout | tail -12"]
    if negative:
        other = (f"on -T loadwise_status_t -u {STATUS_ID}:{STATUS_ID} scout_statusd -p /dev/loadwise/other" if typed
                 else f"scout_statusd -U {STATUS_ID}:{STATUS_ID} -p /dev/loadwise/other")
        lines += ["echo '===== the status server asks for another path ====='", f"echo '$ {other}'",
                  f"{other} > other.txt 2>&1 &", "OTHER=$!", "sleep 1", "cat other.txt", "ls /dev/loadwise", "kill $OTHER 2>/dev/null"]
    lines += ["echo '===== replay ====='; cat replay.txt", "echo '===== end ====='"]
    return f"{governor}scout_balance {unrooted}", NEWLINE.join(lines) + NEWLINE


def capture(args):
    """Record what the freshly booted guest shows, then replay one recorded trial through the installed service.

    With a security policy the governor and the clients run under their own types and without root. --negative
    adds two attempts that the design should refuse. They are left out while a policy is being generated, so
    that the generated policy never learns to allow them.
    """
    from runtime.check_scout_interference import session as recorded_session, sections
    image, _ = session_dirs(args.session)
    prepared = json.loads((image / "local/loadwise/prepared.json").read_bytes())
    mode = image_mode(image)
    typed = mode != "no"
    guest = Guest(args.session, args.identity)
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    lines = []
    for label, command in boot_commands(typed):
        code, text = guest.run(command)
        lines += [f"===== {label} =====", "$ " + command, text.rstrip(NEWLINE), f"[exit {code}]"]
    # The executables on the guest are the ones that were built: read them back and compare.
    with tempfile.TemporaryDirectory(prefix="lw-image-") as scratch:
        guest.copy([f"{guest.destination}:/system/bin/{name}" for name in BINARIES], scratch)
        installed = {name: sha(Path(scratch) / name) for name in BINARIES}
        data, expected = recorded_session()
        (Path(scratch) / "session.txt").write_bytes(data)
        guest.run("rm -rf /tmp/lw-boot && mkdir /tmp/lw-boot")
        guest.copy([str(Path(scratch) / "session.txt")], f"{guest.destination}:/tmp/lw-boot/")
    governor, script = replay_script(typed, args.negative)
    code, text = guest.run("sh -s", timeout=180, data=script.encode("ascii"))
    lines += ["===== replay through the installed service =====",
              f"$ {governor}--period-us 10000 --high-resolution < session.txt > replay.txt", text.rstrip(NEWLINE)]
    record = NEWLINE.join(lines) + NEWLINE
    (out / "guest.txt.gz").write_bytes(gzip.compress(record.encode("utf-8"), compresslevel=9, mtime=0))
    replies = [line for line in sections(record).get("replay", []) if line.startswith("LWSCMD1 ")]
    summary = dict(schema="loadwise-scout-boot/1", captured_utc=utc(), hostname=prepared["hostname"], security_policy=mode, prepared=prepared,
                   installed_sha256=installed, installed_equal_to_build=installed == prepared["binaries_sha256"],
                   image_options=sorted(line.strip() for line in (image / "local/options").read_text(encoding="utf-8", errors="replace").splitlines()
                                        if re.match(r"OPT_(TYPE|ARCH|HOSTNAME|SECPOL|POLICY|IP|SSHD_PREGEN|CPU|RAM)=", line.strip())),
                   users=dict(status_server=STATUS_ID, governor=GOVERNOR_ID, client=CLIENT_ID),
                   replies=len(replies), recorded_replies=len(expected), replies_equal_to_recorded=replies == expected,
                   negative_attempts=bool(args.negative), artifact_sha256={"guest.txt.gz": sha(out / "guest.txt.gz")})
    (out / "boot.json").write_text(json.dumps(summary, indent=1) + NEWLINE, encoding="utf-8", newline=NEWLINE)
    print(record[:record.index("===== replay =====")] if "===== replay =====" in record else record)
    print(json.dumps({key: summary[key] for key in ("security_policy", "installed_equal_to_build", "replies", "replies_equal_to_recorded")}, indent=1))


def policy(args):
    """Fetch the policy that secpolgenerate wrote for everything this guest did since boot, and what it flagged."""
    image, _ = session_dirs(args.session)
    if image_mode(image) != "open":
        sys.exit("Only an image built with --secpol open runs secpolgenerate")
    guest = Guest(args.session, args.identity)
    code, text = guest.run("cat /dev/secpolgenerate/policy", timeout=60)
    if code != 0 or "allow" not in text:
        sys.exit("No generated policy on the guest")
    args.out.write_text(text, encoding="utf-8", newline=NEWLINE)
    for name in ("errors", "unused"):
        _, extra = guest.run("cat /dev/secpolgenerate/" + name, timeout=60)
        args.out.with_name(args.out.name + "." + name).write_text(extra, encoding="utf-8", newline=NEWLINE)
    ours = [line for line in text.splitlines() if "loadwise" in line]
    print(f"{len(text.splitlines())} policy lines, {len(ours)} mention loadwise")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--session", type=Path, required=True)
    parser.add_argument("--bundle", type=Path, default=ROOT / "build/gcc_ntox86_64")
    commands = parser.add_subparsers(dest="command", required=True)
    one = commands.add_parser("prepare")
    one.add_argument("--public-key", type=Path)
    one.add_argument("--policy", type=Path)
    two = commands.add_parser("build")
    two.add_argument("--secpol", choices=["no", "open", "secure"], default="no")
    two.add_argument("--policy-in-image", action="store_true", help="Compile local/loadwise/policy into the image")
    commands.add_parser("run")
    commands.add_parser("pin")
    commands.add_parser("stop")
    five = commands.add_parser("capture")
    five.add_argument("--identity", type=Path, required=True)
    five.add_argument("--out", type=Path, required=True)
    five.add_argument("--negative", action="store_true", help="Also make the two attempts that the design should refuse")
    six = commands.add_parser("policy")
    six.add_argument("--identity", type=Path, required=True)
    six.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    {"prepare": prepare, "build": build, "run": run, "pin": pin, "stop": stop, "capture": capture, "policy": policy}[args.command](args)


if __name__ == "__main__":
    main()
