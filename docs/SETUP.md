# Build and run LoadWise Rover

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

Oracle VirtualBox 7.2.22 was downloaded and its SHA-256 and Oracle signature checked. The first unattended installation stopped with Windows cancellation 0x800704c7. Verify VBoxManage after installation. The target owner uses the installed qnxsdp-env.bat, enumerates supported q++ targets, builds an image in a separate directory and records its real OS, architecture and address. Guest commands remain pending until target evidence is saved. [Target runbook](QNX_RUNTIME.md) · [Current status](STATUS.md)
