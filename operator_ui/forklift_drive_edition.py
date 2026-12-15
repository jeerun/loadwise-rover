"""Register the interactive forklift drive without rewriting a recorded map."""
import base64
from datetime import datetime
import gzip
from hashlib import sha256
from html import escape
import json
from pathlib import Path
from urllib.parse import urlsplit

from operator_ui.forklift_turn_attachments import scheduler_edits
from operator_ui.forklift_stop_attachments import stop_edits
from operator_ui.fleet_preview_attachments import preview_edits
from operator_ui.fleet_batch_attachments import batch_edits, shift_result_edits
from operator_ui.paired_optics_build import DRIVE_PUBLIC, checked_bundle
from operator_ui import pickup_motion
from scripts.judge_fleet_orders import register_extension, registered_extension


MODEL = "forklift-corner/1"
EDITS = "submission/forklift-drive-edition.json"
PRESENTATION = "submission/forklift-presentation.bin"
STYLE = "submission/fleet-operator.css"
FLOOR_SCRIPT = "submission/packing-floor.js"
FLOOR_STYLE = "submission/packing-floor.css"


def dispatch_endpoint_meta(config):
    """Expose the public route and which payment options that deployment offers."""
    funding = config.get("funding", "team-or-personal")
    if funding not in ("team-or-personal", "personal-only"):
        raise ValueError("Unknown dispatch funding option")
    endpoint = config["endpoint"]
    if endpoint is None:
        return ""
    if not isinstance(endpoint, str) or any(c.isspace() for c in endpoint):
        raise ValueError("Expected a public HTTPS dispatch endpoint")
    url = urlsplit(endpoint)
    if (url.scheme != "https" or not url.hostname or url.username is not None
            or url.password is not None or url.query or url.fragment or not url.path.strip("/")):
        raise ValueError("Use the public HTTPS interpretation route without credentials, query or fragment")
    if funding == "personal-only" and url.path != "/interpret":
        raise ValueError("Personal keys require the HTTPS /interpret route")
    funding_attr = ' data-funding="personal-only"' if funding == "personal-only" else ""
    if "team_expires_at" in config:
        expiry = config["team_expires_at"]
        if funding != "team-or-personal" or not isinstance(expiry, str):
            raise ValueError("A team cutoff requires a team-funded service and a UTC timestamp")
        utc_format = "%Y-%m-%dT%H:%M:%SZ"
        if datetime.strptime(expiry, utc_format).strftime(utc_format) != expiry:
            raise ValueError("Use an ISO UTC timestamp for the Team API cutoff")
        funding_attr = f' data-funding="team-or-personal" data-team-expires-at="{expiry}"'
    return '<meta name="loadwise-dispatch-api" content="' + escape(endpoint, quote=True) + '"' + funding_attr + '>'


def map_camera_assets(files):
    files[FLOOR_SCRIPT] = checked_bundle(bundle="map-cameras")
    files[FLOOR_STYLE] = checked_bundle(bundle="map-style")
    script_sri = base64.b64encode(sha256(files[FLOOR_SCRIPT]).digest()).decode()
    style_sri = base64.b64encode(sha256(files[FLOOR_STYLE]).digest()).decode()
    script = f'<script src="packing-floor.js" integrity="sha256-{script_sri}" crossorigin="anonymous"></script>'
    sheet = f'<link rel="stylesheet" href="packing-floor.css" integrity="sha256-{style_sri}" crossorigin="anonymous">'
    return script, sheet


def decoded_edits(packet, presentation=None):
    """Read the original plain or current compact driving edition."""
    rows = packet["edits"]
    if "scheduler_gzip" in packet:
        rows = json.loads(gzip.decompress(base64.b64decode(packet["scheduler_gzip"], validate=True))) + rows
    if "presentation_sha256" in packet or presentation is not None:
        if "presentation_gzip" in packet or not presentation or sha256(presentation).hexdigest() != packet.get("presentation_sha256"):
            raise ValueError("Drive presentation registration mismatch")
        rows = rows + json.loads(gzip.decompress(presentation))
    for key in ("presentation_gzip", "relay_gzip"):
        if key in packet:
            rows = rows + json.loads(gzip.decompress(base64.b64decode(packet[key], validate=True)))
    return rows


def map_projection_edits():
    """Use one size for the pins in a draw. Input handlers still measure on demand."""
    return {
        "T, world, reg, stage, rigs, trails, actors: model.actors,":
            "T, world, reg, site, stage, rigs, trails, actors: model.actors,",
        "function project(x,y,z=0){": "function project(x,y,z=0,width,height){",
        "[(p.x+1)*area.clientWidth/2,(1-p.y)*area.clientHeight/2]":
            "[(p.x+1)*(width??area.clientWidth)/2,(1-p.y)*(height??area.clientHeight)/2]",
        "function positionPins(){\n    const w=area.clientWidth,h=area.clientHeight;":
            "function positionPins(w,h,project){",
        "function positionPins(){\n    if(!active)return;":
            "  const placeCompactPins = compactFleetPins(layer,pins);\n"
            "  function positionPins(w,h,project,perspective){\n    if(!active)return;",
        'pin.style.top=xy[1]+"px";}\n    }\n  }\n  function drawPlan(ctx,projection,scale){':
            'pin.style.top=xy[1]+"px";}\n    }\n    placeCompactPins(w);\n  }\n  function drawPlan(ctx,projection,scale){',
        "floor[0]>map.clientWidth||floor[1]>map.clientHeight": "floor[0]>w||floor[1]>h",
        "xy[0]>map.clientWidth-4||xy[1]>map.clientHeight-4": "xy[0]>w-4||xy[1]>h-4",
        "    positionPins();\n    window.observeFleetMapCanvas":
            "    const w=area.clientWidth,h=area.clientHeight;\n"
            "    const projectPin=(x,y,z=0)=>project(x,y,z,w,h);\n"
            "    positionPins(w,h,projectPin);\n    window.observeFleetMapCanvas",
        "fleet?.positionPins();":
            'const perspective=(streetView||rail?.following)&&mode==="orbit";\n'
            '    fleet?.positionPins(w,h,projectPin,perspective);',
        '    const perspective=(streetView||rail?.following)&&mode==="orbit";$("scaleBar").hidden=perspective;':
            '    $("scaleBar").hidden=perspective;',
        # RT1 chooses its own offset after the fleet labels. Include the floor marker and camera dock
        # in that search so its final position cannot steal their taps.
        '#fleetEditMapOrder"': '#fleetEditMapOrder,#packingFloorPin,"+fleetMapObstacles',
        "const slot=offsets.find(([dx,dy])=>{": "let slot=offsets.find(([dx,dy])=>{",
        "if(!slot){pin.hidden=true;return;}":
            "slot??=window.freeRailSlot?.(p,w,h,bounds,other);if(!slot){pin.hidden=true;return;}",
        "const a=project(...mid),b=project(mid[0]+1,mid[1]),px=":
            "const a=projectPin(...mid),b=projectPin(mid[0]+1,mid[1]),px=",
        'if(perspective)$("scaleLabel").textContent=': "let scaleText;\n    if(perspective)scaleText=",
        '$("scaleLabel").textContent=length+" m E–W";\n    }':
            'scaleText=length+" m E–W";\n    }\n'
            '    const label=$("scaleLabel");if(label.textContent!==scaleText)label.textContent=scaleText;',
    }


def camera_locator_edits():
    return {
        "  let mapSurface;": "  let mapSurface, mapLocator;\n  const present = window.makeMapPresenter?.();",
        "window.observeFleetMapCanvas = source => {\n    mapSurface = source;":
            "window.observeFleetMapCanvas = (source, vehicle, project, w, h) => {\n"
            "    mapSurface = source;\n    present?.(source);\n    mapLocator = vehicle ? captureCameraLocator(vehicle, project, w, h) : null;",
        "window.renderFleetMapThumbnail = canvas => {": "window.renderFleetMapThumbnail = (canvas, vehicle, name) => {",
        "    ctx.drawImage(source, x, y, w, h);":
            """    ctx.drawImage(source, x, y, w, h);
    const locator = paintCameraLocator(ctx, mapLocator?.vehicle === vehicle ? mapLocator : null, x, y, w, h);
    const button = canvas.parentElement;
    const locate = locator && !locator.inside ? vehicle : "";
    if (locate !== (button.dataset.locateVehicle || "")) {
      if (locate) button.dataset.locateVehicle = locate;
      else delete button.dataset.locateVehicle;
    }
    const caption = locate ? " Locate" : " Map";
    const captionText = button.querySelector(".cameraMapCaption").lastChild;
    if (captionText.textContent !== caption) captionText.textContent = caption;
    const label = locate ? "Locate " + name + " on factory map · outside map view" : "Return to factory map · " + name;
    if (button.getAttribute("aria-label") !== label) { button.setAttribute("aria-label", label); button.title = label; }""",
        "dest: [x, y, w, h], frame: mapFrame}": "dest: [x, y, w, h], frame: mapFrame, locator}",
        "window.renderFleetMapThumbnail?.(overhead)": "window.renderFleetMapThumbnail?.(overhead, viewed, names.get(viewed))",
        "  function selectCamera(id, trigger) {": """  function revealCameraSwitch() {
    if (!viewed || switcher.scrollWidth <= switcher.clientWidth) return;
    const box = switcher.getBoundingClientRect();
    const item = switches.get(viewed).getBoundingClientRect();
    // Match the strip's snap-start stops without moving the map, page or focus.
    if (item.left < box.left || item.right > box.right) switcher.scrollLeft += item.left - box.left;
  }
  new ResizeObserver(revealCameraSwitch).observe(switcher);
  function selectCamera(id, trigger) {""",
        "    viewed = id;\n    dock.dataset.vehicle = id;":
            '    viewed = id;\n    mapSampleAt = -Infinity; frozenMap = "";\n    dock.dataset.vehicle = id;\n    revealCameraSwitch();',
        "back.onclick = () => { returnToMap(true); refresh(); };": """back.onclick = () => {
    const locate = back.dataset.locateVehicle === viewed ? viewed : "";
    returnToMap(true);
    if (locate) map.dispatchEvent(new CustomEvent("loadwise:locate-vehicle", {detail:locate}));
    refresh();
  };""",
        "  let lastCoveredMapPaint = -Infinity;":
            """  let lastCoveredMapPaint = -Infinity, cameraSubject = "", preparedMap=0;
  document.addEventListener("loadwise:camera-vehicle", event => {
    cameraSubject = event.detail.vehicle || "";
    lastCoveredMapPaint = -Infinity;
    // Returning can also resize the desk. The next normal map frame sees its final layout.
    if (cameraSubject && fleet?.active) render();
  });
  area.addEventListener("loadwise:locate-vehicle", event => {
    const scene = window.fleetVehicleCameraScene?.();
    const actor = scene?.active() && scene.actors.get(event.detail);
    if (!actor) return;
    focus = actor.xy.slice();
    // Clear the previous section highlight while retaining the operator's zoom and view.
    department(null, null, false);
  });""",
        'window.observeFleetMapCanvas?.(mode === "plan" || !gl ? plan : canvas);':
            'window.observeFleetMapCanvas?.(mode === "plan" || !gl ? plan : canvas, cameraSubject, projectPin, w, h);',
    }


def register(files, application, loader_name, *, register_transport=False):
    """Verify every insertion against the offline application the loader reconstructs."""
    script = checked_bundle(drive=True)
    sri = base64.b64encode(sha256(script).digest()).decode()
    tag = '<script src="forklift-drive.min.js" integrity="sha256-' + sri + '" crossorigin="anonymous"></script>'
    style = checked_bundle(bundle="operator-style")
    files[STYLE] = style
    style_sri = base64.b64encode(sha256(style).digest()).decode()
    sheet = '<link rel="stylesheet" href="fleet-operator.css" integrity="sha256-' + style_sri + '" crossorigin="anonymous">'
    floor_script, floor_sheet = map_camera_assets(files)
    schedule = scheduler_edits()
    edits = dict(schedule)
    edits.update(stop_edits())
    edits.update(preview_edits())
    edits.update(map_projection_edits())
    # The desk disables Send while the route reply is pending. Keep keyboard
    # operators in the order form when it completes, unless they have moved on.
    submit = "      submission = true;\n      feedback = null;"
    edits[submit] = '      const keyboardSend = $("deliverySend").matches(":focus-visible");\n' + submit
    # Follow only an admitted, deliberate touch delivery. If the operator has
    # moved on (or a tour is running), leave the current task and focus alone.
    admit = "if (order) latest.order = order.order;"
    edits[admit] = """if (order) {
          latest.order = order.order;
          if (phoneActions.matches && !keyboardSend && order.decision === "ADMIT" &&
              tour.hidden && !desk.hasAttribute("data-composing") &&
              (document.activeElement === document.body || desk.contains(document.activeElement)) &&
              $("deliverySend").getBoundingClientRect().bottom > 0 &&
              $("deliverySend").getBoundingClientRect().top < innerHeight) {
            $("deliveryLocate").click();
            showMapHeader();
          }
        }"""
    finish = "submission = false; loadField.disabled = picker.disabled = false; render();"
    edits[finish] = finish + """
        if (keyboardSend && document.hasFocus() && document.activeElement === document.body) {
          const send = $("deliverySend");
          (send.disabled ? picker : send).focus({preventScroll:true});
        }"""
    # Compact screens get the same mounted lenses when the operator expands
    # the map. Keep the embedded phone map clear for picking a destination.
    desktop = 'const desktop = matchMedia("(min-width: 1080px) and (any-hover: hover)");'
    edits[desktop] = desktop + '\n  const dockAvailable = () => desktop.matches || Boolean(map.closest(".mapExpanded"));'
    edits['!names.has(id) || !desktop.matches'] = '!names.has(id) || !dockAvailable()'
    edits['const active = desktop.matches && document.body.matches'] = 'const active = dockAvailable() && document.body.matches'
    edits['desktop.addEventListener("change", refresh);'] = ('desktop.addEventListener("change", refresh);\n  '
                                                           'document.addEventListener("loadwise:map-expanded", refresh);')
    # A shortcut from the compact map returns to that same layout. Entering
    # from an already-expanded map keeps its existing return behavior.
    ready = 'dock.dataset.ready = "true";'
    edits[ready] = 'const touchCamera = window.installFleetTouchCamera?.(map, names, selectCamera);\n  ' + ready
    focus = 'if (restoreFocus) {\n      const target = opener?.isConnected'
    edits[focus] = '''if (restoreFocus && opener === touchCamera) {
      if (map.closest(".mapExpanded")) document.getElementById("mapSizeToggle").click();
      (touchCamera.offsetWidth ? touchCamera : browse).focus({preventScroll:true});
    } else ''' + focus
    dock_media = '@media (min-width: 1080px) and (any-hover: hover) {\n  .deliveryEdition[data-fleet=true]:not([data-photo=true]) #fleetCameras {'
    edits[dock_media] = dock_media.replace('@media (min-width: 1080px) and (any-hover: hover)', '@media screen')
    # The archived fleet cameras have their own signed HTML and optics bundle.
    # Attach the current lens at their private renderer only for the driving edition.
    shadow_cache = "const localShadows = new Map();"
    static = Path(__file__).with_name("static")
    # Add shortcuts in the desk's scope. The recorded offline application
    # retains its original controls and its verified camera/film identity.
    phone = '    const phoneActions = matchMedia("(max-width:640px)");'
    edits[phone] = """    // Use the existing carton finder and delivery form, so opening either
    // shortcut cannot create an order or change a pending selection.
    const shortcuts = document.createElement("div");
    shortcuts.id = "mobileOrders";
    const single = document.createElement("button");
    single.id = "singleOrder";
    single.type = "button";
    single.textContent = "One delivery ↓";
    single.setAttribute("aria-label", "One delivery. Choose a load and destination");
    single.setAttribute("aria-controls", "deliveryDesk");
    single.onclick = () => {
      desk.tabIndex = -1;
      desk.focus({preventScroll:true});
      desk.scrollIntoView({block:"center", behavior:"instant"});
    };
    shortcuts.append(single);
    launch.after(shortcuts);
    // Keep the header and fleet visible together on a portrait screen.
    // A short landscape screen still follows the selected vehicle.
    function showMapHeader() {
      if ($("map").getBoundingClientRect().bottom + scrollY <= innerHeight + 1)
        scrollTo({top:0, behavior:"instant"});
    }
    const back = document.createElement("button");
    back.id = "orderMap";
    back.type = "button";
    back.textContent = "Map ↑";
    back.setAttribute("aria-label", "Return to the map without sending");
    back.setAttribute("aria-controls", "map");
    back.onclick = () => {
      single.focus({preventScroll:true});
      single.scrollIntoView({block:"start", behavior:"instant"});
      showMapHeader();
    };
    $("deliveryTitle").after(back);
""" + phone
    edits['$("deliverySend").before(findBox)'] = "shortcuts.append(findBox)"
    # A separate tab keeps the current dispatch and camera clock intact.
    from operator_ui import aisle_planner
    files[aisle_planner.PAGE] = aisle_planner.render()
    # Stop comparisons are isolated from the working shift. Both alternatives
    # receive a fresh scheduler and the same admitted route catalogue.
    entry_code = checked_bundle(bundle="stop-entry")
    for suffix, bundle, placeholder in (("js", "stop-study", b"@STOP_JS@"), ("css", "stop-style", b"@STOP_STYLE@")):
        content = checked_bundle(bundle=bundle)
        files[f"submission/compare-stops.{suffix}"] = content
        entry_code = entry_code.replace(placeholder, b"sha256-" + base64.b64encode(sha256(content).digest()))
    files["submission/stop-entry.js"] = entry_code
    integrity = base64.b64encode(sha256(entry_code).digest()).decode()
    tag += f'<script src="stop-entry.js" integrity="sha256-{integrity}" crossorigin="anonymous"></script>'
    actors = "  const stage=new T.Group(),rigs=new Map(),buttons=new Map(),pins=new Map(),trails=new Map(),hiddenOriginals=new Map();"
    edits[actors] = actors + """
  window.newStopModel=()=>{
    const paths=globalThis.fleetCornerMotion.create(site,inventory,shipping.pilotSolids);
    return [()=>squareFleetSchedule(site,cases,inventory,runId,shipping.fleetCargo,paths),paths];
  };"""
    monitor = '  narrow.addEventListener("change", positionMonitor);'
    edits[monitor] = monitor + '\n  window.installStopComparison?.(monitor,readFleetExchange);'
    # The modal has its own renderer. Avoid an expensive second paint of the
    # covered factory during its first turn. Never touch the scheduler clock.
    map_guard = '    if($("pilot")?.open||!area.clientWidth)return;'
    edits[map_guard] = '    if(document.documentElement.classList.contains("comparingStops"))return;\n' + map_guard
    # The loader can show the registered site while the optical fittings
    # arrive. Keep the normal pin pass, including the numbered draft routes.
    # Only a real WebGL paint counts toward the original "drawn" flag.
    map_paint = "      gl.render(world,camera());"
    edits[map_paint + "drawn=true;"] = """      if(drawn||!window.fleetOpeningPlan?.(canvas,site,shipping,geomBox,project,w,h,render)){
      if(fleet?.active && window.top===window){
        const phase=window.fleetEnvironmentInspection?2:1;
        if(phase>preparedMap){gl.compile(world,camera());preparedMap=phase}
      }
""" + map_paint + "drawn=true;\n      }"
    history = '    previousCount = state.history.length;'
    edits[history] = history + """
    const compareStops=document.getElementById("compareStops");
    if(compareStops && compareStops.hidden!==(previousCount>0)) compareStops.hidden=previousCount>0;"""
    links = '    nav.append($("qnxCoverageLink"), evidence);'
    edits[links] = """    const planner = document.createElement("a");
    planner.id = "aislePlanner";
    planner.href = "Aisle-Planner.html";
    planner.target = "_blank";
    planner.rel = "noopener noreferrer";
    planner.setAttribute("aria-label", "Aisle planner. Check your own routes in a new tab");
    planner.innerHTML = "<span>Aisle&nbsp;</span>planner";
    nav.append(planner, $("qnxCoverageLink"), evidence);"""
    entry_css = checked_bundle(bundle="shortcut-style").decode()
    # Share one cached control-room script across the map and cameras. The signed
    # attachment only wires controls into the historical dispatch application.
    workspace = checked_bundle(bundle="workspace")
    tour_style = checked_bundle(bundle="workspace-style")
    if len(workspace) + len(tour_style) > 20 * 1024:
        raise ValueError("Factory map controls and walkthrough exceed 20 KiB")
    files["submission/fleet-workspace.js"] = workspace
    files["submission/fleet-tour.css"] = tour_style
    workspace_sri = base64.b64encode(sha256(workspace).digest()).decode()
    tour_sri = base64.b64encode(sha256(tour_style).digest()).decode()
    tag += f'<script src="fleet-workspace.js" integrity="sha256-{workspace_sri}" crossorigin="anonymous"></script>'
    sheet += f'<link rel="stylesheet" href="fleet-tour.css" integrity="sha256-{tour_sri}" crossorigin="anonymous">'
    # The public desk reuses the original order, receiver and roster updates.
    # Only static optical fittings and a read-out are added to the survey.
    board = checked_bundle(bundle="shift-board")
    board_style = checked_bundle(bundle="board-style")
    files["submission/shift-board.js"] = board
    files["submission/shift-board.css"] = board_style
    board_sri = base64.b64encode(sha256(board).digest()).decode()
    style_sri = base64.b64encode(sha256(board_style).digest()).decode()
    tag += f'<script src="shift-board.js" integrity="sha256-{board_sri}" crossorigin="anonymous"></script>'
    sheet += f'<link rel="stylesheet" href="shift-board.css" integrity="sha256-{style_sri}" crossorigin="anonymous">'
    # A vehicle can already have an ETA while waiting for a departure slot.
    # Count only active routes. The strip reports waiting and braking separately.
    moving = 'setCopy($("shiftMoving"), String(state.vehicles.filter(v => v.eta_remaining_s != null).length));'
    edits[moving] = moving.replace("v.eta_remaining_s != null", 'v.state === "Moving" && !v.operator_stop')
    paint = "      renderHandoffs(state, latest);"
    edits[paint] = paint + "\n      window.showShiftStrip?.(state);"
    unavailable = '        setCopy(announcement, feedback || "No available vehicle has an approved route to this destination. Choose another destination or use manual controls.");'
    edits[unavailable] = """        const kinds = visit ? ["scout"] : loads.get(loadField.value).vehicles;
        const pool = state.vehicles.filter(v => kinds.includes(v.kind));
        const busy = pool.length && pool.every(v => v.handling || v.cargo_aboard ||
          v.eta_remaining_s != null || v.state === "Waiting" || v.state === "Requesting");
        const message = busy ? "No available vehicle for another " +
          (visit ? "visit. Scout is busy." : loadField.value === "loaded-pallet" ?
           "pallet. Both forklifts are busy." : "case. Both carriers are busy.") :
          "No available vehicle has an approved route to this destination. Choose another destination or use manual controls.";
        setCopy(announcement, feedback || message);"""
    # Only a visit to the paired pickup requests poses and WebGL dressing.
    motion = checked_bundle(bundle="pickup-scene")
    poses_hash = pickup_motion.register(files, motion, register_transport)
    motion_sri = base64.b64encode(sha256(motion).digest()).decode()
    tag += f'<meta name="pickup-motion" content="sha256-{motion_sri}" data-poses="{poses_hash}">'
    # Keep natural-language ordering on the interactive map. The archived
    # operator edition and the recorded QNX inputs retain their original bytes.
    dispatch = checked_bundle(bundle="fleet-dispatch")
    dispatch_style = checked_bundle(bundle="dispatch-style")
    files["submission/fleet-dispatch.js"] = dispatch
    files["submission/fleet-dispatch.css"] = dispatch_style
    dispatch_sri = base64.b64encode(sha256(dispatch).digest()).decode()
    dispatch_style_sri = base64.b64encode(sha256(dispatch_style).digest()).decode()
    dispatch_bindings = {**shift_result_edits(), **batch_edits()}
    launch = checked_bundle(bundle="fleet-launcher").decode()
    for kind, bundle in (("js", "shift-results"), ("css", "shift-style")):
        asset = checked_bundle(bundle=bundle)
        files["submission/fleet-results." + kind] = asset
        integrity = base64.b64encode(sha256(asset).digest()).decode()
        launch = launch.replace(f"@RESULTS_{kind.upper()}_SRI@", "sha256-" + integrity)
    launch = launch.replace("@DISPATCH_JS_SRI@", "sha256-" + dispatch_sri)
    launch = launch.replace("@DISPATCH_CSS_SRI@", "sha256-" + dispatch_style_sri)
    service = json.loads((static / "fleet_dispatch_service.json").read_text(encoding="utf-8"))
    dispatch_bindings["</head>"] = dispatch_endpoint_meta(service) + "<script>" + launch + "</script></head>"
    hooks = json.dumps(list(dispatch_bindings.items()), separators=(",", ":"), ensure_ascii=False).encode()
    files["submission/fleet-dispatch-hooks.json"] = hooks
    edits.update(camera_locator_edits())
    # Keep the archived walker's bindings as fallback if the optional script is unavailable.
    entry = "    const entry = new URL(location.href);"
    edits[entry] = "    shiftTour = window.installShiftTour?.(desk, tour, tourStart, markTourControl);\n" + entry
    edits["    const tour = $(\"deliveryTour\");"] = "    let shiftTour;\n    const tour = $(\"deliveryTour\");"
    edits["      if (!tour.hidden) {"] = "      if (!tour.hidden && shiftTour) shiftTour.update();\n      else if (!tour.hidden) {"
    edits["      openTour();"] = "      tourStart.click();"
    dock = checked_bundle(bundle="dock-surfaces")
    files["submission/fleet-dock-surfaces.js"] = dock
    dock_sri = base64.b64encode(sha256(dock).digest()).decode()
    lens = checked_bundle(bundle="fleet-lenses").decode()
    edits[shadow_cache] = shadow_cache + "\n" + lens.replace("@DOCK_INTEGRITY@", "sha256-" + dock_sri)
    ident = '  const key = "loadwise.ident.seen";'
    edits[ident] = (checked_bundle(bundle="header-ident").decode()
                    + "\n  if (presentFleetHeaderIdent()) return;\n" + ident)
    edits["Math.min(devicePixelRatio || 1, 1440 / Math.max(1,rect.width), 810 / Math.max(1,rect.height))"] = (
        "window.fleetLensScale(rect, picture, !paused, timestamp)"
    )
    lens_draw = "renderer.render(scene.world, lens);"
    edits[lens_draw] = ("frameFleetLensShadow(scene, renderer, lens, canvas, vehicle);\n    "
                        "if (prepareFleetLens(scene, renderer, lens, canvas)) return false;\n    "
                        "window.renderFleetView(renderer, scene.world, lens, canvas);")
    edits['ready ? "" : "Camera unavailable"'] = (
        'ready ? "" : canvas.dataset.cameraStatus === "preparing" ? "Opening camera…" : "Camera unavailable"'
    )
    wake = 'document.addEventListener("visibilitychange", refresh);'
    edits[wake] = wake + '\n  document.addEventListener("loadwise:lens-ready", () => requestAnimationFrame(refresh));'
    # The existing two-truck observation camera can also follow the operator's selected vehicle.
    scene_fields = "actors: model.actors,"
    edits[scene_fields] = scene_fields + " survey: site,"
    restore = '<button id="fleetCameraRestore"'
    edits[restore] = ('<button type="button" data-track-vehicle aria-pressed="false" disabled>Track vehicle</button>\n      ' + restore)
    tracker = 'const switches = new Map();'
    edits[tracker] = tracker + '\n  const tracking = window.installFleetTrackingSwitch(viewer, picture, refresh);'
    render = "function render(views, paused) {"
    edits[render] = render + "\n    if (viewed) { const result = tracking.draw(viewed); if (result !== null) return result; }"
    close = 'function returnToMap(restoreFocus) {'
    edits[close] = close + "\n    tracking.reset();"
    # Packing faces the road at court_d. The section action opens a separate
    # browser simulation and keeps the operator's running shift in its tab.
    studies = "const studyLinks={"
    edits[studies] = studies + '\n      D:["Road crossing ↗","Mixed-Traffic.html","Open the delivery van crossing at Packing D in a new tab"],'
    # This independent carrier recording crosses the northern packing aisle.
    # Keep it distinct from the van at the central court junction.
    section = '<a id="fleetSectionStudy"'
    edits[section] = ('<a id="fleetFloorReplay" href="Packing-Fleet.html#cable" target="_blank" rel="noopener" '
                      'aria-label="Cable cover and ramp in the north Packing D aisle, recorded carrier (opens in a new tab)" '
                      'hidden>Cable cover &amp; ramp ↗</a>' + section)
    visibility = 'sectionStudy.hidden=!study;'
    edits[visibility] = visibility + '$("fleetFloorReplay").hidden=d?.id!=="D";'
    layer = 'layer.id="fleetLayer";layer.hidden=true;map.append(layer);'
    edits[layer] = layer + ('\n  const floorCamera=window.installPackingFloorPin?.({'
                            'layer,map,project,site,features:shipping.packing.floor_features});'
                            '\n  const mapMotion=window.installFleetMapMotion?.({layer,project});')
    tick = "model.update(dt);window.shippingRackMap.step(dt);"
    edits[tick] = ('model.update(dt);if($("fleetCameras")?.dataset.view==="camera")'
                   'mapMotion?.sample(model.actors,model.time);window.shippingRackMap.step(dt);')
    position = 'rackStock?.positionTag();'
    edits[position] = position + ('\n    floorCamera?.position(viewedSection()?.id);'
                                  '\n    mapMotion?.draw(model.actors,model.time,w,h,perspective);')
    draw = 'rackStock?.drawPlan(ctx,projection,scale);'
    edits[draw] = draw + '\n    floorCamera?.drawPlan(ctx,projection,scale);'
    gesture = 'canvas,.fleetCarPin,.fleetStationPin,#pins .pin'
    edits[gesture] = gesture + ',#packingFloorPin'
    menu = '["mapPickupReplay",'
    edits[menu] = ('["mapReplayOpening", "../index.html?intro=replay", "Replay opening"],\n      '
                   '["mapTwinFrontReplay", "Twin-Front-Replay.html", "Recorded front cameras · twin pickup"],\n      '
                   '["mapRoadCrossing", "Mixed-Traffic.html", "Road crossing · delivery van"],\n      '
                   '["mapFreightReplay", "../index.html?view=motion", "Freight crossing · recorded replay"],\n      '
                   '["mapFloorReplay", "Packing-Fleet.html#cable", "Cable cover & ramp · north Packing D"],\n      ' + menu)
    # Standalone dispatch has no parent camera desk to initialize the optical pass.
    opened = "stage.visible=true;panel.hidden=false;"
    edits[opened] = opened + "if(window.top===window)queueMicrotask(()=>window.installFleetBayLight(window));"
    log = "const log = fleetShiftLog(snapshot(), sourceMapHash);"
    edits[log] = log + f'\n    log.browser_motion_model = "{MODEL}";'
    edits["</head>"] = tag + floor_script + "</head>"
    # The legacy desk installs its own styles in the body after the signed map.
    edits["</body>"] = sheet + floor_sheet + "<style>" + entry_css + "</style></body>"
    # Mark the document itself so a captured shift can identify its motion model.
    html_start = application.decode().split("<html", 1)[1].split(">", 1)[0]
    html_tag = "<html" + html_start + ">"
    edits[html_tag] = html_tag[:-1] + ' data-drive-edition="' + MODEL + '">'
    from operator_ui import rack_carrier_edition
    direct = rack_carrier_edition.register(files)
    enhanced = application.decode()
    for before, after in (*edits.items(), *direct.items(), *dispatch_bindings.items()):
        if enhanced.count(before) != 1:
            raise ValueError(f"Forklift drive attachment did not match one location: {before[:90]!r}")
        enhanced = enhanced.replace(before, after, 1)
    target = sha256(enhanced.encode()).hexdigest()
    # Keep the stop/resume bindings plain and individually byte-accountable.
    # Compress the recurring scheduler strings separately from view changes.
    rows = list(edits.items())
    if rows[:len(schedule)] != list(schedule.items()):
        raise ValueError("The route bindings must precede stops and presentation")
    turns = json.dumps(rows[:len(schedule)], separators=(",", ":"), ensure_ascii=False).encode()
    rows = rows[len(schedule):]
    stop_keys = stop_edits().keys()
    split = max(i for i, (key, _) in enumerate(rows) if key in stop_keys) + 1
    visual = json.dumps(rows[split:], separators=(",", ":"), ensure_ascii=False).encode()
    encode = register_extension if register_transport else registered_extension
    routing = encode(turns, path=static / "shared_pages" / "Fleet-Drive-scheduler.bin")
    packed = encode(visual, path=static / "shared_pages" / "Fleet-Drive-presentation.bin")
    relay = json.dumps(list(direct.items()), separators=(",", ":"), ensure_ascii=False).encode()
    attached = encode(relay, path=static / "shared_pages" / "Fleet-Rack-relay.bin")
    patch = json.dumps(dict(model=MODEL, base=sha256(application).hexdigest(), result=target,
                            scheduler_gzip=base64.b64encode(routing).decode(),
                            relay_gzip=base64.b64encode(attached).decode(),
                            edits=rows[:split], presentation_sha256=sha256(packed).hexdigest()),
                       separators=(",", ":"), ensure_ascii=False).encode()
    files[DRIVE_PUBLIC] = script
    files[EDITS] = patch
    # Transfer the pinned gzip bytes directly, without base64 expansion on the first map.
    files[PRESENTATION] = packed
    loader = files[loader_name]
    anchor = b"document.write(expand(application));"
    if loader.count(anchor) != 1:
        raise ValueError("Missing verified map writer")
    # Finish all network work *before* document.open() destroys the loader.
    opening = b"document.open();"
    if loader.count(opening) != 1:
        raise ValueError("Missing verified map document")
    extension = """    function driveFiles() {
      return Promise.all([
        fetch("forklift-drive-edition.json", {mode:"same-origin"}),
        fetch("fleet-dispatch-hooks.json", {mode:"same-origin"}),
        fetch("forklift-presentation.bin", {mode:"same-origin"})
      ]);
    }
    if (driving) {
      const responses = await patch;
      if (responses.some(r=>!r.ok)) throw Error("Drive edition unavailable");
      const [bytes,hooksBytes,display] = await Promise.all(responses.map(r=>r.arrayBuffer()));
      if (await digest(bytes) !== "@PATCH_SHA@") throw Error("Drive registration mismatch");
      if (await digest(hooksBytes) !== "@HOOKS_SHA@") throw Error("Dispatch registration mismatch");
      const edition = JSON.parse(decoder.decode(bytes));
      if (edition.base !== hashes.offlineSha256) throw Error("Drive base mismatch");
      if (await digest(display) !== edition.presentation_sha256) throw Error("Drive presentation mismatch");
      async function bindings(payload) {
        const member = typeof payload === "string" ? Uint8Array.from(atob(payload), c => c.charCodeAt(0)) : payload;
        const data = new Blob([member]).stream().pipeThrough(new DecompressionStream("gzip"));
        return new Response(data).json();
      }
      const [routes, visual, relay] = await Promise.all([
        bindings(edition.scheduler_gzip), bindings(display), bindings(edition.relay_gzip)
      ]);
      for (const [before, after] of routes.concat(edition.edits,visual,relay,JSON.parse(decoder.decode(hooksBytes)))) {
        const at = application.indexOf(before);
        if (at < 0 || at !== application.lastIndexOf(before)) throw Error("Drive attachment mismatch");
        application = application.replace(before, () => after);
      }
      if (await digest(encoder.encode(expand(application))) !== edition.result) throw Error("Drive application mismatch");
      @OPENING_PLAN@
    }
"""
    start = loader.index(b"<script>\n(async function openFleetOrders()")
    body = start + len(b"<script>\n")
    end = loader.index(b"\n</script>", body)
    plan = checked_bundle(bundle="opening-plan").decode()
    extension = extension.replace("@OPENING_PLAN@", plan)
    extension = "\n".join(line.strip() for line in extension.splitlines())
    extension = extension.replace("@PATCH_SHA@", sha256(patch).hexdigest()).replace("@HOOKS_SHA@", sha256(hooks).hexdigest())
    launcher = loader[body:end].replace(opening, extension.encode() + opening)
    launcher_sri = base64.b64encode(sha256(launcher).digest())
    files["submission/open-fleet.js"] = launcher
    files[loader_name] = (loader[:start] + b'<script src="open-fleet.js" integrity="sha256-' + launcher_sri
                          + b'" crossorigin="anonymous">' + loader[end:])
    return target, len(script) + len(patch) + len(packed) + len(launcher)
