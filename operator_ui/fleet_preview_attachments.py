"""Place and size the live corner lenses on the public driving edition."""


def preview_edits():
    # The photographed offline map is immutable. Insert the tile-sizing pass in
    # the live dock after it has installed all visible buttons in this batch.
    draw = "const ready = render(views, paused);"
    append = "previews.append(button);"
    return {append: """// Keep a vehicle under the pointer when another camera joins or leaves.
    let slot = 0;
    while (previews.querySelector('[data-camera-slot="' + slot + '"]')) slot++;
    button.dataset.cameraSlot = slot;
    button.style.setProperty("--column", slot % 2 + 1);
    button.style.setProperty("--row", Math.floor(slot / 2) + 1);
    button.style.setProperty("--slot", slot + 1);
    if (slot >= 2) button.dataset.extraFeed = "";
    button.lastElementChild.dataset.code = actor.code;
    """ + append,
            # Expanded maps also expose the dock to compact-screen keyboard users.
            "&& desktop.matches ? opener : desktop.matches ? browse":
                "&& dockAvailable() ? opener : dockAvailable() ? browse",
            draw: """if (!viewed) window.sizeFleetCameraTiles?.(views);
    const previewStarted = performance.now();
    """ + draw + """
    const tileDelayMs = views.length <= 2 && performance.now() - previewStarted < 40 ? 70 : 170;""",
            "paused || !views.length ? 350 : 170":
                "paused || !views.length ? 350 : tileDelayMs"}
