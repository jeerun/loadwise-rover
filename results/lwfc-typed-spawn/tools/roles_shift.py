"""The runner of the typed-spawn demonstration runs in this folder (kept with the records; demonstration, not registered).

It is runtime/lwfc/policy_shift.py, unchanged, with three differences made here in a subclass:
  * the start command also exports LWFC_TYPED_SPAWN=1:
      cd <dir> && echo LWFC_SUPER_PID $$ && export LWFC_TYPED_SPAWN=1 && exec on -T <type> ./lwfc_super <args>
  * the type snapshot expects every process in its own role type (policy/lwfc-roles.secpol), not all in one type;
  * the snapshot command asks pidin for a 32-character type column (from the second run on).
policy.json is still written by policy_shift.py: its start_command.change sentence does not mention the export, and
start_command.sent is what was sent.

    python results/lwfc-typed-spawn/tools/roles_shift.py --owner-config <dev guest operator-local.json> --shift <shift>
        --type lwfc_super_t --expect-policy-id <id> --bundle <a QNX build of sources/> [run_shift.py arguments]

This copy finds the checkout from its own location; the script that ran named the checkout's folder in one line.
The first run (roles-smoke-20261207t163740z) ran without the third difference.
"""
import sys
from pathlib import Path

WORKTREE = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(WORKTREE))
from runtime.lwfc import contract, policy_shift as ps  # noqa: E402

ROLE_TYPE = {contract.SUPER: "lwfc_super_t"}
for role in contract.ROLES:
    ROLE_TYPE[role] = role.replace(".", "_") + "_t"


class RolesShift(ps.PolicyShift):
    def typed_start(self, command, address):
        m = ps.START_COMMAND.fullmatch(command)
        if not m:
            raise ps.Refused("not the lwfc_super start command; nothing was sent")
        if self.rewrites:
            raise ps.Refused("a second lwfc_super start command in one run; nothing was sent")
        typed = "cd %s && echo LWFC_SUPER_PID $$ && export LWFC_TYPED_SPAWN=1 && exec on -T %s ./%s %s" % (
            m.group("remote"), self.type, contract.SUPER, m.group("args"))
        if typed.replace("export LWFC_TYPED_SPAWN=1 && ", "", 1).replace("on -T %s " % self.type, "", 1) != command:
            raise ps.Refused("internal: the typed start command differs in more than the export and on -T")
        self.rewrites += 1
        self.commands = dict(run_shift=ps.without_address(command, address), sent=ps.without_address(typed, address))
        return typed

    def type_snapshot(self, state):
        before = len(self.problems)
        record = super().type_snapshot(state)
        # the parent expects one type for all seven; replace that expectation by the role types
        self.problems[before:] = [p for p in self.problems[before:] if "LWFC processes are of type" not in p]
        for p in record.get("processes", []):
            p["expected_type"] = ROLE_TYPE.get(p["process"])
        ok = [p for p in record.get("processes", []) if p.get("type") and p["type"] == p["expected_type"]]
        record["of_role_type"], record["all_of_role_type"] = len(ok), len(ok) == len(record.get("processes", [])) and bool(ok)
        record["distinct_types"] = sorted({p["type"] for p in record.get("processes", []) if p.get("type")})
        if not record["all_of_role_type"]:
            self.problems.append("%d of %d LWFC processes are of their role type in the snapshot" % (len(ok), len(record.get("processes", []))))
        ps.say("type snapshot by role: %d of %d in their role type; types %s" % (len(ok), len(record.get("processes", [])), ", ".join(record["distinct_types"])))
        return record


# pidin -f a_n cuts the type at 16 characters (lwfc_cell_conveyor_b_t has 22): ask for a 32-character column.
ps.TYPES_COMMAND = 'pidin -F "%a %32_ %n" | grep lwfc_'
ps.PolicyShift = RolesShift
if __name__ == "__main__":
    sys.exit(ps.main())
