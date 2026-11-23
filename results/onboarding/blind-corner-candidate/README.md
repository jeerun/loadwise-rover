# Blind-corner reproduction from a private GitHub clone

A fresh checkout of `feat/blind-corner` at `67824057046c052292a36e0a6b9257aa29b152f0` ran a new loaded, restricted-visibility crossing on the original authorized Windows workstation. Gazebo advanced the physical state at 2 ms per step. The QNX 8.0.0 x86_64 guest returned 2,642 speed and steering decisions. The cart became visible at 10.50 s, the rover stopped at 11.36 s, resumed at 14.04 s and docked with the pallet at 26.42 s. Its smallest projected gap was 219.279 mm. The CSV trajectory matched the original zoned native drive byte for byte. [Fresh evidence receipt](receipt.json) · [Original drive](../../blind-corner/qnx-blind-zoned/mission.json)

The target owner performed a new HTTPS clone, ran `scripts/bootstrap.ps1` and used the job's locked Gazebo environment and private guest configuration to invoke `runtime/crossing_qnx.py --scenario late --blind-corner zoned --owner-config <private-owner-file> --out build/onboard-native-blind-zoned`. Bootstrap created a project-local Python 3.14.5 environment, compiled with Clang 23.1.6 and passed 124 C++ checks, 16 experiment tests and 5 route tests. The receipt was assembled after matching every simulated command with the independent native transcript and checking file and source digests. The clone was clean before and after the run. The native guest, personal license and simulator installation were already commissioned on this workstation. [Run instructions](../../blind-corner/EXPERIMENT.md)

## Integrated viewer from a second clean checkout

The team separately cloned private revision `8e2761ea798a80d18e1d003506a9a9b94d73719e` into an empty Windows directory. The bootstrap again created its own Python environment and passed the host checks. From that checkout the following commands checked the eight crossing records, all four blind-corner pairs, both predictions and the offline export. Chrome reproduced the [reference screenshot and HTML digests](../../blind-corner/browser.json), issued zero HTTP requests during playback, and passed the 390 px viewport check. Test output went into the ignored build directory. This test used the same workstation and its installed Chrome.

```powershell
.\.venv\Scripts\python.exe gazebo_bridge/check_crossing.py --check
.\.venv\Scripts\python.exe gazebo_bridge/check_blind_corner.py --check
.\.venv\Scripts\python.exe operator_ui/export_blind_corner.py --check
node operator_ui/check_offline_blind_corner.mjs .\.venv\Scripts\python.exe "C:\Program Files\Google\Chrome\Application\chrome.exe" submission/Blind-Corner.html build/onboarding-browser
```
