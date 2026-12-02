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
  function install() {
    const command = document.querySelector(".deliveryCommand");
    if (!document.body.classList.contains("deliveryEdition") || !command || !$("deliveryDesk")) return false;
    if ($("controlRoom")) return true;
    const facts = JSON.parse($("controlRoomFacts").textContent);
    document.title = "Factory control room · LoadWise on QNX 8.0";
    // The inherited wordmark opens the Mixed-Floor desk (its href stays in the archived map); here it is home.
    const brand = document.querySelector("body > header a.brand");
    if (brand) brand.setAttribute("href", "Fleet-Orders.html");
    const mast = document.querySelector(".fleetMast");
    mast.querySelector("h1 .dispatchOn").textContent = "Factory control room";
    mast.querySelector(".fleetDirections").textContent =
      "Choose a task and destination. After you send the order, look for the assigned vehicle’s name on the map.";

    const room = element("section", {id: "controlRoom", "aria-labelledby": "controlRoomProduct"});
    const product = element("p", {id: "controlRoomProduct", class: "crProduct"},
      [element("span", {class: "crBrand"}, [element("b", {text: "LoadWise"}), " · "]), "factory control on ", element("b", {text: "QNX 8.0"})]);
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
