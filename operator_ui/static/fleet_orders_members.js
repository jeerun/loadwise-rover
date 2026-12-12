async function readOrderMember(file, pin) {
  if (!/^ref\.[0-9a-f]{64}$/.test(pin)) throw Error("Missing delivery attachment identity");
  const response = await fetch(file, {mode: "same-origin"});
  if (!response.ok) throw Error("Delivery attachment unavailable");
  const bytes = await response.arrayBuffer();
  if (await digest(bytes) !== pin.slice(4)) throw Error("Delivery attachment mismatch");
  const stream = new Blob([bytes]).stream().pipeThrough(new DecompressionStream("gzip"));
  return decoder.decode(await new Response(stream).arrayBuffer());
}
async function orderFiles() {
  return Promise.all([
    readOrderMember("fleet-orders-extension.bin", document.getElementById("fleetOrderExtension").textContent),
    readOrderMember("fleet-orders-edits.bin", JSON.parse(document.getElementById("fleetMapEdits").textContent))
  ]);
}
const [extra, changes] = await members;
const edits = JSON.parse(changes);
if (!Array.isArray(edits)) throw Error("Unknown map edit format");
for (const [before, after] of edits) {
  const start = base.indexOf(before);
  if (start < 0 || start !== base.lastIndexOf(before)) throw Error("Unknown rack map attachment");
  base = base.slice(0, start) + after + base.slice(start + before.length);
}
const insertion = base.indexOf("</body>");
if (insertion < 0 || insertion !== base.lastIndexOf("</body>")) throw Error("Unknown map layout");
let application = base.slice(0, insertion) + extra + base.slice(insertion);
