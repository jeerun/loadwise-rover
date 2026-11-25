"""Verify the new fleet page preserves its recorded routes and uses the current dispatch program."""
import base64
import gzip
import hashlib
import json
import re


PAGE = "submission/Fleet-Dispatch.html"
DIRECTORY = "results/endurance-review/factory-square/"
FLEET_SOURCE = "operator_ui/static/square_fleet_dispatch.js"
HISTORY = "operator_ui/static/square_fleet_dispatch.4241f42d.js.gz"
IMAGE_FILES = {"dispatch-desktop.jpg", "lifting-desktop.jpg", "arrived-phone.jpg"}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def records(page):
    packed = re.search(rb'<script id="records" type="text/plain">([A-Za-z0-9+/=]+)</script>', page)
    require(packed is not None, "Fleet application has no embedded factory")
    return gzip.decompress(base64.b64decode(packed[1], validate=True))


def verify_twin(read, public):
    page = read("submission/Twin-Lifts.html")
    source = "results/endurance-v2/twin-forklift/"
    trace = re.search(rb'<script id="record" type="application/octet-stream">([A-Za-z0-9+/=]+)</script>', page)
    require(trace is not None, "Missing paired lift samples")
    trials = json.loads(gzip.decompress(base64.b64decode(trace[1], validate=True)))["trials"]
    audited = json.loads(read(source + "report.json"))["cases"]
    require(set(trials) == {"native", "native-offset"}, "The two fixture conditions must stay separate")
    optics = DIRECTORY + "twin-optics/"
    camera = json.loads(read(optics + "camera.json"))
    original, web = camera["view"], camera["web_view"]
    embedded = re.search(rb'<img\b[^>]*\bid="workcellPhoto"[^>]*\bsrc="data:image/jpeg;base64,([A-Za-z0-9+/=]+)"', page)
    frame = json.loads(gzip.decompress(read(source + "native/poses.json.gz")))["frames"][524]
    pose_digest = sha(json.dumps(frame["poses"], separators=(",", ":")).encode())
    require(camera["schema"] == "loadwise-twin-forklift-studio/1" and camera["run_id"] == trials["native"]["run_id"]
            and camera["seq"] == frame["seq"] == 525 and camera["time_s"] == frame["time_s"] == 5.25
            and camera["pose_sha256"] == pose_digest
            and set(camera["actors"]) == {"forklift_a", "forklift_b", "pallet_a", "pallet_b"},
            "The twin lift camera differs from its physical shutter")
    require(embedded and original["file"] == "lift.jpg" and web["file"] == "review.jpg"
            and [original["width"], original["height"]] == [3840, 2160] and [web["width"], web["height"]] == [1440, 810]
            and web["source_sha256"] == original["sha256"] == sha(read(optics + "lift.jpg"))
            and web["sha256"] == sha(read(optics + "review.jpg")) == sha(base64.b64decode(embedded[1], validate=True)),
            "The embedded twin lift photograph differs from the registered full-resolution frame")
    for name, shown in trials.items():
        directory = source + name + "/"
        guest = json.loads(read(directory + "native.json"))
        journal = json.loads(gzip.decompress(read(directory + "wire.json.gz")))
        require(shown["run_id"] == guest["run_id"] == audited[name]["run_id"]
                and shown["elf_sha256"] == guest["guest_elf_sha256"]
                and shown["wire_sha256"] == sha(read(directory + "wire.json.gz"))
                and shown["pose_sha256"] == sha(read(directory + "poses.json.gz"))
                and len(shown["rows"]) == len(journal) == audited[name]["source_samples"]
                and all(row["seq"] == raw["seq"] and row["reply"] == raw["command"]
                        for row, raw in zip(shown["rows"], journal)), "Twin lift trial or original QNX reply changed: " + name)
    directory = DIRECTORY + ("online/" if public else "") + "twin-lifts/"
    browser = json.loads(read(directory + "browser.json"))
    require(browser["schema"] == "loadwise-twin-lifts-browser/1" and browser["page_sha256"] == sha(page)
            and set(browser["views"]) == {"desktop", "phone"} and set(browser["images"]) == {"phone.jpg", "desktop.jpg"},
            "Twin lift operator captures differ from the verified page")
    if public:
        require(browser["source"].startswith("https://") and browser["application_html_sha256"] == sha(page),
                "Public twin lift page differs from its signed application")
    for name, digest in browser["images"].items():
        require(sha(read(directory + name)) == digest, "Twin lift screenshot differs: " + name)


def verify(read, *, public=False):
    retained = read("submission/Factory-Square.html")
    fleet = read(PAGE)
    require(sha(retained) == "4241f42d72e8b8cc6483a167cc2be00e591dbd1295e8a9e73b3513e37948453d"
            and fleet != retained, "Historical factory or separate fleet application changed")
    original = gzip.decompress(read(HISTORY))
    program = read(FLEET_SOURCE).replace(b"\r\n", b"\n")
    require(sha(original) == "14581bfba4bf39b1e7a7cb9f79d3917769180b297ac9915a9f10702e736d8541"
            and original != program and original in retained and program in fleet
            and b'const requested=location.hash||"#fleet";' in fleet, "Incorrect compiled fleet program or entry mode")
    if b'<body class="fleetEdition">' in fleet:
        for name in ("fleet_entry.html", "fleet_entry.css"):
            fragment = read("operator_ui/static/" + name).replace(b"\r\n", b"\n")
            require(fragment.strip() and fragment in fleet, "Fleet entry differs from its editable source: " + name)
    data = records(fleet)
    require(data == records(retained), "Fleet and the recorded factory disagree on geometry, source routes or evidence")
    planner = json.loads(data)["dispatch"]
    wire = sha(read("results/endurance-v2/square-dispatch/wire.json.gz"))
    require(planner["files"]["wire.json.gz"] == wire, "Fleet route journal identity changed")
    directory = DIRECTORY + ("online/" if public else "") + "fleet-operations/"
    receipt = json.loads(read(directory + "browser.json"))
    has_sections = b'id="fleetSection"' in fleet
    section_images = {"section-a-desktop.jpg", "section-e-phone.jpg", "carton-f-desktop.jpg"} if has_sections else set()
    require(receipt["schema"] == "loadwise-fleet-operations-browser/1" and receipt["page_sha256"] == sha(fleet)
            and receipt["route_run_id"] == planner["run_id"] and receipt["wire_sha256"] == wire
            and set(receipt["views"]) == {"desktop", "phone"} and set(receipt["images"]) == (IMAGE_FILES | section_images),
            "Fleet operation evidence belongs to a different browser application or route journal")
    if has_sections:
        for view in receipt["views"].values():
            zoom = view["section_zoom"]
            require(zoom["orders_preserved"] and zoom["selection_preserved"],
                    "Changing section lost an order or the selected vehicle")
            for mode in ("orbit", "plan"):
                projection = zoom[mode]
                require(all(projection[s]["extent_width_px"] > 1.4 * projection["factory_width_px"] for s in ("A", "E")),
                        "Measured section projection failed to enlarge the map")
            stock = view["stock_pick"]
            require(len({c["id"] for c in stock["cartons"]}) == 30 and stock["duplicate_prevented"]
                    and stock["no_native_action"] and stock["request"]["pickup_confirmed"] is False,
                    "The selected scene carton, its reservation or its physical status is inconsistent")
    if public:
        require(receipt["source"].startswith("https://") and receipt["application_html_sha256"] == sha(fleet)
                and re.fullmatch(r"[0-9a-f]{64}", receipt["served_page_sha256"]),
                "Public fleet application identity differs from the reviewed application")
        if has_sections:
            station = json.loads(read(DIRECTORY + "online/floor-lift/browser.json"))
            observed = json.loads(read("results/endurance-v2/floor-lift/report.json"))["runs"]
            require(station["application_html_sha256"] == sha(read("submission/Mixed-Floor-3D.html"))
                    and station["source"].endswith("/submission/Mixed-Floor-3D.html#lift")
                    and set(station["views"]) == {"desktop", "phone"}, "Public vehicle lift replay changed")
            for view in station["views"].values():
                require(sha(read(DIRECTORY + "online/floor-lift/" + view["image"])) == view["image_sha256"],
                        "Public vehicle lift screenshot changed")
                for trial,reason in (("nominal","HEIGHT_HOLD"),("too-high","UNREACHABLE")):
                    end = view["trials"][trial]
                    require(end["run_id"] == observed[trial]["run_id"] and reason in end["reason"]
                            and f"{observed[trial]['terminal_tray_top_m']:.3f} m" in end["value"],
                            "Displayed lift state differs from its recorded trial")
    else:
        require(receipt["source"] == PAGE, "Local fleet evidence points to another page")
    for name, digest in receipt["images"].items():
        require(sha(read(directory + name)) == digest, "Fleet operation screenshot differs: " + name)
    if b'liftLink.href="Twin-Lifts.html"' in fleet:
        verify_twin(read, public)
    return sha(fleet)
