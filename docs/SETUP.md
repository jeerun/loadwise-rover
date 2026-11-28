# Build and run LoadWise Rover

## Current factory dispatch desk

Open `submission/Factory-Square.html` from a checkout or unpacked kit. Choose a vehicle, pickup and destination and select the gate condition. Each route resolves to a stored native QNX reply. Select an equipment position to open its measured workcell. The page has an offline 2D floor plan and a 3D view. [Portable checks, Gazebo and native reproduction](../results/endurance-v2/square-layout/README.md)

From a clone or the unpacked review kit, open `submission/Shipping-F.html` in Chromium. Choose **Whole factory** for departments A–F or **F gate** for the powered door. **2D plan** shows the surveyed layout. Open the workcell directory at the bottom to inspect the storage, conveyor, Scout, packing and dispatch studies. The Shipping F page plays three recordings offline. Rebuilding the native cases requires the configured QNX guest and Gazebo installation. [Door acquisition commands](../results/endurance-v2/shipping-door/README.md) · [RTX camera reproduction](../results/endurance-review/shipping-door/isaac/README.md)

Open `submission/index.html` in a modern Chromium browser after cloning. The factory map, films, loaded-carrier and released-case meshes and recorded QNX decisions are included. Choose **3D floor** for the departments or **Watch the turn** for the matched trial. Offline playback needs no licensed SDK. For rebuilding and verifying the page use a real Python 3.12+ installation with the standard library. On Windows, an unconfigured Microsoft Store alias named `python.exe` may not start an interpreter; use your installed Python executable or project's virtual environment. [Measured results and commands](../results/endurance-v2/README.md) · [Native QNX and Gazebo prerequisites](ENDURANCE_NATIVE.md) · [GPU rendering](ISAAC.md)

The lift and floor monitor run offline from `submission/LoadWise-Rover.html`. **Camera** plays the recorded H.264 films from `results/lift-height-review/`, so keep `submission/` and `results/` together, **Floor plan** uses a 2D canvas, and **Orbit** and **Follow** use WebGL. Run `python -m gazebo_bridge.check_platform_lift --check --negative` for portable validation of the saved missions. Repeating native trials requires the configured QNX guest and Gazebo host. [Exact specialty commands and evidence](../results/platform-lift/README.md)

For Isaac Sim on the Windows RTX workstation, see the [pinned installation, verified compatibility check, PhysX runs and local QNX configuration](ISAAC.md). The specialty runtime is optional for reviewing native evidence, using the cargo console or reproducing host tests.

To review the four-wheel experiment offline, open `submission/LoadWise-Rover.html` in Chrome or Edge and choose **Compare loads**. A teammate can inspect all nine matched pairs and export evidence on a machine without QNX, Gazebo or an RTX GPU. To repeat the physics, use the pinned Gazebo setup below. The native run uses the Windows SDP and the generated VirtualBox target. [Native run](../results/native-recheck-20261124/route01/report.md) · [Reduced-case physics checks](../results/rollover_validation/execution.md)

For the factory driving demo on a review computer, download [Scout-Factory.html](../submission/Scout-Factory.html) and open it in Chrome or Edge with WebGL 2. It replays measured Gazebo courses, including grasping and driving through the aisle. To start new physics runs on Windows, follow the live scout instructions below. [Watch the recorded crossing](../results/scout-live/factory-view/Factory-Crossing.mp4)

For offline factory inspection open `submission/Scout-Transfer.html` in Chrome or Edge. **Factory passage** shows both wheels and the actual path. **Self-righting** compares recovery levers with a wheel-only attempt. **Sample grip** includes the original fingertips and revised geometry. **Pick & place** shows the wheel encoders, lift and final support during a transfer between two fixed tables. Select either physics step and use the time slider to inspect a recorded instant. The browser needs no Arduino board or additional service. Use the [four-wheel simulation desk](../results/chicane/simulation-desk/README.md) to inspect native steering or to run fresh host-controlled trials from the loopback console.

For immediate driving without an SDK, download the [standalone yard](../submission/Drive-3D.html) and open the local HTML in a desktop browser with WebGL. Keep the other standalone recordings next to it to use the evidence links.

For video playback and the measured crossing, floor and suspension recordings, extract the [private reviewer kit](../submission/REVIEW.md) and open the local files in Chrome or Edge. The Arduino firmware is an optional tabletop instrument with its own [setup and calibration guide](../hardware/witness-deck/README.md).

For a quick first run, open `submission/Blind-Corner.html` in Chrome or Edge, or choose **Try the blind crossing** in the running console at `/blind-corner`. The replay includes the measured moving vehicles. A new physical simulation requires the dependencies and target in the [blind crossing runbook](../results/blind-corner/EXPERIMENT.md).

Double-click `submission/Aisle-Crossing.html` in desktop Chrome or Edge to inspect the cart experiments without a simulator. The local console also serves it at `/crossing`. The [crossing runbook](../results/crossing/EXPERIMENT.md) covers new runs with the locked simulator and optional native target.

Open `submission/Rack-Decision.html` or `submission/Forklift-Replay.html` in Chrome or Edge for offline evaluation. The console exposes the same workflows at `/rack` and `/forklift`. Recorded missions open immediately. The [pickup runbook](FORKLIFT.md) covers new Gazebo and native trials.

**Offline judge replay.** Open the extracted [Takeover-Replay.html](../submission/Takeover-Replay.html) directly in a current desktop Chrome or Edge. Choose a prediction and reveal it. The source checkout also serves the same page at `/takeover`.

**Recorded 3D replay.** From the source root, run `python operator_ui/server.py` and open `/robot` on the printed loopback address. Select the raised-offset nominal run, pause or scrub to 2.640 s, then select raised-offset adaptive to see its docking. Recorded playback uses the checked-in poses and Python standard library.

## Windows x86-64

Use PowerShell and a local folder outside cloud synchronization. Windows 11 Home build 26300, CPython 3.14.5, Git 2.55.0 and LLVM-MinGW UCRT/Clang 23.1.6 were exercised. The host starter uses the Python standard library and C++17. GitHub access is needed to clone the private project.

```powershell
git clone https://github.com/jeerun/loadwise-rover.git
cd loadwise-rover
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/bootstrap.ps1
.\.venv\Scripts\python.exe scripts/host.py preflight
.\.venv\Scripts\python.exe runtime/build.py
.\.venv\Scripts\python.exe operator_ui/server.py
```

Open the printed loopback URL, normally http://127.0.0.1:8765/. Stop the foreground server with Ctrl+C. The bootstrap creates a checkout-local venv, executes a new C++17 smoke binary and builds the braking and route executables. It detects installed tools and installs missing prerequisites using WinGet or a digest-checked upstream compiler ZIP. The cache is under `%LOCALAPPDATA%\LoadWise\toolchains`. CXX can select an existing GNU-compatible compiler. The policy flag applies to that PowerShell process. [Compiler release](https://github.com/mstorsjo/llvm-mingw/releases/tag/20261117) · [Actual test output](../results/windows_validation/README.md)

### Headless physics

The console can display checked-in physics results immediately. To execute new Gazebo experiments, run the following from the checkout.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File sim/bootstrap_physics.ps1
```

Pixi installs the locked Win64 Gazebo environment under `%LOCALAPPDATA%\LoadWise\gazebo-harmonic`. MuJoCo gets its own environment in `build\physics-env`. The physics setup needs 64-bit Python 3.14 under the py launcher. The Windows Gazebo route is experimental upstream. The verification steps advance MuJoCo and run the articulated Gazebo world. Use -GazeboEnv for a different no-spaces environment location and pass that manifest to the console. [Physics setup and trials](../sim/README.md) · [Actual package versions](../results/physics_setup/versions.json)

### Live two-wheel scout on Windows

On Windows, Gazebo's service discovery tool may prompt for public and private inbound network access. Select **Cancel** for the single-machine demonstration. The recorded HTML opens directly from disk. The live browser binds to loopback. On the tested Windows x64 installation, `Library/libexec/gz/transport13/gz-transport-service.exe` was unsigned and its SHA-256 matched the installed `libgz-transport13 13.5.0` package manifest. The prompt's **Show more** control reveals the requesting executable's path. [Gazebo Transport](https://gazebosim.org/libs/transport/) · [Microsoft's firewall guidance](https://support.microsoft.com/en-gb/windows/security/firewall/risks-of-allowing-apps-through-windows-firewall)

From a checkout with the host venv and the locked Gazebo installation above, launch the three-dimensional factory course.

```powershell
.venv/Scripts/python.exe operator_ui/scout_live_server.py --world factory --open
```

Select **Pick, carry & place**, choose a specimen reference mass and use **Start run** or **Run selection**. The **Hands** camera follows both physical grippers. The other factory courses use the wheel-only chassis. Ctrl+C closes the service. The main console also offers **Drive the two-wheel factory course** and the separate **Live two-wheel pickup** bench. [Controls and recorded outcomes](../results/scout-live/README.md) · [Optional native Gazebo pickup client](../results/scout-live/native-gui/README.md)

### Observed problems

* The Windows Store python alias printed “Python was not found”; py -3 located a working interpreter. Use the explicit venv path after bootstrap.
* Windows Gazebo printed a gz-msgs descriptor warning. The DART server produced real pose, velocity and wheel observations in the recorded trials. Verify a complete run on each installation.
* Windows Firewall prompted for Ruby and Python. Local testing works on loopback with inbound connections blocked. A guest later needs a deliberately configured VM network with a known peer. [Windows firewall guidance](https://support.microsoft.com/en-us/windows/security/firewall/risks-of-allowing-apps-through-windows-firewall)
* A Windows process can lock its executable during a rebuild. Stop that project process before relinking.
* Repetitions need new output directories. Restarting the console preserves existing evidence. Each mission starts a new plant.

## Ubuntu host CI

The Actions runner uses Ubuntu 24.04, GNU Make, g++ and CPython 3.12. The complete commands are in the [workflow](../.github/workflows/host.yml).

```sh
python scripts/host.py preflight
make test
make build/route_governor
python bench/run_campaign.py --seed 7 --cases 0 --output build/ci-campaign
```

## Native QNX

The chosen route is QNX SDP 8.0 on Windows x86-64 and a generated x86-64 VirtualBox guest. The owner signs in to myQNX, requests the applicable non-commercial license, accepts it in License Manager and deploys it to their own account. Request acknowledgement precedes deployment. QNX then grants access to QNX Software Center and the entitled packages. At kickoff the Windows QSC listing was 2.0.4 build 202501021438, 102,817,584 bytes and publisher-listed MD5 53c0eb86d804ce9f60a562080ad50ad7. Verify installer signatures and keep SDK and VM bytes outside Git. [License request](https://www.qnx.com/products/everywhere/) · [License Manager](https://www.qnx.com/account/dashboard/) · [QSC Windows download](https://www.qnx.com/download/feature.html?programid=79443)

On the project workstation the owner deployed the license to their own account. The QSC installer matched the publisher's checksum and had a valid BlackBerry Limited signature. Its SHA-256 was 18e9038105f377d8d8da387eadc14be6338f567308e5455c81c5a856f85ccb22. The installed CLI reported 2.0.4:v202501021438. Oracle VirtualBox 7.2.22 was downloaded and its SHA-256 and Oracle signature checked. The first unattended attempt returned Windows cancellation 0x800704c7. After the attended installation VBoxManage reported 7.2.22r175245. Its host-only adapter was up with an enabled DHCP server.

In Software Center choose Add Installation, expand QNX Software Development Platform 8.0, select its baseline, and choose Conservative as the update policy for 8.0.6. Use an empty SDK installation path. Check the actual installed qnxsdp-env.bat and q++ targets before building the image. Run the read-only readiness check from the repository root with the project Python interpreter and runtime/qnx_preflight.py. [Actual preflight](../results/qnx_preflight/windows.json) · [Target runbook](QNX_RUNTIME.md) · [8.0.6 release instructions](https://developers.qnx.com/developers/docs/relnotes8.0/com.qnx.doc.release_notes/topic/8.0.6_prod_release_notes/8.0.6_rn.html)

On this machine the standard-user command-line client initially returned “Request requires authorization” for repository synchronization. The owner completed installation in the signed-in graphical client. Cross-compilation and native execution subsequently succeeded. The compiler enumerated gcc_ntox86_64, and a generated guest reported QNX 8.0.0 / x86_64. [Final readiness check](../results/qnx_preflight/commissioned.json) · [Build and boot the verified guest](QNX_VM_WINDOWS.md) · [Native proof](TARGET_PROOF.md) · [QSC authentication](https://www.qnx.com/developers/docs/qsc/com.qnx.doc.qsc.user_guide/topic/commandline_qsc.html)

For a repeat of the commissioned workstation check, set the variables below to the owner's actual SDP directory, IPv4 address, per-image pinned host file, private identity file and guest account. The guest IP is allocated by DHCP; retrieve it again after a restart. Re-run the native proof after a new image or reboot to populate the per-session target directory for the route tool.

```powershell
.\.venv\Scripts\python.exe runtime/qnx_preflight.py --sdk $sdk --guest $guestIPv4 --guest-user $guestAccount --known-hosts $knownHosts --identity-file $identity --qnx-ssh-sha2 --require-ready
.\.venv\Scripts\python.exe operator_ui/server.py --native-config $ownerConfig
```

The second command enables the local console's **Run on QNX guest** button using the owner's private configuration. The ordinary console starts without this configuration and opens recorded QNX sessions. [Configuration fields and measured browser launch](OPERATOR.md#launch-a-native-mission-from-the-dashboard)

On the original Windows workstation the target owner's configuration is under `%LOCALAPPDATA%\LoadWise\qnx-vm\rover-8.0.6-v1\operator-local.json`. The native console was launched on loopback port 8766 alongside an earlier host-only instance. Other teammates create a configuration for their own target. To let Windows select a free port, pass `--port 0` and open the printed URL.
