import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {readFile} from "node:fs/promises";

// Called by the clean-browser hub check on each viewport, with the same real pointer and frame reader as the player tests.
export async function checkScoutStudio({name, inside, tap, wait, shot, cards, nativeFrames}) {
  const view = "scoutqnx";
  const source = JSON.parse(await readFile("results/product-studio/portraits.json", "utf8"));
  const evidence = {};
  for (const card of cards) {
    const grip = card.key === "grip";
    const photo = source.photos.find(p => p.file === (grip ? "scout-grip.jpg" : "scout-recovery.jpg"));
    const row = nativeFrames[grip ? "handling-4g" : "front-lever-1ms"].find(f => f.time_s === photo.time_sim_s);
    assert.deepEqual([card.run, card.seq, card.seconds], [row.session_id, row.seq, row.time_s]);
    const bytes = Buffer.from(card.image.split(",")[1], "base64");
    assert.equal(createHash("sha256").update(bytes).digest("hex"), photo.sha256);
    const selector = `[data-inspect-scout="${card.key}"]`;
    const control = 'document.getElementById("frame-scoutqnx").contentDocument.querySelector(' + JSON.stringify(selector) + ')';
    await tap(control, name + " Studio photograph " + card.key);
    const state = await wait(async () => {
      const current = await inside(view, "w.scoutFloor.state()");
      return current?.run_id === row.session_id && current.seq === row.seq && current.status === "paused" ? current : null;
    }, name + " " + card.key + " photographed sample");
    assert.deepEqual(state.poses, Object.fromEntries(row.links.map((link, i) => [link, row.poses[i]])));
    assert.equal(state.camera.mode, grip ? "hands" : "mechanism");
    assert.equal(await inside(view, "d.querySelector('.scout-studio-message').textContent"), "");
    evidence[card.key] = {run: state.run_id, seq: state.seq, time_s: state.time_s, phase: state.phase,
      photo_sha256: photo.sha256, camera: state.camera.mode};
    if (grip) {
      await inside(view, "(d.getElementById('scout-studio-header').scrollIntoView({block:'start'}),true)");
      const widths = await inside(view, "[...d.querySelectorAll('.scout-studio-shot img')].map(img=>img.naturalWidth)");
      assert.deepEqual(widths, [3840, 3840]);
      await shot(name + "-scout-studio");
    }
  }
  return evidence;
}
