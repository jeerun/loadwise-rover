// Capture an actual SSH command session at 10 fps. Chrome receives stdout only after the guest sends it.
import {spawn} from "node:child_process";
import {createHash} from "node:crypto";
import {mkdir, stat, writeFile} from "node:fs/promises";
import path from "node:path";
import {createInterface} from "node:readline";
import {setTimeout as sleep} from "node:timers/promises";
import {fileURLToPath} from "node:url";
import {until, withBrowser} from "../operator_ui/chromium.mjs";

const [python, chrome, config, proof, destination, receiptPath] = process.argv.slice(2);
if (!receiptPath) throw Error("Supply Python, Chrome, private owner config, proof, new frame folder and new receipt path.");
const root = fileURLToPath(new URL("../", import.meta.url));
const out = path.resolve(destination);
if (await stat(receiptPath).then(() => true, () => false)) throw Error("Receipt already exists.");
await mkdir(out);
const digest = data => createHash("sha256").update(data).digest("hex");
const html = [
  '<!doctype html><html lang="en"><meta charset="utf-8"><title>Native target console</title><style>',
  '*{box-sizing:border-box}body{margin:0;background:#202324;color:#f3f2e9;font:24px "Segoe UI",Arial,sans-serif}',
  'main{width:1280px;height:720px;padding:50px 68px 42px;display:flex;flex-direction:column}',
  'header{display:flex;align-items:baseline;justify-content:space-between;padding-bottom:24px;border-bottom:1px solid #697268}',
  'h1{font-weight:650;font-size:42px;letter-spacing:-1.6px;line-height:1.18;margin:0}',
  '#platform{font:19px Consolas,monospace;color:#c5cec5}.product{color:#c7d3c4;font-size:18px;letter-spacing:1.2px;margin-bottom:8px}',
  'section{flex:1;padding-top:42px}.meta{display:flex;align-items:center;justify-content:space-between;margin-bottom:24px}',
  'h2{font-size:32px;font-weight:600;margin:0;letter-spacing:-0.45px}#status{font:19px Consolas,monospace;color:#bbdaa8}',
  '.panel{background:#151818;border:1px solid #414943;border-radius:6px;padding:25px 29px 27px;min-height:230px}',
  'pre{margin:0;white-space:pre-wrap;overflow-wrap:anywhere;font:24px/1.54 Consolas,"Courier New",monospace}',
  '#cmd{color:#b6da92}#stdout{padding-top:18px;color:#f6f5eb}footer{font-size:22px;line-height:1.42;color:#d1d3cb}',
  '</style><main><header><div><div class="product">LOADWISE ROVER</div><h1>Native target console</h1></div><div id="platform"></div></header>',
  '<section><div class="meta"><h2 id="title"></h2><span id="status"></span></div><div class="panel"><pre id="cmd"></pre><pre id="stdout"></pre></div></section><footer id="description"></footer></main>',
].join("");
const brokerPath = fileURLToPath(new URL("../runtime/live_terminal.py", import.meta.url));
const broker = spawn(path.resolve(python), [brokerPath, "--owner-config", path.resolve(config), "--proof", path.resolve(proof)],
                     {cwd:root, windowsHide:true, stdio:["pipe","pipe","ignore"]});
const events = [];
let closed = false;
broker.on("exit", () => { closed = true; });
createInterface({input:broker.stdout}).on("line", s => events.push(JSON.parse(s)));

try {
  await until(() => events.length || closed, "authenticated live QNX session", 55000);
  const ready = events.shift();
  if (ready?.event !== "ready") throw Error("Could not confirm the authenticated QNX guest and binary hashes.");
  const captures = [];
  const unique = new Map();
  const commands = ready.commands.map(entry => ({...entry}));
  const startedUTC = new Date().toISOString();
  await withBrowser(path.resolve(python), path.resolve(chrome), async ({cdp,evaluate,info,exceptions}) => {
    await cdp("Emulation.setDeviceMetricsOverride", {width:1280,height:720,deviceScaleFactor:1,mobile:false});
    const {frameTree} = await cdp("Page.getFrameTree");
    await cdp("Page.setDocumentContent", {frameId:frameTree.frame.id, html});
    await evaluate("document.fonts.ready.then(() => true)");
    async function paint(fields) {
      await evaluate("Object.entries(" + JSON.stringify(fields) +
        ").forEach(([id,v]) => document.getElementById(id).textContent = v)");
    }
    await paint({platform:ready.guest_identity.system+" "+ready.guest_identity.release+" / "+ready.guest_identity.processor});
    const schedule = new Map([[0,0],[16,1],[35,2],[69,3]]);
    const start = performance.now();
    let current = -1, phase = "";
    for (let i=0;i<100;i++) {
      await sleep(Math.max(0,start+i*100-performance.now()));
      if (schedule.has(i)) {
        current = schedule.get(i);
        if (current && commands[current-1].exit_code !== 0) throw Error("Previous SSH command did not complete before next cue.");
        const cmd = commands[current];
        broker.stdin.write(String(current)+"\n");
        phase = "submitted";
        await paint({title:cmd.label, cmd:"$ "+cmd.command, stdout:"", description:"", status:"Submitted"});
      }
      while(events.length) {
        const e = events.shift();
        if (e.event === "failed" || e.index !== current) throw Error("Live guest command session failed.");
        const cmd = commands[current];
        if (e.event === "started") {
          cmd.started_utc = e.started_utc;
          phase = "running";
          await paint({status:"Running"});
        } else if (e.event === "exited") {
          Object.assign(cmd, {finished_utc:e.finished_utc, output:e.output, exit_code:e.exit_code, host_elapsed_s:e.elapsed_s});
          phase = "exited";
          await paint({stdout:e.output, status:"Exit "+e.exit_code+"  /  "+Math.round(1000*e.elapsed_s)+" ms", description:cmd.description});
        }
      }
      const grab = await cdp("Page.captureScreenshot", {format:"jpeg",quality:93,fromSurface:true,captureBeyondViewport:false});
      const bytes = Buffer.from(grab.data, "base64"), hash = digest(bytes);
      let file = unique.get(hash);
      if (!file) {
        file = "frame-"+String(i).padStart(4,"0")+".jpg";
        await writeFile(path.join(out,file),bytes,{flag:"wx"});
        unique.set(hash,file);
      }
      captures.push({index:i, file, sha256:hash, elapsed_ms:Math.round(performance.now()-start),command_index:current,phase});
    }
    if (exceptions.length || commands.some(c=>c.exit_code !== 0) ||
        commands.some((_,i)=>!captures.some(f=>f.command_index===i&&f.phase==="exited"))) throw Error("Incomplete live capture");
    const frames=captures.map(f=>f.file);
    const manifest={schema:"loadwise-live-target-frames/1",width:1280,height:720,fps:10,frames,captures,
                    duration_s:frames.length/10,source:"Page.captureScreenshot during authenticated SSH execution"};
    const raw = JSON.stringify(manifest,null,2)+"\n";
    await writeFile(path.join(out,"capture.json"),raw,{flag:"wx"});
    const record={schema:"loadwise-live-target-film/1",started_utc:startedUTC,finished_utc:new Date().toISOString(),
                  capture:"Real headless Chrome frames sampled during fresh SSH command execution; duplicate images share a file",
                  width:1280,height:720,fps:10,frame_count:frames.length,browser:info.product,
                  elapsed_ms:captures.at(-1).elapsed_ms,
                  proof:path.relative(path.dirname(path.resolve(receiptPath)),path.resolve(proof)).split(path.sep).join("/"),
                  proof_sha256:ready.proof_sha256,
                  proof_run_id:ready.proof_run_id,guest_identity:ready.guest_identity,build_revision:ready.build_revision,
                  guest_file_sha256:ready.guest_file_sha256,commands,
                  manifest_sha256:digest(raw),frame_sha256:Object.fromEntries([...unique].map(([h,f])=>[f,h])),
                  frames, command_frame_ranges:commands.map((_,i)=>({index:i,first:captures.find(f=>f.command_index===i).index,
                    first_exited:captures.find(f=>f.command_index===i&&f.phase==="exited").index,
                    last:captures.findLast(f=>f.command_index===i).index}))};
    await writeFile(receiptPath,JSON.stringify(record,null,2)+"\n",{flag:"wx"});
    console.log("Captured",frames.length,"live frames;",unique.size,"unique images;",commands.length,"actual guest exits");
  });
} finally {
  broker.stdin.end();
  if (!closed) broker.kill();
}
