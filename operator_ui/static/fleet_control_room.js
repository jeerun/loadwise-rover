/* Control-room framing for the operator map: what the product is, where each part runs, and the QNX proof. */
(() => {
  "use strict";
  const $ = id => document.getElementById(id);
  function element(tag, props = {}, children = []) {
    const node = document.createElement(tag);
    for (const [key, value] of Object.entries(props)) {
      if (key === "text") node.textContent = value;
      else node.setAttribute(key, value);
    }
    node.append(...children);
    return node;
  }
  function link(href, text, id) {
    const a = element("a", {href, text});
    if (id) a.id = id;
    return a;
  }
  function installMapSizeControl() {
    const map = $("map");
    const drawing = $("drawing");
    const workspace = drawing.closest(".workspace");
    const label = element("span", {text: "Expand map"});
    const toggle = element("button", {id: "mapSizeToggle", type: "button", "aria-controls": "map", "aria-expanded": "false"}, [
      element("span", {class: "mapSizeIcon", "aria-hidden": "true"}), label
    ]);
    const tools = element("div", {id: "mapNavigation", role: "group", "aria-label": "Map view"});
    for (const [id, text, name, factor] of [
      ["mapZoomOut", "−", "Zoom out", 1.3], ["mapZoomIn", "+", "Zoom in", 1 / 1.3]
    ]) {
      const button = element("button", {id, text, type: "button", title: name, "aria-label": name, "aria-controls": "map"});
      button.addEventListener("click", () => map.dispatchEvent(new CustomEvent("loadwise:map-zoom", {detail: factor})));
      tools.append(button);
    }
    tools.append(toggle);
    map.append(tools);
    const hint = "Drag to pan. Scroll or pinch to zoom at a point. Use arrow keys to pan, plus and minus to zoom, and Home to fit the map.";
    $("world").setAttribute("aria-label", "3D factory map. " + hint + " Shift-drag to rotate.");
    $("diagram").setAttribute("aria-label", "2D factory plan. " + hint);
    tools.title = "Drag to pan · Scroll or pinch to zoom · Shift-drag to rotate in 3D";
    let previousTop;
    function resize(expanded) {
      if (expanded) previousTop = drawing.getBoundingClientRect().top;
      workspace.classList.toggle("mapExpanded", expanded);
      toggle.setAttribute("aria-expanded", String(expanded));
      label.textContent = expanded ? "Restore map" : "Expand map";
      if (expanded) {
        if (tools.parentElement === map) drawing.scrollIntoView({block: "start", behavior: "instant"});
        else {
          // Leave room above the viewport edge for a newly assigned job's
          // route and status to wrap above the map on a narrow screen.
          const bottom = toggle.getBoundingClientRect().bottom;
          const room = Math.min(2 * toggle.offsetHeight, innerHeight / 8);
          window.scrollBy({top: bottom + room - innerHeight, behavior: "instant"});
        }
      } else window.scrollBy({top: drawing.getBoundingClientRect().top - previousTop, behavior: "instant"});
      toggle.focus({preventScroll: true});
    }
    toggle.addEventListener("click", () => resize(!workspace.classList.contains("mapExpanded")));
    workspace.addEventListener("keydown", event => {
      if (event.key === "Escape" && !event.defaultPrevented && workspace.classList.contains("mapExpanded") &&
          !event.target.closest("dialog, details[open], select, input, textarea")) {
        event.preventDefault();
        resize(false);
      }
    });
  }
  function install() {
    const command = document.querySelector(".deliveryCommand");
    if (!document.body.classList.contains("deliveryEdition") || !command || !$("deliveryDesk")) return false;
    if ($("controlRoom")) return true;
    installMapSizeControl();
    window.installFleetCameraDock();
    const facts = JSON.parse($("controlRoomFacts").textContent);
    document.title = "Factory control room · LoadWise on QNX 8.0";
    // The inherited wordmark opens the Mixed-Floor desk (its href stays in the archived map); here it is home.
    const brand = document.querySelector("body > header a.brand");
    if (brand) brand.setAttribute("href", "Fleet-Orders.html");
    const mast = document.querySelector(".fleetMast");
    mast.querySelector("h1 .dispatchOn").textContent = "Factory control room";
    mast.querySelector(".fleetDirections").textContent =
      "Choose a load and destination. Select either stop to see it on the map.";

    // On a handheld the section picker sits beside the floor it controls, just below the map.
    // Move the existing controls so their selection, listeners and focus order stay together.
    const map = $("map");
    const toolbar = document.querySelector(".fleetTools");
    const sectionBar = toolbar.querySelector(".fleetSectionBar");
    const navigation = $("mapNavigation");
    const compactMap = matchMedia("(max-width: 800px)");
    const narrowMap = matchMedia("(max-width: 640px)");
    function positionMapControls() {
      const active = document.activeElement;
      const keepFocus = sectionBar.contains(active) || navigation.contains(active);
      if (compactMap.matches && map.nextElementSibling !== sectionBar) map.after(sectionBar);
      if (!compactMap.matches && sectionBar.parentElement !== toolbar) toolbar.append(sectionBar);
      if (narrowMap.matches && navigation.parentElement !== sectionBar) sectionBar.prepend(navigation);
      if (!narrowMap.matches && navigation.parentElement !== map) map.append(navigation);
      if (keepFocus && active !== document.activeElement) active.focus({preventScroll: true});
    }
    positionMapControls();
    compactMap.addEventListener("change", positionMapControls);
    narrowMap.addEventListener("change", positionMapControls);

    const room = element("section", {id: "controlRoom", "aria-labelledby": "controlRoomProduct"});
    const product = element("p", {id: "controlRoomProduct", class: "crProduct"},
      [element("span", {class: "crBrand"}, [element("b", {text: "LoadWise"}), " · "]),
       element("span", {class: "crContext", text: "factory control on "}), element("b", {text: "QNX 8.0"})]);
    const legend = element("ul", {class: "crLegend", "aria-label": "Where each part of this map runs"}, [
      element("li", {"data-source": "qnx"}, [element("b", {text: "QNX 8.0"}), " recorded decisions"]),
      element("li", {"data-source": "browser"}, [element("b", {text: "Browser"}), " live motion"]),
      element("li", {"data-source": "physics"}, [element("b", {text: "Gazebo & host"}), " recorded physics"])
    ]);
    const proof = element("a", {href: "QNX-Coverage.html", id: "controlRoomProof",
      "aria-label": "See the QNX proof: what QNX controls, with each recorded decision and its source records"},
      [element("span", {class: "crLong", text: "See the"}), "QNX proof"]);
    const shift = element("a", {href: "Factory-Control.html#incident", id: "controlRoomShift",
      "aria-label": "Replay a registered QNX shift: the LWFC process set on the QNX guest deciding every permit"},
      [element("span", {class: "crLong", text: "Registered"}), "QNX shift"]);

    const detail = element("details", {id: "controlRoomDetail"}, [element("summary", {text: "What runs where"})]);
    const columns = element("div", {class: "crColumns"}, [
      element("section", {"data-source": "qnx"}, [
        element("h2", {text: facts.guest + " guest · recorded"}),
        element("p", {text: "Every route on this map is a recorded reply from the native route-admission process (run " +
          facts.route_run + ": " + facts.requests + " requests, " + facts.admitted + " admitted, " + facts.held + " held). " +
          "Rack picks, the paired forklifts, the West transfer and the roller zones open their own recorded QNX trials."}),
        element("p", {}, ["A supervised QNX process set (LWFC) also decided a whole registered factory shift on the guest: ",
          link("Factory-Control.html#incident", "replay that shift"), "."])
      ]),
      element("section", {"data-source": "browser"}, [
        element("h2", {text: "This browser · live"}),
        element("p", {text: "Order assignment, queueing, ETAs and vehicle motion run in this page, in simulation seconds. " +
          "Opened from disk or the public site, it does not contact a QNX guest. A presenter's local bridge can request fresh routes; " +
          "Fleet activity then reads Live QNX."})
      ]),
      element("section", {"data-source": "physics"}, [
        element("h2", {text: "Gazebo/DART and host models · recorded"}),
        element("p", {text: "Load, lift, contact and door outcomes in the linked trials were measured in Gazebo/DART or advanced by " +
          "a host kinematic model. Each trial page names which one."})
      ])
    ]);
    const notes = element("p", {class: "crNotes"}, [
      "Guest CLOCK_MONOTONIC, host time and simulated time are kept separate. ",
      link("QNX-Coverage.html", "Open the QNX proof"), " for every responsibility, its decision and the digests of its records. ",
      "Earlier editions of this map, ", link("Pallet-Fleet.html", "Pallet-Fleet"), ", ", link("Fleet-Dispatch.html", "Fleet-Dispatch"),
      " and ", link("Factory-Square.html", "Factory-Square"),
      ", stay unchanged because recorded films and photographs are bound to their bytes. This control room supersedes them."
    ]);
    detail.append(element("div", {class: "crPanel"}, [columns, notes]));
    room.append(product, element("div", {class: "crLegendRow"}, [legend, detail]), element("div", {class: "crActions"}, [proof, shift]));
    command.prepend(room);
    document.addEventListener("click", event => { if (!detail.contains(event.target)) detail.open = false; });
    detail.addEventListener("keydown", event => {
      if (event.key === "Escape") { detail.open = false; detail.querySelector("summary").focus(); }
    });
    return true;
  }
  if (!install()) {
    const observer = new MutationObserver(() => { if (install()) observer.disconnect(); });
    observer.observe(document.body, {childList: true, subtree: true});
  }
})();
