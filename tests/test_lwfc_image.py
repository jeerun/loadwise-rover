"""runtime/lwfc/lwfc_image.py against a stand-in: a mocked subprocess, a fake mkqnximage and a fake image folder.

Nothing here runs mkqnximage, VirtualBox, ssh or scp, and no QNX guest is contacted: every subprocess call goes to
FakeSystem, which fails the test on any call it does not expect. The fake mkqnximage writes the files the real one
generates from the snippets (local/options, output/build/ifs.build, system.build, post_startup.sh, secpol.bin and the
pre-generated host key), or on request one of them with the fault that one check of the generated files must catch, and
the fake guest answers the push commands, secpol -Q in the format of the SDP 8.0 secpol.
Checked: the protected guests' folders and host names are refused; a bundle whose ELF digests differ from
results/lwfc/plan.json is refused; the snippets and prepared.json are written as specified; the mkqnximage command lines
are exactly the specified ones (never --secpol=open or secure); each check of the generated files fails the build on
its own fault; --dry-run runs and writes nothing; the owner
configuration loads with runtime/lwfc/guest.py's own Guest; the push takes the policy id from the compiled file, checks
the declaration against it, records every command with redacted output and requires secpol -Q to report that id; an ssh
or scp exit 255 reads as a failed SSH login, which stops the push before secpolpush (at secpolpush itself with a hint
that the policy may already be in force) and, after it, is recorded as a push whose policy could not be read back (the
development guest's records in results/lwfc-dev-guest/pushes read the same way); the identity and the read-back copy
are judged only when their step exited 0; and no printed or written file names an address except the owner
configuration. Host test, standard library only:

  python -m unittest discover -s tests -p test_lwfc_image.py -v
"""
import base64
import contextlib
import hashlib
import hmac
import io
import json
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from runtime.lwfc import contract  # noqa: E402
from runtime.lwfc import guest as guest_mod  # noqa: E402
from runtime.lwfc import lwfc_image  # noqa: E402

ADDRESS = "192.0.2.10"  # a documentation address (RFC 5737), never a real guest
HOST_KEY_BLOB = base64.b64encode(b"\x00\x00\x00\x0bssh-ed25519\x00\x00\x00\x20" + bytes(range(32))).decode("ascii")
OPERATOR_BLOB = base64.b64encode(b"\x00\x00\x00\x0bssh-ed25519\x00\x00\x00\x20" + bytes(range(32, 64))).decode("ascii")
SINGLE_POLICY = "# single type\ntype lwfc_super_t;\nallow lwfc_super_t self:ability { spawn pgrp };\n"
ADDON_POLICY = "type default;\nallow_attach default /...;\nallow_link default /...;\n"
DEFAULT_CALL = 'call "%USERPROFILE%\\qnx800\\qnxsdp-env.bat" >nul && mkqnximage '
BUILD = ("--type=vbox --arch=x86_64 --hostname=loadwise-lwfc-dev --ssh-ident=../identity/operator.pub --sshd-pregen=yes "
         "--secpol=no")
# The ids of two policies compiled in the policy research, with -m and without (runtime/lwfc/image/README.md).
MUTABLE_ID, IMMUTABLE_ID = 0x4fd7c41a, 0xa054fe5d


def compiled_policy(policy_id, magic=b"SECP", version=1, pma=b"PMA1"):
    """A stand-in for a policy compiled by the SDP 8.0 secpolcompile: SECP, the version and the number of blobs, one
    (magic, offset, size) entry per blob, then the blobs, each starting with its magic and the policy id."""
    blobs = [(b"TMAP", b"TMAP" + struct.pack("<I", 2) + bytes(24)),
             (b"PMR1", b"PMR1" + struct.pack("<I", policy_id) + bytes(16)),
             (pma, pma + struct.pack("<I", policy_id) + bytes(32))]
    header = magic + struct.pack("<II", version, len(blobs))
    offset, table, body = len(header) + 12 * len(blobs), b"", b""
    for name, blob in blobs:
        table += name + struct.pack("<II", offset + len(body), len(blob))
        body += blob
    return header + table + body


def stand_in_policy_id(data):
    """How the fake guest takes the id of a pushed policy: the word after the last PMA1 (not the reader under test)."""
    return struct.unpack_from("<I", data, data.rfind(b"PMA1") + 4)[0]


class FakeSystem:
    """Stands in for subprocess.run: a fake mkqnximage (shell=True), and ssh/scp to a fake guest.

    The fake guest keeps the policy in force: secpolpush takes the one /proc/boot/secpol.bin links to (and refuses while
    an immutable one is in force), and secpol -Q answers in the format of the SDP 8.0 secpol binary. The error texts are
    stand-ins. A scripted answer in ssh_answers replaces the fake guest's own answer to that command."""

    def __init__(self):
        self.calls = []
        self.guest_files = {}
        self.ssh_answers = {"uname -s && uname -r && uname -m && uname -n": [(0, "QNX\n8.0.0\nx86pc\nloadwise-lwfc-dev\n")]}
        self.policy = None  # the policy id in force on the fake guest
        self.linked = None  # what /proc/boot/secpol.bin links to
        # An invented secpolpush output that names an address and an e-mail address, so that the redaction is tested.
        self.push_output = "secpolpush: done for root@%s (operator@example.com)\n" % ADDRESS
        self.link_exit = 0
        self.timeout_on = None
        self.corrupt_readback = False
        self.scp_exit = {}  # "put" or "get": that scp's exit status (raised as CalledProcessError when check=True)
        self.getip = (0, ADDRESS + "\n")
        self.faults = {}
        self.build_output = "Generating output/build/ifs.build\nBuilding disk\n"

    # Faults the fake mkqnximage can generate, one per check of lwfc_image.generated_checks:
    #   omit_ifs_tools      ifs.build without bin/secpol and bin/secpolpush
    #   drop_system_line    system.build without the line of this ELF
    #   options             OPT_ values written to local/options instead of those of the command line
    #   post_lines          these lines in post_startup.sh instead of the post_start snippet
    #   omit_post           no post_startup.sh at all
    #   secpol_bin          "omit": no secpol.bin line or file; "no file": the line only; "extra": both without --policy

    # ---- the entry point the tests patch in
    def __call__(self, argv, **kw):
        self.calls.append((argv, kw))
        if kw.get("shell"):
            return self.mkqnximage(argv, Path(kw["cwd"]))
        if isinstance(argv, list) and argv and argv[0] == "ssh":
            return self.ssh(argv, kw)
        if isinstance(argv, list) and argv and argv[0] == "scp":
            return self.scp(argv, kw)
        raise AssertionError("unexpected subprocess call: %r" % (argv,))

    def commands(self):
        return [argv for argv, kw in self.calls if kw.get("shell")]

    def guest_commands(self):
        return [argv[-1] for argv, kw in self.calls if isinstance(argv, list) and argv[0] == "ssh"]

    # ---- mkqnximage
    def mkqnximage(self, command, image):
        assert " && mkqnximage " in command, command
        arguments = command.split(" && mkqnximage ", 1)[1]
        if arguments.endswith("--build"):
            return self.build(arguments, image)
        if arguments == "--run=-h":
            return subprocess.CompletedProcess(command, 0, "Starting loadwise-lwfc-dev\nguest address %s\n" % ADDRESS, "")
        if arguments == "--getip":
            code, text = self.getip
            return subprocess.CompletedProcess(command, code, text, "")
        if arguments == "--stop":
            return subprocess.CompletedProcess(command, 0, "", "")
        raise AssertionError("unexpected mkqnximage arguments: " + arguments)

    def build(self, arguments, image):
        options = dict(re.findall(r"--([a-z-]+)=(\S+)", arguments))
        faults = self.faults
        local, out = image / "local", image / "output/build"
        out.mkdir(parents=True, exist_ok=True)
        (local / "misc_files").mkdir(parents=True, exist_ok=True)
        saved = {"OPT_" + k.upper().replace("-", "_"): v for k, v in options.items()}
        saved.update(OPT_IP="dhcp", **{"OPT_" + k: v for k, v in faults.get("options", {}).items()})
        (local / "options").write_text("".join("%s='%s'\n" % item for item in saved.items()), encoding="utf-8")
        snippets = local / "snippets"

        def snippet(name):
            path = snippets / name
            return path.read_text(encoding="utf-8").splitlines() if path.is_file() else []

        ifs = ["[search=...]", "[+optional]", "[-autolink]"]
        ifs += [line for line in snippet("ifs_files.custom") if not (faults.get("omit_ifs_tools") and line.startswith("bin/"))]
        compiled = options["policy"] != "none"
        if faults.get("secpol_bin") in ("omit", "no file", "extra"):
            compiled = faults["secpol_bin"] != "omit"
        if compiled:
            ifs.append("[-optional] secpol.bin=output/build/secpol.bin")
            if faults.get("secpol_bin") != "no file":
                (out / "secpol.bin").write_bytes(compiled_policy(IMMUTABLE_ID))
        (out / "ifs.build").write_text("\n".join(ifs) + "\n", encoding="utf-8")
        system = [line for line in snippet("system_files.custom")
                  if not (faults.get("drop_system_line") and line.endswith("/" + faults["drop_system_line"]))]
        (out / "system.build").write_text("\n".join(["[+optional]"] + system) + "\n", encoding="utf-8")
        post = faults.get("post_lines", snippet("post_start.custom") or ["# local/snippets/post_start.custom", "# (template of the SDP)"])
        if not faults.get("omit_post"):
            (out / "post_startup.sh").write_text("\n".join(["#!/bin/sh"] + post + ["exit 0"]) + "\n", encoding="utf-8")
        (local / "misc_files/ssh_host_ed25519_key.pub").write_text("ssh-ed25519 %s \n" % HOST_KEY_BLOB, encoding="ascii")
        # vbox_postbuild: createvm --name <host name> --basefolder local/vbox_files, and its own parameter files
        vm = local / "vbox_files" / options["hostname"]
        vm.mkdir(parents=True, exist_ok=True)
        (vm / (options["hostname"] + ".vbox")).write_text("<VirtualBox/>\n", encoding="ascii")
        (local / "vbox_files/qnx.params").write_text("BOOT_MODE=bios\n", encoding="ascii")
        return subprocess.CompletedProcess(arguments, 0, self.build_output, "")

    # ---- the guest
    def ssh(self, argv, kw):
        assert argv[-2] == "root@" + ADDRESS and "StrictHostKeyChecking=yes" in argv, argv
        command = argv[-1]
        if self.timeout_on == command:
            raise subprocess.TimeoutExpired(argv, kw.get("timeout"))
        answers = self.ssh_answers.get(command)
        if answers:
            code, text = answers.pop(0) if len(answers) > 1 else answers[0]
        elif command.startswith("ln -sPf "):
            code, text = self.link_exit, "" if self.link_exit == 0 else "ln: Operation not permitted\n"
            if code == 0:
                self.linked = command.split()[2]
        elif command == "secpolpush":
            if self.policy is not None and self.policy & 0x80000000:
                code, text = 1, "secpolpush: stand-in refusal, an immutable policy is in force\n"
            else:
                self.policy = stand_in_policy_id(self.guest_files[self.linked])
                code, text = 0, self.push_output
        elif command == "secpol -Q":
            if self.policy is None:
                code, text = 1, "Failed to query policy id:stand-in error\n"
            else:
                code, text = 0, "policy id:%x%s\n" % (self.policy, " (immutable)" if self.policy & 0x80000000 else "")
        else:
            raise AssertionError("unexpected guest command: " + command)
        return subprocess.CompletedProcess(argv, code, text, "")

    def scp(self, argv, kw):
        source, destination = argv[-2], argv[-1]
        prefix = "root@%s:" % ADDRESS
        direction = "put" if destination.startswith(prefix) else "get" if source.startswith(prefix) else None
        if direction is None:
            raise AssertionError("scp without the guest: %r" % (argv,))
        code = self.scp_exit.get(direction, 0)
        if code:
            if kw.get("check"):
                raise subprocess.CalledProcessError(code, argv)
            return subprocess.CompletedProcess(argv, code, b"", b"")
        if direction == "put":
            self.guest_files[destination[len(prefix):]] = Path(source).read_bytes()
        else:
            data = self.guest_files[source[len(prefix):]]
            Path(destination).write_bytes(data + b"x" if self.corrupt_readback else data)
        return subprocess.CompletedProcess(argv, 0, b"", b"")


def no_popen(*args, **kw):
    raise AssertionError("no process may be started in this test")


def link_folder(link, target):
    """A directory link: a symbolic link, or a junction on Windows without the right to make one."""
    try:
        os.symlink(target, link, target_is_directory=True)
        return
    except (OSError, NotImplementedError):
        pass
    if sys.platform == "win32":
        import _winapi
        try:
            _winapi.CreateJunction(str(target), str(link))
            return
        except OSError:
            pass
    raise unittest.SkipTest("this host can make no directory link")


class Case(unittest.TestCase):
    """A temporary workstation: a fake registered bundle and plan, a fake SDP, keys and a session folder."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="lwfc-image-test-")).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.bundle = self.tmp / "bundle"
        self.bundle.mkdir()
        digests = {}
        for name in contract.QNX_BINARIES:
            data = ("fake QNX ELF " + name + "\n").encode("ascii")
            (self.bundle / name).write_bytes(data)
            digests[name] = hashlib.sha256(data).hexdigest()
        (self.bundle / "build.json").write_bytes(b"{}\n")
        self.plan = self.tmp / "plan.json"
        self.plan.write_text(json.dumps(dict(registered_build=dict(
            elf_sha256=digests, build_receipt_sha256=hashlib.sha256(b"{}\n").hexdigest()))), encoding="utf-8")
        self.sdp = self.tmp / "qnx800"
        for tool in lwfc_image.SDP_TARGET_TOOLS:
            (self.sdp / tool).parent.mkdir(parents=True, exist_ok=True)
            (self.sdp / tool).write_bytes(b"fake target tool\n")
        keys = self.tmp / "keys"
        keys.mkdir()
        self.public_key = keys / "operator.pub"
        self.public_key.write_text("ssh-ed25519 %s operator@example.com\n" % OPERATOR_BLOB, encoding="ascii")
        self.identity = keys / "operator"
        self.identity.write_text("stand-in private key; lwfc_image.py must never open it\n", encoding="ascii")
        self.single = keys / "lwfc-single.secpol"
        self.single.write_text(SINGLE_POLICY, encoding="ascii")
        self.addon = keys / "default-permissive.secpol"
        self.addon.write_text(ADDON_POLICY, encoding="ascii")
        self.policy_bin = keys / "p1-single-mutable.bin"
        self.policy_bin.write_bytes(compiled_policy(MUTABLE_ID))
        self.immutable_bin = keys / "p2-immutable.bin"
        self.immutable_bin.write_bytes(compiled_policy(IMMUTABLE_ID))
        self.session = self.tmp / "qnx-vm" / "lwfc-policy-dev-v1"
        self.image = self.session / "image"
        self.fake = FakeSystem()
        patcher = mock.patch("subprocess.run", self.fake)
        patcher.start()
        self.addCleanup(patcher.stop)
        patcher = mock.patch("subprocess.Popen", no_popen)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.printed = []

    def main(self, *argv, session=None, sdp=True):
        """lwfc_image.main with this case's bundle, plan and SDP; returns the exit code; keeps what was printed."""
        args = ["--session", str(session or self.session), "--bundle", str(self.bundle), "--plan", str(self.plan)]
        if sdp:
            args += ["--sdp", str(self.sdp)]
        out, err = io.StringIO(), io.StringIO()
        try:
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                return lwfc_image.main(args + [str(a) for a in argv])
        finally:
            self.printed.append(out.getvalue() + err.getvalue())

    def refused(self, *argv, session=None, sdp=True):
        with self.assertRaises(SystemExit) as caught:
            self.main(*argv, session=session, sdp=sdp)
        return str(caught.exception.code)

    def prepare(self, *extra):
        self.assertEqual(self.main("prepare", "--public-key", self.public_key, *extra), 0)
        return json.loads((self.image / "local/loadwise/prepared.json").read_text(encoding="utf-8"))

    def built(self, *prepare_extra, policy_in_image=False):
        self.prepare(*prepare_extra)
        self.assertEqual(self.main("build", *(["--policy-in-image"] if policy_in_image else [])), 0, self.printed[-1])

    def pinned(self, *prepare_extra, policy_in_image=False):
        self.built(*prepare_extra, policy_in_image=policy_in_image)
        self.assertEqual(self.main("pin", "--identity", self.identity), 0, self.printed[-1])

    def files(self, folder):
        return {p: (p.stat().st_size, p.stat().st_mtime_ns) for p in Path(folder).rglob("*") if p.is_file()}


class ProtectedGuests(Case):
    def test_protected_session_folders_and_names_are_refused(self):
        for name in ("rover-8.0.6-v1", "ROVER-8.0.6-V1", "scout-service-v1", "loadwise-rover", "loadwise-scout"):
            for session in (self.tmp / "qnx-vm" / name, self.tmp / "qnx-vm" / name / "image-copy"):
                message = self.refused("prepare", "--public-key", self.public_key, session=session)
                self.assertIn("holds evidence", message)
                self.assertFalse(session.exists())
                for command in (["build"], ["run"], ["stop"], ["info"], ["pin", "--identity", self.identity],
                                ["push", "--identity", self.identity, "--policy-bin", self.policy_bin, "--mutable",
                                 "--out", self.tmp / "r.json"]):
                    self.assertIn("holds evidence", self.refused(*command, session=session))
        self.assertEqual(self.fake.calls, [])

    def test_session_inside_the_repository_is_refused(self):
        self.assertIn("outside the repository", self.refused("info", session=ROOT / "build" / "lwfc-dev-session"))

    def test_inputs_in_a_protected_folder_are_refused(self):
        evidence = self.tmp / "qnx-vm" / "rover-8.0.6-v1"
        evidence.mkdir(parents=True)
        for source in (self.public_key, self.single, self.identity, self.policy_bin):
            shutil.copy(source, evidence / source.name)
        self.assertIn("holds evidence", self.refused("prepare", "--public-key", evidence / "operator.pub"))
        self.assertIn("holds evidence", self.refused("prepare", "--public-key", self.public_key, "--policy", evidence / self.single.name))
        self.assertIn("holds evidence", self.refused("prepare", "--public-key", self.public_key, "--policy", self.single,
                                                     self.tmp / "scout-service-v1" / "x.secpol"))
        self.pinned()
        self.assertIn("holds evidence", self.refused("pin", "--identity", evidence / "operator"))
        self.assertIn("holds evidence", self.refused("push", "--identity", self.identity, "--policy-bin",
                                                     evidence / self.policy_bin.name, "--mutable", "--out", self.tmp / "r.json"))
        self.assertIn("holds evidence", self.refused("push", "--identity", self.identity, "--policy-bin", self.policy_bin,
                                                     "--mutable", "--out", evidence / "r.json"))

    def test_an_image_generated_for_another_guest_is_refused(self):
        self.prepare()
        for host in ("loadwise-rover", "loadwise-scout", "some-other-guest"):
            (self.image / "local/options").write_text("OPT_HOSTNAME='%s'\nOPT_SECPOL='no'\n" % host, encoding="utf-8")
            for command in (["build"], ["run"], ["stop"], ["info"], ["pin", "--identity", self.identity],
                            ["prepare", "--public-key", self.public_key]):
                message = self.refused(*command)
                self.assertIn("generated for the guest " + host, message)
                if host != "some-other-guest":
                    self.assertIn("holds evidence", message)
        self.assertEqual(self.fake.calls, [])

    def test_a_vm_folder_of_another_guest_is_refused(self):
        """vbox_postbuild runs VBoxManage modifyvm on the VM that the first local/vbox_files/*/*.vbox names, and renames
        it; stopimage powers that VM off. A copied VM folder must never reach mkqnximage."""
        self.prepare()
        vbox = self.image / "local/vbox_files"
        copied = vbox / "loadwise-rover"
        copied.mkdir(parents=True)
        (copied / "loadwise-rover.vbox").write_text("<VirtualBox/>\n", encoding="ascii")  # stands for a copied VM folder
        self.assertIn("image/local/options does not", self.refused("build"))  # nothing generated it here
        shutil.rmtree(vbox)
        self.assertEqual(self.main("build"), 0, self.printed[-1])
        self.assertTrue((vbox / "loadwise-lwfc-dev/loadwise-lwfc-dev.vbox").is_file())
        built = len(self.fake.calls)
        for folder, settings, evidence in (("loadwise-rover", "loadwise-rover.vbox", True), ("loadwise-scout", "a.vbox", True),
                                           ("old-vm", "old-vm.vbox", False), ("loadwise-lwfc-dev", "loadwise-rover.vbox", True),
                                           ("loadwise-lwfc-dev", "Other.VBOX", False)):
            (vbox / folder).mkdir(exist_ok=True)
            (vbox / folder / settings).write_text("<VirtualBox/>\n", encoding="ascii")
            for command in (["build"], ["run"], ["stop"], ["info"], ["pin", "--identity", self.identity],
                            ["prepare", "--public-key", self.public_key],
                            ["push", "--identity", self.identity, "--policy-bin", self.policy_bin, "--mutable",
                             "--out", self.tmp / "r.json"]):
                message = self.refused(*command)
                self.assertIn("vbox_postbuild and stopimage would act on", message)
                self.assertEqual("holds evidence" in message, evidence, message)
            (vbox / folder / settings).unlink()
            if folder != "loadwise-lwfc-dev":
                (vbox / folder).rmdir()
        self.assertEqual(len(self.fake.calls), built)
        self.assertEqual(self.main("info"), 0)

    def test_generated_files_without_options_are_refused(self):
        self.prepare()
        (self.image / "output").mkdir()  # a copied folder, or a first build that stopped before it saved the options
        message = self.refused("build")
        self.assertIn("image/output exists but image/local/options does not", message)
        self.assertIn("remove image/output", message)
        self.assertEqual(self.fake.calls, [])
        (self.image / "output").rmdir()
        self.assertEqual(self.main("build"), 0, self.printed[-1])

    def test_linked_folders_are_refused(self):
        elsewhere = self.tmp / "elsewhere"
        (elsewhere / "local").mkdir(parents=True)
        for n, (folder, target) in enumerate((("image", elsewhere), ("identity", elsewhere), ("image/local", elsewhere / "local"))):
            session = self.tmp / "qnx-vm" / ("linked-%d" % n)
            (session / folder).parent.mkdir(parents=True, exist_ok=True)
            link_folder(session / folder, target)
            self.assertIn("is a link", self.refused("info", session=session))
            self.assertIn("is a link", self.refused("prepare", "--public-key", self.public_key, session=session))
        self.assertEqual(sorted(p.name for p in elsewhere.rglob("*")), ["local"], "nothing was written through a link")
        self.assertEqual(self.fake.calls, [])

    def test_constants(self):
        self.assertNotIn(lwfc_image.HOSTNAME, lwfc_image.PROTECTED_HOSTS)
        self.assertIn("--secpol=no", lwfc_image.BUILD_OPTIONS)
        self.assertNotRegex(lwfc_image.BUILD_OPTIONS, r"--secpol=(open|secure|develop)")
        self.assertEqual(lwfc_image.LABEL, "demonstration, not registered")


class Prepare(Case):
    def test_a_bundle_other_than_the_registered_build_is_refused(self):
        # A plan that registers other ELFs than the contract's five binds nothing here.
        registered = self.plan.read_text(encoding="utf-8")
        digests = json.loads(registered)["registered_build"]["elf_sha256"]
        for other in (dict(digests, lwfc_extra=digests["lwfc_gw"]), {k: v for k, v in digests.items() if k != "lwfc_gw"}):
            self.plan.write_text(json.dumps(dict(registered_build=dict(elf_sha256=other))), encoding="utf-8")
            self.assertIn("registers other ELFs", self.refused("prepare", "--public-key", self.public_key))
        self.plan.write_text(registered, encoding="utf-8")
        (self.bundle / "lwfc_gw").write_bytes(b"a rebuilt lwfc_gw\n")
        message = self.refused("prepare", "--public-key", self.public_key)
        self.assertIn("not the registered build", message)
        self.assertIn("lwfc_gw", message)
        (self.bundle / "lwfc_gw").unlink()
        self.assertIn("lwfc_gw is missing", self.refused("prepare", "--public-key", self.public_key))
        self.assertFalse(self.session.exists(), "nothing is written before every check passed")

    def test_the_real_plan_binds_the_five_elfs(self):
        registered = json.loads((ROOT / "results/lwfc/plan.json").read_text(encoding="utf-8"))["registered_build"]
        self.assertEqual(sorted(registered["elf_sha256"]), sorted(contract.QNX_BINARIES))
        self.assertEqual(lwfc_image.PLAN, ROOT / "results/lwfc/plan.json")
        self.assertEqual(lwfc_image.BUNDLE, ROOT / "build/gcc_ntox86_64/lwfc")

    def test_prepare_writes_the_snippets_copies_and_receipt(self):
        prepared = self.prepare()
        plan = json.loads(self.plan.read_text(encoding="utf-8"))["registered_build"]["elf_sha256"]
        loadwise, snippets = self.image / "local/loadwise", self.image / "local/snippets"
        for name in contract.QNX_BINARIES:
            self.assertEqual((loadwise / name).read_bytes(), (self.bundle / name).read_bytes())
            self.assertEqual(prepared["elf_sha256"][name], plan[name])
            self.assertEqual(prepared["installed_as"][name], "/system/bin/" + name)
        for name in ("ifs_files.custom", "system_files.custom"):
            source = (ROOT / "runtime/lwfc/image" / name).read_bytes().replace(b"\r\n", b"\n")
            self.assertEqual((snippets / name).read_bytes(), source)
            self.assertEqual(prepared["snippets"][name]["image_sha256"], hashlib.sha256(source).hexdigest())
            self.assertEqual(prepared["snippets"][name]["source"], "runtime/lwfc/image/" + name)
        self.assertFalse((snippets / "post_start.custom").exists())
        self.assertNotIn("post_start.custom", prepared["snippets"])
        ifs = (snippets / "ifs_files.custom").read_text(encoding="ascii").splitlines()
        self.assertEqual([line for line in ifs if line and not line.startswith("#")], ["bin/secpol", "bin/secpolpush"])
        system = [line for line in (snippets / "system_files.custom").read_text(encoding="ascii").splitlines()
                  if line and not line.startswith("#")]
        self.assertEqual(system, ["[uid=0 gid=0 perms=0500] bin/%s=local/loadwise/%s" % (n, n) for n in contract.QNX_BINARIES])
        self.assertEqual(prepared["label"], "demonstration, not registered")
        self.assertEqual(prepared["hostname"], "loadwise-lwfc-dev")
        self.assertIsNone(prepared["policy"])
        self.assertIsNone(prepared["autostart"])
        self.assertTrue(prepared["registered_build"]["build_receipt"]["equal_to_registered"])
        self.assertEqual(prepared["registered_build"]["plan_sha256"], hashlib.sha256(self.plan.read_bytes()).hexdigest())
        self.assertEqual(prepared["tool"]["file"], "runtime/lwfc/lwfc_image.py")
        self.assertEqual(prepared["ifs_additions"]["lines"], ["bin/secpol", "bin/secpolpush"])
        # The public key enters the image without its comment (often user@host).
        self.assertEqual((self.session / "identity/operator.pub").read_text(encoding="ascii"), "ssh-ed25519 %s\n" % OPERATOR_BLOB)

    def test_autostart_renders_the_post_start_snippet(self):
        prepared = self.prepare("--policy", self.addon, self.single, "--autostart")
        auto = prepared["autostart"]
        self.assertRegex(auto["run_id"], r"^demo-boot-[0-9]{8}t[0-9]{6}z$")
        self.assertEqual(auto["super_type"], "lwfc_super_t")
        self.assertEqual(auto["run_dir"], "/tmp/lwfc-" + auto["run_id"])
        self.assertEqual(auto["duration_s"], 3600)
        text = (self.image / "local/snippets/post_start.custom").read_text(encoding="ascii")
        self.assertNotRegex(text, r"@[A-Z_]+@")
        lines = [line.strip() for line in text.splitlines()]
        start = ("on -T lwfc_super_t /system/bin/lwfc_super --run-id %s --bin-dir /system/bin --run-dir $LWFC_DIR "
                 "--port 47210 --duration-s 3600 < /dev/null > $LWFC_DIR/super.out 2>&1 &" % auto["run_id"])
        self.assertIn(start, lines)
        self.assertIn("LWFC_DIR=/tmp/lwfc-" + auto["run_id"], lines)
        self.assertLess(lines.index("secpolpush > $LWFC_DIR/secpolpush.txt 2>&1"), lines.index(start))
        self.assertLess(lines.index("if [ $LWFC_PUSH -eq 0 ]; then"), lines.index(start), "the set starts only after a push")
        moved, made = "if [ -e $LWFC_DIR ]; then mv $LWFC_DIR $LWFC_DIR-before-$LWFC_BOOT; fi", "(umask 077; mkdir -p $LWFC_DIR)"
        self.assertLess(lines.index(moved), lines.index(made), "an earlier boot's folder is renamed, never written into")
        self.assertLess(lines.index(made), lines.index("secpolpush > $LWFC_DIR/secpolpush.txt 2>&1"))
        self.assertEqual(prepared["snippets"]["post_start.custom"]["image_sha256"], hashlib.sha256(text.encode("ascii")).hexdigest())
        self.assertEqual((self.image / "local/loadwise/policy").read_text(encoding="ascii"), ADDON_POLICY + SINGLE_POLICY)
        self.assertEqual([s["file"] for s in prepared["policy"]["sources"]], [self.addon.name, self.single.name])
        self.assertEqual(prepared["policy"]["declared_types"], ["default", "lwfc_super_t"])
        self.assertEqual(prepared["warnings"], [])
        # Prepared again without --autostart: the boot start and the policy text leave the image.
        prepared = self.prepare()
        self.assertFalse((self.image / "local/snippets/post_start.custom").exists())
        self.assertFalse((self.image / "local/loadwise/policy").exists())
        self.assertIsNone(prepared["autostart"])

    def test_autostart_arguments_are_accepted_by_lwfc_super(self):
        prepared = self.prepare("--policy", self.single, "--autostart", "--run-id", "demo-boot-a1", "--duration-s", "900")
        words = prepared["autostart"]["command"].split()
        self.assertEqual(words[:4], ["on", "-T", "lwfc_super_t", "/system/bin/lwfc_super"])
        options = words[4:]
        source = (ROOT / "runtime/lwfc/lwfc_super.cpp").read_text(encoding="utf-8")
        accepted = set(re.findall(r'k == "(-{1,2}[A-Za-z-]+)" && v', source))
        self.assertEqual(accepted, set(contract.SUPER_VALUE_OPTIONS))
        for k in range(0, len(options), 2):
            self.assertIn(options[k], accepted)
        values = dict(zip(options[::2], options[1::2]))
        self.assertEqual(values, {"--run-id": "demo-boot-a1", "--bin-dir": "/system/bin", "--run-dir": "/tmp/lwfc-demo-boot-a1",
                                  "--port": str(contract.UDP_PORT), "--duration-s": "900"})
        self.assertRegex(values["--run-id"], r"^[a-z0-9][a-z0-9-]{0,47}$")  # guest.py's run id rule (lwfc_super's is wider)

    def test_autostart_refusals(self):
        self.assertIn("--policy", self.refused("prepare", "--public-key", self.public_key, "--autostart"))
        self.assertIn("declares no type lwfc_super_t", self.refused("prepare", "--public-key", self.public_key, "--policy",
                                                                    self.addon, "--autostart"))
        self.assertIn("only go with --autostart", self.refused("prepare", "--public-key", self.public_key, "--run-id", "demo-x"))
        for bad in (["--run-id", "boot-1"], ["--run-id", "demo-UPPER"], ["--run-id", "demo-" + "a" * 44],
                    ["--duration-s", "10"], ["--duration-s", "86400"], ["--super-type", "default"], ["--super-type", "x;y"]):
            self.refused("prepare", "--public-key", self.public_key, "--policy", self.single, "--autostart", *bad)
        self.assertFalse(self.session.exists())
        typed = self.tmp / "keys/typed.secpol"
        typed.write_text("type lwfc_t;\n", encoding="ascii")
        self.assertEqual(self.prepare("--policy", typed, "--autostart", "--super-type", "lwfc_t")["autostart"]["super_type"], "lwfc_t")

    def test_unused_derive_rules_are_flagged(self):
        per_role = self.tmp / "keys/per-role.secpol"
        per_role.write_text("type lwfc_super_t;\ntype lwfc_traffic_t;\nderive_type lwfc_super_t traffic lwfc_traffic_t;\n",
                            encoding="ascii")
        prepared = self.prepare("--policy", per_role, "--autostart")
        self.assertEqual(len(prepared["warnings"]), 1)
        self.assertIn("inherit lwfc_super_t", prepared["warnings"][0])
        self.assertIn("WARNING", self.printed[-1])

    def test_public_key_is_one_openssh_key(self):
        bad = self.tmp / "keys/bad.pub"
        bad.write_text("-----BEGIN OPENSSH PRIVATE KEY-----\n", encoding="ascii")
        self.assertIn("public key", self.refused("prepare", "--public-key", bad))
        self.assertIn("--public-key", self.refused("prepare"))

    def test_snippets_survive_the_image_preprocessor(self):
        """mkqnximage runs every snippet through the C preprocessor (inputs/../preprocess): a line that starts with a
        directive is interpreted and a macro name is replaced. The snippets use neither; checked on the host with the
        SDP's ntox86_64-cpp for runtime/lwfc/image/README.md, here as text rules."""
        directive = re.compile(r"#\s*(ifdef|ifndef|define|else|elif|include|if|endif|undef)\b")
        macro = re.compile(r"__[A-Za-z0-9_]+__|\bOPT_[A-Z]|\b(START|STARTU|DROPROOT|SUBST|SLMTYPE|SLMUSER)_[A-Z]+\b")
        for name in ("ifs_files.custom", "system_files.custom", "post_start.custom"):
            text = (ROOT / "runtime/lwfc/image" / name).read_text(encoding="ascii")
            self.assertNotIn("\r", text)
            for line in text.splitlines():
                self.assertFalse(directive.match(line), name + ": " + line)
                self.assertNotRegex(line, macro, name)
                self.assertNotIn("*", line, name)
            self.assertFalse(guest_mod.has_address(text), name)


class Mkqnximage(Case):
    def test_build_run_stop_and_getip_command_lines(self):
        home = self.tmp / "home"
        for tool in lwfc_image.SDP_TARGET_TOOLS:
            (home / "qnx800" / tool).parent.mkdir(parents=True, exist_ok=True)
            (home / "qnx800" / tool).write_bytes(b"tool\n")
        with mock.patch.dict(os.environ, {"USERPROFILE": str(home)}):
            self.prepare("--policy", self.single)
            self.assertEqual(self.main("build", sdp=False), 0, self.printed[-1])
            self.assertEqual(self.main("build", "--policy-in-image", sdp=False), 0, self.printed[-1])
            self.assertEqual(self.main("run", sdp=False), 0)
            self.assertEqual(self.main("pin", "--identity", self.identity, sdp=False), 0)
            self.assertEqual(self.main("stop", sdp=False), 0)
        self.assertEqual(self.fake.commands(), [
            DEFAULT_CALL + BUILD + " --policy=none --noprompt --build",
            DEFAULT_CALL + BUILD + " --policy=local/loadwise/policy --noprompt --build",
            DEFAULT_CALL + "--run=-h", DEFAULT_CALL + "--getip", DEFAULT_CALL + "--stop"])
        for argv, kw in self.fake.calls:
            self.assertTrue(kw["shell"])
            self.assertEqual(Path(kw["cwd"]), self.image)
        self.assertIn(DEFAULT_CALL + BUILD + " --policy=none --noprompt --build", self.printed[1], "printed before it runs")
        sdp_call = 'call "%s" >nul && mkqnximage --stop' % (self.sdp / "qnxsdp-env.bat")
        self.assertEqual(self.main("stop"), 0)
        self.assertEqual(self.fake.commands()[-1], sdp_call)

    def test_never_secpol_open_or_secure(self):
        self.pinned("--policy", self.single, "--autostart", policy_in_image=True)
        for command in self.fake.commands():
            self.assertNotRegex(command, r"--secpol=(open|secure|develop)")
        self.assertIn("--secpol=no", self.fake.commands()[0])
        with contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit):
                lwfc_image.parser().parse_args(["--session", str(self.session), "build", "--secpol", "open"])

    def test_build_checks_what_mkqnximage_generated(self):
        self.built("--policy", self.single, "--autostart", policy_in_image=True)
        receipt = json.loads((self.image / "local/loadwise/build.json").read_text(encoding="utf-8"))
        self.assertEqual(receipt["exit"], 0)
        self.assertTrue(receipt["checks"] and all(receipt["checks"].values()), receipt["checks"])
        self.assertEqual(receipt["compiled_policy_sha256"], hashlib.sha256((self.image / "output/build/secpol.bin").read_bytes()).hexdigest())
        self.assertIn("OPT_SECPOL='no'", receipt["image_options"])
        self.assertEqual(receipt["label"], "demonstration, not registered")
        self.fake.faults = dict(omit_ifs_tools=True)
        self.assertEqual(self.main("build", "--policy-in-image"), 1)
        receipt = json.loads((self.image / "local/loadwise/build.json").read_text(encoding="utf-8"))
        self.assertFalse(receipt["checks"]["ifs.build adds bin/secpol and bin/secpolpush"])
        self.assertIn("FAIL", self.printed[-1])
        self.assertIn("build again", self.refused("run"))

    def test_every_post_build_check_fails_the_build(self):
        """Each check of the generated files fails the build, alone, when the fake mkqnximage generates its fault."""
        ifs, system = "ifs.build adds bin/secpol and bin/secpolpush", "system.build installs the five registered ELFs"
        options = "local/options: vbox, the host name, --secpol=no and the policy"
        auto_post, plain_post = ("post_startup.sh pushes the policy, then starts lwfc_super under its type",
                                 "post_startup.sh starts no LWFC process")
        compiled, none = "ifs.build carries the compiled policy as secpol.bin", "no compiled policy in the IFS"
        auto = ("--policy", self.single, "--autostart", "--run-id", "demo-check")
        start = ("on -T lwfc_super_t /system/bin/lwfc_super --run-id demo-check --bin-dir /system/bin --run-dir $LWFC_DIR "
                 "--port 47210 --duration-s 3600 < /dev/null > $LWFC_DIR/super.out 2>&1 &")
        cases = [(ifs, dict(omit_ifs_tools=True), (), False),
                 (system, dict(drop_system_line="lwfc_gw"), (), False),
                 (options, dict(options=dict(SECPOL="open")), (), False),
                 (options, dict(options=dict(POLICY="local/loadwise/policy")), (), False),
                 (options, dict(options=dict(POLICY="none")), auto, True),
                 (options, dict(options=dict(TYPE="qemu")), (), False),
                 (options, dict(options=dict(HOSTNAME="loadwise-other")), (), False),
                 (plain_post, dict(post_lines=["/system/bin/lwfc_super --run-id x &"]), (), False),
                 (plain_post, dict(omit_post=True), (), False),
                 (auto_post, dict(post_lines=["secpolpush > $LWFC_DIR/secpolpush.txt 2>&1"]), auto, True),
                 (auto_post, dict(post_lines=[start]), auto, True),
                 (compiled, dict(secpol_bin="omit"), auto, True),
                 (compiled, dict(secpol_bin="no file"), auto, True),
                 (none, dict(secpol_bin="extra"), (), False)]
        for n, (check, faults, prepare_extra, in_image) in enumerate(cases):
            session = self.tmp / "qnx-vm" / ("fault-%02d" % n)
            self.assertEqual(self.main("prepare", "--public-key", self.public_key, *prepare_extra, session=session), 0)
            self.fake.faults = faults
            code = self.main("build", *(["--policy-in-image"] if in_image else []), session=session)
            self.fake.faults = {}
            receipt = json.loads((session / "image/local/loadwise/build.json").read_text(encoding="utf-8"))
            self.assertEqual((code, [name for name, ok in receipt["checks"].items() if not ok]), (1, [check]), faults)
            self.assertIn("FAIL " + check, self.printed[-1])
            with self.assertRaises(SystemExit):
                self.main("run", session=session)
        self.assertFalse([c for c in self.fake.commands() if not c.endswith(" --build")])

    def test_build_output_is_redacted(self):
        self.prepare()
        self.fake.build_output = "Generating output/build/ifs.build\nbridge %s, maintainer operator@example.com\n" % ADDRESS
        self.assertEqual(self.main("build"), 0, self.printed[-1])
        log = (self.image / "local/loadwise/build.log").read_text(encoding="utf-8")
        self.assertIn("bridge <ipv4>, maintainer <email>", log)
        self.assertIn("bridge <ipv4>, maintainer <email>", self.printed[-1])
        self.assertNotIn(ADDRESS, log + self.printed[-1])

    def test_build_refusals(self):
        self.assertIn("prepare first", self.refused("build"))
        self.prepare("--policy", self.single, "--autostart")
        self.assertIn("--policy-in-image", self.refused("build"))
        self.prepare()
        self.assertIn("needs a policy text", self.refused("build", "--policy-in-image"))
        (self.image / "local/loadwise/lwfc_traffic").write_bytes(b"changed\n")
        self.assertIn("lwfc_traffic", self.refused("build"))
        self.prepare()
        (self.image / "local/snippets/ifs_files.custom").write_text("# emptied\n", encoding="ascii")
        self.assertIn("ifs_files.custom", self.refused("build"))
        self.prepare()
        (self.sdp / lwfc_image.SDP_TARGET_TOOLS[1]).unlink()
        self.assertIn("secpolpush", self.refused("build"))
        self.assertEqual(self.fake.calls, [])

    def test_run_and_stop_are_logged(self):
        self.built()
        self.assertEqual(self.main("run"), 0)
        self.assertEqual(self.main("stop"), 0)
        lines = (self.image / "local/loadwise/runs.ndjson").read_text(encoding="utf-8").splitlines()
        self.assertEqual([(e["action"], e["command"], e["exit"], e["label"]) for e in map(json.loads, lines)],
                         [("run", "mkqnximage --run=-h", 0, "demonstration, not registered"),
                          ("stop", "mkqnximage --stop", 0, "demonstration, not registered")])

    def test_run_needs_the_current_build(self):
        self.prepare()
        self.assertIn("run build first", self.refused("run"))
        self.assertEqual(self.main("build"), 0)
        self.prepare("--policy", self.single)
        self.assertIn("prepare ran after the last build", self.refused("run"))
        self.assertEqual(self.main("build"), 0)
        options = (self.image / "local/options").read_text(encoding="utf-8").replace("OPT_SECPOL='no'", "OPT_SECPOL='open'")
        (self.image / "local/options").write_text(options, encoding="utf-8")
        for command in (["run"], ["pin", "--identity", self.identity],
                        ["push", "--identity", self.identity, "--policy-bin", self.policy_bin, "--mutable", "--out", self.tmp / "r.json"]):
            self.assertIn("generated with --secpol=open", self.refused(*command))
        self.assertTrue(all(command.endswith(" --build") for command in self.fake.commands()))

    def test_a_build_that_dies_leaves_no_receipt_in_force(self):
        """mkqnximage rewrites local/options and output/ before it builds: the previous receipt must not outlive it."""
        self.prepare("--policy", self.single)
        self.assertEqual(self.main("build"), 0, self.printed[-1])
        self.assertEqual(self.main("pin", "--identity", self.identity), 0)
        real = self.fake.build

        def timing_out(arguments, image):
            real(arguments, image)
            raise subprocess.TimeoutExpired("mkqnximage", 1800, output=b"Building disk\nfrom 192.0.2.10\n")

        self.fake.build = timing_out
        self.assertEqual(self.main("build", "--policy-in-image"), 1)
        receipt = json.loads((self.image / "local/loadwise/build.json").read_text(encoding="utf-8"))
        self.assertEqual((receipt["status"], receipt["exit"], receipt["checks"]), ("timed out after 1800 s", None, {}))
        self.assertIn("OPT_POLICY='local/loadwise/policy'", receipt["image_options"])
        log = (self.image / "local/loadwise/build.log").read_text(encoding="utf-8")
        self.assertIn("from <ipv4>", log)
        self.assertIn("no exit within 1800 s", log)
        for command in (["run"], ["pin", "--identity", self.identity],
                        ["push", "--identity", self.identity, "--policy-bin", self.policy_bin, "--mutable", "--out", self.tmp / "r.json"]):
            self.assertIn("did not finish", self.refused(*command))

        def interrupted(arguments, image):
            real(arguments, image)
            raise KeyboardInterrupt  # Ctrl-C, or a closed window, while mkqnximage runs

        self.fake.build = interrupted
        with self.assertRaises(KeyboardInterrupt):
            self.main("build")
        receipt = json.loads((self.image / "local/loadwise/build.json").read_text(encoding="utf-8"))
        self.assertEqual((receipt["status"], receipt["exit"], receipt["finished_utc"]), ("started", None, None))
        self.assertFalse((self.image / "local/loadwise/build.log").exists(), "the timed-out build's log went with its receipt")
        self.assertIn("did not finish", self.refused("run"))
        self.assertEqual(self.main("info"), 0)
        self.assertIn("started, mkqnximage --type=vbox", self.printed[-1])
        self.assertIn("== build log, last 20 lines\n(none)\n", self.printed[-1])
        self.fake.build = real
        self.assertEqual(self.main("build"), 0, self.printed[-1])
        self.assertEqual(self.main("run"), 0)
        self.assertEqual(self.fake.guest_commands(), [])

    def test_options_changed_after_the_build_are_refused(self):
        self.prepare("--policy", self.single)
        self.assertEqual(self.main("build"), 0, self.printed[-1])
        options = self.image / "local/options"
        text = options.read_text(encoding="utf-8")
        options.write_text(text.replace("OPT_POLICY='none'", "OPT_POLICY='local/loadwise/policy'"), encoding="utf-8")
        for command in (["run"], ["pin", "--identity", self.identity]):
            self.assertIn("local/options (OPT_POLICY) is not what the last build receipt records", self.refused(*command))
        options.write_text(text, encoding="utf-8")
        self.assertEqual(self.main("run"), 0)

    def test_dry_run_runs_and_writes_nothing(self):
        self.pinned()
        before, calls = self.files(self.tmp), len(self.fake.calls)
        out = self.tmp / "records/push.json"
        for command in (["build"], ["build", "--policy-in-image"], ["run"], ["stop"], ["pin", "--identity", self.identity],
                        ["push", "--identity", self.identity, "--policy-bin", self.policy_bin, "--mutable", "--out", out]):
            if command == ["build", "--policy-in-image"]:
                continue  # refused: no policy text in this preparation
            self.assertEqual(self.main(*command, "--dry-run"), 0, self.printed[-1])
            self.assertIn("dry run", self.printed[-1])
        self.assertEqual(len(self.fake.calls), calls)
        self.assertEqual(self.files(self.tmp), before)
        self.assertIn("mkqnximage --run=-h", self.printed[-4])
        push = self.printed[-1]
        for command in ("uname -s && uname -r && uname -m && uname -n", "ln -sPf /tmp/p1-single-mutable.bin /proc/boot/secpol.bin",
                        "secpolpush", "secpol -Q", "StrictHostKeyChecking=yes", "must then report policy id 0x4fd7c41a"):
            self.assertIn(command, push)
        self.assertNotIn(ADDRESS, push)
        self.assertIn("root@<ipv4>", push)


class PinAndOwnerConfiguration(Case):
    def test_owner_configuration_loads_with_guest_py(self):
        self.pinned()
        # run_shift.py files a run without --pilot as a registered guest run; pin says so when it writes the file.
        self.assertIn("use operator-local.json with run_shift.py only together with --pilot", self.printed[-1])
        self.assertIn("results/lwfc as a registered guest run", self.printed[-1])
        owner_path = self.session / "operator-local.json"
        owner = json.loads(owner_path.read_text(encoding="utf-8"))
        self.assertEqual(sorted(owner), sorted(["guest", "user", "ssh_port", "identity_file", "known_hosts", "hostname", "label"]))
        self.assertEqual((owner["hostname"], owner["label"]), ("loadwise-lwfc-dev", "demonstration, not registered"))
        self.assertFalse((self.session / "operator-local.json.new").exists())
        guest = guest_mod.Guest(owner_path)  # the loader of guest.py, which push uses (and run_shift.py, with --pilot only)
        self.assertEqual(guest.address, ADDRESS)
        self.assertEqual(guest.destination, "root@" + ADDRESS)
        self.assertEqual(guest.port, 22)
        self.assertEqual(guest.options[guest.options.index("-i") + 1], str(self.identity.resolve()))
        known = (self.session / "identity/known_hosts").resolve()
        self.assertIn('UserKnownHostsFile="%s"' % known.as_posix(), guest.options)
        self.assertEqual(Path(owner["identity_file"]), self.identity.resolve())
        pin = json.loads((self.session / "identity/pin.json").read_text(encoding="utf-8"))
        self.assertEqual(pin["label"], "demonstration, not registered")

    def test_known_hosts_pins_the_image_key_without_the_address(self):
        self.pinned()
        text = (self.session / "identity/known_hosts").read_text(encoding="ascii")
        self.assertNotIn(ADDRESS, text)
        self.assertFalse(guest_mod.has_address(text))
        lines = text.splitlines()
        self.assertEqual(len(lines), 1)
        name, algorithm, blob = lines[0].split()
        self.assertEqual((algorithm, blob), ("ssh-ed25519", HOST_KEY_BLOB))
        magic, salt, digest = name.split("|")[1:]
        self.assertEqual(magic, "1")
        expected = hmac.new(base64.b64decode(salt), ADDRESS.encode("ascii"), hashlib.sha1).digest()
        self.assertEqual(base64.b64decode(digest), expected, "OpenSSH's hashed host name for the address")

    def test_pin_refusals(self):
        self.prepare()
        self.assertIn("run build first", self.refused("pin", "--identity", self.identity))
        self.assertEqual(self.main("build"), 0, self.printed[-1])
        public = self.tmp / "keys/operator.pub"
        self.assertIn("not the .pub file", self.refused("pin", "--identity", public))
        self.assertIn("names no file", self.refused("pin", "--identity", self.tmp / "keys/absent"))
        self.assertIn("inside the repository", self.refused("pin", "--identity", ROOT / "README.md"))
        for answer in ((1, "Failed to find address\n"), (0, "169.254.3.4\n"), (0, "8.8.8.8\n"), (0, "no address\n")):
            self.fake.getip = answer
            self.assertIn("no private IPv4 address", self.refused("pin", "--identity", self.identity))
        # Only the image's one ed25519 host key is pinned; without it nothing is asked of mkqnximage.
        asked = len(self.fake.calls)
        host_key = self.image / "local/misc_files/ssh_host_ed25519_key.pub"
        for text in ("ssh-rsa %s\n" % HOST_KEY_BLOB, "ssh-ed25519\n", "ssh-ed25519 not*base64\n"):
            host_key.write_text(text, encoding="ascii")
            self.assertIn("is not one ed25519 public key", self.refused("pin", "--identity", self.identity))
        host_key.unlink()
        self.assertIn("has no local/misc_files/ssh_host_ed25519_key.pub", self.refused("pin", "--identity", self.identity))
        self.assertEqual(len(self.fake.calls), asked)
        self.assertFalse((self.session / "operator-local.json").exists())
        self.assertFalse((self.session / "identity/known_hosts").exists())

    def test_push_uses_only_the_owner_configuration_pin_wrote(self):
        """A configuration copied from another guest's folder, or edited since pin, never reaches ssh."""
        self.pinned()
        owner_path = self.session / "operator-local.json"
        good = json.loads(owner_path.read_text(encoding="utf-8"))
        elsewhere = self.tmp / "elsewhere"
        elsewhere.mkdir()
        shutil.copy(self.session / "identity/known_hosts", elsewhere / "known_hosts")  # stands for another guest's pin
        for owner, wanted in ((dict(good, known_hosts=str(elsewhere / "known_hosts")), "its known_hosts is not this session's"),
                              (dict(good, guest="192.0.2.77"), "does not pin the image's host key for its address"),
                              (dict(good, user="qnxuser"), "root on port 22"),
                              (dict(good, ssh_port=2222), "root on port 22"),
                              ({k: v for k, v in good.items() if k not in ("hostname", "label")}, "the label"),
                              (dict(good, hostname="loadwise-rover"), "the host name loadwise-lwfc-dev")):
            owner_path.write_text(json.dumps(owner), encoding="utf-8")
            message = self.refused("push", "--identity", self.identity, "--policy-bin", self.policy_bin, "--mutable",
                                   "--out", self.tmp / "r.json")
            self.assertIn("not the owner configuration that pin wrote", message)
            self.assertIn(wanted, message)
            self.assertNotIn("192.0.2", message)
        owner_path.write_text(json.dumps(good), encoding="utf-8")
        (self.session / "identity/pin.json").unlink()
        self.assertIn("pin.json is missing", self.refused("push", "--identity", self.identity, "--policy-bin", self.policy_bin,
                                                          "--mutable", "--out", self.tmp / "r.json"))
        self.assertEqual(self.main("pin", "--identity", self.identity), 0)
        # The image's host key changed after pin (a rebuild with a new key): the pinned entry no longer holds.
        (self.image / "local/misc_files/ssh_host_ed25519_key.pub").write_text("ssh-ed25519 %s\n" % OPERATOR_BLOB, encoding="ascii")
        self.assertIn("does not pin the image's host key", self.refused("push", "--identity", self.identity, "--policy-bin",
                                                                        self.policy_bin, "--mutable", "--out", self.tmp / "r.json"))
        self.assertEqual(self.fake.guest_commands(), [])
        self.assertFalse((self.tmp / "r.json").exists())

    def test_pin_keeps_no_owner_configuration_that_does_not_load(self):
        self.built()
        with mock.patch.object(lwfc_image.guest_mod, "Guest", side_effect=ValueError("stand-in loader failure")):
            self.assertIn("does not load", self.refused("pin", "--identity", self.identity))
        self.assertFalse((self.session / "operator-local.json").exists())
        self.assertFalse((self.session / "operator-local.json.new").exists())
        self.assertFalse((self.session / "identity/pin.json").exists())

    def test_pinned_entry(self):
        entry = "%s ssh-ed25519 %s\n" % (lwfc_image.hashed_host(ADDRESS), HOST_KEY_BLOB)
        known = self.tmp / "known_hosts"
        known.write_text(entry, encoding="ascii")
        self.assertTrue(lwfc_image.pinned(known, ADDRESS, HOST_KEY_BLOB))
        self.assertFalse(lwfc_image.pinned(known, "192.0.2.11", HOST_KEY_BLOB))
        self.assertFalse(lwfc_image.pinned(known, ADDRESS, OPERATOR_BLOB))
        self.assertFalse(lwfc_image.pinned(known, None, HOST_KEY_BLOB))
        self.assertFalse(lwfc_image.pinned(self.tmp / "absent", ADDRESS, HOST_KEY_BLOB))
        for text in (entry + entry, "%s ssh-ed25519 %s\n" % (ADDRESS, HOST_KEY_BLOB), entry.replace("ssh-ed25519", "ssh-rsa")):
            known.write_text(text, encoding="ascii")
            self.assertFalse(lwfc_image.pinned(known, ADDRESS, HOST_KEY_BLOB), text)

    def test_guest_address_choice(self):
        self.assertEqual(lwfc_image.guest_address("ping 127.0.0.1\n%s\n" % ADDRESS), ADDRESS)
        self.assertEqual(lwfc_image.guest_address("10.0.2.15\n192.168.56.101\n"), "192.168.56.101", "the last one printed")
        self.assertIsNone(lwfc_image.guest_address("QNX 8.0.0.20241204 build 8.0.6"))
        self.assertIsNone(lwfc_image.guest_address("0.0.0.0"))


class Push(Case):
    def push(self, *extra, out=None, declare="--mutable", policy_bin=None):
        out = out or self.tmp / "records" / "push.json"
        code = self.main("push", "--identity", self.identity, "--policy-bin", policy_bin or self.policy_bin, "--out", out,
                         *([declare] if declare else []), *extra)
        return code, (json.loads(out.read_text(encoding="utf-8")) if out.is_file() else None)

    def step(self, record, name):
        return next(s for s in record["steps"] if s["step"] == name)

    def test_push_records_every_command(self):
        self.pinned()
        code, record = self.push()
        self.assertEqual(code, 0, self.printed[-1])
        self.assertEqual([s["step"] for s in record["steps"]],
                         ["identity", "copy", "read back", "policy before", "link", "push", "policy after"])
        commands = {s["step"]: s["command"] for s in record["steps"]}
        self.assertEqual(commands["link"], "ln -sPf /tmp/p1-single-mutable.bin /proc/boot/secpol.bin")
        self.assertEqual(commands["push"], "secpolpush")
        self.assertEqual(commands["policy after"], "secpol -Q")
        self.assertEqual(self.fake.guest_commands(), ["uname -s && uname -r && uname -m && uname -n", "secpol -Q",
                                                      "ln -sPf /tmp/p1-single-mutable.bin /proc/boot/secpol.bin",
                                                      "secpolpush", "secpol -Q"])
        self.assertEqual(self.fake.guest_files["/tmp/p1-single-mutable.bin"], self.policy_bin.read_bytes())
        self.assertEqual(record["policy"]["roundtrip_sha256"], record["policy"]["sha256"])
        self.assertEqual((record["policy"]["policy_id"], record["policy"]["immutable"]), ("0x4fd7c41a", False))
        pushed = self.step(record, "push")
        self.assertEqual(pushed["output"], "secpolpush: done for root@<ipv4> (<email>)")
        before, after = self.step(record, "policy before"), self.step(record, "policy after")
        self.assertEqual((before["exit"], before["policy_id"], before["immutable"]), (1, None, None))
        self.assertEqual((after["output"], after["policy_id"], after["immutable"]), ("policy id:4fd7c41a", "0x4fd7c41a", False))
        self.assertEqual(record["result"], dict(outcome="pushed", policy_id="0x4fd7c41a", expected_policy_id="0x4fd7c41a",
                                                matches_file=True, immutable=False, matches_declaration=True,
                                                in_force_before=None))
        self.assertEqual(record["label"], "demonstration, not registered")
        for step in record["steps"]:
            self.assertLessEqual(step["sent_ns"], step["done_ns"])
        self.assertIn("host monotonic", record["clock"])
        text = (self.tmp / "records/push.json").read_text(encoding="utf-8")
        self.assertFalse(guest_mod.has_address(text))
        self.assertNotIn(str(self.tmp), text, "no workstation path in the record")

    def test_push_stops_at_the_first_failed_step(self):
        self.pinned()
        self.fake.link_exit = 1
        code, record = self.push()
        self.assertEqual(code, 1)
        self.assertNotIn("secpolpush", self.fake.guest_commands())
        self.assertTrue(record["result"]["outcome"].startswith("stopped at link"))
        self.assertEqual(record["steps"][-1]["output"], "ln: Operation not permitted")

    def test_push_stops_on_another_guest_or_a_changed_copy(self):
        self.pinned()
        uname = "uname -s && uname -r && uname -m && uname -n"
        for n, (answer, failure) in enumerate((
                ("QNX\n8.0.0\nx86pc\nloadwise-rover\n", "the guest is loadwise-rover, not loadwise-lwfc-dev"),
                ("QNX\n7.1.0\nx86pc\nloadwise-lwfc-dev\n", "the guest does not identify as QNX 8.0"),
                ("QNX\n8.01\nx86pc\nloadwise-lwfc-dev\n", "the guest does not identify as QNX 8.0"),
                ("Linux\n8.0.0\nx86_64\nloadwise-lwfc-dev\n", "the guest does not identify as QNX 8.0"),
                ("QNX\n8.0.0\nx86pc\n", "the guest does not identify as QNX 8.0"))):
            self.fake.ssh_answers[uname] = [(0, answer)]
            code, record = self.push(out=self.tmp / ("records/identity-%d.json" % n))
            self.assertEqual((code, record["result"]["outcome"]), (1, "stopped at identity: " + failure))
        self.assertEqual(self.fake.guest_files, {}, "nothing was copied to those guests")
        self.assertEqual(set(self.fake.guest_commands()), {uname})
        self.fake.ssh_answers[uname] = [(0, "QNX\n8.0.0\nx86pc\nloadwise-lwfc-dev\n")]
        self.fake.corrupt_readback = True
        code, record = self.push(out=self.tmp / "records/b.json")
        self.assertEqual(code, 1)
        self.assertTrue(record["result"]["outcome"].startswith("stopped at read back"))
        self.assertNotIn("secpolpush", self.fake.guest_commands())

    def test_push_timeout(self):
        self.pinned()
        self.fake.timeout_on = "secpolpush"
        code, record = self.push()
        self.assertEqual(code, 1)
        self.assertEqual(record["steps"][-1]["error"], "no answer within the timeout")
        self.assertTrue(record["result"]["outcome"].startswith("stopped at push"))

    def test_a_failed_ssh_login_after_the_push_is_reported_as_such(self):
        """As on the development guest: secpolpush exits 0, then the next SSH login fails (ssh exit 255). The record
        says that the policy in force could not be read over SSH, not that secpol -Q answered in another format."""
        self.pinned()
        self.fake.ssh_answers["secpol -Q"] = [(1, "Failed to query policy id:stand-in error\n"), (255, "")]
        code, record = self.push()
        self.assertEqual(code, 1)
        self.assertEqual(self.fake.policy, MUTABLE_ID, "secpolpush ran on the fake guest")
        after = self.step(record, "policy after")
        self.assertEqual((after["exit"], after["error"], after["policy_id"], after["immutable"]),
                         (255, "SSH login failed (exit 255)", None, None))
        outcome = ("pushed; the next SSH login failed (ssh exit 255), so the policy now in force could not be read "
                   "over SSH")
        self.assertEqual(lwfc_image.AFTER_LOGIN_FAILED, outcome)
        self.assertEqual(record["result"], dict(outcome=outcome, policy_id=None, expected_policy_id="0x4fd7c41a",
                                                matches_file=None, immutable=None, matches_declaration=None,
                                                in_force_before=None))
        printed = self.printed[-1]
        self.assertIn("policy after  exit 255: SSH login failed (exit 255)", printed)
        self.assertIn("result: " + outcome, printed)
        self.assertIn("no SSH login succeeded after it: read secpol -Q on the guest's console", printed)
        self.assertIn("so `stop` and then `run` boot it again without a policy", printed)
        self.assertNotIn("may already be in force", printed)
        self.assertNotIn("format", printed)

    def test_a_failed_ssh_login_stops_the_push_at_that_step(self):
        """An ssh or scp exit 255 before secpolpush stops the push there, also at the step that otherwise only reports
        (secpol -Q before the push); other failures keep their own wording."""
        self.pinned()
        uname = "uname -s && uname -r && uname -m && uname -n"
        link = "ln -sPf /tmp/p1-single-mutable.bin /proc/boot/secpol.bin"
        steps = ["identity", "copy", "read back", "policy before", "link", "push", "policy after"]
        sent_before = {"identity": [uname], "copy": [uname], "read back": [uname], "policy before": [uname, "secpol -Q"],
                       "link": [uname, "secpol -Q", link], "push": [uname, "secpol -Q", link, "secpolpush"]}
        for n, (step, ssh, scp) in enumerate((("identity", {uname: [(255, "")]}, {}),
                                              ("copy", {}, {"put": 255}),
                                              ("read back", {}, {"get": 255}),
                                              ("policy before", {"secpol -Q": [(255, "")]}, {}),
                                              ("link", {link: [(255, "")]}, {}),
                                              ("push", {"secpolpush": [(255, "")]}, {}))):
            self.fake.ssh_answers = {uname: [(0, "QNX\n8.0.0\nx86pc\nloadwise-lwfc-dev\n")], **ssh}
            self.fake.scp_exit, self.fake.policy, self.fake.linked, self.fake.guest_files = scp, None, None, {}
            sent = len(self.fake.calls)
            code, record = self.push(out=self.tmp / ("records/login-%d.json" % n))
            self.assertEqual((code, record["result"]["outcome"]), (1, "stopped at %s: SSH login failed (exit 255)" % step))
            self.assertEqual([s["step"] for s in record["steps"]], steps[:steps.index(step) + 1])
            self.assertEqual((record["steps"][-1]["exit"], record["steps"][-1]["error"]), (255, "SSH login failed (exit 255)"))
            self.assertIsNone(self.fake.policy, "nothing was pushed")
            self.assertEqual([argv[-1] for argv, kw in self.fake.calls[sent:] if argv[0] == "ssh"], sent_before[step],
                             "nothing after the failed step reached the guest")
            self.assertIn("result: stopped at %s: SSH login failed (exit 255)" % step, self.printed[-1])
            # Only at secpolpush can the policy already be in force: the console hint is printed there alone.
            hint = "so the policy may already be in force: read secpol -Q on the guest's console"
            (self.assertIn if step == "push" else self.assertNotIn)(hint, self.printed[-1])
        # scp's other exit statuses keep the generic description.
        self.fake.ssh_answers, self.fake.scp_exit = {uname: [(0, "QNX\n8.0.0\nx86pc\nloadwise-lwfc-dev\n")]}, {"put": 1}
        code, record = self.push(out=self.tmp / "records/copy-1.json")
        self.assertEqual((code, record["result"]["outcome"]),
                         (1, "stopped at copy: CalledProcessError while accessing the configured QNX guest"))

    def test_a_failed_read_back_or_identity_keeps_its_own_failure(self):
        """The checks of a step's output (the identity words, the read-back copy) run only when the step exited 0: an
        scp exit 1 at read back and an identity exit 1 stop the push with their own failure, not with a check's."""
        self.pinned()
        self.fake.scp_exit = {"get": 1}
        code, record = self.push(out=self.tmp / "records/get-1.json")
        self.assertEqual((code, record["result"]["outcome"]),
                         (1, "stopped at read back: CalledProcessError while accessing the configured QNX guest"))
        self.assertNotIn("equal", self.step(record, "read back"), "no copy came back to compare")
        self.assertIsNone(self.fake.policy, "nothing was pushed")
        uname = "uname -s && uname -r && uname -m && uname -n"
        self.fake.scp_exit, self.fake.ssh_answers = {}, {uname: [(1, "")]}
        code, record = self.push(out=self.tmp / "records/identity-1.json")
        self.assertEqual((code, record["result"]["outcome"]), (1, "stopped at identity: exit 1"))
        self.assertEqual([s["step"] for s in record["steps"]], ["identity"])

    def test_other_failures_after_the_push_are_not_a_format_complaint(self):
        self.pinned()
        failed = "Failed to query policy id:stand-in error\n"
        self.fake.ssh_answers["secpol -Q"] = [(1, failed), (1, failed)]
        code, record = self.push(out=self.tmp / "records/exit-1.json")
        self.assertEqual((code, record["result"]["outcome"]),
                         (1, "pushed; secpol -Q after the push failed (exit 1), so it reported no policy id"))
        self.assertNotIn("error", self.step(record, "policy after"))
        del self.fake.ssh_answers["secpol -Q"]
        self.fake.timeout_on = "secpol -Q"
        code, record = self.push(out=self.tmp / "records/timeout.json")
        self.assertEqual(record["result"]["outcome"],
                         "pushed; secpol -Q after the push failed (no answer within the timeout), so it reported no policy id")
        self.assertEqual(code, 1)
        self.assertEqual([s["step"] for s in record["steps"]][-3:], ["link", "push", "policy after"],
                         "secpol -Q before the push only reports; its timeout does not stop the push")

    def test_push_outcome_of_recorded_steps(self):
        """push_outcome reads only the last step; a genuine format mismatch is still called one."""
        def steps(**after):
            return [dict(step="policy before", exit=0, policy_id="0x00000000"), dict(step="policy after", **after)]
        want = "0x4fd7c41a"
        for after, outcome in ((dict(exit=0, policy_id=want), "pushed"),
                               (dict(exit=0, policy_id=None, output="policy id: 4fd7c41a"),
                                "pushed; secpol -Q reported no policy id in the SDP 8.0 format"),
                               (dict(exit=0, policy_id="0x00000007"),
                                "pushed; secpol -Q reports policy id 0x00000007, not the file's 0x4fd7c41a"),
                               (dict(exit=255, policy_id=None, output=""), lwfc_image.AFTER_LOGIN_FAILED),
                               (dict(exit=2, policy_id=None), "pushed; secpol -Q after the push failed (exit 2), so it "
                                                              "reported no policy id")):
            self.assertEqual(lwfc_image.push_outcome(steps(**after), want), outcome)

    def test_push_confirms_the_policy_id_that_secpol_reports(self):
        self.pinned()
        # Another id after the push, or an answer in another format, is recorded as it came and exits 1.
        for n, (answer, outcome) in enumerate((
                ("policy id:12345678\n", "pushed; secpol -Q reports policy id 0x12345678, not the file's 0x4fd7c41a"),
                ("0x4fd7c41a\n", "pushed; secpol -Q reported no policy id in the SDP 8.0 format"),
                ("policy id:cfd7c41a\n", "pushed; secpol -Q reported no policy id in the SDP 8.0 format"))):
            self.fake.ssh_answers["secpol -Q"] = [(1, "Failed to query policy id:stand-in error\n"), (0, answer)]
            code, record = self.push(out=self.tmp / ("records/%d.json" % n))
            self.assertEqual(code, 1, answer)
            self.assertEqual(record["result"]["outcome"], outcome)
            self.assertEqual(self.step(record, "policy after")["output"], answer.strip())
        # The same mutable policy once more, now answered by the fake guest: it was in force before this push.
        del self.fake.ssh_answers["secpol -Q"]
        code, record = self.push(out=self.tmp / "records/again.json")
        self.assertEqual(code, 0, self.printed[-1])
        self.assertEqual(self.step(record, "policy before")["policy_id"], "0x4fd7c41a")
        self.assertEqual((record["result"]["outcome"], record["result"]["in_force_before"]), ("pushed", True))

    def test_an_immutable_policy_is_declared_and_stays_in_force(self):
        self.pinned()
        message = self.refused("push", "--identity", self.identity, "--policy-bin", self.immutable_bin, "--mutable",
                               "--out", self.tmp / "r.json")
        self.assertIn("declare it with --immutable", message)
        self.assertIn("until the guest reboots", message)
        message = self.refused("push", "--identity", self.identity, "--policy-bin", self.policy_bin, "--immutable",
                               "--out", self.tmp / "r.json")
        self.assertIn("declare it with --mutable", message)
        self.assertEqual(self.fake.guest_commands(), [])
        self.assertFalse((self.tmp / "r.json").exists())
        code, record = self.push(policy_bin=self.immutable_bin, declare="--immutable", out=self.tmp / "records/a.json")
        self.assertEqual(code, 0, self.printed[-1])
        self.assertIn("stays in force until the guest reboots", self.printed[-1])
        self.assertEqual((record["policy"]["policy_id"], record["policy"]["immutable"]), ("0xa054fe5d", True))
        self.assertEqual(self.step(record, "policy after")["output"], "policy id:a054fe5d (immutable)")
        self.assertEqual(record["result"], dict(outcome="pushed", policy_id="0xa054fe5d", expected_policy_id="0xa054fe5d",
                                                matches_file=True, immutable=True, matches_declaration=True,
                                                in_force_before=None))
        # Nothing can be pushed after it: the fake guest refuses, and the record says where the push stopped.
        code, record = self.push(out=self.tmp / "records/b.json")
        self.assertEqual(code, 1)
        self.assertTrue(record["result"]["outcome"].startswith("stopped at push"))
        self.assertEqual(self.step(record, "policy before")["policy_id"], "0xa054fe5d")

    def test_push_needs_a_declaration_and_a_compiled_policy(self):
        self.pinned()
        for declare in ([], ["--mutable", "--immutable"]):
            self.assertEqual(self.refused("push", "--identity", self.identity, "--policy-bin", self.policy_bin,
                                          "--out", self.tmp / "r.json", *declare), "2")
        empty, large = self.tmp / "keys/empty.bin", self.tmp / "keys/large.bin"
        empty.write_bytes(b"")
        large.write_bytes(compiled_policy(MUTABLE_ID) + bytes(lwfc_image.POLICY_BIN_LIMIT))
        for policy_bin in (empty, large):
            self.assertIn("1 byte to 1 MiB", self.refused("push", "--identity", self.identity, "--policy-bin", policy_bin,
                                                          "--mutable", "--out", self.tmp / "r.json"))
        not_compiled = self.tmp / "keys/not-compiled.bin"
        not_compiled.write_bytes(b"\x01compiled stand-in policy\x00")
        self.assertIn("not a policy compiled", self.refused("push", "--identity", self.identity, "--policy-bin", not_compiled,
                                                            "--mutable", "--out", self.tmp / "r.json"))
        for value, declare in ((0, "--mutable"), (0x80000000, "--immutable")):
            p0 = self.tmp / ("keys/p0-%x.bin" % value)
            p0.write_bytes(compiled_policy(value))
            self.assertIn("-p 0", self.refused("push", "--identity", self.identity, "--policy-bin", p0, declare,
                                               "--out", self.tmp / "r.json"))
        self.assertEqual(self.fake.guest_commands(), [])
        self.assertFalse((self.tmp / "r.json").exists())

    def test_push_refusals(self):
        self.assertIn("run pin", self.refused("push", "--identity", self.identity, "--policy-bin", self.policy_bin,
                                              "--mutable", "--out", self.tmp / "r.json"))
        self.pinned()
        other = self.tmp / "keys/other"
        other.write_text("another stand-in key\n", encoding="ascii")
        self.assertIn("differs from the identity", self.refused("push", "--identity", other, "--policy-bin", self.policy_bin,
                                                                "--mutable", "--out", self.tmp / "r.json"))
        existing = self.tmp / "exists.json"
        existing.write_text("{}\n", encoding="utf-8")
        self.assertIn("exists", self.refused("push", "--identity", self.identity, "--policy-bin", self.policy_bin,
                                             "--mutable", "--out", existing))
        # The guard against a stand-in for results/lwfc in this test's folder: if it regressed, a full push would write
        # its record there, never into the checkout.
        study = self.tmp / "checkout/results/lwfc"
        study.mkdir(parents=True)
        with mock.patch.object(lwfc_image, "REGISTERED_STUDY", study):
            for out in (study / "push-demo.json", study / "a/push-demo.json"):
                self.assertIn("registered study", self.refused("push", "--identity", self.identity, "--policy-bin",
                                                               self.policy_bin, "--mutable", "--out", out))
        self.assertEqual(list(study.iterdir()), [])
        # The real folder only with --dry-run, which writes nothing even if the guard regressed.
        real = ROOT / "results/lwfc/push-demo.json"
        self.assertEqual(lwfc_image.REGISTERED_STUDY, ROOT / "results/lwfc")
        self.assertFalse(real.exists())
        self.assertIn("registered study", self.refused("push", "--identity", self.identity, "--policy-bin", self.policy_bin,
                                                       "--mutable", "--out", real, "--dry-run"))
        self.assertFalse(real.exists())
        odd = self.tmp / "keys/odd name.bin"
        odd.write_bytes(b"x")
        self.assertIn("plain file name", self.refused("push", "--identity", self.identity, "--policy-bin", odd,
                                                      "--mutable", "--out", self.tmp / "r.json"))
        self.assertEqual(self.fake.guest_commands(), [])

    def test_push_refuses_an_image_with_a_compiled_in_policy(self):
        self.pinned("--policy", self.single, "--autostart", policy_in_image=True)
        self.assertIn("compiled in", self.refused("push", "--identity", self.identity, "--policy-bin", self.policy_bin,
                                                  "--mutable", "--out", self.tmp / "r.json"))

    def test_policy_id_reads_the_sdp_format(self):
        """secpol -Q of the SDP 8.0 prints "policy id:%x%s" with " (immutable)" when the top bit is set."""
        self.assertEqual(lwfc_image.policy_id("policy id:4fd7c41a\n"), MUTABLE_ID)
        self.assertEqual(lwfc_image.policy_id("policy id:a054fe5d (immutable)\n"), IMMUTABLE_ID)
        self.assertEqual(lwfc_image.policy_id("policy id:7"), 7)
        for text in ("policy id:80000003\n",               # the top bit without the suffix
                     "policy id:3f2a01c4 (immutable)\n",   # the suffix without the top bit
                     "Failed to query policy id:stand-in error\n", "0x80000003\n", "policy id: 2147483658\n",
                     "policy id:123456789\n", "policy id:4fd7c41a\npolicy id:a054fe5d (immutable)\n", ""):
            self.assertIsNone(lwfc_image.policy_id(text), text)

    def test_compiled_policy_id(self):
        for value in (MUTABLE_ID, IMMUTABLE_ID, 7, 0x80000007):
            self.assertEqual(lwfc_image.compiled_policy_id(compiled_policy(value)), value)
        good = compiled_policy(MUTABLE_ID)
        into_table = bytearray(good)
        into_table[40:44] = struct.pack("<I", 4)  # the PMA1 entry (the third) points into the header
        other_magic = bytearray(good)
        other_magic[good.rfind(b"PMA1"):good.rfind(b"PMA1") + 4] = b"PMX1"  # the blob does not start with PMA1
        for bad in (b"", good[:11], compiled_policy(1, magic=b"SECQ"), compiled_policy(1, version=2),
                    compiled_policy(1, pma=b"PMX1"), good[:-8], bytes(into_table), bytes(other_magic),
                    good.replace(b"PMR1", b"PMA1")):
            self.assertIsNone(lwfc_image.compiled_policy_id(bad))


needs_records = unittest.skipUnless((ROOT / "results/lwfc-dev-guest/pushes").is_dir(),
                                    "results/lwfc-dev-guest is not in this checkout (CI's core job checks out a sparse tree)")


@needs_records
class RecordedPushes(unittest.TestCase):
    def test_the_development_guest_records_read_with_the_current_wording(self):
        """The records of the development guest session, written by this tool at commit 7c43863: where secpol -Q after
        the push exited 255, push_outcome now says that the next SSH login failed; the others read as recorded."""
        records = [json.loads(p.read_text(encoding="utf-8"))
                   for p in sorted((ROOT / "results/lwfc-dev-guest/pushes").glob("push-*.json"))]
        failed = [r for r in records if r["steps"][-1]["exit"] == lwfc_image.SSH_FAILED]
        self.assertTrue(failed and len(failed) < len(records))
        for record in records:
            now = lwfc_image.push_outcome(record["steps"], record["result"]["expected_policy_id"])
            if record in failed:
                self.assertEqual(record["result"]["outcome"], "pushed; secpol -Q reported no policy id in the SDP 8.0 format")
                self.assertEqual(now, lwfc_image.AFTER_LOGIN_FAILED)
                self.assertEqual(lwfc_image.step_failure(record["steps"][-1]), "SSH login failed (exit 255)")
            else:
                self.assertEqual(now, record["result"]["outcome"])
                self.assertEqual(now, "pushed")


class NoAddressAnywhere(Case):
    def test_nothing_printed_or_written_names_an_address_but_the_owner_configuration(self):
        # A boot-start image and a runtime-push image, every subcommand, guest output that holds an address.
        self.pinned("--policy", self.addon, self.single, "--autostart", policy_in_image=True)
        self.assertEqual(self.main("run"), 0)
        self.assertEqual(self.main("info"), 0)
        self.assertEqual(self.main("stop"), 0)
        self.pinned()
        code, record = Push.push(self)
        self.assertEqual(code, 0)
        printed = "\n".join(self.printed)
        self.assertIn("present  owner configuration", printed, "info names the file, never its content")
        self.assertNotIn(ADDRESS, printed)
        self.assertFalse(guest_mod.has_address(printed), [l for l in printed.splitlines() if guest_mod.has_address(l)])
        owner = (self.session / "operator-local.json").resolve()
        checked = 0
        for path in list(self.session.rglob("*")) + [self.tmp / "records/push.json"]:
            if not path.is_file():
                continue
            text = path.read_bytes().decode("utf-8", "replace")
            if path.resolve() == owner:
                self.assertIn(ADDRESS, text)
            else:
                self.assertFalse(guest_mod.has_address(text), path)
                checked += 1
        self.assertGreater(checked, 15)

    def test_a_record_that_names_an_address_is_refused(self):
        """write_text is the last guard of every record: only the owner configuration may hold an address."""
        record = self.tmp / "records/record.json"
        for text in ("guest %s\n" % ADDRESS, "maintainer operator@example.com\n", "link fe80::1\n"):
            with self.assertRaises(SystemExit) as caught:
                lwfc_image.write_text(record, text)
            self.assertEqual(caught.exception.code, "lwfc_image: refusing to write an address into record.json")
        with self.assertRaises(SystemExit):
            lwfc_image.write_json(record, dict(guest=ADDRESS))
        self.assertFalse(record.parent.exists())
        lwfc_image.write_text(record, json.dumps(dict(guest=ADDRESS)), owner=True)
        self.assertEqual(json.loads(record.read_text(encoding="utf-8")), dict(guest=ADDRESS))

    def test_info_names_the_access_files_without_their_content(self):
        self.pinned()
        self.assertEqual(self.main("info"), 0)
        printed = self.printed[-1]
        for what in ("operator public key (in the image)", "pinned host key (hashed entry)",
                     "owner configuration (holds the address; not printed)"):
            self.assertIn("present  " + what, printed)
        identity = str(self.identity.resolve())
        for content in (OPERATOR_BLOB, HOST_KEY_BLOB, "|1|", '"identity_file"', identity, json.dumps(identity)[1:-1],
                        Path(identity).as_posix()):
            self.assertNotIn(content, printed)

    def test_the_readme_states_the_limits(self):
        text = (ROOT / "runtime/lwfc/image/README.md").read_text(encoding="utf-8")
        for words in ("demonstration, not registered", "--secpol=no", "uid 0", "type 0", "loadwise-lwfc-dev",
                      "rover-8.0.6-v1", "operator-local.json", "only together with `--pilot`"):
            self.assertIn(words, text)
        self.assertFalse(guest_mod.has_address(text))


if __name__ == "__main__":
    unittest.main()
