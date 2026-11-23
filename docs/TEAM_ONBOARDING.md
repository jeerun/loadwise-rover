# Five-person team onboarding

## 1. One canonical repository

Use **one private GitHub repository** as the team's canonical source. This ZIP
seeds the repository; after setup, teammates clone and update through GitHub.
Keep working code, decisions, issues, pull requests and reproducible evidence
connected to the same project history.

**Repository URL:** Pending. Codex must fill in the actual verified URL after the
repository is created or an existing repository is selected. Do not invent an
owner, organization or URL.

The project owner supplies or confirms teammates' GitHub handles and roles.
Codex must verify the identities before configuring access; names mentioned in
earlier conversations are not an invitation list. Keep the repository private
initially. Public release and competition submission are separate actions.

## 2. Setup status and first clone

| Capability | Status in this starter |
|---|---|
| Environment inspection | Implemented: `python3 scripts/check_environment.py` |
| Portable C++ build and host tests | Implemented: `make test` |
| Host experiment CLI | Implemented: `python3 bench/run_campaign.py --help` |
| Automatic dependency bootstrap | **Pending Codex implementation and testing** |
| QNX SDK/target and Gazebo integration | Separate setup and verification required |

Codex's setup task is to detect the host, implement an appropriate bootstrap,
document the exact supported invocation, and test it. Record required user
actions for administrator access, accounts or licenses. Until that work is
verified, use the existing inspection/build commands below; a bootstrap script
is not supplied merely because this document describes it.

Once access is granted, replace `ACTUAL_GITHUB_CLONE_URL` with the verified
repository clone URL:

```bash
git clone ACTUAL_GITHUB_CLONE_URL loadwise-rover
cd loadwise-rover
python3 scripts/check_environment.py
make test
python3 bench/run_campaign.py --help
```

The host baseline needs Python 3, Make and a suitable C++17 compiler. Have Codex
inspect and resolve missing prerequisites before the build. A successful host
test is evidence for the portable core, not QNX execution or robot physics.

For a fresh host experiment, use a new output directory:

```bash
python3 bench/run_campaign.py --seed 7
```

The command prints its generated results directory. Preserve its configuration,
metrics, traces and failures. When replaying a run made with a nondefault `--dt`,
reuse that step, recorded in `campaign.json`.

## 3. QNX access and shared resources

Each teammate who installs or uses QNX development tools must have the access
and license applicable to their use. A Devpost registration does not supply SDK
entitlement. Teammates working only on portable code, CAD or host experiments can
start without a local QNX installation.

A compatible, authorized shared QNX development host is an option. Assign **one
owner** to its SDK/image configuration, active target session and target-evidence
directory. Give other people individually authorized access where appropriate;
otherwise, they contribute code by pull request and the owner runs target checks.
Record the source revision and configuration for every shared-target experiment.

Keep credentials, activation material, proprietary SDK/runtime distributions and
employer-owned CAD out of Git. Record reproducible setup instructions and
project-owned assets instead. Host, QNX and simulator evidence remain separately
labeled in the project status.

## 4. Roles and task ownership

Assign actual people after their roles are confirmed:

| Role | First responsibility |
|---|---|
| Mechanics | Geometry, payload profiles, mass/COM/inertia and contact checks |
| QNX | Supported target setup, native execution, IPC/supervision evidence |
| Control | Portable governor, motion constraints and meaningful boundary tests |
| Simulation | Finite dynamics, world/model, observations and bridge |
| Integration/experiments | Protocol coordination, campaigns, replay and reporting |

Keep one integration owner for shared protocols, build changes and merges.
Assign narrow tasks with explicit file ownership and an acceptance check. Five
human contributors do not require five agent tools; Codex uses only available
concurrency. Coordinate access before multiple workers use the same QNX guest.

## 5. One branch and pull request per task

Start from the up-to-date repository default branch, with local changes
understood and preserved. Replace the task and path placeholders below:

```bash
git status --short
git fetch origin
git pull --ff-only
git switch -c feat/TASK_SLUG
# Implement the assigned task and run its relevant checks.
git diff
git add PATHS_YOU_CHANGED
git commit -m "Explain the behavior changed"
git push -u origin HEAD
```

Open a pull request against the actual default branch. Include the handoff below
and request the assigned reviewer. Coordinate protocol changes before both ends
are edited. Merge reviewed work that satisfies its acceptance checks, then update
other working branches deliberately. Preserve teammates' uncommitted work and
shared branch history.

## 6. Required run/evidence/next-action handoff

Every meaningful task or target session ends with these fields in the pull
request or task update. Keep the project status and next-action record current.

1. **Owner and change:** role, task, files, branch, PR URL and commit hash.
2. **Environment:** host OS/architecture and relevant compiler, simulator,
   QNX image/target versions; state which environments actually executed code.
3. **Commands and outcome:** exact build/run/test commands, pass/fail result and
   any checks not run. Link the actual output or evidence directory.
4. **Experiment:** scenario/configuration, seed, timestep, timing domain,
   source revision and paths to metrics/traces. Retain unsuccessful cases.
5. **Interface changes:** protocol/version or shared-file changes and the
   integration owner who needs to review them.
6. **Blocker:** the specific missing dependency/access or observed failure;
   provide the smallest actionable setup request without including secrets.
7. **Next action:** one executable task, its owner, required inputs and an
   acceptance condition. State whether another teammate can start immediately.

## สรุปภาษาไทย

ใช้ GitHub private repo เดียวเป็นงานหลักของทีม หลังตั้งค่าแล้วให้ทั้งห้าคน clone
จาก URL จริงที่ Codex บันทึกไว้ แบ่งงานคนละ branch และรวมผ่าน pull request
พร้อมผลทดสอบกับสิ่งที่คนถัดไปต้องทำ

Starter นี้มีคำสั่งเช็กเครื่องและทดสอบโค้ดบน host แล้ว ส่วนระบบติดตั้งอัตโนมัติ
ยังเป็นงานที่ Codex ต้องเขียนและทดสอบ ใครต้องใช้ QNX ต้องมีสิทธิ์ที่เหมาะสม
กับการใช้งานของตัวเอง หรือทำงานผ่านเครื่องกลางที่ได้รับอนุญาตและมีเจ้าของ
ดูแลหนึ่งคน ผลทดสอบบนคอมพิวเตอร์ทั่วไปยังไม่ใช่หลักฐานว่ารันบน QNX สำเร็จ
