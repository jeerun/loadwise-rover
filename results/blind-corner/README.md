# Can a mapped slow zone protect a loaded forklift at a blind crossing?

At a crossing with only 0.45 m of observation range, the ordinary approach brought both fork tines into contact with the moving cart. Capping the nominal approach speed at 0.40 m/s let the forklift stop and keep 219.3 mm between the loaded assembly and the cart. The cart still crossed directly in front of the forklift. The same restriction cost 3.80 seconds when the aisle was clear. All times below use the Gazebo simulation clock. [Experiment plan](plan.json) · [Machine-readable audit](audit.json)

| Cart | Nominal approach | Speed at detection | Closest forward gap during overlap | Gazebo cart contact | Docking time |
|---|---|---:|---:|---|---:|
| Crossing | Ordinary, 0.85 m/s | 0.850 m/s | 0.0485 mm | Both tines | Mission failed |
| Crossing | Mapped, 0.40 m/s | 0.400 m/s | 219.3 mm | No events | 26.42 s |
| Parked | Ordinary, 0.85 m/s | — | No lateral overlap | No events | 19.52 s |
| Parked | Mapped, 0.40 m/s | — | No lateral overlap | No events | 23.32 s |

Each row is a fresh 2 ms Gazebo Sim 8 / DART trial running the same governor binary on a QNX 8.0.0 x86_64 guest. Across the four rows the guest returned 8,034 speed and steering replies. Each policy received observations from its own trajectory. Moving and parked trials used the same visibility limit, 89 kg loaded assembly with a 30 kg box, high fork, 20 ms control interval, 80 ms speed-command delay, braking model and docking criteria. The cap changed only the host planner's nominal input while carrying on mapped route stations 0.95–4.00 m. QNX returned the final speed and curvature. [Moving ordinary](qnx-blind-ordinary/mission.json) · [Moving mapped](qnx-blind-zoned/mission.json) · [Parked ordinary](qnx-clear-ordinary/mission.json) · [Parked mapped](qnx-clear-zoned/mission.json)

### The cart crossed while the forklift waited

On the ordinary approach, the vehicle detected the cart at 10.12 s and crossed the 120 mm reserve at 10.58 s. Gazebo reported three positive solver contacts on the two tines starting at 11.036 s. The smallest separation sampled at 50 Hz was still 0.0485 mm. The finer contact stream captured what the pose sampling missed. The run ended at 11.08 s with its load retained and the mission incomplete. [Raw contact evidence](qnx-blind-ordinary/contacts.json) · [Sensor positive control](../crossing/contact-witness/witness.json)

With the mapped approach, the first changed QNX reply arrived at 9.44 s, the wheel target changed at 9.52 s, and both the observed velocity and the speed reconstructed from successive poses diverged at 9.54 s. The vehicle detected the cart at 10.50 s. QNX first reduced the target for the crossing at 10.60 s, the first reduced target reached the actuator at 10.68 s, and the vehicle stopped at 11.36 s after travelling 225 mm from detection. The cart and loaded assembly overlapped laterally **inside observation range for 110 samples, from 10.50 to 12.68 s**. Their centerlines approached the same crossing while the rover maintained the reserve. After five clear observations at 13.92 s, speed rose above 0.05 m/s at 14.04 s. The nominal request rose above the cap downstream at 19.78 s. The load remained supported through docking. [Tick trace](qnx-blind-zoned/trace.csv) · [Independent guest receipt](qnx-blind-zoned/native-session/native.json)

The mapped and ordinary cart positions agreed to within 0.01 mm before the first solver contact. With the cap enabled, encountering the moving cart added 3.10 s relative to the matched parked run. The ordinary moving trial failed, so it has no valid docking-time comparison. QNX reported 49 infeasible replies during the ordinary crossing hold and zero during the mapped crossing hold. The mapped mission later received nine infeasible replies on its dock approach. [Policy-pair and reason checks](audit.json)

### Reproduce the result

From the repository root, run this tested Python standard-library command. It resolves each 2 ms native stream to its guest and binary, checks both speed and steer exchanges, reconstructs the delayed wheel target and validates the timing against per-link poses. It decodes solver packets, recomputes signed projected gaps from SDF collision corners and rejects a deliberately falsified speed request. The four independent 1 ms host runs reproduced the docking times and contact classifications. The mapped moving minimum was 219.2 mm at 1 ms. [Host sensitivity run](host-blind-zoned-1ms/mission.json)

```sh
python gazebo_bridge/check_blind_corner.py --check
```

The 0.45 m case came from the earlier visibility search and was used to design this countermeasure. These results cover one box, fixed cart timing, one flat route and a declared map. The separation measurement is an axis-aligned projection of recorded collision geometry; the independent contact evidence comes from the cart body’s Gazebo sensor. The experiment uses an idealized visibility gate and simulated dynamics. Cart timing variation, map error, perception noise and physical hardware remain open evaluations. [All visibility search attempts](../crossing/search/search.json)
