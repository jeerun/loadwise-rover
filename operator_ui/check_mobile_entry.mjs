// Check the real map entrance. Use fresh touch contexts and the actual buttons,
// including across the 640 px breakpoint. Never request hosted interpretation.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdir, writeFile} from "node:fs/promises";
import {createRequire} from "node:module";
import {join} from "node:path";

const [engine, root, out] = process.argv.slice(2);
assert.ok(["chromium", "webkit"].includes(engine) && root?.endsWith("/") && out,
  "Usage: node operator_ui/check_mobile_entry.mjs chromium|webkit SITE_ROOT/ OUTPUT_DIR");
const runner = createRequire(import.meta.url)("playwright")[engine];
const browser = await runner.launch(engine === "chromium" ? {executablePath:process.env.CHROME_PATH} : {});
try {
  await mkdir(out, {recursive:true});
  for (const [width,height] of [[320,640], [390,844]]) {
    const context = await browser.newContext({
      viewport:{width,height}, deviceScaleFactor:1, isMobile:true, hasTouch:true,
      reducedMotion:"reduce", locale:"en-US"
    });
    try {
      const page = await context.newPage();
      page.setDefaultTimeout(18000);
      const row = {engine, version:browser.version(), width, height, touchEmulation:true,
        root, errors:[], writes:[], controls:{}, images:{}};
      page.on("pageerror", error => row.errors.push(error.message));
      await context.route("**/*", route => {
        const req = route.request();
        if (req.method() !== "GET" || new URL(req.url()).pathname.endsWith("/interpret")) {
          row.writes.push(req.method() + " " + new URL(req.url()).pathname);
          return route.abort();
        }
        return route.continue();
      });
      const shot = async name => {
        const file = width+"-"+name+".jpg";
        const bytes = await page.screenshot({path:join(out, file), quality:88});
        row.images[file] = createHash("sha256").update(bytes).digest("hex");
      };
      const at = id => page.locator("#"+id);
      const tap = id => at(id).tap();
      const orders = () => page.evaluate(() => window.squareFleetInspection().history.length);
      const focus = () => page.evaluate(() => document.activeElement.id);
      const geometry = async id => {
        const r = await at(id).boundingBox();
        assert.ok(r, id + " should be visible");
        const {x,y,width,height} = r;
        return [x,y,width,height].map(Math.round);
      };
      const noOverflow = async () => assert.ok(await page.evaluate(() =>
        document.documentElement.scrollWidth <= innerWidth + 1), "Unexpected horizontal scrolling");
      const inReach = async id => {
        const {width,height} = page.viewportSize();
        const [x,y,w,h] = await geometry(id);
        assert.ok(x >= 0 && y >= 0 && x+w <= width+1 && y+h <= height+1 && h >= 44,
          id+" must fit without scrolling and have a touch target at least 44 px high "+[x,y,w,h]);
        assert.ok(await at(id).evaluate(el => {
          const r = el.getBoundingClientRect();
          return el.contains(document.elementFromPoint(r.x+r.width/2, r.y+r.height/2));
        }), id + " is covered");
        return [x,y,w,h];
      };
      const manifest = await context.request.get(new URL("manifest.json",root).href);
      assert.ok(manifest.ok());
      row.manifest_sha256 = createHash("sha256").update(await manifest.body()).digest("hex");
      row.application_sha256 = (await manifest.json()).forklift_driving_application_sha256;
      await page.goto(root, {waitUntil:"commit"});
      await page.waitForFunction(() => window.squareFleetInspection && document.querySelector("#dispatchShift") &&
        document.querySelector("#deliverySend:enabled"), null, {timeout:60000});
      await page.evaluate(() => document.fonts.ready);
      await page.waitForFunction(() => {
        const el = document.querySelector("#singleOrder"), r = el?.getBoundingClientRect();
        return r && el.contains(document.elementFromPoint(r.x+r.width/2, r.y+r.height/2));
      });
      await noOverflow();
      row.map = await geometry("map");
      const [,y,w,h] = row.map;
      assert.ok(y+h <= height && w >= width*.92 && h >= height*.44, "The whole map must fit at entry");
      for (const id of ["tourStart","dispatchShift","dispatchPair","deliveryRelay","singleOrder","deliveryFindBox","dispatchOpen"]) {
        row.controls[id] = await inReach(id);
      }
      assert.ok(!await at("dispatchComposer").isVisible());
      assert.equal(await orders(), 0);
      await shot("map");

      await tap("deliveryFindBox");
      await at("shelfCargoQuery").waitFor();
      await tap("shelfClose");
      assert.equal(await focus(), "deliveryFindBox");
      await tap("dispatchShift");
      await at("dispatchConfirm").waitFor();
      await page.waitForFunction(() => document.querySelectorAll("[data-draft-route]").length === 5);
      assert.equal(await page.locator("#dispatchLegs > li").count(), 5);
      await inReach("dispatchConfirm");
      await inReach("dispatchCancel");
      row.previewMap = await geometry("map");
      assert.ok(row.previewMap[1] > 0 && row.previewMap[1]+row.previewMap[3] <= height+1,
        "The full route preview must fit below the unconfirmed orders " + row.previewMap);
      assert.ok(await page.locator("[data-dispatch-draft]").evaluateAll(pins =>
        pins.length >= 5 && pins.every(pin => {
          const r = pin.getBoundingClientRect();
          return pin.contains(document.elementFromPoint(r.x+r.width/2,r.y+r.height/2));
        })), "A draft pin is covered");
      await noOverflow();
      await shot("preview");
      await tap("dispatchCancel");
      assert.equal(await focus(), "dispatchShift");
      assert.equal(await orders(), 0);
      await tap("dispatchOpen");
      await at("dispatchRequest").waitFor();
      assert.ok(await at("dispatchModeLocal").isChecked());
      assert.ok(!await at("dispatchKeyField").isVisible());
      await tap("dispatchClose");
      assert.equal(await focus(), "dispatchOpen");

      await tap("singleOrder");
      assert.equal(await focus(), "deliveryDesk");
      const load = await inReach("deliveryLoad"), dest = await inReach("deliveryTo");
      const send = await inReach("deliverySend");
      assert.ok(send[1] >= Math.max(load[1]+load[3], dest[1]+dest[3]), "Send must follow both fields");
      await at("deliveryTo").selectOption("dispatch");
      await shot("order");
      await tap("orderMap");
      assert.equal(await focus(), "singleOrder");
      assert.equal(await orders(), 0);
      // Moving the finder must preserve focus and the pending choice.
      await at("deliveryFindBox").focus();
      for (const [vw,vh] of [[844,390],[1080,720],[844,390],[width,height]]) {
        await page.setViewportSize({width:vw,height:vh});
        await page.waitForFunction(narrow => document.querySelector("#deliveryFindBox")?.parentElement?.id ===
          (narrow ? "mobileOrders" : "fleetLaunch"), vw <= 640);
        assert.equal(await focus(), "deliveryFindBox");
        assert.equal(await at("deliveryFindBox").count(), 1);
        assert.equal(await at("singleOrder").isVisible(), vw === 844 || vw <= 640);
        assert.equal(await at("deliveryTo").inputValue(), "dispatch");
        await noOverflow();
      }
      // Inspect a real landscape draft next to the map without sending it.
      // Restoring the original orientation must retain the single-order choice.
      const wide = width === 320 ? 667 : 844;
      const short = width === 320 ? 375 : 390;
      await page.setViewportSize({width:wide,height:short});
      await page.waitForFunction(() => document.querySelector("#deliveryFindBox").parentElement.id === "fleetLaunch");
      await page.evaluate(() => window.scrollTo({top:0,behavior:"instant"}));
      await inReach("dispatchShift");
      await inReach("singleOrder");
      const home = await geometry("map");
      assert.ok(home[1] >= 0 && short - home[1] >= 160, "Map must be visible above the fold");
      await tap("singleOrder");
      await inReach("deliveryLoad");
      await inReach("deliveryTo");
      await inReach("deliverySend");
      await inReach("orderMap");
      await tap("orderMap");
      await tap("dispatchShift");
      await page.waitForFunction(() => document.querySelectorAll("[data-draft-route]").length === 5);
      const map = await geometry("map"), list = await geometry("dispatchLegs");
      assert.ok(list[0] + list[2] <= map[0] && map[0] + map[2] <= wide + 1 &&
        map[1] >= 0 && map[1] + map[3] <= short + 1 && map[2] >= 300, "Review beside map " + map);
      const pick = page.locator("#dispatchLegs li:nth-child(2) button");
      await pick.tap();
      assert.equal(await pick.getAttribute("aria-pressed"), "true");
      assert.match(await at("dispatchStatus").innerText(), /Storage A.*Packing D.*#65/);
      const approval = await page.locator("path.draftTrace").getAttribute("data-route-seq");
      const markers = await page.locator("[data-dispatch-draft]:not(.draftDim)").evaluateAll(pins =>
        pins.map(pin => {
          const r = pin.getBoundingClientRect();
          return pin.contains(document.elementFromPoint(r.x+r.width/2, r.y+r.height/2))
            ? pin.dataset.dispatchDraft : "covered";
        }));
      assert.equal(approval, "65");
      assert.deepEqual(markers, ["2","2"]);
      assert.equal(await at("dispatchConfirm").textContent(), "Send all 5 orders");
      const confirm = await inReach("dispatchConfirm"), cancel = await inReach("dispatchCancel");
      await noOverflow();
      row.landscape = {wide,short,home,list,map,approval,markers,confirm,cancel};
      await shot("landscape");
      await tap("dispatchCancel");
      row.landscape.afterCancel = await orders();
      assert.equal(row.landscape.afterCancel, 0);
      await page.setViewportSize({width,height});
      await page.waitForFunction(() => document.querySelector("#deliveryFindBox").parentElement.id === "mobileOrders");
      row.landscape.restored = await at("deliveryTo").inputValue();
      assert.equal(row.landscape.restored, "dispatch");
      // Keyboard navigation remains possible when the compact bar is present.
      await at("singleOrder").focus();
      await page.keyboard.press("Enter");
      assert.equal(await focus(), "deliveryDesk");
      await page.keyboard.press("Tab");
      assert.equal(await focus(), "orderMap");
      await page.keyboard.press("Enter");
      assert.equal(await focus(), "singleOrder");
      assert.equal(await orders(), 0);

      await tap("singleOrder");
      await at("deliveryTo").selectOption("shipping");
      await tap("deliverySend");
      await page.waitForFunction(() => window.squareFleetInspection().history.length === 1);
      const {history,selected} = await page.evaluate(() => {
        const {history,selected} = window.squareFleetInspection();
        return {history,selected};
      });
      const {vehicle,run_id,decision,mode,to,order} = history[0];
      assert.deepEqual([vehicle,decision,mode,to,selected], ["forklift","ADMIT","RECORDED_QNX","shipping",vehicle]);
      assert.ok(run_id);
      row.delivery = {vehicle,run_id,decision,mode,to,order};
      row.followMap = await geometry("map");
      assert.ok(row.followMap[1] >= -1 && row.followMap[1]+row.followMap[3] <= height+1, "Return to the active map");
      assert.equal(await page.evaluate(() => document.activeElement.dataset.fleetActor), vehicle);
      await noOverflow();
      await shot("tracking");
      assert.equal(await orders(),1);
      assert.deepEqual(row.writes, []);
      assert.deepEqual(row.errors, []);
      await writeFile(join(out,width+".json"), JSON.stringify(row,null,2)+"\n");
      console.log("PASS",engine,width,row.map,"draft cancelled, rotation, keyboard, one order, selected vehicle", vehicle);
    } finally {
      await context.close();
    }
  }
} finally {
  await browser.close();
}
