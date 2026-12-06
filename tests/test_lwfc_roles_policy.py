"""lwfc-roles.secpol (for lwfc_super typed spawn, LWFC_TYPED_SPAWN=1) against lwfc.secpol, the reviewed per-role floor.

    python -m unittest discover -s tests -p test_lwfc_roles_policy.py -v

lwfc-roles.secpol must be lwfc.secpol plus exactly two statements: the declaration of io-sock's custom ability
network/jailroot and its grant to lwfc_gw_t alone. Every other rule (types, abilities, derive_type, attach, connect)
must be the same, so test_lwfc_policy.py's check of lwfc.secpol against the code covers it. The derive names that
lwfc_super.cpp derive_name() produces must all have a derive_type rule.
"""
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_lwfc_policy as base  # noqa: E402

POLICY = base.ROOT / "runtime/lwfc/policy"
DECLARE = "ability network/jailroot;"
GRANT = re.compile(r"allow\s+lwfc_gw_t\s+self:ability\s*\{\s*network/jailroot\s*\};")


def statements(text):
    """The policy's statements without comments, each with its white space collapsed."""
    text = re.sub(r"#[^\n]*", "", text)
    return [" ".join(s.split()) + ";" for s in text.split(";") if s.strip()]


class RolesPolicy(unittest.TestCase):
    def setUp(self):
        self.floor = (POLICY / "lwfc.secpol").read_text(encoding="utf-8")
        self.roles = (POLICY / "lwfc-roles.secpol").read_text(encoding="utf-8")

    def test_only_the_gateway_socket_rule_is_added(self):
        roles = statements(self.roles)
        self.assertIn(DECLARE, roles)
        grants = [s for s in roles if GRANT.fullmatch(s)]
        self.assertEqual(len(grants), 1, "network/jailroot must be granted to lwfc_gw_t exactly once")
        rest = [s for s in roles if s != DECLARE and not GRANT.fullmatch(s)]
        self.assertEqual(rest, statements(self.floor), "every other statement must be lwfc.secpol's, in order")

    def test_no_other_type_gets_network_jailroot(self):
        for s in statements(self.roles):
            if "network/jailroot" in s and s != DECLARE:
                self.assertRegex(s, GRANT, "network/jailroot outside lwfc_gw_t: " + s)

    def test_rest_parses_as_the_reviewed_floor(self):
        rest = "\n".join(s for s in statements(self.roles) if s != DECLARE and not GRANT.fullmatch(s))
        a, b = base.Policy(rest), base.Policy(self.floor)
        self.assertEqual((a.abilities, a.connect, a.attach, a.derive), (b.abilities, b.connect, b.attach, b.derive))

    def test_every_spawned_role_has_a_derive_rule(self):
        derive = re.findall(r"derive_type\s+lwfc_super_t\s+(\w+)\s+(\w+)\s*;", self.roles)
        rules = dict(derive)
        for role in ("lwfc_traffic", "lwfc_cell.door_f", "lwfc_cell.lift_w", "lwfc_cell.conveyor_b", "lwfc_gw",
                     "lwfc_statusd"):
            name = base.derive_name(role)
            self.assertEqual(rules.get(name), base.role_type(role), "derive_type for %s" % name)

    def test_the_supervisor_spawns_by_these_derive_names(self):
        src = (base.ROOT / "runtime/lwfc/lwfc_super.cpp").read_text(encoding="utf-8")
        self.assertIn("secpol_posix_spawnattr_settypeid(nullptr, &attr, type.c_str(), 0)", src)
        self.assertIn('if (n.rfind("lwfc_", 0) == 0) n.erase(0, 5);', src)  # derive_name(): strip lwfc_ ...
        self.assertIn("if (ch == '.') ch = '_';", src)                       # ... and "." -> "_"

    def test_a_widened_grant_is_refused(self):
        widened = self.roles.replace("allow lwfc_gw_t self:ability { network/jailroot };",
                                     "allow lwfc_set self:ability { network/jailroot };")
        with self.assertRaises(AssertionError):
            self.roles = widened
            self.test_only_the_gateway_socket_rule_is_added()


if __name__ == "__main__":
    unittest.main()
