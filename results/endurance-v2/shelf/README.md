# Delivering a free parts case to two factory departments

Receiving A stores the 30 kg case on a shelf. Receiving B transfers it to a powered outfeed. The selected department controls the arrival trajectory, location of the stationary equipment and identity of the QNX unloading transaction.

| Department and trial | Physical case travel | Empty carrier retreat | Outcome |
|---|---:|---:|---|
| A · low shelf, 259 mm surface | 0.708 m | 0.750 m | Retained on the shelf |
| A · raised shelf, 679 mm surface | 0.709 m | 0.750 m | Retained on the shelf |
| B · low outfeed, 259 mm surface | 1.125 m | 0.750 m | Downstream position reached |
| A · shelf 90 mm too high | 0.000 m | 0.000 m | Height interlock held |
| B · outgoing lane physically occupied | 0.000 m | 0.000 m | Occupancy interlock held |

The B conveyor carried the box **0.418 m after the pusher cleared**. Its final speed measured 0.00135 m/s. The final A trials each recorded a 0.00981 m/s residual vertical velocity while supported. The acceptance limit was 0.035 m/s. The raw Gazebo solver produced contacts with the vehicle tray, pusher and receiver, then continued reporting receiver support after the carrier withdrew. The carrier had 31.64 kg modeled mass plus one separately instantiated 30 kg case. [Physical audit](review.json) · [Native permit and corruption checks](native-audit.json) · [Frozen acceptance criteria](plan.json)

## How the two stages join

The travel run drives to the selected receiving department with its case secured. The cargo-handling fixture uses the recorded terminal X, Y and heading. It resets the vehicle level and at rest, with the retainers released and steering initialized for a stationary transfer. The body inertia is recalculated after subtracting the rigid case and retracting the retainers. The new free body has the corresponding box inertia and no joint. Arrival and unloading form two linked physical runs. The source run, recorded QNX terminal command, poses, physical trace and registered workcell coordinates are saved in each `trial.json`.

Both stations sit 150 mm before their virtual stop lines. The shelf station registers at (5.45, 1.80) m and the conveyor at (5.45, 4.00) m. The receiver stays fixed to the mapped station as the rover departs. The original B travel archive predates named stations, so every B trace sample is checked against B's independently specified path length using measured arc position and remaining clearance. [Department geometry](../../../sim/factory_destinations.json) · [A trial and arrival provenance](raised/trial.json) · [B trial and arrival provenance](conveyor/trial.json)

The native QNX 8 process checks the dock, relative deck height and occupancy before permitting the finite 180 N station pusher. Positive transfer commands advance a prismatic joint. Its pad moves the cargo through solver contact. For B, the QNX interlock waits for sensed retention and pusher clearance before enabling outfeed. The host applies finite equivalent belt traction at the case bottom while the receiver's solver contact is fresh. Traction saturates at 0.22 times the case weight. The renderer can animate belt markings from that command. The physical plant represents belt action with tangential force and a supporting bed; it does not model individual driven roller rotation. The working shelf sits 1 mm below the locked tray.

Station transactions use synchronous 20 ms samples against 1 ms physical integration. This experiment tests transfer and admission. The [separate motion-governor termination test](../native/raised_offset-adaptive-loss/native.json) measures asynchronous fallback while the vehicle continues moving.

### Receiving B repeat

Two more sessions ran the same station ELF on QNX 8.0 x86-64 against independent Gazebo worlds. In the free-line repeat, command 443 at 8.84 s enabled 0.11 m/s outfeed. After the pusher cleared, the belt carried the free case 0.418389 m. Command 615 confirmed arrival at 12.28 s. With a queued crate, all 151 commands withheld both drives and the case travelled 0.000 m. Each experiment started from the same archived docked arrival with one incoming case. These trials measure individual transfers. Sustained multi-job throughput remains unmeasured. [Clear-line receipt](repeat-b/conveyor/receipt.json) · [Occupied-line receipt](repeat-b/occupied/receipt.json)

The operator page opens the original recording at its first belt permit. Select the occupied-line condition to inspect the first refusal. Both repeats retain their own raw packets and run IDs. Run the following from the repository root to join the repeated decisions to actuation and independently verify solver contacts.

```powershell
foreach ($case in 'conveyor','occupied') {
    python -m runtime.check_factory_handoff --folder results/endurance-v2/shelf/repeat-b --case $case --negative
    python -m gazebo_bridge.check_factory_shelf --dir results/endurance-v2/shelf/repeat-b --case $case
}
```

## Reproduce

From the repository root, the original journals and both phases can be checked without QNX, Gazebo or a GPU.

```sh
python -m gazebo_bridge.check_factory_shelf
python -m runtime.check_factory_handoff --negative --check
```

For physical acquisition, use the project's locked Gazebo installation and verified owner-local QNX connection. Build and deploy the station interlock before acquisition. Supply your own verified receipt paths. Each trial requires an unused output folder.

```powershell
$px = Join-Path $env:USERPROFILE 'AppData/Local/pixi/bin/pixi.exe'
$manifest = Join-Path $env:USERPROFILE 'AppData/Local/LoadWise/gazebo-harmonic/pixi.toml'
$cfg = Join-Path $env:LOCALAPPDATA 'LoadWise/qnx-vm/rover-8.0.6-v1/operator-local.json'
foreach ($case in 'low','raised','misaligned','conveyor','occupied') {
    & $px run --locked --manifest-path $manifest python -m gazebo_bridge.factory_shelf --case $case --out "build/my-shelf/$case" --owner-config $cfg --proof $proof --deployment $deployment --handoff-build $handoffBuild
}
Copy-Item results/endurance-v2/shelf/plan.json build/my-shelf/plan.json
python -m gazebo_bridge.check_factory_shelf --dir build/my-shelf --write
```

The [plant](../../../gazebo_bridge/factory_shelf.py), [independent free-body and contact audit](../../../gazebo_bridge/check_factory_shelf.py) and [native interlock](../../../runtime/factory_handoff.cpp) are versioned with these recordings.
