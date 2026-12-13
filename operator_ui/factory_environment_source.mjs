// The original optics film, paired visit and its matched survey used the
// same environment at 6c4db5425e90ea4c1d4f3e5470793c6db2139f54.
// Choose bytes by the whole receipt, never by a digest provided inside it.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {readFile} from "node:fs/promises";
import {join} from "node:path";

const original = new Set([
  "f327e7b4f7b87c848853b75a0a71b9f3af6fd6d1910eb617c5674298051ef204",
  "099a94437166e579bbab493fdfdf7a4932c7a86b7e1e567467714ba0dd12f0c3",
  "0b58637401af1e3bea3a7cdd9bdcf2eebeb626e2db9c4376a679f1df4736c60d"
]);
const digest = bytes => createHash("sha256").update(bytes).digest("hex");

export async function environmentSource(receipt) {
  const historical = receipt && original.has(digest(receipt));
  const folder = historical ? "results/endurance-review/twin-mobile-pick/factory-environment/source-6c4db542" : "operator_ui/static";
  const build = await readFile(join(folder,"factory-environment-build.json"));
  if (historical) assert.equal(digest(build),"f9bc7abb4f6bf75084b2c9da32235851e0f0fdcd34f59fb7896dbb3a3457edf4");
  const {output} = JSON.parse(build);
  const bundle = await readFile(join(folder,"factory-environment.min.js"));
  assert.equal(output.bytes,bundle.length);
  assert.equal(output.sha256,digest(bundle));
  return output.sha256;
}
