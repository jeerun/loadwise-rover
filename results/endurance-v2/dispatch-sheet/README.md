# Execute an exported dispatch sheet

Open the offline factory dispatch desk in `submission/Mixed-Floor-3D.html`. Assign a machine, destination and aisle, then download the sheet. The portable command checks its survey and dispatch revisions, vehicle compatibility, source recordings, ordered gates, coordinates and distance against the repository.

```sh
python -m gazebo_bridge.dispatch_sheet /path/to/LoadWise-dispatch-sheet.json
```

The following selections have physical workcell runs on the main aisle.

| Assignment | Executable physical stage | Native authority |
|---|---|---|
| Forklift → Packing D pallet pickup | Approach the pallet from x = 14.35 m, insert the tines at x = 14.96 m and lift with a finite mast | Speed and steering |
| Carrier → Outbound E belt or shipping approach | Drive the locked 30 kg load from x = 23.35 m to the selected x = 29.20 or 39.60 m aisle gate | Speed, braking and steering |
| Carrier → Outbound E vehicle lift, 950 mm | Start at the boarding gate, drive up the 55 mm ramp, settle on four tires and raise the loaded vehicle 635 mm | Wheel approval, support checks and hoist target |
| Scout → Outbound E machine service | Approach the slot from (35.70, 0.20) m to (35.70, −2.00) m and hold inside the cabinets | Both balancing wheel torques |

The forklift sheet can show zero metres of aisle travel because it is assigned to its starting station. Its local insertion still moves the vehicle. The Scout's longer dispatch line includes travel to its service workcell. Its qualified physical stage covers the final approach with the line already set. The three jobs run sequentially in independent physical worlds and guest sessions.

Use the project Gazebo environment and verified QNX guest for physical execution. Build the Scout service executable with `python -m runtime.outbound_service_qnx --build` in a QNX SDP shell first. Substitute a private local configuration and a fresh output directory.

```sh
python -m gazebo_bridge.dispatch_sheet /path/to/LoadWise-dispatch-sheet.json --run --owner-config /path/to/private/operator-local.json --out build/my-dispatch
```

A sheet containing a planning-only job stops before beginning any physical work. Select a qualified machine explicitly with `--machine forklift`, `--machine endurance` or `--machine scout` to execute just that row. South-aisle selections remain planning-only.

The separate [vehicle-lift sheet](vehicle-lift/sheet.json) was downloaded from the offline browser and passed to the native runner. The sheet's 12.873 m aisle line leads to the workcell. Its physical stage begins at the boarding gate. The fresh guest session authorized 850 decisions and the loaded tray reached the 950 mm shelf plane. Raw files from a new run can be checked against the compact [execution receipt](vehicle-lift/receipt.json).

```sh
python -m gazebo_bridge.dispatch_sheet results/endurance-v2/dispatch-sheet/vehicle-lift/sheet.json --check --negative
```

The [browser sheet](sheet.json), [execution results](receipt.json) and [per-job native and physical receipts](witness/) are the compact handoff. This portable check validates the input and output bindings and tries invalid schedules.

```sh
python -m gazebo_bridge.dispatch_sheet results/endurance-v2/dispatch-sheet/sheet.json --check --negative
```

To validate every command and pose again after executing your own sheet, pass `--receipt build/my-dispatch/receipt.json --raw build/my-dispatch` with `--check`. Each fresh run's raw wire and solver output remain under its own directory. The compact handoff contains their hashes and audited outcomes.
