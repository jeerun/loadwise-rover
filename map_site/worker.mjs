// Serve the verified Pages release unchanged, including explicit .html and .gz paths.
const site = "https://loadwiserover.com";

// The static binding can return the entire MP4 even when a mobile player
// asks for just its first two bytes. Keep at most one source chunk in memory.
async function videoResponse(request, response, assets) {
  const headers = new Headers(response.headers);
  headers.set("Accept-Ranges", "bytes");
  let size = Number(headers.get("Content-Length"));
  const range = /^bytes=(\d*)-(\d*)$/i.exec(request.headers.get("Range") || "");
  const validator = request.headers.get("If-Range");
  if (request.method !== "GET" || !range || !(range[1] || range[2]) || (validator && validator !== headers.get("ETag"))) {
    return new Response(response.body, {headers});
  }

  // The binding can defer Content-Length until the response reaches the edge.
  // Read the length from the same immutable release as the video.
  if (!size) {
    const manifest = await (await assets.fetch(site + "/manifest.json")).json();
    size = manifest.files[new URL(request.url).pathname.slice(1)]?.bytes;
    if (!Number.isSafeInteger(size) || size <= 0) return new Response(response.body, {headers});
  }
  const start = range[1] ? Number(range[1]) : Math.max(0, size - Number(range[2]));
  const end = range[1] && range[2] ? Math.min(size - 1, Number(range[2])) : size - 1;
  if (start > end) {
    response.body.cancel().catch(() => {});
    return new Response(null, {status:416, headers:{"Content-Range":"bytes */" + size}});
  }
  headers.set("Content-Range", `bytes ${start}-${end}/${size}`);
  headers.set("Content-Length", String(end - start + 1));
  let offset = 0;
  const part = response.body.pipeThrough(new TransformStream({
    transform(chunk, controller) {
      const from = Math.max(0, start - offset);
      const to = Math.min(chunk.byteLength, end + 1 - offset);
      if (to > from) controller.enqueue(chunk.subarray(from, to));
      offset += chunk.byteLength;
      if (offset > end) controller.terminate();
    }
  }));
  // Workers needs a known-length stream to emit a Content-Length header.
  const body = typeof FixedLengthStream === "undefined" ? part : part.pipeThrough(new FixedLengthStream(end - start + 1));
  return new Response(body, {status:206, headers});
}

export default {
  async fetch(request, env) {
    if (!["GET", "HEAD"].includes(request.method)) {
      return new Response(null, {status:405, headers:{Allow:"GET, HEAD"}});
    }
    const url = new URL(request.url);
    if (url.hostname !== "loadwiserover.com" && url.hostname !== "www.loadwiserover.com") {
      return new Response(null, {status:404});
    }
    if (url.origin !== site) {
      // Never resolve a visitor-controlled path as a hostname.
      return Response.redirect(site + url.pathname + url.search, 308);
    }
    if (url.pathname.endsWith("/")) url.pathname += "index.html";
    const response = await env.ASSETS.fetch(new Request(url, request.clone()));
    const type = response.headers.get("Content-Type") || "";
    if (type.startsWith("text/html")) {
      // Preserve the HTML bytes covered by the release manifest.
      const page = new Response(response.body, response);
      page.headers.append("Cache-Control", "no-transform");
      return page;
    }
    if (response.status === 200 && type.startsWith("video/mp4")) return videoResponse(request, response, env.ASSETS);
    return response;
  }
};
