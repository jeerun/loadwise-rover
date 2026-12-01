"""Build the operator's QNX responsibility index from the archived experiment records."""
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
from urllib.parse import urlsplit


@dataclass(frozen=True)
class Entry:
    id: str
    title: str
    record: str                 # Relative to results/
    decision: str
    host: str
    measurement: str            # Formatted from this record at export time
    replay: str = ""            # Relative to submission/
    guide: str = ""             # Repository-relative, otherwise use the adjacent README
    run: str = ""               # Optional dot-separated key of a single recorded run
    extra: str = ""             # Second results file when figures come from two records


V2 = "endurance-v2/"
# The registered LWFC run the Factory Control page replays (operator_ui/export_factory_control.py RUN).
LWFC_RUN = "lwfc/shift-a-20261201t124203z/"

GROUPS = (
    ("factory-control", "Factory control (LWFC)", (
        Entry("lwfc-shift", "A registered factory shift on a supervised process set", LWFC_RUN + "check.json",
              "lwfc_super starts and supervises lwfc_traffic, three lwfc_cell processes, lwfc_gw and lwfc_statusd. "
              "lwfc_traffic grants every vehicle corridor and GO, HOLD or STOP permit and keeps a write-ahead journal; "
              "the cells run the Shipping F door, West lift and Production B conveyor interlocks.",
              "A host kinematic plant moves the five vehicles, the door, the lift and the conveyor only under the QNX "
              "leases; it is not physics. One VirtualBox QNX 8.0.0 virtual machine, not hardware. The checker uses host "
              "records and the journal, never the controller's verdicts.",
              "In registered run {r[run_id]} the independent checker recorded {r[verdict]}: {r[checks][orders][done]} of "
              "{r[checks][orders][orders]} orders done, minimum disc gap {r[checks][separation][min_gap_m]} m, fleet at rest "
              "{r[checks][estop][fleet_at_rest_after_ms]} ms after the ESTOP was sent. {batches}",
              "Factory-Control.html#incident", guide="runtime/lwfc/README.md", extra=LWFC_RUN + "run.json"),
    )),
    ("dispatch", "Routes and traffic", (
        Entry("factory-routes", "Factory route admission", V2 + "square-dispatch/report.json",
              "Choose a route or hold the vehicle using its width, gate state and available aisles.",
              "The public map reuses recorded decisions and schedules the five vehicles locally. A presenter can request a fresh route on the local QNX bridge.",
              "Across {route_count} recorded requests, the guest admitted {r[counts][ADMIT]} and held {r[counts][HOLD]}.",
              "Fleet-Orders.html", extra=V2 + "square-dispatch-live/receipt.json"),
        Entry("passing-bay", "Two-car passing bay", V2 + "traffic/comparison.json",
              "Assign priority, a lane and bounded speed targets to two approaching carriers.",
              "Gazebo advances both loaded vehicles in one mapped aisle and measures clearance.",
              "Both docked in {r[records][rolling-pass][makespan_s]:.2f} s using the passing bay, versus "
              "{r[records][hold-release][makespan_s]:.2f} s with hold and release."),
        Entry("shipping-door", "Shipping door and latch", V2 + "shipping-door/native-audit.json",
              "Coordinate the shutter, upper lock and vehicle entry. Reopen on curtain obstruction.",
              "Gazebo models the shutter, pin, moving vehicle and independent test bar.",
              "The obstruction triggered reopening at {r[runs][obstruction][first_phase_s][REOPEN]:.2f} s. "
              "A mechanical jam produced {r[runs][jammed][phase_counts][JAM_HOLD]:,} hold replies.",
              "Shipping-F.html"),
        Entry("ground-freight", "Loaded ground delivery", V2 + "ground-freight/audit.json",
              "Authorize a load at its bay, govern approach speed and permit release at Shipping F.",
              "A finite host model moves the vehicle and supplies a scripted doorway occupancy signal.",
              "QNX permitted release of the {r[load_kg]:g} kg pallet at {r[cases][clear][release_s]:.2f} s with a clear "
              "doorway and {r[cases][occupied][release_s]:.2f} s after the obstruction.",
              "Ground-Freight.html"),
        Entry("west-freight-transfer", "Hold a loose pallet while the conveyor runs", V2 + "west-freight-transfer/report.json",
              "Keep PT1 at Shipping F until its named pallet is restrained. An independent QNX process controls the Production B line.",
              "The host advances the ground carrier, pusher and belt with finite speed changes. Restraint and contact switches are simulated inputs.",
              "Production B received its case at {r[cases][restraint_hold][events][companion_received][time_s]:.2f} s. "
              "PT1 accepted the {r[gross_kg]:g} kg pallet at {r[cases][restraint_hold][events][load_accepted][time_s]:.2f} s "
              "and reached West at {r[cases][restraint_hold][events][at_west][time_s]:.2f} s. The clear delivery took "
              "{r[cases][clear][events][at_west][time_s]:.2f} s.", "West-Transfer.html",
              extra=V2 + "west-freight-transfer/native.json"),
        Entry("packing-passage", "Loaded carrier through packing", V2 + "portal-fleet/report.json",
              "Approve steering and drive for the active carrier over a cable cover and onto a raised deck.",
              "Gazebo models four loaded carriers together. Three stay parked during this delivery.",
              "The active carrier travelled {r[travel_m]:.2f} m. Its tail cleared the opening at "
              "{r[crossing_rear_clear_s]:.2f} s.", "Packing-Fleet.html"),
        Entry("blind-crossing", "Forklift at a blind crossing", "blind-corner/audit.json",
              "Limit the forklift's requested motion on the mapped approach and yield to observed cross traffic.",
              "The host supplies a simulated visibility range and cart motion. Gazebo checks contact.",
              "With the cart parked, the capped approach cost {r[countermeasure_results][qnx][parked_zone_docking_cost_s]:.2f} s. "
              "With a crossing cart, it stopped and subsequently docked."),
    )),
    ("handling", "Lifting and workstations", (
        Entry("shipping-pallet-matrix", "Retrieve a pallet by rack, tier and bay", V2 + "shipping-pallet-matrix/report.json",
              "Resolve the addressed world, command finite drive and lift forces, and wait for measured rack clearance before lowering the load to travel height.",
              "Gazebo measures a separately free pallet and carton, four rolling wheel contacts, both fork contacts and the receiving rails. Each address starts a separate aligned trial.",
              "The QNX guest issued {decisions:,} replies in {addresses} independent address trials. "
              "{parked} ended with the forklift parked after release. The highest measured mast travel was {peak:.3f} m.",
              "Pallet-Rack.html?carton=F-N2-L3-B5&view=carry", run="cases.F-N2-L3-B5.run_id", extra=V2 + "shipping-pallet-matrix/F-N2-L3-B5/native.json"),
        Entry("shipping-pallet", "Lift a separately supported carton from the intact rack", V2 + "shipping-pallet-pick/report.json",
              "Check the pallet pocket and carton support, limit wheel and mast forces, then release only after the receiver takes the pallet.",
              "The guest received separate poses for the carton and pallet. Gazebo measured the changing contacts at the full timber board, both tines and receiving rails. This layout moves the manifest table south to open the bay.",
              "A free {r[cases][native][carton_mass_kg]:g} kg carton rode on a separate {r[cases][native][pallet_mass_kg]:g} kg pallet for "
              "{r[cases][native][measured_horizontal_travel_m]:.3f} m. The same native executable held the bare carton on the original board.",
              "Shipping-Forklift.html", run="cases.native.run_id", extra=V2 + "shipping-pallet-pick/native/native.json"),
        Entry("shipping-forklift", "Drive a forklift to the selected carton", V2 + "shipping-mobile-pick/report.json",
              "Admit the selected shelf and aisle, then use wheel and fork contact to govern drive and mast forces through pickup, reverse carry and release.",
              "The QNX 8.0 x86-64 guest sent both effort commands every 20 ms of simulation. Gazebo applied wheel torque and mast force and measured the free carton at its receiving rails.",
              "The forklift carried the {r[cases][native][carton_mass_kg]:g} kg carton from B1 and B5 in separate trials. "
              "Their measured horizontal displacements were {r[cases][native][measured_horizontal_travel_m]:.3f} and "
              "{r[cases][native-east][measured_horizontal_travel_m]:.3f} m. The guest also held the flat shelf, blocked aisle and upper shelf.",
              "Shipping-Forklift.html", run="cases.native.run_id", extra=V2 + "shipping-mobile-pick/native/native.json"),
        Entry("shipping-pick", "Retrieve a selected Shipping F carton", V2 + "shipping-pick/report.json",
              "Check the slot and fork opening, then command reach and mast force through insertion, lift, withdrawal and placement.",
              "A QNX 8.0 x86-64 guest controlled the guided fork station. Gazebo applied both forces and measured contact on the free carton, tines and receiver.",
              "The {r[cases][native][carton_mass_kg]:g} kg carton travelled {r[cases][native][measured_horizontal_travel_m]:.3f} m onto the receiver. "
              "The same guest executable held insertion for all {r[cases][native-flat][phase_counts][CLEARANCE_HOLD]:,} flat-shelf decisions.",
              "Shipping-Pick.html", run="cases.native.run_id", extra=V2 + "shipping-pick/native/native.json"),
        Entry("twin-lifts", "Two forklift masts", V2 + "twin-forklift/report.json",
              "Compute an independent lift force for each parked forklift from a shared observation.",
              "Gazebo applies both commands to the two masts and measures two free 33 kg pallets.",
              "Both rose together for {r[cases][native][longest_simultaneous_loaded_ascent_s]:.2f} s. "
              "With B displaced, B stayed down through {r[cases][native-offset][source_samples]:,} decisions while A lifted.",
              "Twin-Lifts.html"),
        Entry("shelf-outfeed", "Shelf and conveyor release", V2 + "shelf/review.json",
              "Permit the pusher after checking dock height and occupancy. Enable the outfeed after the pusher clears.",
              "Gazebo applies finite belt traction and measures receiver contact with the free case.",
              "The outfeed moved the case another {r[records][conveyor][belt_only_transport_m]:.3f} m. "
              "The blocked receiver allowed {r[records][occupied][case_displacement_m]:.1f} m of transfer.",
              "index.html#conveyor"),
        Entry("floor-lift", "Whole-vehicle lifting platform", V2 + "floor-lift/report.json",
              "Authorize boarding, settling and lifting after checking wheel support and shelf reach.",
              "Gazebo applies finite forces to wheels and hoist. The cargo stays on the vehicle.",
              "The tray reached {r[runs][nominal][terminal_tray_top_m]:.3f} m. The "
              "{r[runs][too-high][requested_height_m]:.2f} m request was refused.", "Mixed-Floor-3D.html#lift"),
        Entry("tooling-arm", "Tooling arm grip and release", V2 + "outbound-arm/report.json",
              "Permit lateral travel after the part is gripped and clear. Permit release over the receiving nest.",
              "The host drives the six joint servos. Gazebo measures contact on both jaws.",
              "With a jaw stuck open, the guest denied {r[runs][native-clamp-open][blocked_attempts]:,} "
              "movement requests. The part stayed at its source.", "Mixed-Floor-3D.html#arm",
              run="runs.native-clamp-open.run_id"),
        Entry("battery-exchange", "Battery exchange and departure", V2 + "mobile-battery/report.json",
              "Sequence the pack exchange and govern the carrier leaving the dock. Check the replacement ID.",
              "Gazebo models two free packs and their contacts. Identification and electrical signals are simulated.",
              "The matched pack allowed {r[cases][native][onward_m]:.3f} m of onward travel. A wrong ID "
              "produced {r[cases][native-wrong-id][refused_samples]:,} hold samples.", "Mobile-Battery.html"),
    )),
    ("rail", "Freight rail", (
        Entry("rail-loading", "Load the parked railcar", V2 + "freight-berth/audit.json",
              "Permit lift, feed, retraction and empty return after checking deck alignment and load support.",
              "Gazebo models a free 120 kg pallet and the fixed receiver at the west berth.",
              "The pallet moved {r[cases][native][x_travel_m]:.3f} m across the joint onto the "
              "{r[cases][native][final_xyz_m][2]:.2f} m deck.", "Freight-Loading.html", run="cases.native.run_id"),
        Entry("rail-roller-zones", "Index pallets into P3, P2 and P1", V2 + "freight-berth/roller-zones/audit.json",
              "Command roller speed toward the selected bay, wait for the restraint switch, and withhold travel through occupied positions.",
              "The QNX guest governed a finite one-axis roller model. The host screened the carton dimensions. Support, restraint and berth-lock switches were supplied inputs.",
              "The mixed-stock run secured {weights} kg gross in loading order. Of {samples} replies, {refused} withheld motion for injected faults. Peak roller speed was {peak:.3f} m/s.",
              "Roller-Commands.html", guide="results/endurance-v2/freight-berth/README.md",
              extra=V2 + "freight-berth/roller-zones/native.json"),
        Entry("rail-transfer", "Shuttle movement and berth release", V2 + "rail-transfer/audit.json",
              "Set signed speed limits, hold for an occupied block or overload, and release at the destination.",
              "The host integrates longitudinal position and applies finite braking, including after transport loss.",
              "The guest issued {r[native_decisions]:,} decisions across eight scenarios. Eastbound berth "
              "release came at {r[cases][eastbound][first_release_s]:.2f} s.", "Factory-Square.html#rail"),
        Entry("rail-bend", "Curve braking and speed limit", V2 + "rail-curve/audit.json",
              "Reduce speed before the lead bogie reaches the bend and maintain the limit until the rear clears.",
              "The host reconstructs the railcar and both bogies on the surveyed track.",
              "On the northbound run, speed peaked at {r[cases][corner_north][max_speed_while_bogie_on_arc_mps]:.3f} m/s "
              "with a bogie in the bend. Berth release came at {r[cases][corner_north][first_release_s]:.2f} s.",
              "Factory-Square.html#rail-bend"),
    )),
    ("vehicles", "Vehicle motion and balance", (
        Entry("cargo-governor", "Cargo-dependent motion limits", V2 + "native/review.json",
              "Approve speed, steering curvature and longitudinal acceleration for a declared load configuration.",
              "The host proposes a path and applies bounded wheel efforts. Gazebo measures motion on each run.",
              "The raised-offset Endurance with a {r[records][raised_offset-adaptive][case_kg]:g} kg case "
              "docked in {r[records][raised_offset-adaptive][duration_s]:.2f} s with the adaptive policy.",
              guide="docs/ENDURANCE_NATIVE.md", run="records.raised_offset-adaptive.run_id"),
        Entry("policy-takeover", "Switch a moving rover to adaptive control", "takeover-native/three-outcomes.json",
              "Switch the motion policy at the specified control tick and return speed and steering for that observation.",
              "The host supplies the takeover schedule. Gazebo applies queued speed commands and measures the final outcome.",
              "In matched trials the rover docked with a switch at {switches[earlier_1][activation_s]:.2f} s, "
              "crossed the terminal line at the {switches[middle_1][activation_s]:.2f} s setting, and rolled "
              "at the {switches[later_1][activation_s]:.2f} s setting."),
        Entry("scout-recovery", "Two-wheel balance and self-righting", "scout-native/audit.json",
              "Command both wheel torques and the recovery levers through a fall and a return to balance.",
              "The host actuates the hands and hinges. Gazebo measures whether the body holds upright.",
              "At a 1 ms solver step, the lever run regained balance at {r[runs][lever-1ms][events][recovered_s]:.2f} s "
              "from trial start. It used {r[runs][lever-1ms][native_replies]:,} replies.",
              run="runs.lever-1ms.session_id"),
        Entry("scout-carry", "Scout pickup, carry and place", "shoulder-transfer/native/review.json",
              "Approve wheel torque, grip, lift, travel and release between two work stands.",
              "Gazebo applies the joint forces and records when the receiver alone supports the 1 kg case.",
              "The free case travelled {r[nominal][physical][metrics][case_transport_m]:.3f} m. The Scout "
              "then withdrew {r[nominal][physical][metrics][axle_withdrawal_m]:.3f} m.",
              "Industrial-Scout.html#native-transfer", "results/shoulder-transfer/QNX.md", "nominal.run_id"),
        Entry("thresholds", "Wheel torque over floor steps", "industrial-steps/native-10mm/review.json",
              "Compute left and right balancing torques while the unloaded Scout climbs and descends steps.",
              "Gazebo resolves tire and tread contacts. The host holds the unused limbs in neutral poses.",
              "The guest sent {r[commands]:,} paired commands over three {r[riser_m]:.2f} m rises and "
              "the matching descent.", guide="results/industrial-steps/README.md"),
        Entry("airborne-wheels", "Wheel torque during a powered hop", "industrial-linear-hop/native/review.json",
              "Set both wheel torques to zero when measured clearance puts both tires above the 2 mm threshold.",
              "Host-controlled linear feet propel the unloaded prototype. Gazebo measures contact, flight and landing.",
              "The guest issued {r[native_airborne_coast_samples]} coasting commands in "
              "{r[paired_wheel_decisions]} decisions. The whole vehicle was airborne for "
              "{r[full_vehicle_airborne_s]:.3f} s.", guide="results/industrial-linear-hop/README.md"),
        Entry("grade-leveling", "Axle leveling on a grade", "leveling-climb-native/comparison.json",
              "Command separate front and rear axle displacement references from measured wheel elevations.",
              "The host commands wheel torque and actuates the axles after a finite delay.",
              "At the 2 ms step, uphill RMS pitch was {r[runs][active-2ms][grade_rms_pitch_deg]:.3f}° "
              "with active leveling and {r[runs][locked-2ms][grade_rms_pitch_deg]:.2f}° with locked axles.",
              guide="docs/AXLE_REFERENCE.md"),
        Entry("gpu-approval", "Review a GPU steering proposal", "gpu-proposal/audit.json",
              "Bound the speed and curvature proposed by the GPU before the steering and drive command takes effect.",
              "The RTX 5080 searches steering candidates. Isaac Sim / PhysX measures this separate short turn.",
              "Native command {r[example][native_command_seq]} reduced the request from "
              "{r[example][requested_speed_mps]:.2f} to {r[example][approved_speed_mps]:.3f} m/s."),
    )),
    ("platform", "QNX services, timing and faults", (
        Entry("native-ipc", "Timer-driven governor and bounded IPC", "native-recheck-20261124/proof02/proof.json",
              "A monotonic timer pulse releases the governor. The receiver calls MsgSend, the governor calls "
              "MsgReceive and MsgReply, and TimerTimeout bounds their exchange.",
              "The network host observes replies and applies a command only while its independent lease is valid.",
              "With a {r[timing][guest_period_requested_ms]} ms target, a measured route had a "
              "{extra[packet_timing][governor_elapsed_period_ms][p50]} ms median and "
              "{extra[packet_timing][governor_elapsed_period_ms][max]} ms maximum between commands.",
              guide="results/native-recheck-20261124/README.md", extra="qnx-route-observer/trials/mission/receipt.json"),
        Entry("status-service", "Status device and system log", "scout-interference/audit.json",
              "Expose the last decision through the /dev/loadwise/scout resource manager, devctl, shared memory and slog2.",
              "Registered traces are replayed on the guest with readers, interference and injected service faults.",
              "Across {r[runs]} guest runs, all {matched_replies:,} returned replies matched the reference. "
              "The stalled-governor runs ended early."),
        Entry("boot-privileges", "Service startup and process privileges", "scout-boot/audit.json",
              "Start the status service during boot. Drop identity and lock process-manager abilities before replay.",
              "A separate experimental VM image was built for this test. An enforced policy image did not finish booting.",
              "The status server appeared {r[image][status_server_started_after_boot_s]:.2f} s after boot "
              "in the working image."),
        Entry("model-binding", "Model identity and rearm", V2 + "native-model-rejection.json",
              "Match the physical model digest before admitting motion. Rearm only on a fresh generation and valid samples.",
              "The host checks the same identity again at actuation and tracks the source sample's lease.",
              "In the mismatched-model probe, witness {r[witnesses][0][source_seq]} received "
              "{r[witnesses][0][reason]} and a {r[witnesses][0][target_mps]:.1f} m/s target.",
              guide="docs/ENDURANCE_NATIVE.md"),
        Entry("producer-loss", "Motion authority after controller loss", "qnx-route-observer/audit.json",
              "Supply time-limited motion authority until the native producer is terminated.",
              "The host expires the command, keeps physics advancing and applies finite braking.",
              "The governor was terminated at {r[producer-loss][outcome][kill_mps]:.3f} m/s. The host "
              "recorded expiry {r[producer-loss][outcome][expiry_after_stop_request_host_ms]:.1f} ms after the request.",
              run="producer-loss.run_id"),
        Entry("thread-observer", "Per-thread CPU observation", "qnx-route-observer/audit.json",
              "A guest observer reads thread states and CPU clocks for the governor and network receiver.",
              "The observation window includes host plant setup. Figures cover TID 1 of two processes in this VM run.",
              "Over {r[mission][threads][governor][route][guest_wall_ms]:,.1f} ms, their CPU clocks advanced "
              "{r[mission][threads][governor][route][tid_cpu_ms]:.2f} and "
              "{r[mission][threads][receiver][route][tid_cpu_ms]:.2f} ms respectively.", run="mission.run_id"),
    )),
)


def build_coverage(root: Path) -> dict:
    """Count the named responsibilities once. Keep each result within its source experiment."""
    groups = []
    identifiers = set()
    for group_id, title, entries in GROUPS:
        items = []
        for entry in entries:
            if entry.id == "shipping-pallet-matrix" and not (root / "submission/Pallet-Rack.html").exists():
                continue
            if entry.id in identifiers:
                raise ValueError(f"Duplicate QNX responsibility {entry.id}")
            identifiers.add(entry.id)
            path = Path("results") / entry.record
            guide = Path(entry.guide) if entry.guide else path.with_name("README.md")
            sources = []
            files = [(path, "Measurement record"), (guide, "Experiment notes")]
            if entry.extra:
                files.append((Path("results") / entry.extra, "Companion record"))
            values = {}
            for relative, label in files:
                content = (root / relative).read_bytes().replace(b"\r\n", b"\n")
                sources.append({"path": relative.as_posix(), "label": label,
                                "sha256_lf": hashlib.sha256(content).hexdigest()})
                if relative.suffix == ".json":
                    values["r" if relative == path else "extra"] = json.loads(content)
            record = values["r"]
            if entry.id == "west-freight-transfer":
                from runtime.check_west_freight import review
                if review((root/path).parent) != record:
                    raise ValueError("PT1 and conveyor results differ from the two native journals")
            if entry.id == "rail-roller-zones":
                from runtime.rail_loading_zones import audit
                if audit((root/path).parent) != record:
                    raise ValueError("The roller entry differs from its original native journals")
                mixed=record["three_cartons_on_freight_carriers"]
                values.update(weights=", ".join(f"{item['gross_kg']:g}" for item in mixed["secured"]),
                              samples=mixed["checked_replies"],refused=sum(mixed["refusals"].values()),
                              peak=mixed["max_speed_mps"])
            if entry.id == "shipping-pallet-matrix":
                guest, cases = values["extra"], record["cases"]
                slots={f"F-N{rack}-L{tier}-B{bay}" for rack in (1,2) for tier in (1,2,3) for bay in range(1,6)}
                if not (set(cases)==slots and len({c["run_id"] for c in cases.values()})==len(slots)
                        and len({c["world_sha256"] for c in cases.values()})==len(slots)
                        and guest["run_id"]==cases["F-N2-L3-B5"]["run_id"]
                        and guest["world_sha256"]==cases["F-N2-L3-B5"]["world_sha256"]
                        and guest["status"]=="complete" and guest["guest_identity"]["release"]=="8.0.0"
                        and guest["guest_identity"]["processor"]=="x86_64" and all(
                            c["mode"]=="QNX" and c["slot"]==slot and c["control_elf_sha256"]==guest["guest_elf_sha256"]
                            for slot,c in cases.items())):
                    raise ValueError("The pallet rack needs a native trial bound to every registered address")
                parked=[c for c in cases.values() if c["phases"][-1]=="PARKED"]
                values.update(decisions=sum(c["samples"] for c in cases.values()),addresses=len(cases),parked=len(parked),
                              peak=max(c["maximum_measured_mast_m"] for c in parked))
            if entry.id == "shipping-pallet":
                loaded, bare = (record["cases"][k] for k in ("native","native-bare"))
                guest = values["extra"]
                if not (guest["mode"] == loaded["mode"] == bare["mode"] == "QNX" and guest["status"] == "complete" and
                        guest["run_id"] == loaded["run_id"] and bare["run_id"] != loaded["run_id"] and
                        loaded["world_sha256"] == guest["world_sha256"] and
                        loaded["control_elf_sha256"] == bare["control_elf_sha256"] == guest["guest_elf_sha256"] and
                        loaded["phases"][-1] == "PARKED" and bare["phases"] == ["CLEARANCE_HOLD"]):
                    raise ValueError("Original rack comparison differs from the two native trials")
            if entry.id == "shipping-forklift":
                guest = values["extra"]
                expected = {"native":"PARKED","native-east":"PARKED","native-flat":"CLEARANCE_HOLD",
                            "native-blocked":"AISLE_HOLD","native-upper":"HEIGHT_HOLD"}
                cases = record["cases"]
                if not (guest["mode"] == "QNX" and guest["status"] == "complete" and
                        guest["guest_identity"]["release"] == "8.0.0" and guest["guest_identity"]["processor"] == "x86_64" and
                        cases["native"]["run_id"] == guest["run_id"] and cases["native"]["world_sha256"] == guest["world_sha256"] and
                        len({cases[key]["run_id"] for key in expected}) == len(expected) and
                        all(cases[key]["phases"][-1] == phase and cases[key]["mode"] == "QNX" and
                            cases[key]["control_elf_sha256"] == guest["guest_elf_sha256"] for key,phase in expected.items())):
                    raise ValueError("Wheeled carton results do not identify five registered native trials")
            if entry.id == "shipping-pick":
                placed, held = (record["cases"][key] for key in ("native","native-flat"))
                guest = values["extra"]
                if not (placed["transferred"] and not held["transferred"] and
                        held["phase_counts"] == {"CLEARANCE_HOLD":held["samples"]} and
                        placed["mode"] == held["mode"] == guest["mode"] == "QNX" and
                        guest["guest_identity"]["system"] == "QNX" and guest["guest_identity"]["release"] == "8.0.0" and
                        guest["guest_identity"]["processor"] == "x86_64" and guest["status"] == "complete" and
                        placed["run_id"] == guest["run_id"] and placed["world_sha256"] == guest["world_sha256"] and
                        placed["control_elf_sha256"] == held["control_elf_sha256"] == guest["guest_elf_sha256"]):
                    raise ValueError("Shipping F results do not identify a matched native pair")
            if entry.id == "factory-routes":
                values["route_count"] = len(record["cases"])
                if sum(record["counts"].values()) != values["route_count"]:
                    raise ValueError("Route decision count differs from the case record")
            if entry.id == "status-service":
                conditions = record["conditions"].values()
                if not all(c["every_reply_equal_to_recorded"] for c in conditions):
                    raise ValueError("A status-service reply differs from its reference")
                values["matched_replies"] = sum(sum(c["replies"]) for c in conditions)
            if entry.id == "policy-takeover":
                values["switches"] = {case["directory"]: case for case in record["cases"]}
            if entry.id == "lwfc-shift":
                from operator_ui.lwfc_registered import batches, summary
                found = batches(root)
                run_json = values["extra"]
                if not (record["run_id"] == run_json["run_id"] and run_json["purpose"] == "registered guest run"
                        and record["checks"]["registration"]["ok"] and run_json["controller"]["identity"]["system"] == "QNX"
                        and any(r["run"] == record["run_id"] for b in found for r in b["runs"])):
                    raise ValueError("The LWFC entry must cite a registered QNX guest run of a whole batch")
                values["batches"] = "Every registered run: " + " ".join(summary(found))
            row = {"id": entry.id, "title": entry.title, "decision": entry.decision, "host": entry.host,
                   "measurement": entry.measurement.format(**values), "sources": sources}
            if entry.replay:
                if not (root / "submission" / urlsplit(entry.replay).path).is_file():
                    raise ValueError(f"Missing {entry.replay}")
                row["replay"] = entry.replay
            run = record
            if entry.run:
                for key in entry.run.split("."):
                    run = run[key]
                row["run_id"] = run
            elif record.get("run_id"):
                row["run_id"] = record["run_id"]
            items.append(row)
        groups.append({"id": group_id, "title": title, "items": items})
    return {"groups": groups}
