"""Size the live corner lenses on the public driving edition."""


def preview_edits():
    # The photographed offline map is immutable. Insert the tile-sizing pass in
    # the live dock after it has installed all visible buttons in this batch.
    draw = "const ready = render(views, paused);"
    return {draw: """if (!viewed) window.sizeFleetCameraTiles?.(views);
    const previewStarted = performance.now();
    """ + draw + """
    const tileDelayMs = views.length <= 2 && performance.now() - previewStarted < 40 ? 70 : 170;""",
            "paused || !views.length ? 350 : 170":
                "paused || !views.length ? 350 : tileDelayMs"}
