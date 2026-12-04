"""Size the live corner lenses on the public driving edition."""


def preview_edits():
    # The photographed offline map is immutable. Insert the tile-sizing pass in
    # the live dock after it has installed all visible buttons in this batch.
    draw = "const ready = render(views, paused);"
    return {draw: """if (!viewed && views.length) {
      // Read the common tile width once. Bound aggregate work for busy shifts;
      // a larger single or paired lens also qualifies for the bay reflection.
      const tileWidth = views[0].canvas.getBoundingClientRect().width;
      const maxWidth = views.length === 1 ? 416 : views.length === 2 ? 352 : 256;
      const sampling = Math.max(2, Math.min(2.5, window.devicePixelRatio || 1));
      const width = 16 * Math.round(Math.min(maxWidth, Math.max(128, tileWidth * sampling)) / 16);
      const height = width * 9 / 16;
      for (const {canvas} of views) {
        if (canvas.width === width && canvas.height === height) continue;
        canvas.width = width;
        canvas.height = height;
        canvas.dataset.frozen = "false";
      }
    }
    const previewStarted = performance.now();
    """ + draw + """
    const tileDelayMs = views.length <= 2 && performance.now() - previewStarted < 40 ? 70 : 170;""",
            "paused || !views.length ? 350 : 170":
                "paused || !views.length ? 350 : tileDelayMs"}
