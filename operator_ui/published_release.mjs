// The published releases that the online receipts describe.
//
// An online receipt records what a browser saw on a hosted deployment of the judge site at one moment. It
// is checked against the record of the release it observed (results/endurance-review/factory-square/online/
// release.json and the publication record a release may cite), not against the pages in the current
// checkout. The current pages are covered by the offline and loopback-staged receipts.
//
// release.json lists the releases oldest first. Each online receipt is registered in the observed_by of
// exactly one release, and every source URL it recorded lies under that release's url, which may carry a
// project path (https://<owner>.github.io/loadwise-rover/). Nothing here contacts the network.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {readFile} from "node:fs/promises";
import path from "node:path";
import {fileURLToPath} from "node:url";

const root = new URL("../", import.meta.url);
const rootPath = fileURLToPath(root);
export const ONLINE = "results/endurance-review/factory-square/online/";
const sha = bytes => createHash("sha256").update(bytes).digest("hex");
const hex = /^[0-9a-f]{64}$/;
const siteURL = /^https:\/\/[^/?#\s]+(?:\/[^?#\s]*)?$/;
// The November archive (scripts/check_public_release.py names it too). Its map predates the route evidence, the
// itinerary, the map locator, the named pins and the cargo finder, so its receipts hold none of them. A receipt
// of any later release holds them all, whether or not the checkout still holds the page that release served.
export const ARCHIVE = "archive-20261127";

// A receipt's path relative to the checkout, with forward slashes, as release.json lists it.
export function repositoryPath(file) {
  return path.relative(rootPath, path.resolve(file)).replaceAll("\\", "/");
}

function describe(entry, publication, current) {
  const base = entry.url.endsWith("/") ? entry.url : entry.url + "/";
  return {
    ...entry, publication, base, current, origin: new URL(base).origin, archive: entry.id === ARCHIVE,
    // True for the release's own URL and every URL under it (its project path, if any).
    contains(url) {
      return typeof url === "string" && (url === base || url === base.slice(0, -1) || url.startsWith(base));
    },
    // The application digest of a page in this release; fails for a page the release does not register.
    application(page) {
      assert.ok(Object.hasOwn(entry.applications, page), `Release ${entry.id} does not register ${page}`);
      return entry.applications[page];
    },
    // The served (manifest) digest of a file in this release, as read from its live manifest.
    manifestFile(page) {
      assert.ok(Object.hasOwn(entry.manifest_observed.files, page), `The manifest record of release ${entry.id} lacks ${page}`);
      return entry.manifest_observed.files[page];
    },
    // The application digest of a page that this release serves as a transport (scripts/judge_shared_pages.py),
    // as its manifest lists it.
    sharedPageApplication(page) {
      const pages = entry.manifest_observed.shared_page_application_sha256 ?? {};
      assert.ok(Object.hasOwn(pages, page), `The manifest record of release ${entry.id} lacks the application of ${page}`);
      return pages[page];
    },
    // Report, without failing, whether the checkout still holds the published bytes of a page. Only the
    // release the site serves now (the last one) raises a GitHub Actions warning when it is behind.
    async drift(page) {
      const file = entry.application_sources?.[page] ?? page;
      let bytes = await readFile(new URL(file, root));
      if (page === "index.html") bytes = Buffer.from(bytes.toString("utf8").replaceAll("\r\n", "\n"));
      const published = entry.applications[page], now = sha(bytes);
      const line = now === published
        ? `${page}: the checkout still holds the bytes ${published.slice(0, 12)} of release ${entry.id}`
        : `${page}: release ${entry.id} published ${published.slice(0, 12)} (revision ${entry.repository_revision.slice(0, 12)}); the checkout holds ${now.slice(0, 12)}, covered by the offline receipts`;
      console.log("NOTE " + line);
      if (now !== published && current && process.env.GITHUB_ACTIONS === "true")
        console.log(`::warning title=Hosted site is behind the checkout::${line}. Before submission run python -m scripts.check_public_release --require-current.`);
      return now === published;
    },
  };
}

export async function publishedReleases() {
  const read = async name => JSON.parse(await readFile(new URL(ONLINE + name, root), "utf8"));
  const record = await read("release.json");
  assert.equal(record.schema, "loadwise-public-release/2");
  assert.ok(Array.isArray(record.releases) && record.releases.length > 0, "release.json lists no release");
  const releases = [], owner = new Map();
  for (const [index, entry] of record.releases.entries()) {
    assert.match(entry.id, /^[a-z0-9][a-z0-9.-]*$/);
    assert.ok(!releases.some(r => r.id === entry.id), "Duplicate release " + entry.id);
    assert.match(entry.url, siteURL, "A release url is an https site, optionally with a project path");
    const publication = entry.publication_record ? await read(entry.publication_record) : null;
    if (publication) {
      assert.equal(publication.schema, "loadwise-publication/1");
      assert.equal(entry.url, publication.url, `Release ${entry.id} and its publication record name different sites`);
    }
    assert.match(entry.repository_revision, /^[0-9a-f]{40}$/);
    for (const digest of [...Object.values(entry.applications), ...Object.values(entry.manifest_observed.files),
      entry.manifest_observed.fleet_orders_application_sha256,
      ...Object.values(entry.manifest_observed.shared_page_application_sha256 ?? {})]) assert.match(digest, hex);
    if (entry.manifest_observed.forklift_driving_application_sha256 !== undefined)
      assert.match(entry.manifest_observed.forklift_driving_application_sha256, hex);
    if (entry.manifest_sha256 !== undefined) assert.match(entry.manifest_sha256, hex);
    assert.equal(entry.manifest_observed.fleet_orders_application_sha256, entry.applications["submission/Fleet-Orders.html"]);
    assert.equal(entry.manifest_observed.files["index.html"], entry.applications["index.html"]);
    const release = describe(entry, publication, index === record.releases.length - 1);
    for (const receipt of Object.keys(entry.observed_by)) {
      assert.ok(!owner.has(receipt), `Receipt registered by releases ${owner.get(receipt)?.id} and ${entry.id}: ${receipt}`);
      owner.set(receipt, release);
    }
    releases.push(release);
  }
  return {
    releases, current: releases.at(-1),
    registered: receipt => owner.has(repositoryPath(receipt)),
    // The release that this receipt observed: the one whose observed_by lists it.
    releaseOf(receipt) {
      const relative = repositoryPath(receipt);
      assert.ok(owner.has(relative), "Receipt is not registered as an observation of a published release: " + relative);
      return owner.get(relative);
    },
    // Every registered receipt that this check (operator_ui/<script>) verifies, oldest release first. Each
    // release registers one. Which receipts a release has is stated by the record alone, so a record that left
    // one out would leave that receipt unread (python -m scripts.check_public_release requires all five).
    observations(script) {
      const found = [];
      for (const release of releases) {
        const own = Object.keys(release.observed_by)
          .filter(receipt => release.observed_by[receipt].split(/\s+/).includes("operator_ui/" + script));
        assert.equal(own.length, 1, `Release ${release.id} registers ${own.length} receipts of operator_ui/${script}; a release registers one`);
        found.push({receipt: path.join(rootPath, own[0]), relative: own[0], release});
      }
      return found;
    },
    // A new online recording never replaces the receipt that a release registers.
    guardOutput(receipt) {
      const relative = repositoryPath(receipt);
      if (owner.has(relative))
        throw Error(`${relative} is the registered observation of release ${owner.get(relative).id}. ` +
          `Record a new release into its own folder, ${ONLINE}releases/<release-id>/ (${ONLINE}README.md).`);
    },
  };
}
