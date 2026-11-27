// Follow the public entrance with real keyboard and emulated touch input.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdir, readFile, writeFile} from "node:fs/promises";
import {join, resolve} from "node:path";
import {pathToFileURL} from "node:url";
import {until, withBrowser} from "./chromium.mjs";
import {publicSquareIdentity} from "./public_square_identity.mjs";

const [python, chrome, entry, customOut] = process.argv.slice(2);
const check = python === "--check" || python === "--check-public";
const online = python === "--check-public" || /^https:\/\//.test(entry || "");
const suite = "results/endurance-review/twin-mobile-pick";
const out = resolve((check ? chrome : customOut) || join(suite, "first-visit", online ? "online" : "offline"));
const pairFile = "submission/Twin-Mobile-Pick.html";
const filmFile = "submission/Paired-Pickup.mp4";
const sizes = [["desktop", 1440, 900], ["phone", 390, 844], ["narrow", 320, 700]];
const sha = bytes => createHash("sha256").update(bytes).digest("hex");
const json = async path => JSON.parse(await readFile(path));
const camera = {aligned: await json(join(suite, "native/camera.json")), offset: await json(join(suite, "native-offset/camera.json"))};
const plan = await json("results/endurance-v2/twin-mobile-pick/plan.json");
const pairHash = sha(await readFile(pairFile));
const introHash = sha((await readFile("operator_ui/static/fleet_orders_intro.html", "utf8")).replaceAll("\r\n", "\n"));
const schema = "loadwise-paired-first-visit/1";

// These observations run inside the reviewed page and return only visible operator-facing copy.
function elementBox(id) {
  const el = document.getElementById(id);
  if (!el) return null;
  const r = el.getBoundingClientRect(), x = r.left + r.width / 2, y = r.top + r.height / 2;
  return {text:el.innerText, href:el.getAttribute("href"), x, y, height:r.height,
    visible:r.width > 0 && r.height > 0 && r.top >= 0 && r.left >= 0 &&
      r.right <= innerWidth + 1 && r.bottom <= innerHeight + 1 && el.checkVisibility(),
    hit:el.contains(document.elementFromPoint(x, y))};
}

function verifySample(sample, key) {
  const c = camera[key];
  assert.equal(sample.run, c.run_id);
  assert.equal(sample.seq, c.seq);
  assert.equal(sample.time_s, c.time_s);
  assert.equal(sample.photo, c.web_view.sha256);
  assert.equal(sample.selection, key);
  assert.equal(sample.selected_button, key);
  assert.ok(sample.first_screen, key + " result and reason must fit without scrolling");
  assert.ok(sample.fits);
  for (const [i, bay] of ["a", "b"].entries()) {
    const card = sample.cards[i];
    assert.match(card.text, new RegExp("Truck " + bay.toUpperCase(), "i"));
    const holding = c.phases[bay] === "OFFSET_HOLD";
    assert.match(card.state, holding ? /hold/i : /carry/i);
    const distance = holding ? plan.second_pallet_offset_m : c.pallet_clearances_m[bay];
    assert.ok(card.detail.includes(Math.round(distance * 1000) + " mm"));
    assert.match(card.detail, holding ? /(?:off|misalign|displac)/i : /floor/i);
  }
}

async function verify(r) {
  assert.equal(r.schema, schema);
  assert.equal(r.landing_intro_sha256, introHash);
  assert.equal(r.paired_application_sha256, pairHash);
  assert.equal(r.source.startsWith("https://"), online);
  assert.match(r.landing_application_sha256, /^[a-f0-9]{64}$/);
  if (online) {
    assert.equal(r.landing_application_sha256, r.manifest_landing_sha256);
    assert.equal(r.paired_application_sha256, r.public_pair_identity.application_html_sha256);
  }
  assert.equal(r.film.file, filmFile);
  assert.equal(r.film.sha256, sha(await readFile(filmFile)));
  assert.ok(r.film.duration_s > 0 && r.film.played_s > 0 && r.film.paused);
  assert.equal(r.film.poster, suite + "/native-offset/review.jpg");
  assert.ok(r.film.plays_inline && r.film.controls && r.film.name.trim());
  assert.equal(r.film.preload, "none");
  assert.equal(r.film.autoplay, false);
  assert.deepEqual(r.exceptions, []);
  for (const [name, w, h] of sizes) {
    const v = r.views[name];
    assert.deepEqual(v.viewport, [w, h]);
    assert.equal(v.entry.href, pairFile + "?case=offset");
    assert.ok(v.entry.visible && v.entry.hit, "Opening entry in first viewport");
    assert.ok(v.home_fits);
    assert.equal(v.reduced_motion, name === "phone");
    assert.equal(v.saw_first_visit_logo, !v.reduced_motion);
    assert.deepEqual(v.optional_media_requests_before_action, []);
    assert.ok(Number.isFinite(v.home_to_entry_ms) && v.home_to_entry_ms >= 0);
    assert.ok(v.input === (name === "desktop" ? "keyboard" : "emulated touch"));
    if (name === "desktop") {
      assert.ok(v.entry_keyboard.at(-1) === "pairedOpening" && v.case_keyboard.at(-1) === "aligned");
      assert.ok(v.entry_focus_visible && v.case_focus_visible);
    }
    assert.ok(Number.isFinite(v.activation_to_answer_ms) && v.activation_to_answer_ms >= 0);
    verifySample(v.offset, "offset");
    verifySample(v.aligned, "aligned");
    for (const state of ["home", "offset", "aligned"]) {
      const file = name + "-" + state + ".jpg";
      assert.equal(sha(await readFile(join(out, file))), r.screenshots[file]);
    }
  }
}

if (check) {
  await verify(await json(join(out, "browser.json")));
  console.log("PASS saved first-visit navigation, visible decisions and screenshots");
  process.exit(0);
}
assert.ok(python && chrome && entry, "PYTHON CHROME STAGED_INDEX_OR_HTTPS [OUT], or --check[-public] [OUT]");
const homepage = online ? new URL(entry) : pathToFileURL(resolve(entry));
const report = {schema, scope:"Scripted first visits on a workstation with browser cache disabled. Timings cover opening the homepage through the end of its first-visit logo, and activating the comparison link through the first observed recorded answer with its image ready. Phone sizes use touch emulation. No human comprehension was timed.",
  source:online ? homepage.href : "staged index.html", landing_intro_sha256:introHash, paired_application_sha256:pairHash,
  views:{}, screenshots:{}};
await mkdir(out, {recursive:true});
await withBrowser(python, chrome, async ({cdp, evaluate, info, exceptions, onEvent}) => {
  report.browser = info.product;
  const box = id => evaluate("(" + elementBox + ")(" + JSON.stringify(id) + ")");
  const key = async (name, code) => {
    for (const type of ["keyDown", "keyUp"]) await cdp("Input.dispatchKeyEvent", {type, key:name, code:code === 32 ? "Space" : name, windowsVirtualKeyCode:code});
  };
  async function tabTo(id) {
    const order = [];
    for (let i = 0; i < 24; i++) {
      await key("Tab", 9);
      const focused = await evaluate("document.activeElement.id || document.activeElement.innerText || document.activeElement.tagName");
      order.push(focused);
      if (focused === id) return order;
    }
    assert.fail("Could not tab to " + id + " via " + order.join(", "));
  }
  async function activate(id, touch) {
    const point = await box(id);
    assert.ok(point?.visible && point.hit, id + " must be in view and unobstructed");
    if (touch) {
      await cdp("Input.dispatchTouchEvent", {type:"touchStart", touchPoints:[{x:point.x, y:point.y}]});
      await cdp("Input.dispatchTouchEvent", {type:"touchEnd", touchPoints:[]});
    } else if (id === "aligned") await key(" ", 32);
    else await key("Enter", 13);
  }
  async function screenshot(name) {
    const image = Buffer.from((await cdp("Page.captureScreenshot", {format:"jpeg", quality:86})).data, "base64");
    await writeFile(join(out, name), image);
    report.screenshots[name] = sha(image);
  }
  async function snapshot() {
    return evaluate("(" + (async function (observe) {
      const i = window.twinMobileInspection(), img = document.getElementById("still");
      await img.decode();
      const bytes = await (await fetch(img.currentSrc)).arrayBuffer();
      const digest = await crypto.subtle.digest("SHA-256", bytes);
      const ids = ["decisionA", "decisionB"];
      return {run:i.run, seq:i.seq, time_s:i.t, selection:i.key, selected_button:document.querySelector(".switch button[aria-pressed=true]").id,
        photo:Array.from(new Uint8Array(digest), n => n.toString(16).padStart(2, "0")).join(""),
        first_screen:scrollY === 0 && ids.every(id => observe(id)?.visible),
        fits:document.documentElement.scrollWidth <= innerWidth + 1,
        cards:ids.map(id => {
          const card = document.getElementById(id);
          return {text:card.innerText, state:card.querySelector("[data-state]").innerText, detail:card.querySelector("[data-detail]").innerText};
        })};
    }).toString() + ")(" + elementBox.toString() + ")");
  }
  await cdp("Network.enable");
  await cdp("Network.setCacheDisabled", {cacheDisabled:true});
  // The observer records the optional welcome. It never triggers or dismisses it.
  await cdp("Page.addScriptToEvaluateOnNewDocument", {source:"try {sessionStorage.removeItem('loadwise.ident.seen')} catch {};" +
    "window.firstVisitLogoSeen=false;new MutationObserver(()=>{if(document.querySelector('[data-loadwise-intro]'))window.firstVisitLogoSeen=true}).observe(document,{subtree:true,childList:true})"});
  const optional = new Set();
  onEvent("Network.requestWillBeSent", ({request}) => {
    if (/\/(?:Paired-Pickup\.mp4|[^/]*\.(?:tar\.xz|zip))(?:[?#]|$)/i.test(request.url))
      optional.add(new URL(request.url).pathname.split("/").at(-1));
  });
  for (const [name, width, height] of sizes) {
    const touch = name !== "desktop", v = {viewport:[width,height], input:touch ? "emulated touch" : "keyboard"};
    report.views[name] = v;
    await cdp("Page.navigate", {url:"about:blank"});
    await cdp("Emulation.setDeviceMetricsOverride", {width, height, deviceScaleFactor:1, mobile:touch});
    await cdp("Emulation.setTouchEmulationEnabled", {enabled:touch, maxTouchPoints:2});
    const reduced = name === "phone";
    await cdp("Emulation.setEmulatedMedia", {features:[{name:"prefers-reduced-motion", value:reduced ? "reduce" : "no-preference"}]});
    optional.clear();
    const navigationStart = performance.now();
    await cdp("Page.navigate", {url:homepage.href});
    await until(() => evaluate("document.readyState === 'complete' && !!document.getElementById('pairedOpening') && (matchMedia('(prefers-reduced-motion:reduce)').matches || firstVisitLogoSeen) && !document.querySelector('[data-loadwise-intro]')"), "first-visit logo clears the opening", 30000);
    v.home_to_entry_ms = Math.round(performance.now() - navigationStart);
    v.saw_first_visit_logo = await evaluate("firstVisitLogoSeen");
    v.reduced_motion = await evaluate("matchMedia('(prefers-reduced-motion:reduce)').matches");
    if (!touch) {
      if (online) {
        const identity = await evaluate("(" + publicSquareIdentity + ")()");
        report.landing_application_sha256 = identity.application_html_sha256;
        report.manifest_landing_sha256 = await evaluate("fetch(new URL('manifest.json', location.href),{credentials:'omit',cache:'reload'}).then(r=>r.json()).then(m=>m.files['index.html'].sha256)");
        assert.equal(report.landing_application_sha256, report.manifest_landing_sha256);
      } else report.landing_application_sha256 = sha(await readFile(homepage));
    }
    v.entry = await box("pairedOpening");
    v.home_fits = await evaluate("document.documentElement.scrollWidth <= innerWidth + 1");
    assert.ok(v.entry.visible && v.entry.hit, name + " opening link is hidden");
    // Native video controls briefly animate over an unloaded poster, even with reduced motion.
    // Capture the settled entrance separately from the action-readiness measurement above.
    await until(() => evaluate("performance.now() >= 1200"), "settled native poster controls");
    await screenshot(name + "-home.jpg");
    v.optional_media_requests_before_action = [...optional];
    if (!touch) {
      v.entry_keyboard = await tabTo("pairedOpening");
      v.entry_focus_visible = await evaluate("document.activeElement.matches(':focus-visible')");
    }
    const start = performance.now();
    await activate("pairedOpening", touch);
    await until(() => evaluate("typeof twinMobileInspection === 'function' && twinMobileInspection().key === 'offset' && document.getElementById('still').naturalWidth > 0 && !!document.querySelector('#decisionB [data-detail]')"), "paired recorded answer", 30000);
    v.activation_to_answer_ms = Math.round(performance.now() - start);
    assert.equal(await evaluate("new URLSearchParams(location.search).get('case')"), "offset");
    if (!touch && online) {
      const identity = await evaluate("(" + publicSquareIdentity + ")()");
      assert.equal(identity.application_html_sha256, pairHash);
      report.public_pair_identity = identity;
    }
    v.offset = await snapshot();
    verifySample(v.offset, "offset");
    await screenshot(name + "-offset.jpg");
    if (!touch) {
      v.case_keyboard = await tabTo("aligned");
      v.case_focus_visible = await evaluate("document.activeElement.matches(':focus-visible')");
    }
    await activate("aligned", touch);
    await until(() => evaluate("twinMobileInspection().key === 'aligned'"), "aligned recording", 5000);
    v.aligned = await snapshot();
    verifySample(v.aligned, "aligned");
    await screenshot(name + "-aligned.jpg");
  }
  await cdp("Emulation.setDeviceMetricsOverride", {width:1440, height:900, deviceScaleFactor:1, mobile:false});
  await cdp("Emulation.setTouchEmulationEnabled", {enabled:false});
  await cdp("Page.navigate", {url:homepage.href});
  await until(() => evaluate("!!document.getElementById('pairedFilm')"), "film controls", 30000);
  await tabTo("pairedFilm");
  await key(" ", 32);
  await until(() => evaluate("pairedFilm.currentTime > 0.1 && !pairedFilm.paused"), "keyboard film play", 15000);
  await key(" ", 32);
  await until(() => evaluate("pairedFilm.paused"), "keyboard film pause", 5000);
  report.film = await evaluate("({file:pairedFilm.getAttribute('src'), duration_s:pairedFilm.duration, played_s:pairedFilm.currentTime, paused:pairedFilm.paused, controls:pairedFilm.controls, plays_inline:pairedFilm.playsInline, name:pairedFilm.getAttribute('aria-label'), preload:pairedFilm.preload, autoplay:pairedFilm.autoplay, poster:pairedFilm.getAttribute('poster')})");
  report.film.sha256 = online
    ? await evaluate("(async()=>{const r=await fetch(pairedFilm.currentSrc);if(!r.ok)throw Error('Film unavailable');const hash=await crypto.subtle.digest('SHA-256',await r.arrayBuffer());return Array.from(new Uint8Array(hash),n=>n.toString(16).padStart(2,'0')).join('')})()")
    : sha(await readFile(new URL(report.film.file, homepage)));
  report.exceptions = [...exceptions];
});
await verify(report);
await writeFile(join(out, "browser.json"), JSON.stringify(report, null, 2) + "\n");
console.log("PASS three scripted first visits with visible actions, registered camera evidence and aligned comparison");
