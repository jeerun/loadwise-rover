# LoadWise Rover · Robotics & Medical

**A release decision in 84 seconds.** The forklift picks up a 30 kg box. A second vehicle then cuts across the route. The engineer can change the speed requested before the blind crossing, while both approaches use the same 0.45 m sensing range and the same QNX governor. In one recording a solver contact occurs between two pose samples. In the other the rover physically stops and completes the delivery. The same speed restriction costs 3.80 simulation seconds with the cart parked. The video includes the native QNX terminal and identifies where the simulation supplies visibility and force. [Watch the field test](../submission/Blind-Corner-Field-Test.mp4) · [Make the decision offline](../submission/Blind-Corner.html) · [Audit the matched trials](../results/blind-corner/README.md)

[Aisle Crossing](../submission/Aisle-Crossing.html) follows a loaded forklift through a cart encounter. The operator can inspect the first observation, native speed reply, 80 ms actuator delay, actual stop and first solver contact. A visibility search found a case in which the 50 Hz position samples still showed a small positive gap while the physics engine reported contacts. [Native experiment and search](../results/crossing/README.md) · [Crossing film](../submission/Aisle-Crossing.mp4)

[Rack Decision](../submission/Rack-Decision.html) lets you select the 30 kg cargo position and a delivery time budget. At six seconds, the two centered configurations each achieved three timely adaptive dockings. The offset configuration achieved zero. For a second engineering question, watch the rover pick up a separate free pallet, lift it and carry it through the turn. [Native pickup recordings](../submission/Forklift-Replay.html) · [Handling measurements](FORKLIFT.md)

[Try the control-timing experiment offline](../submission/Takeover-Replay.html). Three native switch times separated by 20 ms yielded a dock, a virtual-line crossing and a rollover at the primary physics step. A smaller-step sensitivity trial changed the middle outcome. [Experimental details and values](../submission/ENTRY.md#try-the-decision-yourself)

[Watch the narrated robot demonstration](../submission/LoadWise-Rover.mp4) · [Read the submission description](../submission/ENTRY.md) · [Open the CAD assemblies](../cad/README.md)

Moving the same 30 kg box to a higher rack changes how hard a cargo robot can turn and brake. LoadWise Rover lets an engineer declare the rack geometry, drive the same delivery route with three policies, and inspect the tradeoff between completing the mission quickly and keeping the rover upright. GuardianLab turns challenging scenarios into replayable evidence. [Profiles and mechanical validation](MECHANICS.md) · [Operator walkthrough](DEMO.md)

## What QNX controls

A C++17 governor running on QNX 8.0.0 x86-64 owns final speed, signed curvature and acceleration. A separate receiver passes state through synchronous Neutrino IPC; a 20 ms monotonic timer pulse wakes the governor. Windows runs Gazebo Sim 8.10.0 / DART with finite wheel and steering torque and checks command expiry every 2 ms physics step. Each policy observes its own trajectory. The guest was generated with QNX SDP 8.0.6 tools and cross-built with q++ / GCC 12.2.0 for VirtualBox 7.2.22. Its binary digests, process IDs, timers and actual outputs are recorded. [Native proof](../results/qnx_native/trial04/proof.json) · [Build and boot](QNX_VM_WINDOWS.md)

## What the comparison showed

Both the fixed conservative policy and the profile-aware policy docked in **18 of 18 governed missions** across three paired blocks on the same flat route. Adaptive saved a median **1.66 simulated seconds** for the low centered load and **0.62 s** for the raised centered load. With the raised offset load, it was 0.06 s faster twice and 0.08 s slower once. The nominal ablation rolled both raised configurations. Changing the rack changed the value of adaptation. [Individual runs, ranges and paired differences](../results/qnx_curved_replicates/report.md)

Each governed run still registered 20–48 command samples marked infeasible. The smallest analytic support margin across the eighteen trajectories was 0.063 m. Wheel separation, slip, roll, terminal clearance and mission completion were measured separately. Direct physical trials repeated the decisive maneuvers at a 1 ms step; softer contact settings exposed four retained solver failures. Results apply to these known rigid loads and simulated surfaces. [Physics gate](PHYSICS_GATE.md) · [Native traces and command correlation](../results/qnx_curved/report.md)

## When the controller disappears

A stalled IPC server received a request and deliberately withheld its reply. The native client returned ETIMEDOUT after 101 guest milliseconds. Killing a moving QNX governor on the curved route triggered host expiry 77.23 ms after the stop request. The rover braked upright and missed the delivery. In a separate straight-line finite-plant test, the host sent 60 state packets during a 1.203 s confirmed pause of the entire guest and received zero new commands. It stopped the robot and required fresh authorization after resume. The first freeze attempt and all seven acceptance checks remain visible. [IPC and 15 fault checks](../results/qnx_native/trial04/proof.json) · [Moving producer loss](../results/qnx_curved/raised_offset_adaptive_producer-loss/native.json) · [Whole-VM pause and recovery](../results/qnx_freeze/trial02/freeze.json)

## Reproduce an engineering decision

Choose a payload in the console, compare policies and inspect the trace at the intervention. GuardianLab also reduced a raised-offset failed turn to a 1.775 m/s case; a fresh replay crossed the 60° rollover threshold at 3.54 simulated seconds. From a clone, run `python scripts/check_demo.py` to verify the captured native sessions and their artifacts. The target owner can launch a new QNX-controlled mission directly from the browser. [Search and reduction](../results/rollover_search/report.md) · [Replay](../results/rollover_replay/report.md) · [English demonstration](DEMO.md) · [Build and run](SETUP.md)
