"""Inspect the Windows SDP/VirtualBox route. Export only version, architecture and status fields."""
import argparse
from datetime import datetime, timezone
import ipaddress
import json
import os
from pathlib import Path
import platform
import re
import shutil
import socket
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from runtime.target_proof import ProofFailure, trusted_identity


def run(argv, cwd=None, limit=8):
    try:
        proc = subprocess.run(argv, cwd=cwd, stdin=subprocess.DEVNULL, capture_output=True,
                              timeout=limit, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        # Only documented version, path discovery and identity commands are invoked.
        # Their raw output is ephemeral and never included in reports or exceptions.
        return proc.returncode, (proc.stdout + b"\n" + proc.stderr).decode(errors="replace")
    except (OSError, subprocess.TimeoutExpired):
        return None, ""


def cmd(command, cwd):
    shell = Path(os.environ["SystemRoot"]) / "System32/cmd.exe"
    return run([str(shell), "/d", "/v:off", "/c", command], cwd=cwd)


def version(text):
    match = re.search(r"(?<![\w.])(\d{1,3}\.\d{1,3}(?:\.\d{1,3})?)(?![\w.])", text)
    return match.group(1) if match else None


def tool(names, dirs):
    for name in names:
        on_path = shutil.which(name)
        if on_path:
            return Path(on_path).resolve()
        for root in dirs:
            path = root/name
            if path.is_file():
                return path.resolve()
    return None


def software_center():
    root = Path(os.environ.get("SystemDrive", "C:") + "/QNX/QNX Software Center")
    names = ["qnxsoftwarecenter_clt.bat", "qnxsoftwarecenter_clt.cmd", "qnxsoftwarecenter_clt.exe"]
    cli = tool(names, [root, root/"qnxsoftwarecenter"])
    if not cli or cli.name.lower() not in names:
        return {"status": "cli_not_found_in_checked_locations"}, []

    def query(option):
        if cli.suffix.lower() == ".exe":
            return run([str(cli), "-offline", option], cwd=cli.parent)
        # Basename is one of our fixed tool names. A custom installation path never enters shell source.
        return cmd(f"call .\\{cli.name} -offline {option}", cli.parent)

    rc, output = query("-version")
    release = version(output) if rc == 0 else None
    rc, output = query("-listProfiles")
    roots = []
    if rc == 0:
        for line in output.splitlines():
            for location in re.findall(r'[A-Za-z]:[\\/][^"<>|\r\n]+', line):
                candidate = Path(location.strip().rstrip(")"))
                if (candidate/"qnxsdp-env.bat").is_file():
                    roots.append(candidate)
    return {"status": "version_verified" if release else "found_version_unconfirmed", "version": release,
            "profile_query_succeeded": rc == 0}, roots


def sdk_environment(explicit, profiles):
    if explicit:
        path = explicit.resolve()
        env = path if path.name.lower() == "qnxsdp-env.bat" else path/"qnxsdp-env.bat"
        return (env if env.is_file() else None), "supplied"
    found = {}

    def consider(path, source):
        env = path/"qnxsdp-env.bat"
        if env.is_file():
            found.setdefault(env.resolve(), source)

    for key in ("QNX_HOST", "QNX_TARGET"):
        if os.environ.get(key):
            p = Path(os.environ[key])
            for parent in [p, *p.parents]:
                consider(parent, "sourced_sdp")
    for path in profiles:
        consider(path, "qsc_profile")
    qpp = shutil.which("q++")
    if qpp:
        for parent in Path(qpp).resolve().parents:
            consider(parent, "compiler_location")
    for base in (Path.home(), Path(os.environ.get("SystemDrive", "C:")+"/")):
        for path in base.glob("qnx8*"):
            consider(path, "standard_install_directory")
    if len(found) > 1:
        return None, "multiple_sdps_supply_sdk"
    return next(iter(found.items())) if found else (None, "not_discovered")


def compiler(env_file, source):
    if not env_file:
        return {"status": "environment_script_missing" if source != "multiple_sdps_supply_sdk" else "ambiguous",
                "discovery": source, "targets": []}
    root = env_file.parent
    prefix = "call .\\qnxsdp-env.bat >nul 2>&1 && "
    rc, where = cmd(prefix+"where.exe q++.exe", root)
    paths = [Path(line.strip()) for line in where.splitlines() if line.lower().strip().endswith("q++.exe")]
    if rc != 0 or not paths or not paths[0].is_file() or not paths[0].resolve().is_relative_to(root.resolve()):
        return {"status": "sdp_compiler_unresolved", "discovery": source, "targets": []}
    rc, output = cmd(prefix+"q++.exe --version", root)
    release = version(output) if rc == 0 else None
    rc, output = cmd(prefix+"q++.exe -V", root)
    targets = sorted(set(re.findall(r"\bgcc_nto(?:x86_64|aarch64le)(?:_cxx|_gpp)?\b", output)))
    ready = rc == 0 and release is not None and "gcc_ntox86_64" in targets
    return {"status": "x86_64_target_enumerated" if ready else "compiler_or_target_unconfirmed",
            "discovery": source, "compiler_version": release, "targets": targets}


def virtualbox():
    dirs = [Path(os.environ.get("ProgramFiles", "C:/Program Files"))/"Oracle/VirtualBox"]
    for key in ("VBOX_MSI_INSTALL_PATH", "VBOX_INSTALL_PATH"):
        if os.environ.get(key):
            dirs.append(Path(os.environ[key]))
    exe = tool(["VBoxManage.exe"], dirs)
    if not exe:
        return {"status": "vboxmanage_not_found_in_checked_locations", "running_vm_count": None}
    rc, output = run([str(exe), "--version"])
    release = re.match(r"(\d+\.\d+\.\d+)(?:r\d+)?\b", output.strip()) if rc == 0 else None
    rc, output = run([str(exe), "list", "runningvms"])
    count = len(re.findall(r'^".*"\s+\{[0-9a-fA-F-]{36}\}\s*$', output, re.M)) if rc == 0 else None
    return {"status": "cli_verified" if release else "found_version_unconfirmed",
            "version": release.group(1) if release else None, "running_vm_count": count}


def target(ip, user, port, identity_file=None, known_hosts=None, sha2=False):
    if ip is None:
        return {"status": "address_not_supplied", "network_probe": False}
    try:
        with socket.create_connection((str(ip), port), timeout=2):
            pass
    except OSError:
        return {"status": "specified_port_unreachable", "network_probe": True}
    if not user or not shutil.which("ssh"):
        return {"status": "tcp_reachable_identity_unverified", "network_probe": True}
    options = ["-n", "-T", "-F", os.devnull, "-o", "BatchMode=yes", "-o", "LogLevel=ERROR",
               "-o", "StrictHostKeyChecking=yes", "-o", "UpdateHostKeys=no", "-o", "ForwardAgent=no",
               "-o", "ConnectTimeout=3", "-o", "ClearAllForwardings=yes", "-o", "PermitLocalCommand=no"]
    if identity_file:
        options.extend(["-o", "IdentitiesOnly=yes", "-i", str(identity_file.resolve())])
    if known_hosts:
        pin = known_hosts.resolve().as_posix()
        if not known_hosts.is_file() or any(c in pin for c in ('"', "\r", "\n", "\x00", "\\")) or "${" in pin:
            return {"status": "invalid_known_hosts_path", "network_probe": True}
        options.extend(["-o", 'UserKnownHostsFile="' + pin.replace("%", "%%") + '"',
                        "-o", "GlobalKnownHostsFile=none", "-o", "VerifyHostKeyDNS=no"])
    if sha2:
        options.extend(["-o", "Ciphers=aes256-ctr", "-o", "MACs=hmac-sha2-256-etm@openssh.com"])
    rc, output = run(["ssh", *options, "-p", str(port), "-l", user, str(ip),
                      "uname -s && uname -r && uname -m && uname -p"])
    if rc != 0:
        return {"status": "qnx_identity_unconfirmed", "network_probe": True}
    try:
        found = trusted_identity(output.strip(), "x86_64")
    except ProofFailure:
        return {"status": "qnx8_x86_64_identity_unconfirmed", "network_probe": True}
    return {"status": "qnx8_x86_64_identified", "release": found["release"],
            "machine": found["machine"], "arch": found["processor"], "network_probe": True}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--sdk", type=Path, help="installed SDP directory or its qnxsdp-env.bat")
    ap.add_argument("--guest", type=ipaddress.IPv4Address, help="single actual guest IPv4 address")
    ap.add_argument("--guest-user", help="authorized SSH account with a previously verified host key")
    ap.add_argument("--known-hosts", type=Path, help="pin SSH to this image's OpenSSH known_hosts file")
    ap.add_argument("--identity-file", type=Path, help="existing private login key retained by the target owner")
    ap.add_argument("--qnx-ssh-sha2", action="store_true", help="use the verified Windows/QNX cipher and MAC")
    ap.add_argument("--port", type=int, default=22)
    ap.add_argument("--out", type=Path, help="replace a generated JSON receipt atomically")
    ap.add_argument("--require-ready", action="store_true", help="return 1 until tools and target identity verify")
    a = ap.parse_args()
    if os.name != "nt":
        ap.error("select a Windows SDP development host for this preflight")
    if a.guest_user and (not a.guest or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.-]{0,63}", a.guest_user)):
        ap.error("guest-user requires an explicit guest IPv4 and a valid local account name")
    if not 1 <= a.port <= 65535 or (not a.guest and a.port != 22):
        ap.error("a nondefault port requires an explicit guest IPv4 and a port between 1 and 65535")
    qsc, roots = software_center()
    env, source = sdk_environment(a.sdk, roots)
    qpp, vbox = compiler(env, source), virtualbox()
    guest = target(a.guest, a.guest_user, a.port, a.identity_file, a.known_hosts, a.qnx_ssh_sha2)
    ready = (qpp["status"] == "x86_64_target_enumerated" and vbox["status"] == "cli_verified" and
             guest["status"] == "qnx8_x86_64_identified")
    report = {"kind": "loadwise.qnx-preflight", "schema": 1, "measured_utc": datetime.now(timezone.utc).isoformat(),
              "host_os": platform.system(), "host_arch": platform.machine(),
              "profile": "Windows SDP to generated x86-64 VirtualBox guest", "software_center": qsc,
              "entitlement": "not_queried", "sdp": qpp, "virtualbox": vbox, "guest": guest,
              "ready_to_attempt_native_proof": ready, "governor_execution": "not_tested"}
    data = json.dumps(report, indent=2) + "\n"
    if a.out:
        if a.out.exists():
            try:
                old = json.loads(a.out.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                old = None
            if not isinstance(old, dict) or old.get("kind") != report["kind"]:
                ap.error("choose an unused output path or an existing LoadWise QNX preflight receipt")
        a.out.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=a.out.parent, delete=False) as tmp:
            tmp.write(data)
        try:
            Path(tmp.name).replace(a.out)
        finally:
            Path(tmp.name).unlink(missing_ok=True)
    print(data, end="")
    return int(a.require_ready and not ready)


if __name__ == "__main__":
    sys.exit(main())
