"""The next LWFC build (runtime/lwfc/next): the registered sources with an overlay of reviewed changes.

Host test, standard library only:

    python -m unittest discover -s tests -p test_lwfc_next.py -v

The repository's own LWFC sources are those of the registered build and stay untouched (tests/test_lwfc_policy.py
binds them to plan.json's registered_build). The next build lays the files of runtime/lwfc/next/overlay/ over them
(runtime/lwfc/next/build_next.py). This test checks, without a compiler, a guest or the SDP:

  * the overlay: every file replaces a file of the tree, the replaced file is the one the change was reviewed
    against, and the overlay file is the reviewed one (REVIEWED pins both LF SHA-256; a change to either needs a
    review and a new pin);
  * the policy floor against the overlaid sources, with the reading and rules of tests/test_lwfc_policy.py: the one
    new sensitive call is the typed spawn's, and the per-role rules still have a counterpart for every connection,
    attach and ability the code shows;
  * runtime/lwfc/next/policy/lwfc-roles.secpol: the per-role floor lwfc.secpol plus exactly two statements, the
    declaration of io-sock's ability network/jailroot and its grant to lwfc_gw_t alone, and a derive_type rule for
    every role by the derive name lwfc_super uses;
  * the changes themselves, as far as text shows them: the typed spawn fails closed, the gateway counts only answered
    requests, and a service that drops root keeps XPROCESS_QUERY and nothing else new;
  * results/lwfc-next, where present: every pilot there carries a build receipt of exactly the overlaid tree.

What only a guest shows (that the programs run, that the kernel enforces the types, that the services work off
root) is in results/lwfc-typed-spawn and results/lwfc-next, as demonstrations, not registered evidence.
"""
import hashlib
import importlib.util
import json
import re
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_lwfc_policy as base  # noqa: E402

ROOT = base.ROOT
NEXT = ROOT / "runtime" / "lwfc" / "next"
OVERLAY = NEXT / "overlay"
ROLES_POLICY = NEXT / "policy" / "lwfc-roles.secpol"
RECORDS = ROOT / "results" / "lwfc-next"
# path: (LF SHA-256 of the tree's file the change was reviewed against, LF SHA-256 of the reviewed overlay file).
REVIEWED = {
    # LatencyStats: the handling-time histogram of lwfc_gw (branch feat/judge-ready-qnx-hardening, e16cea80).
    "include/lwfc/qnx/period.hpp": ("ae5da988d6d16f2c77399d2febf2e0db3a1d2ce29958e65d125fb3ccff165afb",
                                    "4cc85dd1ce92d11e367b400d04546025076405d6cb9a3416e2b2b49069d5c441"),
    # drop_root() keeps XPROCESS_QUERY allowed for the dropped user, so that parent_of() still works off root
    # (the failed pilot and the probe of results/lwfc-nonroot; reviewed 2026-12-07).
    "include/lwfc/qnx/qnx.hpp": ("bbc726918471eab406bc69ad1436e49bab6da8b5526da4f9624153e2a20cdf5f",
                                 "30b9778a40bcf1321c52cdb884c2f08d1f5f184833c061702406e4e0c039e19c"),
    # lwfc_super links libsecpol for the typed spawn (1adbd214).
    "runtime/lwfc/build_lwfc.py": ("847a05da0f9d98dffc492cec4c9c89709c4bdc27d2f69d4239a09c94b2f6c48f",
                                   "f6df2304aae80c78cde75c20a3f84b00b223a7c59ce23cda68bf715a632aa2ca"),
    # The LATENCY line: guest-side handling time of answered requests (e16cea80).
    "runtime/lwfc/lwfc_gw.cpp": ("88cd775aacfbbf6439748e4eeaa91237b1e7267b87ec6e4207ae58e21f58fb81",
                                 "7f4b4d47a762ddaad75c34973e8c509c855ad3cb097f3d48dcdb10ee55bcba7d"),
    # Typed spawn with LWFC_TYPED_SPAWN=1: each child into its role type by derive name, fail closed (1adbd214).
    "runtime/lwfc/lwfc_super.cpp": ("a7d8229f885872708e76f5edeedc044be87d6c9f0a9aaf7a7478418d00666f88",
                                    "5cc6ce13b78e412c55f3d5550e1766c92cce3b0018b024c539d5f87fd3881026"),
    # The host test of LatencyStats (e16cea80).
    "tests/lwfc/test_lwfc_qnx.cpp": ("fac949203ea13c48a402ab5cc6a5c2034b1bb2d817e6f52573217df257b0e730",
                                     "b82ec174edc047c7d4d6bd7854cc62e12846ecba5ec973ce4283969a2bd86f07"),
}
SUPER = "runtime/lwfc/lwfc_super.cpp"
# The one sensitive call the overlay adds. Typed spawn only (LWFC_TYPED_SPAWN=1): each child into its role type by
# derive name; lwfc_super_t's settypeid range and the derive_type rules of lwfc.secpol and lwfc-roles.secpol cover it.
NEW_CALL = "secpol_posix_spawnattr_settypeid"
DECLARE = "ability network/jailroot;"
GRANT = re.compile(r"allow\s+lwfc_gw_t\s+self:ability\s*\{\s*network/jailroot\s*\};")


def lf_text(path):
    return Path(path).read_bytes().replace(b"\r\n", b"\n").decode("utf-8")


def lf_sha256(path):
    return hashlib.sha256(Path(path).read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def overlay_names():
    return sorted(p.relative_to(OVERLAY).as_posix() for p in OVERLAY.rglob("*") if p.is_file())


def next_sources():
    """{path: C++ text} as the policy test reads the tree, with the overlay's C++ files in place of their namesakes."""
    sources = dict(base.code().sources)
    for name in overlay_names():
        if name in sources:
            sources[name] = lf_text(OVERLAY / name)
    return sources


def statements(text):
    """The policy's statements without comments, each with its white space collapsed."""
    text = re.sub(r"#[^\n]*", "", text)
    return [" ".join(s.split()) + ";" for s in text.split(";") if s.strip()]


class Overlay(unittest.TestCase):
    def test_the_overlay_is_the_reviewed_one(self):
        self.assertEqual(overlay_names(), sorted(REVIEWED), "the overlay holds other files than the reviewed ones")
        for name, (registered, reviewed) in REVIEWED.items():
            with self.subTest(file=name):
                self.assertTrue((ROOT / name).is_file(), name + " has no namesake in the tree")
                self.assertEqual(lf_sha256(ROOT / name), registered,
                                 name + ": the tree's file is not the one this change was reviewed against")
                self.assertEqual(lf_sha256(OVERLAY / name), reviewed, name + ": the overlay file changed; review it and pin it")
                self.assertNotEqual(registered, reviewed)

    def test_the_tree_keeps_the_registered_sources(self):
        """The files the overlay replaces are, in the tree, still those of the registered build's receipt."""
        _, _, receipt = base.registered_build()
        for name, (registered, _) in REVIEWED.items():
            if name in receipt["source_sha256_lf"]:
                self.assertEqual(receipt["source_sha256_lf"][name], registered, name)

    def test_the_build_script_lays_exactly_the_overlay_over_the_tree(self):
        spec = importlib.util.spec_from_file_location("build_next", NEXT / "build_next.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        self.assertEqual(module.overlay_files(), sorted(REVIEWED))
        covered = {name for name in REVIEWED for item in module.INPUTS
                   if name == item or name.startswith(item.rstrip("*").rstrip("/") + "/")}
        self.assertEqual(covered, set(REVIEWED), "an overlaid file is not among the inputs the script copies")


class Policy(unittest.TestCase):
    """The overlaid sources against the per-role floor, read as tests/test_lwfc_policy.py reads the registered ones."""

    @classmethod
    def setUpClass(cls):
        cls.sources = next_sources()
        cls.code = base.Code(cls.sources)
        cls.floor = lf_text(base.POLICY / base.compile_policy.PER_ROLE)
        cls.roles = lf_text(ROLES_POLICY)

    def test_the_one_new_sensitive_call_is_the_typed_spawn(self):
        found = base.inventory_problems(self.sources)
        self.assertEqual(len(found), 1, found)
        self.assertIn("%s calls %s 1 time(s)" % (SUPER, NEW_CALL), found[0])
        with mock.patch.dict(base.CALLS[SUPER], {NEW_CALL: 1}):
            self.assertEqual(base.inventory_problems(self.sources), [])

    def test_the_reading_holds_for_the_overlaid_sources(self):
        self.assertEqual(base.include_problems(self.sources), [])
        self.assertEqual(base.pinned_problems(self.sources), [])

    def test_the_floor_still_fits_the_code(self):
        self.assertEqual(base.per_role_problems(base.policy(base.compile_policy.PER_ROLE), self.code), [])

    def test_roles_policy_is_the_floor_plus_the_gateway_socket(self):
        roles = statements(self.roles)
        self.assertIn(DECLARE, roles)
        self.assertEqual(len([s for s in roles if GRANT.fullmatch(s)]), 1, "network/jailroot must be granted to lwfc_gw_t exactly once")
        rest = [s for s in roles if s != DECLARE and not GRANT.fullmatch(s)]
        self.assertEqual(rest, statements(self.floor), "every other statement must be lwfc.secpol's, in order")
        for s in roles:
            if "network/jailroot" in s and s != DECLARE:
                self.assertRegex(s, GRANT, "network/jailroot outside lwfc_gw_t: " + s)

    def test_roles_policy_fits_the_code(self):
        rest = "\n".join(s for s in statements(self.roles) if s != DECLARE and not GRANT.fullmatch(s))
        self.assertEqual(base.per_role_problems(base.Policy(rest), self.code), [])

    def test_every_spawned_role_has_its_derive_rule(self):
        rules = dict(re.findall(r"derive_type\s+lwfc_super_t\s+(\w+)\s+(\w+)\s*;", self.roles))
        self.assertEqual(len(self.code.children), 6)
        for role, _, _ in self.code.children:
            self.assertEqual(rules.get(base.derive_name(role)), base.role_type(role), "derive_type for " + role)

    def test_a_widened_grant_is_refused(self):
        widened = self.roles.replace("allow lwfc_gw_t self:ability { network/jailroot };",
                                     "allow lwfc_set self:ability { network/jailroot };")
        self.assertNotEqual(widened, self.roles)
        self.assertEqual([s for s in statements(widened) if GRANT.fullmatch(s)], [])


class Changes(unittest.TestCase):
    """What the text of the overlaid sources shows of the three changes."""

    @classmethod
    def setUpClass(cls):
        cls.sources = next_sources()

    def test_typed_spawn_is_off_by_default_and_fails_closed(self):
        src = self.sources[SUPER]
        self.assertIn('std::getenv("LWFC_TYPED_SPAWN")', src)
        self.assertIn('args.typed_spawn = typed != nullptr && std::string(typed) == "1";', src)
        self.assertIn("secpol_posix_spawnattr_settypeid(nullptr, &attr, type.c_str(), 0)", src)
        # the type is set, or the child is not spawned: posix_spawn sits in the else branch of the failed call
        failed = src.index("secpol_posix_spawnattr_settypeid(nullptr, &attr, type.c_str(), 0) != 0")
        spawn = src.index("rc = posix_spawn(&pid, path.c_str(), nullptr, &attr, cargv.data(), environ);")
        self.assertLess(failed, spawn)
        self.assertRegex(src[failed:spawn], r"TYPE_FAILED[\s\S]*\} else \{\s*$")
        self.assertIn('if (n.rfind("lwfc_", 0) == 0) n.erase(0, 5);', src)  # derive_name(): strip lwfc_ ...
        self.assertIn("if (ch == '.') ch = '_';", src)                       # ... and "." -> "_"

    def test_gateway_counts_only_answered_requests(self):
        src = self.sources["runtime/lwfc/lwfc_gw.cpp"]
        self.assertIn("if (sent) handled(vobs_to_vcmd);", src)
        self.assertIn("&& send_to(gw.cell_reply(w, r), from))\n                    handled(cobs_to_ccmd);", src)
        self.assertEqual(src.count('"LATENCY"'), 1)
        self.assertIn("class LatencyStats", self.sources["include/lwfc/qnx/period.hpp"])

    def test_a_dropped_service_keeps_xprocess_query_and_nothing_else_new(self):
        allow = r"PROCMGR_ADN_NONROOT \| PROCMGR_AOP_ALLOW \| PROCMGR_AID_(\w+)"
        registered = base.code().sources["include/lwfc/qnx/qnx.hpp"]
        overlaid = self.sources["include/lwfc/qnx/qnx.hpp"]
        self.assertEqual(re.findall(allow, registered), ["CHANNEL_CONNECT", "PROT_EXEC", "MAP_FIXED"])
        self.assertEqual(re.findall(allow, overlaid), ["CHANNEL_CONNECT", "PROT_EXEC", "MAP_FIXED", "XPROCESS_QUERY"])
        lock = "PROCMGR_ADN_NONROOT | PROCMGR_AOP_DENY | PROCMGR_AOP_LOCK | PROCMGR_AID_EOL"
        self.assertEqual(overlaid.count(lock), 1)
        # the root path, which the registered runs took, is unchanged
        root = r"PROCMGR_ADN_ROOT \| PROCMGR_AOP_\w+(?: \| PROCMGR_AOP_LOCK)? \| PROCMGR_AID_\w+"
        self.assertEqual(re.findall(root, overlaid), re.findall(root, registered))


@unittest.skipUnless(RECORDS.is_dir(), "results/lwfc-next is not in this checkout")
class Records(unittest.TestCase):
    def test_every_pilot_ran_a_build_of_the_overlaid_tree(self):
        receipts = sorted(RECORDS.glob("runs/*/controller/qnx-build.json"))
        self.assertTrue(receipts, "no pilot in results/lwfc-next")
        for path in receipts:
            receipt = json.loads(path.read_text(encoding="utf-8"))
            with self.subTest(run=path.parents[1].name):
                for name, digest in receipt["source_sha256_lf"].items():
                    expected = REVIEWED[name][1] if name in REVIEWED else lf_sha256(ROOT / name)
                    self.assertEqual(digest, expected, name)
                self.assertEqual(receipt["warnings"], 0)
                self.assertEqual(receipt["libraries"]["lwfc_super"], ["-lsecpol", "-lslog2"])


if __name__ == "__main__":
    unittest.main()
