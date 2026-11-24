# GPU-proposed turn with native QNX approval

In this opt-in experiment an RTX 5080 proposes the nominal turning curvature from a measured PhysX pose and velocity. The host requests a scheduled cruise speed. A QNX 8.0 process receives both, evaluates the declared raised-offset payload, and returns the approved speed, steering curvature and signed acceleration through LW2. The actuator converts the returned curvature into four steering targets and limits wheel torque to the approved effort. PhysX dynamics run on the host CPU. The QNX guest and GPU proposal worker have separate lifetimes.

The short track begins with a 0.28 m straight followed by a 0.62 m radius left bend. Every request evaluates 65 signed constant-curvature arcs within ±1.8 m⁻¹. Two Warp CUDA kernels score the endpoint distance to the measured-state preview waypoint and select the winner. The planner runs on a separate worker with one pending observation. A result older than 60 ms is withheld. An initial start generation requires at least three distinct fresh results while stopped before 0.60 s; generation stays fixed afterwards. Inputs outside the finite speed, positioning and forward-preview domain stop the trial's nominal planner. The CPU audit independently integrates the arc with midpoint quadrature and joins the selected input and output samples to native datagrams and finite wheel effort.

The requested speed is 1.55 m/s from 0.60 to 1.85 simulated seconds. Each 3.30 s trial uses 2 ms physics and samples every 10 ms. Acceptance requires the existing physical rest/drive/brake limits, at least 0.15 rad net positive yaw and 0.035 m lateral displacement, and a native positive-speed restriction of at least 0.10 m/s while positive torque reaches the wheels. The scheduled-run endpoint is a separate result: it requires active native approval through 1.84 s, absence of a latched stop throughout the active interval after initial engagement, and subsequent finite braking to below 0.05 m/s. These criteria also apply to the matched, non-catch-up cadence repeat. A passing short motion witness alone does not establish delivery of the full Gazebo mission.

## Recorded outcomes

| Trial | CPU-checked CUDA proposals | Physical outcome |
| --- | ---: | --- |
| [Initial start](startup-latched/report.json) | Not evaluated | QNX latched after an invalid sample during warmup. The rover stayed at rest. |
| [First moving witness](audit.json) | 245 | Yaw +0.492 rad, lateral displacement +0.177 m. A stale GPU result triggered an early zero target at 1.54 s. |
| [CUDA worker shutdown](planner-stop-audit.json) | 103 | The worker exited at 1.45 s while moving at 0.798 m/s. At 1.51 s QNX returned INVALID and the host applied −1.92 N m per wheel. Physics advanced 925 more steps and measured final speed below 0.000067 m/s. |
| [Matched cadence repeat](paced-audit.json) | 276 | Approval continued through 1.84 s. The commanded stop produced 36 finite-braking readings. Net yaw was +0.794 rad, lateral travel +0.340 m, and final speed below 0.000037 m/s. |

The cadence repeat kept the same 60 ms limit and intentionally started each new sample at least 10 ms after the preceding sample. A scheduling yield after publishing the observation gave the CUDA worker an opportunity to run. QNX reduced the requested speed by more than 0.10 m/s at 126 actuator samples and the curvature magnitude by more than 0.05 m⁻¹ at 48. Host dispatch and readback across 276 proposals measured 12.19 ms median and 22.97 ms p95. The real-time factor was 0.855. Each trial is a single execution on the specified virtual target and shared Windows workstation.

For the original witness, GPU tick 148 chose curvature 1.40625 m⁻¹. The sampled request reached QNX as LW2 source 150. Command 87 approved 0.8002 m/s and 1.20324 m⁻¹, with TURN and STEER_LIMIT reasons. At actuator tick 153, measured forward speed was 0.79935 m/s and applied torque was +0.01323 N m per wheel. After the step the front-left joint measured 0.50727 rad against its QNX-derived target of 0.50773 rad. The startup failure, early stop and separate fault trial remain in the evidence set. [Native command join](audit.json) · [GPU execution log](native-2ms/cuda.txt)

## Running the experiment

Each archived run includes the exact compressed probe source matched to the SHA-256 recorded at launch. The offline reader also checks the CUDA kernel's recorded digest. New runs use the paced implementation from the current checkout.

Use the Windows Isaac 6.2 installation, passed target proof and ignored operator file described in [the Isaac setup](../../docs/ISAAC.md). Warp 1.17.0 is included with the verified distribution. Run from the repository root with a fresh output directory. No system CUDA toolkit or PyTorch package is needed.

```powershell
$kit = Join-Path $env:USERPROFILE 'isaac62/python.bat'
$target = Join-Path $env:LOCALAPPDATA 'LoadWise/qnx-vm/rover-8.0.6-v1/operator-local.json'
& $kit isaac_bridge/probe.py --stage results/isaac-feasibility/raised-offset-native.usda --profile raised_offset --policy adaptive --operator $target --proof results/native-recheck-20261124/proof01/proof.json --gpu-proposal --out build/gpu-turn-01
python -m isaac_bridge.gpu_proposal_audit results/gpu-proposal/native-2ms --out build/gpu-turn-audit.json
python -m isaac_bridge.gpu_proposal_audit results/gpu-proposal/paced-2ms --out build/gpu-paced-audit.json
python -m isaac_bridge.gpu_proposal_audit results/gpu-proposal/planner-stop-2ms --out build/gpu-stop-audit.json
python -m unittest isaac_bridge.test_gpu_proposal -v
```

Add `--planner-stop` to stop the actual CUDA worker thread while the native governor and physical integration remain running. This injection requests an orderly worker shutdown. The hard process-loss test for QNX is recorded separately in [Isaac feasibility](../../docs/ISAAC.md).

NVIDIA Warp 1.17.0 was bundled with the installed 6.2 release. The worker records the GPU device, kernel source digest and host dispatch-to-readback timings. These timings include CUDA launches, readback and host scheduling. The running code uses the pinned release. The online basics guide tracks the current stable version. [Warp 1.17.0 release](https://github.com/NVIDIA/warp/releases/tag/v1.17.0) · [Current Warp basics guide](https://nvidia.github.io/warp/stable/user_guide/basics.html) (consulted November 24, 2026).
