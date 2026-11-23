"""Exercise the real operator HTTP server with the checked-in evidence and host build."""

import io
import gzip
import json
from pathlib import Path
import sys
import tempfile
import threading
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from operator_ui import server


def main():
    with server.Console(("127.0.0.1", 0)) as http:
        thread = threading.Thread(target=http.serve_forever, daemon=True)
        thread.start()
        base = f"http://127.0.0.1:{http.server_port}"

        def get(path, **query):
            url = base + path + ("?" + urlencode(query) if query else "")
            with urlopen(url, timeout=30) as reply:
                return reply.read()

        def launch(action, token, **inputs):
            req = Request(base + "/api/run", data=json.dumps(dict(inputs, action=action)).encode(),
                          headers={"X-Console-Token":token, "Content-Type":"application/json"})
            with urlopen(req, timeout=60) as reply:
                return json.load(reply)["record"]

        original_results = server.RESULTS
        try:
            assert b"Mission console" in get("/")
            assert b"Rollover trials" in get("/rollover")
            assert b"Native target sessions" in get("/target")
            assert isinstance(json.loads(get("/api/target-sessions")),list)
            assert b"Rover playback" in get("/robot")
            for route, asset in (("/blind-corner", "Blind-Corner.html"), ("/crossing", "Aisle-Crossing.html"),
                                 ("/timing", "Crossing-Timing.html"), ("/terrain", "Floor-Trials.html"),
                                 ("/suspension", "Suspension-Lab.html"), ("/downhill", "Downhill-Drive.html"),
                                 ("/grades", "Grade-Drive.html"), ("/drive", "Drive-3D.html"),
                                 ("/Drive-3D.html", "Drive-3D.html"), ("/Takeover-Replay.html", "Takeover-Replay.html"),
                                 ("/chicane", "Chicane-Challenge.html")):
                assert get(route) == (ROOT / "submission" / asset).read_bytes()
            motions = json.loads(get("/api/robot-records"))
            assert {"low_centered_adaptive", "raised_offset_nominal", "raised_offset_adaptive"} <= {
                motion["id"] for motion in motions}
            motion_id = "raised_offset_nominal"
            geometry = json.loads(get("/api/robot-scene", record=motion_id))
            poses = json.loads(gzip.decompress(get("/api/robot-poses", record=motion_id)))
            assert geometry["run_id"] == poses["run_id"] and geometry["world_sha256"] == poses["world_sha256"]
            assert sorted(shape["shape"] for shape in geometry["shapes"]) == ["box"] * 2 + ["sphere"] * 4
            assert geometry["terminal"]["rollover"] and poses["frames"][-1]["time_s"] == geometry["seconds"]
            assert len(poses["link_order"]) == 9 and poses["frames"][-1]["tick"] == geometry["trace"][-1]["tick"]
            print("PASS verified native 3-D motion catalog, SDF geometry and terminal pose-to-control tick")
            lib = json.loads(get("/api/catalog"))
            assert lib["route_ready"] and lib["campaign_ready"]
            assert len({p["mass_kg"] for p in lib["profile_parameters"].values()}) == 1
            indexed = {r["id"]:r for r in lib["records"]}
            assert indexed["starter_run"]["archive"]
            external = next(r for r in indexed.values() if "gazebo_network/external_loopback" in r.get("members",{}).values())
            assert external["producer_label"] == "External Windows / host-poll" and not external.get("native_members")
            # Native integration is optional in fresh working trees. Verify real evidence when supplied.
            docks = [r for r in indexed.values() if r.get("target_proof",{}).get("trial") == "dock"]
            if docks:
                key = docks[0]["id"]
                with zipfile.ZipFile(io.BytesIO(get("/api/export",record=key))) as bundle:
                    assert {"proof.json","dock/trace.csv","dock/integration.json"} <= set(bundle.namelist())
                    assert bundle.testzip() is None
            assert lib["native_ready"] is False
            try:
                launch("native",lib["token"],profile="low_centered",policy="adaptive")
            except HTTPError as error:
                assert error.code == 400 and b"owner" in error.read()
            else:
                raise AssertionError("Native launch unexpectedly ran without a target owner")
            assert json.loads(get("/api/reduction", record="starter_run"))["predicate"] == "physical_collision"
            groups = [r for r in indexed.values() if r.get("engine") == "gazebo" and len(r["members"]) == 3]
            assert groups, "The repository should carry a measured three-policy Gazebo comparison."
            first = groups[0]
            measured = json.loads(get("/api/trace", record=first["id"], case=first["profile"], policy="adaptive"))
            assert {"x_m","y_m","speed_mps","target_mps","roll_deg"}.issubset(measured[0])
            assert "rollover_search" in json.loads(get("/api/rollovers"))["records"]
            print("PASS observed archive, equal-mass profiles, Gazebo pose/command data and physical-search library")
            try:
                launch("search", "invalid", seed=7, cases=0)
            except HTTPError as error:
                assert error.code == 403
                error.close()
            else:
                raise AssertionError("An invalid console token was accepted")

            # Dedicated scratch evidence is removed by TemporaryDirectory; user records stay intact.
            with tempfile.TemporaryDirectory(dir=ROOT/"build", prefix="operator-api-") as scratch:
                server.RESULTS = Path(scratch)
                key = launch("search", lib["token"], seed=7, cases=0)
                experiment = json.loads(get("/api/record",record=key))
                assert len(experiment["cases"]) == 7
                bundle = zipfile.ZipFile(io.BytesIO(get("/api/export",record=key)))
                with bundle:
                    assert {"operator.json","campaign.json","reduced_scenario.json"} <= set(bundle.namelist())
                    assert bundle.testzip() is None
                replay = launch("replay", lib["token"], record=key)
                result = json.loads(get("/api/record",record=replay))
                assert result["dt_s"] == experiment["dt_s"]
                case, = result["cases"]
                assert next(r for r in result["metrics"][case] if r["mode"] == "adaptive")["collision"]
                print("PASS loopback POST, seed-7 real executable search, ZIP integrity, reduced collision replay")
        finally:
            server.RESULTS = original_results
            http.shutdown()
            thread.join(timeout=5)


if __name__ == "__main__":
    main()
