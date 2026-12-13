# Isaac Sim · current capture and physical feasibility

## Across the factory with PT1

The [delivery camera guide](../results/web-sweep/reach-balance/delivery/) follows **F-N2-L3-B5** from Shipping F to West. It reuses all 780 exposures below at indices 458 through 1237 and adds the approach, departure, cross-building trip and receiving pad. The truck stays behind after setting the pallet on PT1. Use the [track checks](../isaac_bridge/reach_delivery.py) before lighting. Never combine poses from different orders.

For the 4K pass, pre-roll at the final resolution and switch the lamp bank before judging the first shot. In the initial gallery the first low steering view at index 166 had a mean RGB value of 47.5. With the lamp bank restored the same camera gave 97.7. The discarded take never enters a motion ledger. See the [gallery](../results/web-sweep/reach-balance/delivery/gallery.json) and the [preview poses](../results/web-sweep/reach-balance/delivery/probe.json).

## F-RT hands one carton to PT1

![One carton in bay N2, above the aisle, lowered for the turn and supported by PT1](../results/web-sweep/reach-balance/optics/preview.jpg)

The [six 4K stills](../results/web-sweep/reach-balance/optics/gallery.json) use Isaac Sim for lighting and optics. Browser motion supplies the wheel, steering, mast, fork, pallet and carton poses. The first 34 shutters have the box on its shelf, the next 620 have F-RT supporting it, and the last 126 have PT1 supporting it. The transfer at shutter 654 is at browser time 148.20 s. PT1 remains stationary throughout this sequence. The [separate turn recordings](DEMO.md#can-a-tall-truck-tip) supply the physical observations.

Use the Playwright and Chrome setup in [Team onboarding](TEAM_ONBOARDING.md#verify-reach-truck-balance). Pick an unused output folder for each pass. The private directory holds the uncompressed browser entry and its scripts. The public stage has different HTML transport. The 780 shutters cover 61.00 through 164.87 active seconds at 30 fps and 4×. There is no pose interpolation between sampled turns by the renderer.

```powershell
python -B -m operator_ui.rack_carrier_edition --out build/optics/preview
node isaac_bridge/export_reach_handoff.cjs build/optics/preview build/optics/source
python -B -m isaac_bridge.reach_cameras gallery build/optics/gallery.json --label hero_
$env:LW_KIT = (Get-Content "$env:ISAAC_SIM_DIR/VERSION").Trim()
& "$env:ISAAC_SIM_DIR/python.bat" isaac_bridge/capture_reach_handoff.py build/optics/preview build/optics/source build/optics/gallery build/optics/gallery.json
python -B -m isaac_bridge.check_reach_handoff build/optics/preview build/optics/source build/optics/gallery gallery --label hero_ --report build/optics/gallery-report.json
```

`ISAAC_SIM_DIR` points to the licensed installation. Clear unrelated Python paths before launching Kit. Use `proof` for a sweep of smaller test frames or `film` with a fresh output root and label for the full motion sequence. Keep the camera mode and label the same in the generator and checker. The first tests exposed a renderer name mismatch and stale lights when changing camera setups. This pass selects an explicit Kit mode, replaces moved lamp banks and checks the renderer, timeline, camera and all moving links. The [manifest](../results/web-sweep/reach-balance/optics/manifest.json) records exact input bytes, machine, texture and tool identities. Expect new digests across checkouts with different line endings or graphics stacks. Keep full frame directories outside the published stage.

The all-pallet installation reads each carton and all four pieces of its separate timber carrier from the selected trial's SDF. The original continuous orange beams, individual labels and both racks are visible in the overview. Each address has three shutters registered to its own native run. The fixed-view upper-tier film samples every eighth 50 Hz measurement at 25 fps, giving exactly four times simulated speed. The camera covers the full mast and wheels at both ends of the approach. Isaac advances its renderer with physics paused. [Optical construction](../isaac_bridge/pallet_rack_optics.py) · [Capture and independent shutter checks](../isaac_bridge/capture_pallet_rack.py)

The selected carton, pallet and truck use their measured link poses at each exposure. Each address opens in a fresh Kit process with its own SDF, receiver and thirty registered carton/pallet pairs. Each shutter includes a 16-bit camera-depth image and the thirty pairs' USD world positions. Multiple addresses passed to `--slots` launch independent processes in sequence. An earlier renderer reused one stage and left previously delivered cartons visible in other bays' photographs. The sealed upper-tier film was captured in its own process; the film receipt preserves that capture's source revision.

After acquiring the native matrix, run the following with the registered factory hall and stock export in place. The first command captures the two 4K stock photographs. The second captures all per-address shutters and the continuous film. Use a fresh output directory to keep another camera edition.

```powershell
$kit = Join-Path $env:USERPROFILE "isaac62/python.bat"
$addresses = (Get-Content results/endurance-v2/shipping-pallet-matrix/plan.json -Raw | ConvertFrom-Json).conditions
& $kit -m isaac_bridge.capture_pallet_rack
& $kit -m isaac_bridge.capture_pallet_rack --slots @addresses --movie F-N2-L3-B5 --ffmpeg (Get-Command ffmpeg).Source
.venv/Scripts/python.exe -m isaac_bridge.capture_pallet_rack --check
.venv/Scripts/python.exe -m isaac_bridge.capture_pallet_rack --check --slots @addresses
.venv/Scripts/python.exe -m isaac_bridge.check_pallet_shutters
.venv/Scripts/python.exe -m isaac_bridge.check_pallet_shutters --check
```

Across the thirty receiver positions, 20,589 image-space depth rays passed through the expected carton surface on entry. At placement all 20,589 matched its measured surface. The checker uses recorded link poses to locate the active load and checks the world positions of neighboring stock at every exposure. [Image-depth and world-position evidence](../results/endurance-review/pallet-rack/isolation.json)

The Shipping F forklift films register each truck link, the selected printed carton and, for B4, the independent timber pallet against a sampled Gazebo pose. The B4 scene retains the full shelf boards and orange beams, and reads the relocated manifest table position and timber pallet geometry from its recorded SDF. The GPU renders with the physics timeline paused. Each bay has its own UHD still, 25 fps film and camera receipt. [Editable optical scene](../isaac_bridge/mobile_shipping_scene.py) · [B4 pallet and table](../isaac_bridge/pallet_shipping_scene.py)

On the Windows presentation workstation run the following from the repository root after preparing the registered hall and stock scene exports used by `isaac_bridge.capture_shipping_stock`. Choose a new output directory and pass the installed FFmpeg executable. FFprobe must be in the same directory. Change the trial path to `results/endurance-v2/shipping-mobile-pick/native` or `native-east` for the slotted shelf runs.

```powershell
& "$env:USERPROFILE/isaac62/python.bat" -m isaac_bridge.capture_mobile_shipping --trial results/endurance-v2/shipping-pallet-pick/native --out build/b4-review --ffmpeg (Get-Command ffmpeg).Source
python -m isaac_bridge.capture_mobile_shipping --check --trial results/endurance-v2/shipping-pallet-pick/native --out build/b4-review
```

The twin-forklift photograph uses the actual 24 link transforms at sample 525 of the aligned Gazebo workcell. Both forklifts and their free pallets share one camera and one simulation time of 5.25 s. Isaac Sim 6.2 rendered the 3840 × 2160 frame on the workstation RTX 5080. The offline chart embeds its 1440 × 810 rendition and opens the same QNX reply when the photograph is selected. Recheck it with `python -m isaac_bridge.capture_twin_forklift --check`. [Camera and optics](../results/endurance-review/factory-square/twin-optics/) · [Inspect the measurement](../submission/Twin-Lifts.html)

The station-transfer experiments use Gazebo Sim 8 / DART on the host and a native QNX OS 8.0.0 controller. Isaac Sim 6.2.0 on a Windows RTX 5080 supplies the optics. Each render repositions the vehicle from the recorded Gazebo link transforms while the Isaac physics timeline is paused. The job sheet and overlay use the original QNX and plant data. [Factory evidence](../results/endurance-v2/README.md) · [Native motion path](ENDURANCE_NATIVE.md)

The impact movie follows the original Gazebo poses through the cart strike, the self-righting struts touching the floor and the return to balance. The wheel and strut controllers in this experiment ran on the host. [Continuous recovery film](../results/industrial-retention/motion/self-right.mp4) · [Impact audit](../results/industrial-retention/OPTICAL.md)

The linear-foot Scout uses a separate optical rig attached to the 13 measured Gazebo links. Inspect its body at rest, the wheel detail, and the matched camera at the apex. The QNX run has its own six-second command and wheel-effort record. [Vehicle inspection](../submission/Recovery.html#finishReview) · [GPU capture and editable sources](../results/industrial-linear-hop/OPTICAL.md) · [Native session](../results/industrial-linear-hop/native/review.json)

At the passing bay, both four-wheel carriers take their poses from the same native traffic run. Each has its own nine recorded links. The hall places the pallet racks and induction conveyor beyond the six physical barriers. The roller line, stock, loading doors and overhead lights are optical set dressing in this trial. To see a measured handoff to a powered line, use the separate Receiving B recording. [Two-carrier camera and source](../results/endurance-review/working-hall/camera.json) · [Conveyor transfer](../results/endurance-review/STATION_HANDOFF.md)

| Current deliverable | Measured scope |
|---|---|
| Post-dock cargo handling | A camera fitted across the physical history follows the independent case, pusher and receiving surface at each station. Each movie records the stationary vehicle's transfer and its subsequent empty departure. The two origins are 2.20 m apart. [Shelf and conveyor films](../results/endurance-review/STATION_HANDOFF.md) |
| Opening view | An additional 3840 × 2160 service-front portrait uses the nine original link transforms at 2.54 s and QNX command 183. The desk can display the sensor recess at original pixels. The browser geometry uses the same authored front and wheel-arch lips. [Camera, original frame and build](../results/endurance-review/working-hero/README.md) |
| Single carrier | Seven native 1920 × 1080 path-traced stills and four 25 fps RTX films. The paired policy films show the same fixed-camera interval from two independent physical runs. [Rendered files and options](../results/endurance-review/README.md) |
| Two carriers | One path-traced photograph and a native 1080p 76-frame film of the 3.96–6.96 s encounter. The camera registers 18 link transforms to the two vehicles and their original QNX permit sequence. [Passing-bay capture and replay](../results/endurance-review/passing-bay/README.md) |
| Independent PhysX probe | The CPU PhysX import instantiated all nine moving bodies and ran 3,300 steps at 1 ms. Positive motion, finite braking and maximum tilt passed. Passive rest failed with 0.269 m/s vertical velocity in its measurement window. This backend remains experimental for this vehicle. [Probe and raw trace](../results/endurance-v2/physics/isaac-1ms/) · [Gazebo comparison](../results/endurance-v2/physics/README.md) |

From the repository root, `python isaac_bridge/check_endurance_media.py` and `python isaac_bridge/check_factory_pass.py` verify the camera records and their measured samples using the standard library. Each accepts an optional FFmpeg path for full decoding. The respective capture guides include Isaac commands and a fresh output directory.

## Historical validation · previous model, GPU proposal and LW2 integration

The [GPU steering experiment](../results/gpu-proposal/README.md) extends this initial feasibility work with a CUDA planner, a native QNX-approved short bend and a planner shutdown during motion. It includes the first early stop and a separately paced repeat that reached its scheduled brake.

The release under evaluation is NVIDIA Isaac Sim 6.2.0 for native Windows x86-64. Gazebo remains the mission physics backend. The Isaac trial starts from the same four-wheel SDFormat generated by the project and uses the existing native LW2 governor when a verified QNX service is available. One operator owns the target session.

## Measured checkpoint on November 24, 2026

The official compatibility checker passed on Windows 11 Home build 26300, Core Ultra 7 265F, RTX 5080 with 16,303 MiB VRAM and driver 596.49. The standalone ZIP extracted 170,719 entries (18,935,193,812 bytes). Windows tar skipped one Unicode test fixture; the installer restored it from the verified archive. The release's internal VERSION file reads `6.2.0-rc.14+release.52805.02189a84.gl`. [Workstation](../results/isaac-feasibility/workstation-after.json) · [Archive receipt](../results/isaac-feasibility/installation.json) · [Vendor checker](../results/isaac-feasibility/compatibility-check.txt)

The portable stage gate passed for four configurations. Live PhysX returned the raised-offset assembly's link mass properties. Their aggregate at the declared reset joints was 47.99999966 kg with COM at (0, −0.08125000, 0.67124998) m. Every component of the reconstructed inertia, COM and mass met the frozen absolute tolerance. The first calibration produced −0.00645 m of net displacement and failed stable rest and braking. The next calibration made rest passive, held motor effort on every physics step, set and verified the scene timestep and disabled contact within the rover assembly to match the Gazebo model. The stage now specifies a valid timeline range. Tire contact spheres geometrically overlap the deck at their inner edges. The simultaneous changes preclude attributing the improvement to one setting. [Stage checks](../results/isaac-feasibility/openusd.json) · [Failed calibration](../results/isaac-feasibility/calibration-01/report.json) · [Passing calibration](../results/isaac-feasibility/calibration-02/report.json)

| Raised-offset straight runway | Step | Independently measured result | Achieved sim/wall rate |
| --- | --- | --- | --- |
| Calibration | 2 ms | 0.718 m/s while driving, 0.814 m displacement, 46 finite-brake readings | 0.982 |
| QNX adaptive | 2 ms | 0.720 m/s while driving, 0.885 m displacement, 125 positive targets joined to native packet IDs | 0.978 |
| Terminate QNX while moving | 2 ms | Host expiry applied negative torque, 0.187 m to the low-speed dwell, 925 physics steps after request | 0.956 |
| Repeat the same fault | 1 ms | Host expiry applied negative torque, 0.166 m to the low-speed dwell, 1,850 physics steps after request | 0.519 |

Both target processes reported SIGTERM status 143. The intervals from the host observation at the termination request to the first recorded expiry braking sample were 78 and 94 ms. The host lease starts at observation acquisition. The 1 ms repeat ran at half wall speed, which changes the simulated distance covered before a wall-clock lease expires. Each experiment includes the raw datagrams, torque and pose trace and run ID. The native governor SHA-256 begins `fa3a19fd09e6` and comes from revision `a858e8f`. Device-wide sampled peak VRAM was 8,552–8,617 MiB across these three native trials, including other applications. [Offline command joins and timing](../results/isaac-feasibility/audit.json) · [Native build and deployment proof](../results/native-recheck-20261124/proof01/proof.json)

The straight feasibility session began with the Windows ZIP acquisition at 17:40 UTC and completed its initial native fault repeats within 20 minutes. The six-way curved mission comparison, independent threshold calibration, and primary-backend decision remain outside these accepted results.

The signed steering calibration uses the low-centered profile, two fresh stages, the same 0.72 m/s request, 2 ms physics, and curvature requests of +0.8 and −0.8 per metre. The articulated tire steering motor is limited to 2 N m by its physical drive. Prior to running, the acceptance conditions are at least 0.20 rad net yaw and 0.05 m lateral displacement in the requested direction, mean steering angles within 0.08 rad of all four geometric targets at 1.30–1.44 s, and all straight-trial rest, motion, brake and tilt limits. These margins resolve a wrong axis or turn sign while allowing finite tire slip. The calibration exercises steering in open loop. Native curved mission evaluation stays in the Gazebo evidence.

Both steering runs passed. The left trial measured +0.6482 rad net yaw and +0.2531 m lateral displacement. The right measured −0.6477 rad and −0.2529 m. In the left turn, the mean front-left, front-right, rear-left and rear-right angles were +0.318, +0.226, −0.320 and −0.229 rad. All four angles reversed sign in the right turn. Each outcome contains 330 measured samples. [Left trial](../results/isaac-feasibility/turn-left-2ms/report.json) · [Right trial](../results/isaac-feasibility/turn-right-2ms/report.json)

## Before the trial

From the repository root on Windows, use a separate Python environment for asset authoring. It contains the open-source OpenUSD Python bindings and NumPy. NVIDIA's bundled Python runs the subsequent PhysX probe. Run the commands from PowerShell.

```powershell
.\isaac_bridge\preflight.ps1 -Report build\isaac-preflight.json
.\.venv\Scripts\python.exe -m venv build\isaac-usd
.\build\isaac-usd\Scripts\python.exe -m pip install --index-url https://pypi.org/simple --only-binary=:all: -r isaac_bridge\requirements-openusd.txt
.\build\isaac-usd\Scripts\python.exe -m isaac_bridge.check_stage --out-dir build\isaac-scenes --report build\isaac-scenes\checks.json
```

The stage author reads the existing generated SDF for link geometry, collision materials, link mass, COM and full inertia tensors, including off-diagonal terms. Wheels retain the Gazebo model's spherical tire contacts. The visible cylinders have no collision shape. The verifier reopens each USD stage, transforms every principal inertia into vehicle coordinates, and independently reconstructs the aggregate mass, COM and inertia. Its 2e-6 absolute tolerance accounts for float32 USD mass properties. It also checks the support coordinates, joint axes, linkage and wheel torque caps for the empty chassis and all three loaded profiles.

The original live trials applied the self-contact and timestep attributes at reset. The current exporter also authors these defaults into the USD for direct opening in Isaac. The exact USD layers used for the measured runs remain available for byte-level reproduction. [Native straight trial layer](../results/isaac-feasibility/raised-offset-native.usda) · [Steering trial layer](../results/isaac-feasibility/low-centered-steer.usda)

## Bounded runtime trial

The Windows standalone ZIP is 10,528,731,217 bytes (9.81 GiB). The installer retains the archive for resumable downloads and preserves existing installation directories. It checks NVIDIA's published MD5 and records a separate SHA-256. Use the vendor license for the local workstation and keep the archive and extracted runtime outside Git. The documented first-run Kit terms apply to the person installing/using the binary. The optional NVIDIA tutorial symlink, asset packs and WebRTC client are unnecessary for this original stage.

```powershell
.\isaac_bridge\install-windows.ps1
$isaac = Join-Path $env:USERPROFILE 'isaac62'
& "$isaac\isaac-sim.compatibility_check.bat" --/app/quitAfter=10 --no-window
& "$isaac\python.bat" isaac_bridge\probe.py --stage build\isaac-scenes\raised_offset.usda --profile raised_offset --out build\isaac-rest-01
```

To repeat steering, invoke the same probe with `--profile low_centered --stage results/isaac-feasibility/low-centered-steer.usda --turn 0.8 --out build/isaac-left-01` and repeat with `--turn -0.8 --out build/isaac-right-01`.

Each trial writes into a new output directory. The stage advances in fixed steps of 2 ms, with a smaller 1 ms option. The straight runway isolates spin torque and braking before importing the turning route. Fixed-cadence physics runs on CPU PhysX with the application's native RTX renderer available. Full-scene render frame rate, CUDA physics and rollover prediction require distinct measurements.

The first 0.60 s allow the chassis to settle. The request then rises to 0.72 m/s and returns to zero after 1.85 s. Each spin joint receives signed torque capped per wheel by the canonical drive/brake forces and wheel radius. The prototype samples independent articulation position, velocity and tilt. Before examining results, the criteria are resting forward and vertical speed under 0.015 m/s and tilt under 0.03 rad, forward speed and displacement over 0.15 m/s and 0.15 m, final speed below 0.05 m/s, and trial tilt below 0.12 rad. Braking requires at least three separate 10 ms readings with measured speed above 0.05 m/s while the commanded wheel torque is negative. These coarse excursions detect reversed axes, floating assemblies, instantaneous stops or unstable rest. Tipping threshold validation is a separate experiment.

Native trial options are `--proof <native proof.json> --operator <ignored operator-local.json> --policy adaptive`. The bridge verifies the deployed governor hash, starts its own service, records UDP samples and response IDs, then releases it. With `--fault`, the supervisor terminates this service at 1.45 simulation seconds. The scheduled plant keeps stepping and the existing host command lease must expire. Acceptance requires forward motion at termination and subsequent negative wheel torque attributed to `HOST_EXPIRED`. Compare the host monotonic period with simulated time and review the achieved rate and overruns. Trials exercise a short straight runway, with the complete curved delivery kept in Gazebo.

Inspect the archived outcomes from a portable clone with Python 3.12+ using the tested command below. It recomposes the measured tensors and joins the live command IDs to their originating observations.

```powershell
python -m isaac_bridge.audit results/isaac-feasibility/calibration-02 results/isaac-feasibility/native-2ms results/isaac-feasibility/loss-2ms results/isaac-feasibility/loss-1ms results/isaac-feasibility/turn-left-2ms results/isaac-feasibility/turn-right-2ms --out build/isaac-audit.json
python -m unittest isaac_bridge.test_audit -v
```

For fresh experiments use `--stage-dir` with the generated USD layers and `--proof` with the deployed bundle's proof JSON. The offline tests reject a substituted target binary hash, stage digest, originating sample and changed physical inertia tensor.

## Source and licensing record

Consulted 2026-11-24. NVIDIA lists Windows 11, tested Windows driver 595.97 and hardware profiles including the RTX 5080. The official checker ships inside Isaac Sim. [6.2 requirements](https://docs.isaacsim.omniverse.nvidia.com/6.2.0/installation/requirements.html) · [Workstation and checker](https://docs.isaacsim.omniverse.nvidia.com/6.2.0/installation/install_workstation.html) · [Release and checksums](https://docs.isaacsim.omniverse.nvidia.com/6.2.0/installation/download.html)

Isaac Sim's upstream source uses Apache-2.0; Omniverse Kit and vendor assets have separate terms. This trial authors its own scene from the project's geometry. Dependencies stay local. [NVIDIA license FAQ](https://docs.isaacsim.omniverse.nvidia.com/6.2.0/common/license-faq.html) · [Upstream license](https://github.com/isaac-sim/IsaacSim/blob/74a9356b20250dd60337d90b4b4d913c9454d32b/LICENSE)

The selected upstream authoring reference describes USD joint/root semantics. The installation reference describes workstation, compatibility and user-owned license checks. Both were inspected at the 6.2.0 source tag, commit `74a9356b20250dd60337d90b4b4d913c9454d32b`. [USD articulation skill](https://github.com/isaac-sim/IsaacSim/blob/74a9356b20250dd60337d90b4b4d913c9454d32b/skills/usd-articulation/SKILL.md) · [Installation skill](https://github.com/isaac-sim/IsaacSim/blob/74a9356b20250dd60337d90b4b4d913c9454d32b/skills/isaac-sim-installation/SKILL.md)

The run loop uses fixed-step SimulationManager and the 6.2 experimental articulation API. The installed OpenUSD CPU check covers composed scene properties. [SimulationManager](https://docs.isaacsim.omniverse.nvidia.com/6.2.0/py/source/extensions/isaacsim.core.simulation_manager/docs/index.html) · [Articulation](https://docs.isaacsim.omniverse.nvidia.com/6.2.0/py/source/extensions/isaacsim.core.experimental.prims/docs/index.html) · [OpenUSD mass schema](https://openusd.org/release/api/class_usd_physics_mass_a_p_i.html)
