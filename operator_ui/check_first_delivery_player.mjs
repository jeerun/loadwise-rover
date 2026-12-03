// Exercise the same controls with a portable file and a real staged HTTP page.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {readFile, writeFile} from "node:fs/promises";
import path from "node:path";
import {fileURLToPath, pathToFileURL} from "node:url";
import {until, withBrowser} from "./chromium.mjs";

const root = fileURLToPath(new URL("../", import.meta.url));
const pagePath = path.join(root, "submission/First-Delivery.html");
const folder = path.join(root, "results/endurance-review/factory-square/first-delivery");
const sha = value => createHash("sha256").update(value).digest("hex");
const json = async file => JSON.parse(await readFile(file, "utf8"));
const record = await json(path.join(folder, "receipt.json"));
const pageHash = sha(await readFile(pagePath));
const output = path.join(folder, "player.json");

function verify(receipt) {
  assert.equal(receipt.schema, "loadwise-first-delivery-player/1");
  assert.equal(receipt.html_sha256, pageHash);
  assert.equal(receipt.movie_sha256, record.movie.sha256);
  assert.equal(receipt.captions_sha256, record.captions.sha256);
  assert.deepEqual(receipt.views.map(row => row.mode), ["file", "http"]);
  assert.equal(receipt.blocked_movie_fallback, true);
  for (const row of receipt.views) {
    assert.deepEqual(row.viewport, row.mode === "file" ? [1440,900] : [390,844]);
    assert.ok(row.entered_from_gallery);
    assert.equal(row.media_requests_before_play, 0);
    assert.ok(row.media_requests_after_play > 0);
    assert.ok(row.played_s > 0 && row.paused && row.english_captions_visible);
    assert.ok(Math.abs(row.duration_s - record.movie.duration_s) < .15);
    assert.deepEqual(row.pixels, [record.movie.width, record.movie.height]);
    assert.ok(row.cues >= 2 && row.transcript_count === row.cues && row.matched_caption_text);
    assert.ok(row.target_s > 30 && row.seek_s >= row.target_s - .05 && row.seek_s < row.target_s + .75);
    assert.deepEqual(row.chapter_active_cues, {admitted:["admitted"],placed:["placed"]});
    assert.equal(row.horizontal_overflow, 0);
    assert.equal(row.order_log_sha256, shaLog);
    assert.equal(row.direct_movie_sha256, record.movie.sha256);
    assert.ok(row.returned_to_map);
    assert.deepEqual(row.exceptions, []);
    assert.deepEqual(row.external_requests, []);
  }
}

const shaLog = sha(await readFile(path.join(folder, "shift-log.json")));
const [python, chrome, address] = process.argv.slice(2);
if (python === "--check") {
  verify(await json(output));
} else {
  assert.ok(python && chrome && /^https?:/.test(address),
    "Pass PYTHON CHROME and the staged project root URL ending in /");
  const rootUrl = new URL(address.endsWith("/") ? address : address + "/");
  const proof = {schema:"loadwise-first-delivery-player/1", html_sha256:pageHash,
    movie_sha256:record.movie.sha256, captions_sha256:record.captions.sha256, views:[]};
  await withBrowser(python, chrome, async ({cdp, evaluate, exceptions, onEvent, info}) => {
    proof.browser = info.product;
    await cdp("Network.enable");
    let requests = [];
    onEvent("Network.requestWillBeSent", ({request}) => { requests.push(request.url); });
    function filmRequests() { return requests.filter(v => /\/first-delivery\.mp4(?:$|[?#])/.test(v)).length; }
    async function click(selector, touch = false) {
      const point = await evaluate(`(() => { const e=document.querySelector(${JSON.stringify(selector)});
        e.scrollIntoView({block:"center",behavior:"instant"}); const r=e.getBoundingClientRect();
        const x=r.x+r.width/2,y=r.y+r.height/2;return e.contains(document.elementFromPoint(x,y))?{x,y}:null;})()`);
      assert.ok(point, selector+" is covered");
      if (touch) {
        await cdp("Input.dispatchTouchEvent", {type:"touchStart",touchPoints:[point]});
        await cdp("Input.dispatchTouchEvent", {type:"touchEnd",touchPoints:[]});
      } else {
        await cdp("Input.dispatchMouseEvent",{type:"mousePressed",...point,button:"left",clickCount:1});
        await cdp("Input.dispatchMouseEvent",{type:"mouseReleased",...point,button:"left",clickCount:1});
      }
    }
    async function enter() {
      const key = {key:"Enter",code:"Enter",windowsVirtualKeyCode:13};
      await cdp("Input.dispatchKeyEvent",{type:"keyDown",text:"\r",...key});
      await cdp("Input.dispatchKeyEvent",{type:"keyUp",...key});
    }
    for (const [mode,width,height] of [["file",1440,900],["http",390,844]]) {
      const local = mode === "file";
      console.log("Checking gallery, first playback, transcript and factory map at",mode,width,height);
      const directory = local ? pathToFileURL(path.join(root,"submission/")).href : rootUrl.href;
      const gallery = new URL(local ? "Factory-Photographs.html" : "showroom.html", directory);
      await cdp("Emulation.setDeviceMetricsOverride",{width,height,deviceScaleFactor:1,mobile:!local});
      await cdp("Emulation.setTouchEmulationEnabled",{enabled:!local});
      await cdp("Page.navigate",{url:gallery.href});
      const discovery = "a[href$='First-Delivery.html']";
      await until(() => evaluate(`!!document.querySelector(${JSON.stringify(discovery)})`), "delivery film link");
      const skip = await evaluate("document.querySelector('[data-loadwise-intro] button')?.id || ''");
      if (skip) await evaluate(`document.getElementById(${JSON.stringify(skip)})?.click()`);
      await until(() => evaluate("!document.querySelector('[data-loadwise-intro]')"),"showroom intro complete");
      requests = [];
      const firstException = exceptions.length;
      await click(discovery,!local);
      await until(() => evaluate("document.title.startsWith('Watch a delivery') && !document.getElementById('play').hidden && document.readyState==='complete'"),
        "dedicated player");
      assert.equal(await evaluate("film.hasAttribute('src')"), false);
      const view = {mode,viewport:[width,height],entered_from_gallery:true,media_requests_before_play:filmRequests()};
      if (local) {
        await evaluate("document.getElementById('play').focus()");
        await enter();
      } else await click("#play",true);
      await until(() => evaluate("film.currentTime > .15 && !film.paused && film.textTracks[0]?.cues?.length > 1"),
        "movie frames and local English cues",15000).catch(async cause => {
          console.error(await evaluate("({src:film.currentSrc,mediaError:film.error?.message,ready:film.readyState,paused:film.paused,time:film.currentTime,playHidden:document.getElementById('play').hidden,active:document.activeElement.id,trackMode:film.textTracks[0]?.mode,cues:film.textTracks[0]?.cues?.length,trackReady:film.querySelector('track')?.readyState,notice:!document.getElementById('error').hidden})"));
          console.error("Media requests:",requests.filter(v => /(?:mp4|vtt|blob:)/.test(v)));
          throw cause;
        });
      Object.assign(view,await evaluate(`(() => {
        const track=film.textTracks[0],cues=[...track.cues],buttons=[...document.querySelectorAll('.cue')];
        const clean=s=>s.trim().replace(/\\s+/g,' ');
        return {played_s:film.currentTime,duration_s:film.duration,pixels:[film.videoWidth,film.videoHeight],
          english_captions_visible:track.language==='en'&&track.mode==='showing',cues:cues.length,
          transcript_count:buttons.length,matched_caption_text:buttons.every((b,i)=>cues[i]&&
            clean(cues[i].text)===clean(b.lastElementChild.textContent)&&Math.abs(cues[i].startTime-Number(b.dataset.time))<.001),
          horizontal_overflow:Math.max(0,document.documentElement.scrollWidth-innerWidth)};
      })()`));
      view.media_requests_after_play = filmRequests();
      await evaluate("film.pause()");
      view.paused = await evaluate("film.paused");
      await click("#transcript summary",!local);
      const activeCueIds = () => evaluate("[...film.textTracks[0].activeCues].map(cue => cue.id)");
      const admitted = record.events.find(event => event.id === "admitted").video_s;
      await click(`.cue[data-time="${admitted.toFixed(3)}"]`,!local);
      await until(() => evaluate(`!film.seeking && film.currentTime >= ${admitted} + .15 && film.currentTime < ${admitted} + .75`),"QNX admission chapter",7000);
      view.chapter_active_cues = {admitted:await activeCueIds()};
      const cue = "#transcript li:nth-last-child(2) button";
      view.target_s = await evaluate(`Number(document.querySelector(${JSON.stringify(cue)}).dataset.time)`);
      if (!local) await click("#transcript li:nth-last-child(3) button",true);
      await click(cue,!local);
      await until(() => evaluate(`!film.seeking && !film.paused && film.currentTime >= ${view.target_s} - .05 && film.currentTime < ${view.target_s} + .75`),"late transcript chapter seek",7000).catch(async cause => {
        console.error(await evaluate("({time:film.currentTime,ready:film.readyState,pause:film.paused,seeking:film.seeking,seekable:film.seekable.length&&film.seekable.end(0),buffered:film.buffered.length&&film.buffered.end(0)})"));
        throw cause;
      });
      view.seek_s = await evaluate("film.currentTime");
      await until(() => evaluate(`!film.seeking && film.currentTime >= ${view.target_s} + .15 && film.currentTime < ${view.target_s} + .75`),"placed caption",7000);
      view.chapter_active_cues.placed = await activeCueIds();
      const logUrl = await evaluate("document.getElementById('orderLog').href");
      view.order_log_sha256 = local ? sha(await readFile(fileURLToPath(logUrl))) :
        sha(Buffer.from(await (await fetch(logUrl)).arrayBuffer()));
      const directUrl = await evaluate("document.getElementById('openFilm').href");
      view.direct_movie_sha256 = local ? sha(await readFile(fileURLToPath(directUrl))) :
        sha(Buffer.from(await (await fetch(directUrl)).arrayBuffer()));
      view.exceptions = exceptions.slice(firstException);
      view.external_requests = requests.filter(v => /^https?:/.test(v) && (local || new URL(v).origin!==rootUrl.origin));
      await click("a.primary",!local);
      await until(() => evaluate("location.pathname.endsWith('/Fleet-Orders.html') && !!document.getElementById('deliverySend')"),
        "return to the working delivery desk",45000);
      view.returned_to_map = true;
      proof.views.push(view);
    }
    await cdp("Network.setCacheDisabled",{cacheDisabled:true});
    await cdp("Network.setBlockedURLs",{urls:["*first-delivery.mp4*"]});
    await cdp("Page.navigate",{url:new URL("submission/First-Delivery.html",rootUrl).href});
    await until(() => evaluate("!!document.querySelector('#play:not([hidden])')"),"fresh film entry");
    await click("#play",true);
    await until(() => evaluate("!!document.querySelector('#error:not([hidden])')"),"media failure explanation");
    proof.blocked_movie_fallback = await evaluate("document.querySelector('#transcript').open && document.querySelectorAll('.cue').length > 1 && !!document.querySelector('a#openFilm') && !!document.querySelector('a.primary')");
    await cdp("Network.setBlockedURLs",{urls:[]});
  });
  verify(proof);
  await writeFile(output,JSON.stringify(proof,null,2)+"\n");
}
console.log("PASS local keyboard and staged touch playback, deferred film, English cues, shift log and return to map");
