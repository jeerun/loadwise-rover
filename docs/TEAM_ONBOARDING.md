# Join the LoadWise Rover team

**Try a control decision before installing anything.** On GitHub open [Blind-Corner.html](../submission/Blind-Corner.html), use **Download raw file**, then open the saved file in your browser. Choose an approach speed, reveal both trials and inspect the contact and delivery. To work on the implementation, accept the private repo invitation, clone with your own account and use a task branch and pull request. [Role issues](https://github.com/jeerun/loadwise-rover/issues) · [Fresh private clone and 2,642 new QNX replies](../results/onboarding/blind-corner-candidate/README.md) · [Pick up the next simulation task](https://github.com/jeerun/loadwise-rover/issues/30)

**First task for a new reviewer.** After accepting a collaborator invitation, download `submission/Aisle-Crossing.html` with GitHub's **Download raw file**, open it in Chrome or Edge, and choose **Late reveal → Physical contact**. Identify the two bodies in contact, then compare the native reply time with the applied brake time. Opening the offline recordings requires only the HTML file. For code changes, clone the repo, create your own task branch, and open a pull request into `main`. The [experiments issue](https://github.com/jeerun/loadwise-rover/issues/5) and [second-target reproduction issue](https://github.com/jeerun/loadwise-rover/issues/22) are entry points for review and native work respectively.

To try a delivery decision from a fresh clone, open `submission/Rack-Decision.html`. To inspect loading, open `submission/Forklift-Replay.html`, select high lift and jump to pickup. These English, offline pages read the included recordings. [Pickup geometry, runs and reproduction](FORKLIFT.md)

A second checkout from the private remote rebuilt the host controller, reproduced both standalone pages byte-for-byte and docked the high-lift rover via a new QNX session at 19.52 s. It used the original workstation's authorized guest and simulator installation. [Fresh-clone commands and target receipt](../results/onboarding/forklift-candidate/README.md)

To show the interactive judging experiment, open the extracted `submission/Takeover-Replay.html` in a browser. Three native trajectories and a physical sensitivity check travel with the handoff.

For the judging candidate, start with the [English handoff](../submission/HANDOFF.md), [video](../submission/LoadWise-Rover.mp4) and [CAD](../cad/README.md). Use English for GitHub issues, reviews, documentation and user-facing project content.

The canonical repository is [jeerun/loadwise-rover](https://github.com/jeerun/loadwise-rover). It is private and its default branch is `main`. The owner grants access using confirmed GitHub handles. Each teammate uses their own clone and their own authorized QNX account if target access is needed.

## First working session

On a Windows x86-64 development machine, choose an ordinary local folder outside Drive, OneDrive and iCloud. Authenticate to GitHub with the account granted access. Run these commands in PowerShell.

```powershell
git clone https://github.com/jeerun/loadwise-rover.git
cd loadwise-rover
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/bootstrap.ps1
.\.venv\Scripts\python.exe scripts/host.py preflight
.\.venv\Scripts\python.exe runtime/build.py
.\.venv\Scripts\python.exe operator_ui/server.py
```

Open the loopback URL printed by the console. Choose a payload, inspect its COM and select a recorded mission under **Gazebo / network governor**. Compare fixed and adaptive, select a sample, then export the evidence ZIP. For new Gazebo trials, install the locked physics dependencies from [Setup](SETUP.md). In Fault lab replay a retained case. Use Reset view to return to the starting selection. Ctrl+C stops the console. New trials use fresh output directories and preserve earlier evidence. [Operator walkthrough](OPERATOR.md)

## Verified judging checkout

A fresh private HTTPS clone at `73393e71d2a5a6eaccb5bf88d67e1ddce3c13acd` exercised the published 3D candidate on November 23, 2026. Windows bootstrap created its own environment and ran the host checks. The clone rebuilt the host runtime, verified 7,083 recorded pose frames, the STEP files and the film, and opened all three missions in Chrome. Camera, scrubbing, the upright dock, the rollover and a mobile viewport passed. The checkout stayed clean. The installed host compiler and Chrome were available to the new clone. The saved visual inspection required no target login. [Corresponding Linux pull-request run](https://github.com/jeerun/loadwise-rover/actions/runs/45170818075)

The [history-free packager](../scripts/package_submission.py) also created and independently verified a 42,407,546-byte ZIP from that exact feature revision. Regenerate the kit from the desired release commit to record its own SHA-256. [Kit instructions](../submission/HANDOFF.md)

## Pick up a task

For the integrated project, run `.\.venv\Scripts\python.exe scripts/check_demo.py` from the checkout to verify the recorded QNX sessions and experiment files locally. The console's **Supervisor** tab shows real guest output. The authorized target owner can set up the opt-in native launch button to run a new QNX-controlled route. The other four roles can work with the saved native evidence immediately. [Target setup](QNX_VM_WINDOWS.md) · [Run from the dashboard](OPERATOR.md#launch-a-native-mission-from-the-dashboard)

Private main at `7887f18` was cloned into an empty Windows directory. The clone created its local Python environments, built ten QNX executables from source and deployed them to a new guest directory. Its QNX-controlled raised/centered Gazebo mission docked in 5.98 simulated seconds. The guest passed the 15 fault checks, and the clone finished with clean Git status. This test reused the workstation's licensed SDP, VirtualBox guest, compilers, Chrome and locked Pixi installation. A newly provisioned workstation needs the setup steps above. [Native clone verification and commands](../results/onboarding/native-candidate/README.md) · [Earlier host onboarding and browser export](../results/onboarding/README.md)

| Role and issue | Owned module | First acceptance check |
|---|---|---|
| [Mechanics #23](https://github.com/jeerun/loadwise-rover/issues/23) | sim geometry, profile definitions, material/contact fixtures | Reproduce the contact-threshold brackets on an independent installation and inspect retained failures. |
| [QNX #22](https://github.com/jeerun/loadwise-rover/issues/22) | runtime, target session, native evidence | Independently reproduce the native proof and after-receive hang fixture from a new authorized SDP installation. |
| [Control #3](https://github.com/jeerun/loadwise-rover/issues/3) | include/guardianlab, src and route_net/law.hpp | Compare infeasibility flags with the retained offset-case trace under the frozen criteria. |
| [Simulation #4](https://github.com/jeerun/loadwise-rover/issues/4) | sim and gazebo_bridge | Re-run the 2 ms and 1 ms route, then direct the LW2 bridge to the verified guest. |
| [Integration / experiments #5](https://github.com/jeerun/loadwise-rover/issues/5) | bench, operator_ui, evidence/reporting and shared protocol coordination | Replay the reduced rollover and export a matched policy set with original traces and a source fingerprint. |

The QNX role controls the single shared VM session and its native evidence directory. Coordinate protocol or build changes before implementation. Start a named task branch from current main. Submit one focused PR with the tested commands, output, known failures and source revision. Another teammate reviews changes that affect a shared contract. [Contribution workflow](../CONTRIBUTING.md)

For another Codex session open the cloned checkout and use [the teammate prompt](../CODEX_TEAMMATE_PROMPT.txt), [status](STATUS.md) and [next actions](NEXT_ACTIONS.md). Copy only compact rights-cleared evidence into Git. Keep SDK images, credentials, license numbers and optional large original assets out of Git. [Asset inventory](ASSETS.md)
