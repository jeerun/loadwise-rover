"""Build the offline shift review from the operator's registered browser downloads."""
import argparse
import gzip
import hashlib
import json
import math
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "operator_ui/static"
FLOOR = ROOT / "results/endurance-review/factory-square"
ROUTES = ROOT / "results/endurance-v2/square-dispatch"
PAGE = ROOT / "submission/Shift-Review.html"
EXAMPLES = {
    "two-truck": (FLOOR / "usability", "browser.json"),
    "first-delivery": (FLOOR / "first-delivery", "receipt.json"),
    "awaiting-placement": (FLOOR / "usability/pending-handoffs", "receipt.json"),
}


def check_pending_handoffs(log, receipt):
    """Bind the two pending orders to the controls and stock seen before the download."""
    if receipt["schema"] != "loadwise-pending-handoffs/1" or receipt["filename"] != "loadwise-shift-log.json":
        raise ValueError("Unrecognized pending-handoff capture")
    # This acquisition used the operator edition archived with the first-delivery film.
    film = json.loads((FLOOR / "first-delivery/receipt.json").read_bytes())
    if receipt["application_sha256"] != film["application"]["sha256"]:
        raise ValueError("The saved handoffs refer to another operator application")
    orders = log["orders"]
    observed = receipt["observed_orders"]
    if len(orders) != 6 or len(observed) != len(orders):
        raise ValueError("Expected six observed orders in the occupied-receiver example")
    for order, row in zip(orders, observed):
        timeline = order["timeline"]
        route = order["qnx"]
        actual = (order["order"], order["vehicle"], order["from"], order["to"], route["sequence"], route["decision"],
                  route["mode"], route["run_id"], timeline["requested_s"], timeline["arrived_s"],
                  timeline["placement_started_s"], timeline["placed_s"])
        if actual != tuple(row[k] for k in ("order", "vehicle", "from", "to", "seq", "decision", "mode", "run_id",
                                            "requested_at", "arrived_at", "placement_started_at", "placed_at")):
            raise ValueError("Saved order differs from the dispatch desk at capture")
    held = receipt["held_before_dispatch"]
    if (held["order"] != observed[4] or held["phase"] != "occupied" or held["disabled"] is not True
            or held["inventory_order"] != 1):
        raise ValueError("The first receiver was not already occupied before the second dispatch")
    rows = [(r["order"], r["vehicle"], r["phase"], r["disabled"]) for r in receipt["handoffs_at_capture"]]
    if sorted(rows) != [(5, "forklift-2", "occupied", True), (6, "forklift", "ready", False)]:
        raise ValueError("The map did not show one occupied and one ready handoff")
    stock = log["station_inventory"]
    if (stock != receipt["inventory_at_capture"] or [(s["order"], s["station"]) for s in stock] != [(1, "shipping")]
            or sorted((s["order"], s["station"]) for s in receipt["inventory_before_dispatch"])
            != [(1, "shipping"), (2, "packing")]):
        raise ValueError("The receiver stock does not match the observed transfer")
    blocked, ready = (order["timeline"] for order in orders[4:])
    times = [blocked["loaded_s"], blocked["arrived_s"], ready["requested_s"], ready["loaded_s"],
             ready["arrived_s"], log["captured_sim_s"]]
    if (any(type(t) not in (int, float) or not math.isfinite(t) or t < 0 for t in times) or times != sorted(times)
            or any(o["timeline"][key] is not None for o in orders[4:] for key in ("placement_started_s", "placed_s"))
            or [o["phase"] for o in orders] != ["placed", "placed", "arrived", "arrived", "arrived", "arrived"]
            or [o["manifest"]["cargo_id"] for o in orders] !=
            ["loaded-pallet", "loaded-pallet", "travel", "travel", "loaded-pallet", "loaded-pallet"]):
        raise ValueError("The available handoff did not follow the occupied arrival")


def verified_download(folder, receipt_name):
    original = (folder / "shift-log.json").read_bytes()
    receipt = json.loads((folder / receipt_name).read_bytes())
    if receipt_name == "browser.json":
        expected = receipt["shift_export"]["sha256"]
    else:
        expected = receipt["shift_log_sha256"]
    if hashlib.sha256(original).hexdigest() != expected:
        raise ValueError(f"Shift log differs from {folder.name}/{receipt_name}")
    log = json.loads(original)
    # The viewer needs orders and receiving inventory; machine states can be much larger.
    keys = ("schema", "clock", "source_map_sha256", "captured_sim_s", "orders", "station_inventory")
    example = {"log": {key: log[key] for key in keys}, "sha256": expected}
    if folder == EXAMPLES["awaiting-placement"][0]:
        check_pending_handoffs(log, receipt)
        example["observed_handoffs"] = [{key: row[key] for key in ("order", "phase", "disabled")}
                                        for row in receipt["handoffs_at_capture"]]
    return example


def check_recorded_routes(examples):
    report = json.loads((ROUTES / "report.json").read_bytes())
    journal = (ROUTES / "wire.json.gz").read_bytes()
    if report["mode"] != "QNX" or hashlib.sha256(journal).hexdigest() != report["wire_sha256"]:
        raise ValueError("The registered QNX route journal differs")
    by_sequence = {case["seq"]: case for case in report["cases"]}
    packets = {packet["case"]: packet for packet in json.loads(gzip.decompress(journal))}
    for example in examples.values():
        for order in example["log"]["orders"]:
            qnx = order["qnx"]
            evidence = qnx["evidence"]
            case = by_sequence[qnx["sequence"]]
            packet = packets[case["case"]]
            request = packet["request"].split()
            command = packet["command"].split()
            manifest = order["manifest"]
            order_route = (order["from"], order["to"], manifest["vehicle_kind"])
            if (order_route != (case["origin_station"], case["destination"], case["vehicle"])
                    or (manifest["vehicle_id"], manifest["station_id"]) != (order["vehicle"], order["to"])
                    or (qnx["mode"], qnx["run_id"], qnx["decision"]) != ("RECORDED_QNX", report["run_id"], case["decision"])):
                raise ValueError(f"Order {order['order']} refers to a different vehicle or route")
            seq = str(case["seq"])
            expected_request = ["LWSQ1", qnx["run_id"], report["site_sha256"], seq, case["vehicle"], case["origin"], order["to"]]
            expected_reply = ["LWSQ1", "C", qnx["run_id"], seq, qnx["decision"], evidence["reason"]]
            if request[:7] != expected_request or command[:6] != expected_reply:
                raise ValueError(f"Order {order['order']} disagrees with its QNX packet")
            measured = {
                "guest_decision_ns": int(command[-1]),
                "host_roundtrip_ns": packet["host_recv_ns"] - packet["host_send_ns"],
                "required_margin_m": case["required_margin_m"],
            }
            if qnx["decision"] == "ADMIT":
                measured.update(distance_m=float(command[6]), min_clearance_m=float(command[7]))
            for key, value in measured.items():
                if evidence[key] != value:
                    raise ValueError(f"Order {order['order']} has different recorded {key}")


def render():
    examples = {key: verified_download(*source) for key, source in EXAMPLES.items()}
    check_recorded_routes(examples)
    script = (STATIC / "shift_review_data.js").read_text(encoding="utf-8")
    if "</script" in script.lower():
        raise ValueError("Unexpected closing script element in the validator")
    template = (STATIC / "shift_review.html").read_text(encoding="utf-8")
    if template.count("@SHIFT_REVIEW_DATA@") != 1 or template.count("@SHIFT_REVIEW_VALIDATOR@") != 1:
        raise ValueError("The shift-review template requires the registered examples and validator")
    data = json.dumps(examples, separators=(",", ":"), ensure_ascii=True).replace("<", "\\u003c")
    return template.replace("@SHIFT_REVIEW_VALIDATOR@", script).replace("@SHIFT_REVIEW_DATA@", data).encode("utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="verify the checked-in HTML against its inputs")
    args = parser.parse_args()
    result = render()
    if args.check:
        if PAGE.read_bytes() != result:
            raise SystemExit("Regenerate submission/Shift-Review.html")
    else:
        PAGE.write_bytes(result)
    print(PAGE.name, len(result), "bytes", hashlib.sha256(result).hexdigest())
