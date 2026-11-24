# Clean private clone on Windows

A shallow HTTPS clone of `jeerun/loadwise-rover`, branch `feat/four-wheel-evidence-gate`, checked out `f14ecb0a362dbe97de7042f9c50b4e91375ab225` in a new directory on the lead Windows workstation. The clone had its own local virtual environment and build directory. The compiler was already installed on that machine. After the checks `git status --porcelain` was empty.

| Command from the clone | Observed result |
| --- | --- |
| `scripts\bootstrap.ps1` | Created the checkout venv, compiled and executed the host C++17 smoke, built the actual governors and passed their tests. |
| `python sim/validate_rollover_case.py --verify results/rollover_validation` | All 12 physical traces reproduced the stored assessment offline. |
| `python gazebo_bridge/docking_diagnostics.py --check` | Verified the 22 archived native missions and associated packet evidence. |
| `python results/native-recheck-20261124/verify.py` | Verified two native proofs, both IPC stalls, 1-D dock/fault loops, whole-guest pause and ten Gazebo trials. |
| `python operator_ui/export_rover_hub.py --check` | Rebuilt 13,486,508 bytes with SHA-256 `da82cac88f08ae115b9572978e7608158d4b3c1fea481cde6baf0e2697bba121`, including the new comparison. |
| `python scripts/check_demo.py` | Verified 7,083 recorded Gazebo pose frames, four STEP assemblies, the native terminal and the archived film. |

Use the clone's `.venv\Scripts\python.exe` for Python commands on Windows. These offline checks read archived QNX and Gazebo evidence. The real target rerun is recorded separately. GitHub's Ubuntu runner passed its complete host workflow for the same revision. [Native run](../../native-recheck-20261124/README.md) · [CI run](https://github.com/jeerun/loadwise-rover/actions/runs/45452518921) · [Review branch](https://github.com/jeerun/loadwise-rover/pull/44)
