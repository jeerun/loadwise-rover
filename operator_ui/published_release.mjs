// The published release that the online receipts describe.
//
// An online receipt records what a browser saw on the hosted site at one moment. It is checked against
// that release's own record (results/endurance-review/factory-square/online/release.json and the
// publication record it cites), not against the pages in the current checkout. The current pages are
// covered by the offline and loopback-staged receipts. Nothing here contacts the network.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {readFile} from "node:fs/promises";
import path from "node:path";
import {fileURLToPath} from "node:url";

const root = new URL("../", import.meta.url);
const folder = "results/endurance-review/factory-square/online/";
const sha = bytes => createHash("sha256").update(bytes).digest("hex");
const hex = /^[0-9a-f]{64}$/;

export async function publishedRelease() {
  const read = async name => JSON.parse(await readFile(new URL(folder + name, root), "utf8"));
  const release = await read("release.json");
  const publication = await read(release.publication_record);
  assert.equal(release.schema, "loadwise-public-release/1");
  assert.equal(publication.schema, "loadwise-publication/1");
  assert.equal(release.url, publication.url, "Release and publication record name different sites");
  assert.match(release.url, /^https:\/\/[^/]+$/);
  assert.match(release.repository_revision, /^[0-9a-f]{40}$/);
  for (const digest of [...Object.values(release.applications), ...Object.values(release.manifest_observed.files),
    release.manifest_observed.fleet_orders_application_sha256]) assert.match(digest, hex);
  assert.equal(release.manifest_observed.fleet_orders_application_sha256, release.applications["submission/Fleet-Orders.html"]);
  assert.equal(release.manifest_observed.files["index.html"], release.applications["index.html"]);
  return {
    ...release, publication, origin: release.url,
    // The application digest of a page in this release; fails for a page the release does not register.
    application(page) {
      assert.ok(Object.hasOwn(release.applications, page), "The published release does not register " + page);
      return release.applications[page];
    },
    // The served (manifest) digest of a file in this release, as read from the live manifest.
    manifestFile(page) {
      assert.ok(Object.hasOwn(release.manifest_observed.files, page), "The published manifest record lacks " + page);
      return release.manifest_observed.files[page];
    },
    // Each receipt that this module verifies must be listed as an observation of the release.
    observedBy(receipt) {
      const relative = path.relative(fileURLToPath(root), path.resolve(receipt)).replaceAll("\\", "/");
      assert.ok(Object.hasOwn(release.observed_by, relative),
        "Receipt is not registered as an observation of the published release: " + relative);
    },
    // Report, without failing, whether the checkout still holds the published bytes of a page.
    async drift(page) {
      const file = release.application_sources?.[page] ?? page;
      let current = await readFile(new URL(file, root));
      if (page === "index.html") current = Buffer.from(current.toString("utf8").replaceAll("\r\n", "\n"));
      const published = release.applications[page], now = sha(current);
      const line = now === published
        ? `${page}: the checkout still holds the published bytes ${published.slice(0, 12)}`
        : `${page}: published ${published.slice(0, 12)} (revision ${release.repository_revision.slice(0, 12)}); the checkout holds ${now.slice(0, 12)}, covered by the offline receipts`;
      console.log("NOTE " + line);
      return now === published;
    },
  };
}
