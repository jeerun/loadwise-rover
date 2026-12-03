"""Build the offline shift review from the operator's registered browser downloads."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "operator_ui/static"
FLOOR = ROOT / "results/endurance-review/factory-square"
ROUTES = ROOT / "results/endurance-v2/square-dispatch"
PAGE = ROOT / "submission/Shift-Review.html"
EXAMPLES = {
    "two-truck": (FLOOR / "usability", "browser.json"),
    "first-delivery": (FLOOR / "first-delivery", "receipt.json"),
}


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
    return {"log": {key: log[key] for key in keys}, "sha256": expected}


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
