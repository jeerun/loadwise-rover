"""Build a narrow, static, account-free public factory demonstration."""
import argparse
import base64
import gzip
import hashlib
from html.parser import HTMLParser
import json
from pathlib import Path, PurePosixPath
import posixpath
import re
import sys
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from scripts.judge_workcells import card_files
from scripts.judge_photo_renditions import LENSES, run as renditions
from scripts.judge_drive_assets import DIRECTORY as DRIVE_TEXTURES, SUBJECT_COLOR, local_wrappers
from scripts.judge_ground_media import registered as registered_ground_media
from scripts.judge_fleet_edition import verify as verify_fleet_edition
from operator_ui.practice_edition import current_practice
from isaac_bridge.capture_onboard_optics import registered_assets as onboard_assets

DIST = ROOT/"build/judge-online/dist"
SQUARE = "results/endurance-review/factory-square/isaac/"
GALLERY = "results/endurance-review/factory-square/gallery/"
GATE = "results/endurance-review/shipping-door/"
PAGES = ("Factory-Photographs.html","Factory-Square.html","Shipping-F.html")
CAP = 24*1024*1024


def need(ok, message):
    if not ok:
        raise ValueError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def load(path):
    return json.loads((ROOT/path).read_bytes())


class PublicHTML(HTMLParser):
    def __init__(self, mixed_floor=False):
        super().__init__(convert_charrefs=True)
        self.links=[]
        self.layers=[]
        self.capture=False
        self.mixed_floor=mixed_floor

    def handle_starttag(self, tag, attrs):
        a=dict(attrs)
        for k in ("href","src","poster"):
            if a.get(k): self.links.append(a[k])
        if a.get("srcset"):
            self.links.extend(entry.strip().split()[0] for entry in a["srcset"].split(","))
        if tag=="script":
            self.capture=a.get("type") in ("text/plain","application/octet-stream")
            if self.mixed_floor and a.get("id") in ("catalogue","hdrData"):
                self.capture=a["id"]

    def handle_endtag(self, tag):
        if tag=="script":
            self.capture=False

    def handle_data(self, text):
        if self.capture and text.strip():
            if self.capture=="catalogue":
                catalogue=json.loads(text)
                self.links.extend(row["evidence"] for row in catalogue["spec"]["stations"].values() if "evidence" in row)
                for portrait in catalogue["portraits"].values():
                    scan_text(base64.b64decode(portrait, validate=True))
                return
            try:
                raw=base64.b64decode(text.strip(),validate=True)
            except ValueError:
                return
            if raw.startswith(b"\x1f\x8b"):
                self.layers.append(gzip.decompress(raw))
            elif self.capture=="hdrData":
                scan_text(raw)


# Home folders of any account, on the lower-cased text with backslashes turned into slashes: a Windows drive's
# Users folder (c:/users/, d://users//), a Linux /home/<name> and a macOS /users/<name>. A path inside a URL
# (https://host/home/x/) is not a home folder, so the leading slash must not follow a name or host character.
HOME_PATH=re.compile(r"(?<![a-z0-9])[a-z]:/+users/+|(?<![a-z0-9_.~-])/+(?:home|users)/+[a-z0-9_.-]+")


def scan_text(raw):
    decoded=raw.decode("utf-8","replace").lower().replace("\\","/")
    home=HOME_PATH.search(decoded)
    need(not home,"Private marker found in public material: home folder "+
         (re.sub(r"(home|users)(/+)[a-z0-9_.-]+",r"\1\2<name>",home.group()) if home else ""))
    for marker in (".ssh/",
                   "operator-local.json",'"identity_file":','"known_hosts":',"-----begin private key",
                   "-----begin openssh private key","github_pat_"):
        need(marker not in decoded,"Private marker found in public material: "+marker)
    need(not re.search(r"\b(?:192\.168|10\.\d{1,3}|172\.(?:1[6-9]|2\d|3[01]))\.\d{1,3}\.\d{1,3}\b",decoded),
         "Private network address found in public material")


def scan_lwfc_file(path, raw):
    """Privacy scan of a file the LWFC replay links. The runner, its README and the LWFC plan name the owner's local
    configuration file, operator-local.json, as a command-line placeholder; that file and its contents never enter the
    repository. Only that name is allowed here: every other marker, home folder and private address is still refused."""
    data = gzip.decompress(raw) if path.endswith(".gz") else raw
    scan_text(data.replace(b"operator-local.json", b"operator-local") if path.startswith("runtime/lwfc/") or path == "results/lwfc/public/plan.json" else data)


def factory_control(files):
    """Stage the registered replay with public reading copies of its two attribution-bearing documents."""
    from operator_ui.export_factory_control import PAGE, render
    from scripts.lwfc_public_sources import public_replay_page
    page = PAGE.relative_to(ROOT).as_posix()
    raw = PAGE.read_bytes()
    need(raw == render(), "Factory control differs from its recorded LWFC run: python -m operator_ui.export_factory_control")
    raw = public_replay_page(raw)
    data = re.search(rb'<script id="runData" type="application/json">(.*?)</script>', raw, re.S)
    need(data, "Factory control has no run data")
    payload = json.loads(data[1])
    linked = {}
    for row in payload["raw"] + payload["sources"]:
        path = row["path"]
        need(re.fullmatch(r"(?:results/lwfc|runtime/lwfc|include/lwfc|operator_ui)/[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)*", path)
             and ".." not in path, "Unexpected Factory control link: " + path)
        # The page's lists are static links, so check_links sees each one; the run data and the lists must agree.
        need(('href="../' + path + '"').encode() in raw, "Factory control builds a link the static lists lack: " + path)
        content = (ROOT / path).read_bytes()
        # A text file checked out with CRLF on one platform and LF on another would stage different bytes.
        need(path.endswith(".gz") or b"\r" not in content,
             "Factory control links a text file with CR line endings in this checkout; give it eol=lf: " + path)
        scan_lwfc_file(path, content)
        linked[path] = content
    files[page] = raw
    files.update(linked)
    return page, linked


def inspect_payload(value, links):
    if isinstance(value,dict):
        for k,v in value.items():
            if k=="href" and isinstance(v,str): links.append(v)
            if isinstance(v,str) and k.endswith("b64"):
                nested=base64.b64decode(v,validate=True)
                if nested.startswith(b"\x1f\x8b"):
                    nested=gzip.decompress(nested)
                scan_text(nested)
                if nested[:1] in (b"[",b"{"): inspect_payload(json.loads(nested),links)
            elif isinstance(v,(dict,list)):
                inspect_payload(v,links)
    elif isinstance(value,list):
        for row in value:
            if isinstance(row,(dict,list)): inspect_payload(row,links)


def check_links(files):
    for dest,raw in files.items():
        if not dest.endswith(".html"):
            continue
        scan_text(raw)
        parser=PublicHTML(mixed_floor=dest=="submission/Mixed-Floor-3D.html")
        parser.feed(raw.decode("utf-8"))
        for embedded in parser.layers:
            scan_text(embedded)
            if embedded[:1] in (b"[",b"{"): inspect_payload(json.loads(embedded),parser.links)
        for link in parser.links:
            target=urlsplit(link)
            if not target.path or target.scheme in ("blob","data"): continue
            need(not target.scheme and not target.netloc,"Public page contains an external resource: "+link)
            path=posixpath.normpath(posixpath.join(str(PurePosixPath(dest).parent),target.path))
            need(path in files,"Unpublished link from "+dest+" to "+path)


def stage_motion_entrance(files, ground_media, static):
    """Stage the optional preview and full replay of the registered freight run."""
    from operator_ui.entry_motion import motion_data, registered_assets

    prefix = "results/endurance-review/factory-square/entry-motion/"
    preview = motion_data(preview=True)
    full = motion_data(preview=False)
    need(full["full_movie"] in ground_media, "The full replay must use the existing registered freight film")
    assets = registered_assets()
    for name, data in (("preview.json", preview), ("telemetry.json", full)):
        assets[prefix + name] = json.dumps(data, separators=(",", ":"), allow_nan=False).encode("utf-8")
    for name in ("entry-motion.css", "entry-motion.js"):
        files[name] = (static / name.replace("-", "_")).read_text(encoding="utf-8").encode("utf-8")

    # The same freight-media budget covers the master, derived preview and telemetry.
    # This set is fetched only for the optional freight preview.
    cold_paths = ["index.html", "entry-motion.css", "entry-motion.js", preview["movie"],
                  preview["poster"], prefix + "preview.json"]
    ground_media.update(assets)
    files.update(assets)
    cold_bytes = sum(len(files[name]) for name in cold_paths)
    need(cold_bytes <= 384 * 1024, f"Freight preview exceeds 384 KiB: {cold_bytes:,} bytes")
    print(f"Optional freight preview {cold_bytes:,} bytes; full film loads on request")


def stage(out,check,optics=None,gallery=None,*,register_shared_pages=False):
    need(out.resolve().is_relative_to((ROOT/"build").resolve()),"Use a staging folder within build")
    preview=optics is not None
    if preview:
        need(gallery and out.resolve()!=DIST.resolve() and
             all(p.resolve().is_relative_to((ROOT/"build").resolve()) for p in (optics,gallery)),
             "Commissioning input and output must use separate build folders")
    else:
        optics=ROOT/SQUARE
        gallery=ROOT/GALLERY
    files={}
    for name in PAGES:
        path="submission/"+name
        files[path]=(ROOT/path).read_bytes()
    first_delivery_movie = None
    delivery_viewer_bytes = 0
    forklift_drive_bytes = 0
    workspace_bytes = 0
    dispatch_bytes = 0
    results_bytes = 0
    order_member_bytes = 0
    operator_stop_bytes = 0
    dock_surface_bytes = 0
    equipment_bytes = 0
    forklift_drive_hash = None
    environment_bytes = 0
    environment_hash = None
    crossing_bytes = 0
    twin_front_bytes = 0
    if b'href="First-Delivery.html"' in files["submission/Factory-Photographs.html"]:
        from operator_ui.export_first_delivery import DIRECTORY, MOVIE, PAGE, registered_files, render
        movie, assets = registered_files()
        first_delivery_movie = DIRECTORY + "/" + MOVIE
        player = PAGE.read_bytes()
        need(render(movie, assets) == player, "Regenerate the registered first-delivery player")
        files["submission/" + PAGE.name] = player
        files.update(assets)
        # These files are fetched only when opening the separate viewer or its
        # downloads. Keep it bounded independently of the 40 MiB factory core.
        delivery_viewer_bytes = len(player) + sum(len(raw) for path, raw in assets.items() if path != first_delivery_movie)
        if b'href="Shift-Review.html"' in files["submission/Factory-Photographs.html"]:
            from operator_ui.export_shift_review import PAGE as review_page, render as render_review
            review = review_page.read_bytes()
            need(review == render_review(), "Regenerate the shift review from its recorded examples")
            files["submission/" + review_page.name] = review
            delivery_viewer_bytes += len(review)
        need(delivery_viewer_bytes <= 256 * 1024, f"Delivery viewer and companions exceed 256 KiB: {delivery_viewer_bytes:,} bytes")
    if b"Freight-Loading.html" in files["submission/Factory-Square.html"]:
        loading="submission/Freight-Loading.html"
        files[loading]=(ROOT/loading).read_bytes()
    ground_camera=None
    ground_guide=None
    ground_media={}
    pick_media={}
    forklift_media={}
    pallet_media={}
    turn_evidence={}
    fleet_page="submission/Fleet-Dispatch.html"
    pallet_fleet="submission/Pallet-Fleet.html"
    orders_page="submission/Fleet-Orders.html"
    control_linked=False
    control_page,control_media=None,{}
    has_pallet_fleet=b'href="Pallet-Fleet.html"' in files["submission/Factory-Photographs.html"]
    if has_pallet_fleet or b'href="Fleet-Dispatch.html"' in files["submission/Factory-Photographs.html"]:
        files[fleet_page]=(ROOT/fleet_page).read_bytes()
        verify_fleet_edition(lambda name:(ROOT/name).read_bytes())
        # Both applications work as direct entries without fetching the other. The new operations
        # page carries the full factory geometry and original Three.js runtime for offline use.
        need(len(files[fleet_page])<=12*1024*1024,"Unexpected standalone fleet operations size")
        if has_pallet_fleet:
            from operator_ui.export_pallet_fleet import render as render_pallet_fleet
            from operator_ui.export_pallet_rack import assets as pallet_assets, render as render_pallet_rack
            rack_page_name="submission/Pallet-Rack.html"
            for page,builder in ((pallet_fleet,render_pallet_fleet),(rack_page_name,render_pallet_rack)):
                files[page]=(ROOT/page).read_bytes()
                need(files[page]==builder(),"Regenerate the one-map edition or its recorded workcell")
            if (ROOT/orders_page).is_file():
                from operator_ui.export_fleet_orders import render as render_orders
                from operator_ui.rack_order_edition import rack_map_edits
                from operator_ui.export_fleet_orders import operator_map_edits
                from scripts.judge_fleet_orders import compact_page
                orders_app=(ROOT/orders_page).read_bytes()
                need(orders_app==render_orders(),"Regenerate the delivery order desk")
                # The control room links the LWFC replay from its strip, its notes and its Evidence menu.
                control_linked=b"Factory-Control.html" in orders_app
                if b"factory-freight.js" in orders_app:
                    from operator_ui.export_freight_orders import ASSET, MACHINES, render as freight_asset, render_machines
                    from operator_ui.export_roller_commands import render as roller_commands
                    from operator_ui.export_west_transfer import PAGE as west_page, render as render_west
                    files["submission/factory-freight.js"]=ASSET.read_bytes()
                    need(files["submission/factory-freight.js"]==freight_asset(),"Regenerate west receiving controls")
                    for asset,build in ((MACHINES,render_machines),(west_page,render_west)):
                        files["submission/"+asset.name]=asset.read_bytes()
                        need(files["submission/"+asset.name]==build(),"Regenerate "+asset.name)
                    roller="submission/Roller-Commands.html"
                    files[roller]=(ROOT/roller).read_bytes()
                    rendered=roller_commands()
                    need(files[roller]==(rendered.encode() if isinstance(rendered,str) else rendered),"Regenerate the native roller replay")
                # The loader carries a committed gzip encoding of the extension, so every Python and zlib
                # build stages the same bytes (scripts/judge_fleet_orders.py).
                files[orders_page]=compact_page(current_practice(files[pallet_fleet]),orders_app,rack_map_edits() | operator_map_edits(),
                                                register=register_shared_pages)
                turn_plot="results/endurance-v2/shipping-loaded-turn/loaded-turn.png"
                if turn_plot.encode() in orders_app:
                    files[turn_plot]=(ROOT/turn_plot).read_bytes()
                if b'Shipping-Turn-Evidence.html' in orders_app:
                    from operator_ui.export_shipping_turn_evidence import PAGE as evidence_page, render as render_turn, sources as turn_sources
                    from operator_ui.shipping_turn_archive import check_archives
                    desk = evidence_page.relative_to(ROOT).as_posix()
                    raw = evidence_page.read_bytes()
                    need(raw == render_turn(), "Rebuild the turn evidence desk from its recorded runs and physical repeats")
                    check_archives(inspect_text=scan_text)
                    turn_evidence = turn_sources()
                    turn_evidence[desk] = raw
                    for name, source in turn_evidence.items():
                        if not name.endswith(".tar.xz"):
                            scan_text(gzip.decompress(source) if name.endswith(".gz") else source)
                    files.update(turn_evidence)
                if b'Twin-Mobile-Pick.html?case=offset' in orders_app:
                    from operator_ui.export_twin_mobile_pick import render as render_pickup
                    from operator_ui.export_freight_loading import unpack_page
                    viewer = "submission/Twin-Mobile-Pick.html"
                    files[viewer] = (ROOT / viewer).read_bytes()
                    need(unpack_page(files[viewer]) == unpack_page(render_pickup()), "Rebuild the paired transfer from its native trials")
                    camera = "results/endurance-review/twin-mobile-pick/native-offset/"
                    photo = load(camera+"camera.json")["web_view"]
                    need(photo["file"] == "review.jpg", "Expected the registered B-offset preview")
                    preview_path = camera+photo["file"]
                    files[preview_path] = (ROOT/preview_path).read_bytes()
                    need(digest(files[preview_path]) == photo["sha256"], "Incorrect landing camera for Bay B")
                    from scripts.paired_pickup_film import FILM, RECEIPT, source as film_source
                    film_record = json.loads(RECEIPT.read_bytes())
                    story, _ = film_source()
                    film_path = FILM.relative_to(ROOT).as_posix()
                    opening = FILM.read_bytes()
                    need(all(film_record.get(key) == value for key, value in story.items()) and
                         film_record["film"] == film_path and film_record["film_sha256"] == digest(opening)
                         and film_record["film_bytes"] == len(opening), "Opening film differs from its paired trial records")
                    files[film_path] = opening
            base="results/endurance-review/pallet-rack"
            allowed={base+"/rack.jpg",base+"/truck.js",base+"/slots/F-N2-L3-B5/reach.mp4",
                     base+"/slots/F-N2-L3-B5/stability.png"}
            for r in (1,2):
                for l in (1,2,3):
                    for b in range(1,6):
                        allowed.update(f"{base}/slots/F-N{r}-L{l}-B{b}/{n}" for n in
                                       ("entry.jpg","carry.jpg","placed.jpg","replay.js"))
            need(set(pallet_assets())==allowed,"Unexpected stock workcell runtime resource")
            pallet_media={path:(ROOT/path).read_bytes() for path in sorted(allowed)}
            files.update(pallet_media)
        if b'href="QNX-Coverage.html"' in files[fleet_page]:
            from operator_ui.export_qnx_coverage import render as render_coverage
            overview="submission/QNX-Coverage.html"
            files[overview]=(ROOT/overview).read_bytes()
            need(files[overview]==render_coverage(ROOT),"QNX index differs from its archived source records")
            control_linked=control_linked or b'href="Factory-Control.html' in files[overview]
        if control_linked:
            control_page,control_media=factory_control(files)
        if b'href="Shipping-Rack-Camera.html"' in files["submission/Factory-Photographs.html"]:
            from operator_ui.export_rack_camera import assets as rack_assets, render as rack_page
            viewer = "submission/Shipping-Rack-Camera.html"
            files[viewer] = (ROOT / viewer).read_bytes()
            need(files[viewer] == rack_page(), "Shipping F camera differs from the registered RTX photograph")
            for name in rack_assets():
                path = PurePosixPath(name)
                need(path.parent.as_posix() == "results/endurance-review/factory-square/shipping-stock-optics"
                     and path.suffix == ".jpg", "Unexpected Shipping F camera resource")
                files[path.as_posix()] = (ROOT / path).read_bytes()
            if b'href="Shipping-Pick.html"' in files[viewer]:
                from operator_ui.export_shipping_pick import assets as pick_assets, render as pick_page
                pick = "submission/Shipping-Pick.html"
                files[pick] = (ROOT / pick).read_bytes()
                need(files[pick] == pick_page(), "Shipping transfer differs from its QNX and camera records")
                for name in pick_assets():
                    path = PurePosixPath(name)
                    need(path.parent.as_posix() == "results/endurance-review/shipping-pick"
                         and path.name in ("withdrawal.jpg", "transfer.mp4"), "Unexpected transfer resource")
                    pick_media[name] = (ROOT / path).read_bytes()
                files.update(pick_media)
            if b'href="Shipping-Forklift.html"' in files[viewer]:
                from operator_ui.export_mobile_shipping import assets as forklift_assets, render as forklift_page
                page = "submission/Shipping-Forklift.html"
                files[page] = (ROOT/page).read_bytes()
                need(files[page] == forklift_page(), "Forklift desk differs from the independent recorded bays")
                base = "results/endurance-review/shipping-mobile-pick"
                allowed = {f"{base}/{run}/{asset}" for run in ("native", "native-east")
                           for asset in ("forklift.jpg", "pickup.mp4")}
                pallet_camera = "results/endurance-review/shipping-pallet-pick/native"
                if pallet_camera.encode() in files[page]:
                    allowed.update(f"{pallet_camera}/{asset}" for asset in ("forklift.jpg","pickup.mp4"))
                paths = set(map(str, forklift_assets()))
                need(paths - set(rack_assets()) == allowed, "Unexpected mobile forklift runtime resources")
                for name in sorted(allowed):
                    forklift_media[name] = (ROOT/name).read_bytes()
                files.update(forklift_media)
        if b'liftLink.href="Twin-Lifts.html"' in files[fleet_page]:
            twin="submission/Twin-Lifts.html"
            files[twin]=(ROOT/twin).read_bytes()
            # The workcell includes its inspected 1440px still and both complete command traces.
            need(len(files[twin])<=768*1024,"Unexpected paired lift workcell page size")
    if b'id="groundFreight"' in files["submission/Factory-Photographs.html"]:
        ground="submission/Ground-Freight.html"
        files[ground]=(ROOT/ground).read_bytes()
        ground_camera,ground_guide,ground_media=registered_ground_media(files[ground],lambda name:(ROOT/name).read_bytes())
        for raw in ground_media.values():
            scan_text(raw)
        files.update(ground_media)
    square=json.loads((optics/"camera.json").read_bytes())
    # A public edition only shows optional cameras included in the optical receipt.
    offered=[name for name in LENSES if name in square["views"]]
    page="submission/"+PAGES[0]
    page_html=files[page].decode()
    for missing in set(LENSES)-set(offered):
        page_html=re.sub(r'<button type="button" data-lens="'+missing+r'"[^>]*>.*?</button>\s*','',page_html)
    if offered[0]!="carrier":
        # Only the default image's literal resource paths and initial selection change.
        page_html=page_html.replace("/gallery/carrier-1280.jpg","/gallery/"+offered[0]+"-1280.jpg")
        page_html=page_html.replace("/isaac/carrier.jpg","/isaac/"+offered[0]+".jpg")
        page_html=page_html.replace('let active="carrier"','let active="'+offered[0]+'"')
    files[page]=page_html.encode()
    # Stage camera chapters separately so the factory operator opens directly on the map.
    landing=files["submission/"+PAGES[0]].decode().replace("../results/","results/")
    driving_photos = {}
    if orders_page in files:
        from scripts.driver_photographs import verified, verified_clip
        static = ROOT/"operator_ui/static"
        intro = (static/"fleet_orders_intro.html").read_text(encoding="utf-8").rstrip()
        ident = (static/"loadwise_ident.html").read_text(encoding="utf-8").strip()
        brand = (static/"fleet_brand.css").read_text(encoding="utf-8")
        need(landing.count("<body>") == 1 and landing.count("</head>") == 1, "Expected the gallery document")
        showroom_css = (static/"driver_showroom.css").read_text(encoding="utf-8")
        showroom = (static/"driver_showroom.html").read_text(encoding="utf-8").strip()
        landing = landing.replace("</head>", f'<style id="fleetBrand">{brand}</style><style id="driverShowroom">{showroom_css}</style></head>')
        landing = landing.replace("<body>", "<body>" + ident)
        landing = landing.replace("<footer><span>LoadWise Rover</span>",
                                  '<footer><span>LoadWise Rover</span><a href="?intro=replay">Replay logo animation</a>')
        # Keep the registered camera selector and its native photographs in the public entrance.
        photo = re.search(r'<figure class="photo">(.*?)<p class="drivePreview">', landing, re.DOTALL)
        header = '<header><a class="wordmark"'
        shipping_story = '<section class="replay" id="shipping"'
        marker = "<!-- registered camera controls -->"
        need(photo and intro.count(marker) == 1 and landing.count(header) == landing.count(shipping_story) == 1,
             "Expected the registered landing cameras and gate chapter")
        landing = (landing[:landing.index(header)] + intro.replace(marker, photo.group(1)) + "\n" +
                   showroom + "\n" + landing[landing.index(shipping_story):])
        rail_open = '<section class="replay railStory"'
        rail_end = '</figure></section></main>'
        need(landing.count(rail_open) == landing.count(rail_end) == 1, "Expected the optional rail chapter")
        landing = landing.replace(rail_open, '<details class="railOption"><summary>Explore the fixed-route rail study</summary>'+rail_open)
        landing = landing.replace(rail_end, '</figure></section></details></main>')
        driving_photos = verified()
        driving_photos.update(verified_clip())
        files.update(driving_photos)
    gallery_page = "showroom.html" if orders_page in files else "index.html"
    files[gallery_page]=re.sub(r'href="([A-Za-z-]+\.html(?:#[A-Za-z-]+)?)"',r'href="submission/\1"',landing).encode()
    if gallery_page == "showroom.html":
        files["index.html"] = (static / "factory_entry.html").read_text(encoding="utf-8").encode()
        if b"entry-motion.js" in files["index.html"]:
            stage_motion_entrance(files, ground_media, static)
            from operator_ui.paired_optics_build import PUBLIC as paired_bundle, checked_bundle
            files[paired_bundle]=checked_bundle()
            delivery_viewer_bytes+=len(files[paired_bundle])
            for source, public in (("paired_dispatch.html", "Run-Forklifts.html"),
                                   ("paired_dispatch.js", "paired-dispatch.js")):
                raw = (static / source).read_text(encoding="utf-8").encode()
                files["submission/" + public] = raw
                delivery_viewer_bytes += len(raw)
            survey=json.loads((ROOT/"sim/factory_square.json").read_bytes())
            layout=dict(banks=[b["bounds_xy_m"] for b in survey["banks"]],portals=survey["portals"],
                        fixtures=[f["center_xy_m"]+f["size_m"] for f in survey["fixtures"]])
            raw=json.dumps(layout,separators=(",",":")).encode()
            files["submission/paired-camera-layout.json"]=raw
            delivery_viewer_bytes+=len(raw)
            from operator_ui.forklift_drive_edition import EDITS, FLOOR_SCRIPT, FLOOR_STYLE, PRESENTATION, decoded_edits, register as register_forklift_drive
            from operator_ui.forklift_stop_attachments import stop_edits
            forklift_drive_hash, forklift_drive_bytes = register_forklift_drive(files, orders_app, orders_page, register_transport=register_shared_pages)
            # Count precisely the optional stop/resume edits present in the signed patch.
            # Each serialized pair adds one comma to the nonempty list of driving edits.
            packet = json.loads(files[EDITS])
            registered = dict(decoded_edits(packet, files[PRESENTATION]))
            # Keep the existing drive budget intact. Charge the new compressed
            # member separately and verify every lazy resource against its pin.
            relay_member = len(packet["relay_gzip"]) + len(',"relay_gzip":""')
            need(0 < relay_member <= 8 * 1024, "Oversized shelf relay map bindings")
            forklift_drive_bytes -= relay_member
            from operator_ui.rack_carrier_edition import RELAY, OPTICS, CELL, BALANCE, WHEELS, FOOTPRINT
            for name in (RELAY, OPTICS, CELL, BALANCE, WHEELS, FOOTPRINT):
                resource = files[name]
                sri = "sha256-" + base64.b64encode(hashlib.sha256(resource).digest()).decode()
                need(0 < len(resource) <= 64 * 1024 and any(sri in v for v in registered.values())
                     and any(f'await script("{Path(name).name}")' in v for v in registered.values()),
                     "Missing or oversized on-demand rack asset " + name)
            # Only the enhanced map installs the signed dispatch button. Loading
            # its language model, scheduler adapter and form requires a click.
            hook = files["submission/fleet-dispatch-hooks.json"]
            launcher = dict(json.loads(hook))["</head>"]
            need(len(hook) <= 10*1024 and hashlib.sha256(hook).hexdigest().encode() in files["submission/open-fleet.js"],
                 "Missing signed dispatch launcher or oversized attachment")
            dispatch_bytes = len(hook)
            for name in ("fleet-dispatch.js", "fleet-dispatch.css"):
                resource = files["submission/" + name]
                sri = "sha256-" + base64.b64encode(hashlib.sha256(resource).digest()).decode()
                need(name in launcher and sri in launcher and '<script src=' not in launcher and '<link ' not in launcher,
                     "Dispatch assets must be integrity-checked and loaded on request")
                dispatch_bytes += len(resource)
            need(dispatch_bytes <= 52*1024, "Optional fleet order composer exceeds 52 KiB")
            for name in ("fleet-results.js", "fleet-results.css"):
                raw = files["submission/" + name]
                sri = "sha256-" + base64.b64encode(hashlib.sha256(raw).digest()).decode()
                need(name in launcher and sri in launcher, "Missing shift results integrity for " + name)
                results_bytes += len(raw)
            need(0 < results_bytes <= 20*1024, "On-demand shift results exceed 20 KiB")
            # The factory and overall budgets still charge every byte. Only
            # the small entry control belongs on the initial request path.
            entry = files["submission/stop-entry.js"]
            pin = "sha256-" + base64.b64encode(hashlib.sha256(entry).digest()).decode()
            need(0 < len(entry) <= 3*1024 and any(pin in v and "stop-entry.js" in v for v in registered.values()),
                 "Missing or oversized stop comparison entry")
            study_bytes = 0
            for filename in ("compare-stops.js", "compare-stops.css"):
                asset = files["submission/" + filename]
                pin = b"sha256-" + base64.b64encode(hashlib.sha256(asset).digest())
                need(asset and filename.encode() in entry and pin in entry, "Missing comparison integrity for " + filename)
                study_bytes += len(asset)
            need(0 < study_bytes <= 24*1024, "On-demand stop comparison exceeds 24 KiB")
            for name in ("fleet-workspace.js", "fleet-tour.css"):
                resource = files["submission/" + name]
                integrity = "sha256-" + base64.b64encode(hashlib.sha256(resource).digest()).decode()
                need(any(name in value and integrity in value for value in registered.values()),
                     "Missing driving-edition integrity for " + name)
                workspace_bytes += len(resource)
            # Both files are charged to the existing core and total budgets.
            board_bytes = 0
            for name in ("shift-board.js", "shift-board.css"):
                raw = files["submission/" + name]
                sri = "sha256-" + base64.b64encode(hashlib.sha256(raw).digest()).decode()
                need(raw and any(name in v and sri in v for v in registered.values()),
                     "Missing shift board integrity for " + name)
                board_bytes += len(raw)
            need(0 < board_bytes <= 18*1024, "Service banks and shift strip exceed 18 KiB")
            surface_path = "submission/fleet-dock-surfaces.js"
            if surface_path in files:
                surface = files[surface_path]
                surface_sri = b"sha256-" + base64.b64encode(hashlib.sha256(surface).digest())
                need(any(surface_path.split("/")[-1] in value and surface_sri.decode() in value for value in registered.values()),
                     "Missing integrity registration for the optional dock surface pass")
                dock_surface_bytes = len(surface)
                need(0 < dock_surface_bytes <= 8*1024, "Optional dock surface pass exceeds 8 KiB")
            stop = stop_edits()
            if any(key in registered for key in stop):
                need(all(registered.get(k) == v for k, v in stop.items()), "Incomplete operator stop registration")
                operator_stop_bytes = sum(1 + len(json.dumps([k,v], ensure_ascii=False,
                    separators=(",", ":")).encode()) for k,v in stop.items())
            # Every fleet visit fetches the shared loader. Only the drive bundle and edits are optional.
            forklift_drive_bytes -= len(files["submission/open-fleet.js"])
            from scripts.judge_factory_environment import register as register_environment
            environment_bytes, environment_hash = register_environment(files, orders_page)
            from scripts.judge_fleet_orders import externalize_order_members
            order_member_bytes = externalize_order_members(files, orders_page)
            equipment_bytes = len(files["submission/factory-equipment.js"])
            need(0 < equipment_bytes <= 16*1024, "Factory equipment exceeds its 16 KiB optical asset budget")
            from scripts.judge_twin_front import register as register_twin_front
            twin_front_bytes = register_twin_front(files)
            finish_bytes = len(files["submission/fleet-operator.css"])
            need(finish_bytes <= 16*1024, "Operator and camera styling exceeds 16 KiB")
            environment_bytes += finish_bytes + len(files[FLOOR_SCRIPT]) + len(files[FLOOR_STYLE])
            from operator_ui.export_mixed_traffic import render as render_crossing
            crossing_page = "submission/Mixed-Traffic.html"
            crossing = (ROOT / crossing_page).read_bytes()
            need(crossing == render_crossing(), "Regenerate the Packing road crossing")
            files[crossing_page] = crossing
            # On-demand standalone viewer includes the local Three.js runtime for offline playback.
            crossing_bytes = len(crossing)
            need(crossing_bytes <= 1024*1024, "The on-demand road crossing exceeds 1 MiB")
            need(delivery_viewer_bytes <= 256 * 1024, "Delivery viewer and interactive companion exceed 256 KiB")
            anchor = b'<a href="submission/First-Delivery.html">Watch a delivery</a>'
            need(files[gallery_page].count(anchor) == 1, "Missing showroom playback navigation")
            files[gallery_page] = files[gallery_page].replace(
                anchor, anchor + b'\n    <a href="submission/Run-Forklifts.html">Run two forklifts</a>'
                               + b'\n    <a href="index.html?view=motion">Replay the crossing stop</a>'
                               + b'\n    <a href="submission/Mixed-Traffic.html">Delivery van at Packing D</a>')
    # Modern section links open the measured lift itself. Older editions retain their
    # small station directory at this URL. Neither application preloads the replay.
    mixed_page = "submission/Mixed-Floor-3D.html"
    section_replay = b'id="fleetSection"' in files.get(fleet_page, b"")
    for name,raw in card_files(ROOT, section_replay=section_replay).items():
        files["submission/"+name]=raw
    # The small Packing summary is enough for historical releases. The new
    # section action opens the actual camera, measured poses and native trace.
    terrain_bytes = 0
    if crossing_bytes:
        from operator_ui.export_packing_fleet import build as packing_replay
        page = "submission/Packing-Fleet.html"
        summary_bytes = len(files[page])
        replay = (ROOT / page).read_bytes()
        need(replay == packing_replay(require_media=True), "Regenerate the packing cable and ramp replay")
        files[page] = replay
        terrain_bytes = len(replay) - summary_bytes
        for filename in ("report.json", "native.json", "wire.json.gz"):
            path = "results/endurance-v2/portal-fleet/" + filename
            raw = (ROOT / path).read_bytes()
            scan_text(gzip.decompress(raw) if filename.endswith(".gz") else raw)
            if path not in files:
                terrain_bytes += len(raw)
            files[path] = raw
        need(0 < terrain_bytes <= 5200*1024, "Packing terrain replay and recordings exceed their on-demand budget")
    if section_replay:
        raw = (ROOT/mixed_page).read_bytes()
        browser = load("results/endurance-review/mixed-floor/orbit/browser.json")
        audit = load("results/endurance-v2/floor-lift/report.json")
        need(browser["schema"] == "loadwise-mixed-orbit-browser/1" and browser["html_sha256"] == digest(raw)
             and audit["schema"] == "loadwise-floor-lift-audit/1" and audit["status"] == "PASS"
             and set(browser["views"]) == {"desktop", "phone"}, "Unregistered mixed-floor lift replay")
        for case in ("nominal", "too-high"):
            run = audit["runs"][case]
            need(run["native_wheel_and_hoist_authority"] and all(
                view["cells"]["lift/"+case] == run["run_id"] for view in browser["views"].values()),
                "Lift replay and audited native trial differ: "+case)
        files[mixed_page] = raw
    drive_hash=None
    if not preview and b"function createSquareDriveCamera(" in files["submission/Factory-Square.html"]:
        drive_dir=ROOT/DRIVE_TEXTURES
        # The data-URI scripts exist only in the offline handoff.
        # The original carrier portrait already ships with the gallery.
        for name,raw in local_wrappers(drive_dir,check=True).items():
            if name==SUBJECT_COLOR:
                need(digest(raw)==square["views"]["carrier"]["sha256"],"Carrier lens registration differs")
                continue
            scan_text(raw)
            files[DRIVE_TEXTURES+name]=raw
        drive_hash=digest((drive_dir/"plates.json").read_bytes())
        driving="results/endurance-review/factory-square/driving/"
        practice=load(driving+"practice.json")
        clip=practice["gameplay"]
        need(practice["page_sha256"]==digest(files["submission/Factory-Square.html"]) and
             clip["file"]=="gate-drive.mp4" and clip["mime"].startswith("video/mp4") and
             2<clip["elapsed_s"]<90,"Gameplay recording does not belong to this driving application")
        for name,bound in ((clip["file"],clip["sha256"]),("gate-view.jpg",practice["gate_canvas_sha256"])):
            raw=(ROOT/driving/name).read_bytes()
            need(digest(raw)==bound,"Unregistered gameplay preview: "+name)
            scan_text(raw)
            files[driving+name]=raw
    fleet_hash=None
    if b'id="dispatchFleet"' in files["submission/Factory-Photographs.html"]:
        fleet="results/endurance-review/factory-square/fleet/"
        receipt=load(fleet+"browser.json")
        need(receipt["schema"]=="loadwise-square-fleet-browser/1" and
             receipt["page_sha256"]==digest(files["submission/Factory-Square.html"]) and
             receipt["wire_sha256"]==digest((ROOT/"results/endurance-v2/square-dispatch/wire.json.gz").read_bytes()),
             "Fleet floor snapshots do not belong to this map and route journal")
        for name in ("desktop.jpg","desktop-plan.jpg"):
            raw=(ROOT/fleet/name).read_bytes()
            need(digest(raw)==receipt["images"][name],"Fleet floor snapshot differs: "+name)
            scan_text(raw)
            files[fleet+name]=raw
        fleet_hash=digest((ROOT/fleet/"browser.json").read_bytes())
    rail_hash=None
    if b'id="railTitle"' in files["submission/Factory-Photographs.html"]:
        rail="results/endurance-review/factory-square/rail-film/"
        registration=(ROOT/rail/"camera.json").read_bytes()
        camera=json.loads(registration)
        recorded=(ROOT/"results/endurance-v2/rail-curve/report.json").read_bytes()
        trial=json.loads(recorded)
        frames=[row for row in trial["cases"]["corner_north"]["frames"]
                if row["tick"]%2==0 and 14.8<=row["time_s"]<=36.8]
        need(camera["schema"]=="loadwise-rail-browser-film/1" and camera["trial"]=="corner_north"
             and camera["page_sha256"]==digest(files["submission/Factory-Square.html"])
             and camera["report_sha256"]==digest(recorded) and camera["site_sha256"]==trial["site_sha256"]
             and camera["run_id"]==trial["run_id"] and camera["fps"]==25 and camera["decoder"]=="h264"
             and camera["dimensions"]==[1280,720] and camera["seconds"]==len(frames)/25
             and camera["frame_count"]==len(camera["samples"])==len(frames)==551,
             "Rail film is detached from the native corner study")
        need(all(all(s[k]==row[k] for k in ("tick","seq","time_s","s_m","x_m","y_m","yaw_rad","reason"))
                 for s,row in zip(camera["samples"],frames,strict=True)), "Rail film source samples differ")
        for name,key in (("freight.mp4","movie"),("shuttle.jpg","poster")):
            raw=(ROOT/rail/name).read_bytes()
            bound=camera[key]
            need(bound["file"]==name and bound["sha256"]==digest(raw) and bound["bytes"]==len(raw),
                 "Rail media bytes differ: "+name)
            files[rail+name]=raw
        rail_hash=digest(registration)
    gate=load(GATE+"isaac/camera.json")
    film=load(GATE+"tour/receipt.json")
    need((preview or square["dimensions"]==[3840,2160]) and gate["dimensions"]==[3840,2160] and
         film["frames"]==film["decoded_frames"]==469 and film["fps"]==25 and film["duration_s"]==18.76,
         "Wrong registered photography or walkthrough")
    photo_record=renditions(optics,gallery,check=True,preview=preview)
    expected={SQUARE+shot+".jpg":square["views"][shot]["sha256"] for shot in offered}
    for shot in photo_record["photos"].values():
        for v in shot["variants"].values():
            expected[GALLERY+v["file"]]=v["sha256"]
    expected[GATE+"isaac/passage.jpg"]=gate["views"]["passage"]["sha256"]
    expected[GATE+"tour/dispatch.mp4"]=film["files"]["dispatch.mp4"]
    for path,checksum in expected.items():
        f=optics/Path(path).name if path.startswith(SQUARE) else gallery/Path(path).name if path.startswith(GALLERY) else ROOT/path
        raw=f.read_bytes()
        need(digest(raw)==checksum,"Optical registration differs: "+path)
        scan_text(raw)
        files[path]=raw
    # The camera films and route proofs above belong to the archived full HTML.
    # Install the same current driver in all public entry points after validating those sources.
    if orders_page in files:
        for page in ("submission/Factory-Square.html", fleet_page, pallet_fleet):
            files[page] = current_practice(files[page])
    files["NOTICES.txt"]=((ROOT/"LICENSE").read_text("utf-8")+"\nThree.js r160 and RGBELoader\n"
        +(ROOT/"operator_ui/vendor/three-r160/LICENSE").read_text("utf-8")
        +"\nPoly Haven, CC0: https://polyhaven.com/license\nMachine Shop 01 by Sergej Majboroda, "
         "https://polyhaven.com/a/machine_shop_01\nConcrete Floor 02 and Plywood by Rob Tuytel, "
         "https://polyhaven.com/a/concrete_floor_02 and https://polyhaven.com/a/plywood\n").encode()
    dispatch_application_hash = None
    optics_assets = {}
    if orders_page in files:
        dispatch_application_hash = digest(files[fleet_page])
        files[fleet_page] = compact_page(files[pallet_fleet], files[fleet_page])
        need(len(files[fleet_page]) < 8192, "The dispatch loader must reuse the shared factory map")
        optics_assets = onboard_assets()
        files.update(optics_assets)
        scan_text(optics_assets["results/endurance-review/factory-square/onboard-optics/optics.json"])
    check_links(files)
    shared_pages = {}
    if turn_evidence and "submission/Freight-Loading.html" in files:
        # Charge the actual Loading transport (wrapper, loader and full
        # standalone payload) to the core before calculating either budget.
        from scripts.judge_shared_pages import STANDALONE, compact_shared_pages, register_files
        if register_shared_pages:
            register_files(files, names=STANDALONE)
        shared_pages.update(compact_shared_pages(files, names=STANDALONE))
    core_bytes=sum(len(v) for k,v in files.items() if k != first_delivery_movie and k not in ground_media and k not in pick_media and k not in forklift_media and k not in pallet_media and k not in turn_evidence)
    if turn_evidence:
        need(sum(map(len, turn_evidence.values())) < 35*1024*1024, "Unexpected evidence payload for nine turn trials")
    if pallet_media:
        need(len(files[pallet_fleet])<=12*1024*1024 and len(files[rack_page_name])<=4*1024*1024
             and sum(map(len,pallet_media.values()))<=120*1024*1024,"Unexpected recorded rack edition size")
        core_bytes-=len(files[pallet_fleet])+len(files[rack_page_name])
    if orders_page in files:
        orders_bytes = len(files[orders_page]) + order_member_bytes
        need(orders_bytes<=192*1024,"Unexpected public delivery extension size")
        core_bytes-=orders_bytes
    if "submission/factory-relay.js" in files:
        # No relay workcell code or textures are requested on the initial map.
        core_bytes -= sum(len(files[k]) for k in (RELAY, OPTICS, CELL, BALANCE))
    if "submission/factory-freight.js" in files:
        # The operator loads the cell from a button. The native replay is a
        # separate document opened from its evidence link, like the picking film.
        cell=files["submission/factory-freight.js"]
        commands=files["submission/Roller-Commands.html"]
        machines=files["submission/factory-rollers.js"]
        transfer=files["submission/West-Transfer.html"]
        need(len(cell)<=64*1024 and len(commands)<=160*1024 and len(machines)<=64*1024
             and len(transfer)<=128*1024 and all(
                 b'await script("'+name+b'")' in orders_app and b'src="'+name+b'"' not in orders_app
                 for name in (b'factory-freight.js',b'factory-rollers.js'))
             and all(name in cell for name in (b'Roller-Commands.html',b'West-Transfer.html')),
             "Unexpected on-demand freight resources")
        core_bytes-=sum(map(len,(cell,commands,machines,transfer)))
    mobile_pick = "submission/Twin-Mobile-Pick.html"
    if mobile_pick in files:
        # Keep the complete on-demand study, including its optional WebGL view,
        # within the original 1.5 MiB. None of these files belongs on map startup.
        from operator_ui.pickup_motion import SCENE, POSES
        pickup_bytes = len(files[mobile_pick])
        if SCENE in files or POSES in files:
            pickup_bytes += len(files[SCENE]) + len(files[POSES])
            sri = "sha256-" + base64.b64encode(hashlib.sha256(files[SCENE]).digest()).decode()
            stamp = hashlib.sha256(files[POSES]).hexdigest()
            need(any(sri in value and stamp in value and "<script src=\"pickup-scene.js\"" not in value
                     for value in registered.values()), "Missing paired motion registration")
        need(pickup_bytes <= 1536*1024, "Unexpected paired transfer replay size")
        core_bytes -= pickup_bytes
        need(len(opening) <= 1024*1024 and b'preload="none"' in files[gallery_page],
             "The optional opening film must stay under 1 MiB and load on demand")
        core_bytes -= len(opening)
    if forklift_media:
        desk_bytes = len(files["submission/Shipping-Forklift.html"])
        need(desk_bytes <= 5*1024*1024 and sum(map(len,forklift_media.values())) <= (len(forklift_media)//2)*CAP,
             "Unexpected on-demand forklift payload")
        core_bytes -= desk_bytes
    if pick_media:
        desk_bytes = len(files["submission/Shipping-Pick.html"])
        need(desk_bytes <= 3*1024*1024 and sum(map(len,pick_media.values())) <= CAP,
             "Unexpected on-demand shipping workcell size")
        core_bytes -= desk_bytes
    if fleet_page in files:
        core_bytes-=len(files[fleet_page])
    if section_replay:
        # This standalone, on-demand Three.js workstation includes all recorded links,
        # commands, fixtures and local materials. Keep the landing page budget intact.
        need(len(files[mixed_page])<=22*1024*1024, "Unexpected mixed-floor replay size")
        core_bytes-=len(files[mixed_page])
    if driving_photos:
        # Full-size images are fetched only on request; keep previews inside the core budget.
        core_bytes -= sum(len(raw) for path, raw in driving_photos.items() if not path.endswith("-preview.jpg"))
    if control_page:
        # The LWFC replay opens from its own links; neither the landing nor the map requests it or the run files and
        # sources it links (each file is the repository's, byte for byte).
        need(len(files[control_page])<=2*1024*1024 and sum(map(len,control_media.values()))<=4*1024*1024,
             "Unexpected Factory control payload")
        core_bytes -= len(files[control_page]) + sum(map(len,control_media.values()))
    # Onboard cameras load their optical samples on approach. The landing never requests this atlas.
    core_bytes -= sum(map(len, optics_assets.values()))
    if ground_camera:
        # The enhanced offline workcell carries its own HDR environment and detailed factory mesh.
        # Keep it separate from the historical core budget and the five on-demand camera objects.
        desk_bytes=len(files["submission/Ground-Freight.html"])
        core_bytes-=desk_bytes
        desk_limit=(5*1024*1024)+(128*1024 if ground_guide else 0)
        need(desk_bytes<=desk_limit,"Unexpected offline freight-viewer size")
    core_bytes -= delivery_viewer_bytes
    need(operator_stop_bytes <= 15*1024, "Registered operator stop controls exceed 15 KiB")
    need(forklift_drive_bytes - operator_stop_bytes <= 32*1024, "Unexpected optional forklift driving edition size")
    core_bytes -= forklift_drive_bytes
    # These two signed resources are requested only by the enhanced control room.
    # The independent driving and whole-site budgets still apply.
    need(workspace_bytes <= 20*1024, "Factory map controls and walkthrough exceed 20 KiB")
    core_bytes -= workspace_bytes
    core_bytes -= dispatch_bytes
    # Loaded after the first order. Pay for both assets out of existing transport
    # savings below, with no change to the full-site budget.
    core_bytes -= results_bytes
    need(environment_bytes <= 56*1024, "Factory scenery and camera interface exceed 56 KiB")
    core_bytes -= environment_bytes
    core_bytes -= crossing_bytes
    core_bytes -= terrain_bytes
    core_bytes -= twin_front_bytes
    core_bytes -= dock_surface_bytes
    core_bytes -= equipment_bytes
    if first_delivery_movie:
        print(f"Factory core {core_bytes:,} bytes; delivery viewer and companions {delivery_viewer_bytes:,} bytes; "
              f"optional forklift drive {forklift_drive_bytes:,} bytes; factory scenery {environment_bytes:,} bytes")
    oversized = [k for k,v in files.items() if len(v) > CAP and k != first_delivery_movie]
    need(not oversized, f"Public file exceeds {CAP:,} bytes: {oversized}")
    need(core_bytes <= 40*1024*1024, f"Factory core exceeds 40 MiB: {core_bytes:,} bytes")
    ground_bytes = sum(map(len,ground_media.values()))
    need(ground_bytes <= 32*1024*1024, f"Ground media exceeds 32 MiB: {ground_bytes:,} bytes")
    if turn_evidence:
        from scripts.judge_shared_pages import compact_shared_pages, register_files
        if register_shared_pages:
            register_files(files)
        shared_pages.update(compact_shared_pages(files))
        if control_page:
            # The self-contained Shift F viewer is fetched only on demand. Pay
            # for every byte from the newly compressed turn study, including
            # its restoration wrapper. Both count against the whole-site cap.
            from operator_ui.export_traffic_stop import PAGE as stop_page, render as render_stop
            turn = "submission/Shipping-Turn-Evidence.html"
            payload = re.search(rb'data-src="(page-data/[0-9a-f]{64}\.bin)"', files[turn])
            need(payload and shared_pages[turn] == digest(turn_evidence[turn]), "Missing turn study")
            saving = len(turn_evidence[turn]) - len(files[turn]) - len(files["submission/"+payload[1].decode()])
            files[stop_page] = render_stop()
            need(len(files[stop_page]) + results_bytes <= saving, "Stop replay and shift results exceed turn transport savings")
            print(f"Shift F replay {len(files[stop_page]):,} + shift results {results_bytes:,} bytes within {saving:,} bytes saved on turn transport")
        check_links(files)
    manifest=dict(schema="loadwise-public-judge-stage/3",camera_sha256=photo_record["camera_sha256"],
                  renditions_sha256=digest((gallery/"renditions.json").read_bytes()),
                  files={k:dict(bytes=len(v),sha256=digest(v)) for k,v in sorted(files.items())})
    if shared_pages:
        manifest["shared_page_application_sha256"] = shared_pages
    if drive_hash:
        manifest["drive_camera_sha256"]=drive_hash
    if pick_media:
        manifest["shipping_pick_camera_sha256"] = digest((ROOT/"results/endurance-review/shipping-pick/camera.json").read_bytes())
    if forklift_media:
        manifest["shipping_forklift_camera_sha256"] = {
            run: digest((ROOT/"results/endurance-review/shipping-mobile-pick"/run/"camera.json").read_bytes())
            for run in ("native", "native-east")}
        if pallet_camera+"/forklift.jpg" in forklift_media:
            manifest["shipping_pallet_camera_sha256"] = digest((ROOT/pallet_camera/"camera.json").read_bytes())
    if fleet_hash:
        manifest["fleet_browser_sha256"]=fleet_hash
    if rail_hash:
        manifest["rail_camera_sha256"]=rail_hash
    if ground_camera:
        manifest["ground_camera_sha256"]=ground_camera
    if ground_guide:
        manifest["ground_guide_sha256"]=ground_guide
    if fleet_page in files:
        manifest["fleet_operations_sha256"]=digest(files[fleet_page])
    if pallet_media:
        manifest["pallet_fleet_sha256"]=digest(files[pallet_fleet])
        manifest["pallet_rack_camera_sha256"]=digest((ROOT/"results/endurance-review/pallet-rack/camera.json").read_bytes())
    if orders_page in files:
        manifest["fleet_orders_application_sha256"]=digest(orders_app)
        if forklift_drive_hash:
            manifest["forklift_driving_application_sha256"]=forklift_drive_hash
        if environment_hash:
            manifest["factory_environment_sha256"]=environment_hash
        manifest["fleet_dispatch_application_sha256"]=dispatch_application_hash
        manifest["onboard_optics_sha256"]=digest(optics_assets["results/endurance-review/factory-square/onboard-optics/optics.json"])
    files["manifest.json"]=(json.dumps(manifest,separators=(",",":"))+"\n").encode()
    if turn_evidence:
        # Raised on 2026-12-01 from 256 MiB - 1 MiB (267,386,880 bytes), the previous hosting budget,
        # to 261 MiB - 1 MiB (272,629,760 bytes): the site now also carries Factory-Control.html, the replay of the
        # registered LWFC shift, and the 35 run files and sources it links, byte for byte (about 5.0 MB). GitHub Pages
        # publishes sites of up to 1 GB; the cap stays just above this stage so that any further growth is a decision.
        # The explicitly requested first-delivery movie is verified against its
        # camera receipt and limited to 25 MiB. Its player, poster and captions
        # and the entire original site remain within the existing site budget.
        total = sum(len(v) for k,v in files.items() if k != first_delivery_movie)
        # The separately capped optical geometry is lazy-loaded by the driving edition.
        # The cable/ramp film, UHD plate and source trace are fetched only on
        # opening the study; the original Packing card counts against the core.
        # The signed shift controls have a separate 20 KiB allowance above, like the optional camera pass.
        need(total - environment_bytes - crossing_bytes - terrain_bytes - twin_front_bytes - operator_stop_bytes - dock_surface_bytes - equipment_bytes - workspace_bytes
             < 261*1024*1024 - 1024*1024,
             f"Public build exceeds the hosting budget: {total:,} bytes")
    out.mkdir(parents=True,exist_ok=True)
    present={f.relative_to(out).as_posix() for f in out.rglob("*") if f.is_file()}
    need(present<=files.keys(),"Output contains off-register files; select a clean staging directory")
    for path,raw in files.items():
        f=out/path
        need(f.resolve().is_relative_to(out.resolve()),"Path escapes the public release")
        if check:
            need(f.is_file() and f.read_bytes()==raw,"Staged file differs: "+path)
        else:
            f.parent.mkdir(parents=True,exist_ok=True)
            f.write_bytes(raw)
    print(f"{len(files)} public files, {sum(map(len,files.values())):,} bytes; largest {max(map(len,files.values())):,} bytes; registered images, decoded data and links verified.")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path,default=DIST)
    parser.add_argument("--check",action="store_true",
                        help="Compare staged files and, for a full release, both recorded browser manifests")
    parser.add_argument("--preview-optics",type=Path)
    parser.add_argument("--preview-gallery",type=Path)
    parser.add_argument("--register-shared-pages",action="store_true",
                        help="Refresh the stored transport bytes after changing a secondary simulation "
                             "or the delivery desk (operator_ui/static/shared_pages)")
    opts=parser.parse_args()
    if opts.register_shared_pages and (opts.check or opts.preview_optics or opts.preview_gallery):
        parser.error("Register shared pages from a full stage build")
    stage(opts.out,opts.check,opts.preview_optics,opts.preview_gallery,register_shared_pages=opts.register_shared_pages)
    if opts.check and not (opts.preview_optics or opts.preview_gallery):
        from scripts.check_public_release import check_gallery_stage

        check_gallery_stage((opts.out / "manifest.json").read_bytes())
        print("PASS both gallery receipts and their manifest copies match this stage")
