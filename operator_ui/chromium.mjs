import {spawn} from "node:child_process";
import {once} from "node:events";
import {mkdtemp, readFile, rm} from "node:fs/promises";
import {tmpdir} from "node:os";
import path from "node:path";
import {fileURLToPath} from "node:url";
import {setTimeout as delay} from "node:timers/promises";

export async function until(fn, label, timeout = 120000) {
  const deadline = Date.now() + timeout;
  while (Date.now() < deadline) {
    const value = await fn();
    if (value) return value;
    await delay(100);
  }
  throw new Error("Timeout waiting for " + label);
}

export async function withBrowser(python, chromium, visit, serverArgs = [], serverModule = "operator_ui/server.py") {
  const root = fileURLToPath(new URL("../", import.meta.url));
  const profile = await mkdtemp(path.join(tmpdir(), "loadwise-console-"));
  let browser, server, socket;
  try {
    const executable = python.includes("/") || python.includes("\\") ? path.resolve(python) : python;
    server = spawn(executable, [serverModule, "--port", "0", ...serverArgs], {cwd:root, windowsHide:true, stdio:["ignore","pipe","inherit"]});
    const [announcement] = await once(server.stdout, "data");
    const origin = /http:\/\/127\.0\.0\.1:\d+/.exec(String(announcement))[0];
    browser = spawn(chromium, ["--headless=new", "--remote-debugging-port=0", "--no-first-run",
      "--no-default-browser-check", "--disable-extensions", "--disable-background-networking",
      "--user-data-dir=" + profile, "about:blank"], {windowsHide:true, stdio:"ignore"});
    const port = await until(async () => {
      try { return (await readFile(path.join(profile,"DevToolsActivePort"), "utf8")).split(/\r?\n/)[0]; }
      catch { return null; }
    }, "Chromium debugging port", 20000);
    const targets = await (await fetch("http://127.0.0.1:" + port + "/json/list")).json();
    socket = new WebSocket(targets.find(t => t.type === "page").webSocketDebuggerUrl);
    await once(socket, "open");
    let id = 0;
    const callbacks = new Map();
    const eventListeners = new Map();
    const exceptions = [];
    // Browser log entries arrive only after a check calls Log.enable. Existing checks are unaffected.
    const logs = [];
    socket.addEventListener("message", event => {
      const msg = JSON.parse(event.data);
      const cb = callbacks.get(msg.id);
      if (cb) {
        callbacks.delete(msg.id);
        if (msg.error) cb.reject(Error(msg.error.message));
        else cb.resolve(msg.result);
      } else if (msg.method === "Runtime.exceptionThrown") {
        exceptions.push(msg.params.exceptionDetails.text);
      } else if (msg.method === "Log.entryAdded") {
        logs.push({level: msg.params.entry.level, source: msg.params.entry.source, text: msg.params.entry.text});
      }
      for (const listener of eventListeners.get(msg.method) || []) listener(msg.params);
    });
    function onEvent(method, listener) {
      if (!eventListeners.has(method)) eventListeners.set(method, new Set());
      const listeners = eventListeners.get(method);
      listeners.add(listener);
      return () => listeners.delete(listener);
    }
    function cdp(method, params = {}) {
      const messageId = ++id;
      return new Promise((resolve, reject) => {
        callbacks.set(messageId, {resolve,reject});
        socket.send(JSON.stringify({method, params, id: messageId}));
      });
    }
    async function evaluate(expression) {
      const {result, exceptionDetails} = await cdp("Runtime.evaluate", {expression, returnByValue:true, awaitPromise:true});
      if (exceptionDetails) throw Error(result.description || exceptionDetails.text);
      return result.value;
    }
    const click = id => evaluate("document.getElementById(" + JSON.stringify(id) + ").click()");
    const value = id => evaluate("document.getElementById(" + JSON.stringify(id) + ").value");
    await cdp("Runtime.enable");
    await cdp("Page.enable");
    const info = await cdp("Browser.getVersion");
    await visit({origin, cdp, evaluate, click, value, info, exceptions, logs, onEvent});
    // Chrome can exit before it answers Browser.close; a reply that never comes must not hold the caller.
    await Promise.race([cdp("Browser.close"), once(socket, "close"), delay(5000)]);
  } finally {
    socket?.close();
    server?.kill();
    browser?.kill();
    // This directory was created exclusively for this browser process.
    if (path.dirname(profile) === path.resolve(tmpdir()) && path.basename(profile).startsWith("loadwise-console-")) {
      await rm(profile, {recursive:true, force:true, maxRetries:10,retryDelay:100}).catch(() => {});
    }
  }
}
