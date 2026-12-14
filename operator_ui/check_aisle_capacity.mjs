// Browser side of python -m operator_ui.check_aisle_capacity. Only opens a local file.
import assert from "node:assert/strict";
import {existsSync, mkdirSync, writeFileSync} from "node:fs";
import {createRequire} from "node:module";
import {join, resolve} from "node:path";
import {pathToFileURL} from "node:url";

const {chromium, webkit} = createRequire(import.meta.url)("playwright");
const [input, root] = process.argv.slice(2);
assert(input && root);
const url = pathToFileURL(resolve(input)).href;

async function exercise(engine, name) {
  const dir = join(root, name), issues = [], requests = [], rows = [];
  mkdirSync(dir);
  const browser = await engine.launch(engine === chromium ? {executablePath: process.env.CHROME_PATH} : {});
  try {
    const page = await browser.newPage({viewport: {width: 1440, height: 900}, acceptDownloads: true,
      reducedMotion: "reduce", serviceWorkers: "block"});
    page.setDefaultTimeout(12000);
    page.on("pageerror", error => issues.push(error.message));
    await page.route(/^https?:/, route => {
      requests.push(route.request().url());
      return route.abort();
    });
    const el = id => page.locator("#" + id);
    async function download(id, output) {
      const [file] = await Promise.all([page.waitForEvent("download"), el(id).click()]);
      assert(!existsSync(join(dir, output)));
      await file.saveAs(join(dir, output));
    }
    await page.goto(url);
    await el("useLayout").click();
    await el("csvFile").setInputFiles(join(root, "Aisles.csv"));
    await el("apply").click();
    if (await el("replace").isVisible()) await el("accept").click();
    await el("useJobs").click();
    await el("jobsFile").setInputFiles(join(root, "Jobs.csv"));
    await page.locator("#applyJobs:enabled").waitFor();
    assert.match(await el("jobsStatus").innerText(), /24 jobs .*295 trips/);
    await el("applyJobs").click();
    await el("reference").fill("Warehouse 24");

    // Always choose the highest-impact remaining aisle. Each closure remains in effect.
    for (let step = 0; step < 3; step++) {
      await download("export", "report" + step + ".csv");
      await download("save", "plan" + step + ".json");
      const panel = el("stress"), entries = el("stressRows").locator(".stressRow");
      if (!await panel.evaluate(e => e.open)) await panel.locator("summary").click();
      await entries.first().waitFor();
      if (await el("showAll").getAttribute("aria-expanded") !== "true") await el("showAll").click();
      assert.equal(await entries.count(), 96 - step);
      assert.equal(await el("source").innerText(), "Compare with QNX");
      assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
      const row = {step, feasible: await el("feasible").innerText(), held: await el("held").innerText(),
        planned: await el("planned").innerText()};
      rows.push(row);
      await download("exportStress", "closure" + step + ".csv");
      if (step < 2) {
        await entries.first().locator("button").click();
      } else {
        await el("planFile").setInputFiles(join(dir, "plan2.json"));
        await el("accept").click();
        await download("export", "reopened.csv");
        assert.equal(await el("planned").innerText(), row.planned);
      }
    }
    assert.deepEqual(issues, []);
    assert.deepEqual(requests, []);
    const result = {browser: browser.version(), rows, issues, requests};
    writeFileSync(join(dir, "browser.json"), JSON.stringify(result, null, 2), {flag: "wx"});
    console.log(name, result.browser, rows.map(row => row.feasible).join(" → "));
  } finally {
    await browser.close();
  }
}

await exercise(chromium, "chromium");
await exercise(webkit, "webkit");
