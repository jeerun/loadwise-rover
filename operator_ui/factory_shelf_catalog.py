"""Shelf addresses for the floor map. Geometry describes locations, not lifting capacity."""

from collections import defaultdict


def build_shelf_catalog(data):
    site, shipping = data["site"], data["shipping"]
    shift = {b["id"]: b["translation_xy_m"] for b in site["banks"]}
    slots = []

    def add(zone, rack, level, bay, xyz, contents, category="stock", **fields):
        slots.append({"id": f"{zone}-{rack}-L{level}-B{bay}", "zone": zone, "rack": rack,
                      "level": level, "bay": bay, "xyz_m": [round(v, 5) for v in xyz],
                      "contents": contents, "category": category, **fields})

    # The original northern hall is a baked instance register. Distinguish a real
    # empty pallet position from a hidden carton by joining each box to its board.
    original = shipping["original"]
    boards, cartons = defaultdict(list), defaultdict(list)
    for item in original["instances"]:
        material = original["materials"][item["material"]]["name"]
        m = item["matrix"]
        w, d, h = [round(m[i], 4) for i in (0, 5, 10)]
        x, y, z = [round(v, 5) for v in m[12:15]]
        if material == "ivory" and (w, d, h) == (1.66, .80, .03):
            boards[y].append((x, round(z + h / 2, 5)))
        if material in ("blue", "kraft") and (w, d) == (.61, .64):
            cartons[y].append((x, z - h / 2))
    sx, sy = shift["receiving"]
    matched = 0
    for row, y in enumerate(sorted(boards), 1):
        bays = sorted({x for x, _ in cartons[y]})
        boards_by_height = defaultdict(list)
        for center, top in boards[y]:
            boards_by_height[top].append(center)
        for level, top in enumerate(sorted(boards_by_height), 1):
            centers = boards_by_height[top]
            if any(sum(abs(x - center) < .83 for x in bays) != 2 for center in centers):
                raise ValueError("Two northern pallet positions must resolve to each shelf board")
            for bay, x in enumerate(bays, 1):
                occupants = [1 for cx, bottom in cartons[y] if cx == x and 0 < bottom - top < .3]
                if len(occupants) > 1:
                    raise ValueError("Ambiguous northern shelf occupancy")
                matched += len(occupants)
                add("A", f"R{row:02}", level, bay, [sx + x, sy + y, top], "Palletised carton" if occupants else None)
    if not boards or matched != sum(map(len, cartons.values())):
        raise ValueError("Unregistered original storage geometry")

    surfaces = shipping["fleetCargo"]["surfaces"]
    origin = original["anchors"]["cell-a"]
    case = next(c for c in shipping["fleetCargo"]["loads"] if c["id"] == "parts-case")
    for level, key in enumerate(("low", "raised"), 1):
        surface = surfaces[key]
        add("A", "INTAKE", level, 1, [sx + origin[0], sy + origin[1], surface["height_m"]], None,
            "intake", tier=key, reference_kg=case["mass_kg"], run_id=surface["run_id"])

    # Reproduce the supplyRack and outboundHall layouts. check_factory_shelves.mjs
    # independently executes those optical fixtures and joins each address to stock.
    sx, sy = shift["packing"]
    for i, fixture in enumerate((f for f in shipping["packing"]["fixtures"] if f["kind"] == "supply-rack"), 1):
        x, y = fixture["center_xy_m"]
        width = fixture["size_xy_m"][0] - .12
        for level, top in enumerate((.17, .87, 1.57), 1):
            for bay in range(1, 5):
                cx = x + width * ((bay - .5) / 4 - .5)
                if fixture["id"] == "packing-materials":
                    contents = "Kraft rolls" if (bay + level) % 2 == 0 else "Supply carton"
                else:
                    contents = "Flat carton stock" if bay % 2 == 1 else "Supply carton"
                add("D", f"D{i:02}", level, bay, [sx + cx, sy + y, top], contents)
    for i, (x, y) in enumerate(shipping["outbound"]["racks"], 1):
        for level, beam in enumerate((.17, 1.37, 2.56), 1):
            for bay in range(1, 4):
                bin_on_pallet = (bay - 1 + i - 1 + int(beam > 2)) % 4 == 2
                add("E", f"E{i:02}", level, bay, [x + (bay - 2) * 1.47, y, beam + .066],
                    "Pallet with bin" if bin_on_pallet else "Pallet of cartons")
    return {"schema": "loadwise-factory-shelf-directory/1", "slots": slots}
