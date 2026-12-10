"""Register the interactive forklift drive without rewriting a recorded map."""
import base64
from hashlib import sha256
import json
from pathlib import Path

from operator_ui.forklift_turn_attachments import scheduler_edits
from operator_ui.forklift_stop_attachments import stop_edits
from operator_ui.fleet_preview_attachments import preview_edits
from operator_ui.paired_optics_build import DRIVE_PUBLIC, checked_bundle


MODEL = "forklift-corner/1"
EDITS = "submission/forklift-drive-edition.json"
STYLE = "submission/fleet-operator.css"
FLOOR_SCRIPT = "submission/packing-floor.js"
FLOOR_STYLE = "submission/packing-floor.css"


def map_camera_assets(files):
    static = Path(__file__).with_name("static")
    files[FLOOR_SCRIPT] = checked_bundle(bundle="map-cameras")
    styles = ("packing_floor_pin.css", "packing_floor_camera.css", "fleet_touch_camera.css")
    files[FLOOR_STYLE] = "\n".join((static / name).read_text(encoding="utf-8") for name in styles).encode()
    script_sri = base64.b64encode(sha256(files[FLOOR_SCRIPT]).digest()).decode()
    style_sri = base64.b64encode(sha256(files[FLOOR_STYLE]).digest()).decode()
    script = f'<script src="packing-floor.js" integrity="sha256-{script_sri}" crossorigin="anonymous"></script>'
    sheet = f'<link rel="stylesheet" href="packing-floor.css" integrity="sha256-{style_sri}" crossorigin="anonymous">'
    return script, sheet


def register(files, application, loader_name):
    """Verify every insertion against the offline application the loader reconstructs."""
    script = checked_bundle(drive=True)
    sri = base64.b64encode(sha256(script).digest()).decode()
    tag = '<script src="forklift-drive.min.js" integrity="sha256-' + sri + '" crossorigin="anonymous"></script>'
    style = Path(__file__).with_name("static").joinpath("fleet_operator_finish.css").read_text(encoding="utf-8").encode()
    files[STYLE] = style
    style_sri = base64.b64encode(sha256(style).digest()).decode()
    sheet = '<link rel="stylesheet" href="fleet-operator.css" integrity="sha256-' + style_sri + '" crossorigin="anonymous">'
    floor_script, floor_sheet = map_camera_assets(files)
    edits = dict(scheduler_edits())
    edits.update(stop_edits())
    edits.update(preview_edits())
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
    dock = (static / "fleet_dock_surfaces.js").read_text(encoding="utf-8").encode()
    files["submission/fleet-dock-surfaces.js"] = dock
    dock_sri = base64.b64encode(sha256(dock).digest()).decode()
    finish = (static / "fleet_dispatch_finish.js").read_text(encoding="utf-8")
    finish = finish.replace("@DOCK_INTEGRITY@", "sha256-" + dock_sri)
    lens = (static / "fleet_focus_lens.js").read_text(encoding="utf-8")
    edits[shadow_cache] = shadow_cache + "\n" + lens + "\n" + finish
    lens_draw = "renderer.render(scene.world, lens);"
    edits[lens_draw] = "frameFleetLensShadow(scene, renderer, lens, canvas, vehicle);\n    " + lens_draw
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
                            'layer,map,project,site,features:shipping.packing.floor_features});')
    position = 'rackStock?.positionTag();'
    edits[position] = position + '\n    floorCamera?.position(viewedSection()?.id);'
    draw = 'rackStock?.drawPlan(ctx,projection,scale);'
    edits[draw] = draw + '\n    floorCamera?.drawPlan(ctx,projection,scale);'
    gesture = 'canvas,.fleetCarPin,.fleetStationPin,#pins .pin'
    edits[gesture] = gesture + ',#packingFloorPin'
    menu = '["mapPickupReplay",'
    edits[menu] = ('["mapTwinFrontReplay", "Twin-Front-Replay.html", "Recorded front cameras · twin pickup"],\n      '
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
    edits["</body>"] = sheet + floor_sheet + "</body>"
    # Mark the document itself so a captured shift can identify its motion model.
    html_start = application.decode().split("<html", 1)[1].split(">", 1)[0]
    html_tag = "<html" + html_start + ">"
    edits[html_tag] = html_tag[:-1] + ' data-drive-edition="' + MODEL + '">'
    enhanced = application.decode()
    for before, after in edits.items():
        if enhanced.count(before) != 1:
            raise ValueError(f"Forklift drive attachment did not match one location: {before[:90]!r}")
        enhanced = enhanced.replace(before, after, 1)
    target = sha256(enhanced.encode()).hexdigest()
    patch = json.dumps(dict(model=MODEL, base=sha256(application).hexdigest(), result=target,
                            edits=list(edits.items())), separators=(",", ":"), ensure_ascii=False).encode()
    files[DRIVE_PUBLIC] = script
    files[EDITS] = patch
    loader = files[loader_name]
    anchor = b"document.write(application);"
    if loader.count(anchor) != 1:
        raise ValueError("Missing verified map writer")
    # Finish all network work *before* document.open() destroys the loader.
    opening = b"document.open();"
    if loader.count(opening) != 1:
        raise ValueError("Missing verified map document")
    extension = """    if (new URLSearchParams(location.search).get("drive") === "curves") {
      const response = await fetch("forklift-drive-edition.json", {mode:"same-origin"});
      if (!response.ok) throw Error("Forklift drive edition unavailable");
      const bytes = await response.arrayBuffer();
      if (await digest(bytes) !== "@PATCH_SHA@") throw Error("Forklift drive registration mismatch");
      const edition = JSON.parse(decoder.decode(bytes));
      if (edition.base !== hashes.offlineSha256) throw Error("Forklift drive base mismatch");
      for (const [before, after] of edition.edits) {
        const at = application.indexOf(before);
        if (at < 0 || at !== application.lastIndexOf(before)) throw Error("Forklift drive attachment mismatch");
        application = application.slice(0, at) + after + application.slice(at + before.length);
      }
      if (await digest(encoder.encode(application)) !== edition.result) throw Error("Forklift drive application mismatch");
    }
"""
    start = loader.index(b"<script>\n(async function openFleetOrders()")
    body = start + len(b"<script>\n")
    end = loader.index(b"\n</script>", body)
    launcher = loader[body:end].replace(opening, extension.replace("@PATCH_SHA@", sha256(patch).hexdigest()).encode() + opening)
    launcher_sri = base64.b64encode(sha256(launcher).digest())
    files["submission/open-fleet.js"] = launcher
    files[loader_name] = (loader[:start] + b'<script src="open-fleet.js" integrity="sha256-' + launcher_sri
                          + b'" crossorigin="anonymous">' + loader[end:])
    return target, len(script) + len(patch) + len(launcher)
