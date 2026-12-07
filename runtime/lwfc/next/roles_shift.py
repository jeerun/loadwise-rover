"""One policy shift with lwfc_super's typed spawn: every LWFC process in its own security type (development pilot).

It is runtime/lwfc/policy_shift.py, unchanged, with three differences made here in a subclass:
  * the start command also exports LWFC_TYPED_SPAWN=1:
      cd <dir> && echo LWFC_SUPER_PID $$ && export LWFC_TYPED_SPAWN=1 && exec on -T <type> ./lwfc_super <args>
  * the type snapshot expects every process in its own role type (runtime/lwfc/next/policy/lwfc-roles.secpol), not
    all seven in one type;
  * the snapshot command asks pidin for a 32-character type column (pidin -f a_n cuts a type at 16 characters).
policy.json is still written by policy_shift.py: its start_command.change sentence does not mention the export,
start_command.sent is what was sent, and all_of_type is false because policy_shift.py expects one type;
all_of_role_type is this runner's check.

    python runtime/lwfc/next/roles_shift.py --owner-config <dev guest operator-local.json> --shift <shift>
        --type lwfc_super_t --expect-policy-id <id> --bundle build/gcc_ntox86_64/lwfc-next [run_shift.py arguments]

Only the orchestrator runs it, on the policy development guest, with a policy that holds the role types pushed first
(runtime/lwfc/lwfc_image.py push). Every refusal and check of policy_shift.py applies; the result is a development
pilot under build/lwfc-dev/, a demonstration, not registered evidence.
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
