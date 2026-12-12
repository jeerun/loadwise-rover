/* The deployment sets one interpretation endpoint. All order previews and admissions stay on the map. */
(() => {
  "use strict";
  const fail = message => ({ok:false, message});
  const loopback = host => ["localhost", "127.0.0.1", "[::1]"].includes(host);
  const taskByKind = {forklift:"loaded-pallet", carrier:"parts-case", scout:"scout-visit"};
  const deployment = () => document.querySelector('meta[name="loadwise-dispatch-api"]');
  let endedTeamOffer = null;
  const teamEnded = "The team-funded period has ended. Choose Local AI or My API key.";
  const endpoint = () => {
    const value = deployment()?.content?.trim();
    if (!value) return null;
    try {
      const url = new URL(value);
      if (url.username || url.password || url.search || url.hash) return null;
      if (url.protocol === "https:") return url.href;
      if (url.protocol === "http:" && loopback(url.hostname) && loopback(location.hostname)) return url.href;
    } catch { /* An incomplete deployment URL disables the network mode. */ }
    return null;
  };
  function configuration(url = endpoint()) {
    const target = url ? new URL(url) : null;
    const trustedPage = location.protocol === "https:" || loopback(location.hostname);
    const personalAvailable = Boolean(trustedPage && target?.protocol === "https:" && target.pathname === "/interpret");
    const data = target ? deployment()?.dataset : null;
    const personalOnly = data?.funding === "personal-only";
    const teamExpiresAt = data?.teamExpiresAt ?? null;
    const cutoff = teamExpiresAt === null ? Infinity : Date.parse(teamExpiresAt);
    const endedOnServer = Boolean(endedTeamOffer && endedTeamOffer.url === url && endedTeamOffer.expiresAt === teamExpiresAt);
    const teamExpired = Boolean(target && !personalOnly && (endedOnServer || !(Date.now() < cutoff)));
    const teamAvailable = Boolean(target && !personalOnly && !teamExpired);
    const config = {available:teamAvailable || personalAvailable, personalAvailable, teamAvailable, teamExpired,
      teamExpiresAt, origin:target?.origin || ""};
    if (personalOnly) config.personalRequired = true;
    return config;
  }

  // Preserve every named slot, quantity and condition. Only rewrite known dispatch idioms.
  function groundedIntent(text, catalogue) {
    const parse = globalThis.LoadWiseDispatchLanguage.parse;
    let result = parse(text, catalogue);
    if (!result.ok && ["unknown", "intent"].includes(result.code)) {
      const paraphrase = text
        .replace(/\b(?:would you mind|could you arrange to|please arrange to|i(?:'d| would) like you to)\b/gi, "please")
        .replace(/\b(?:(?:i|we) (?:need|want)|i'd like)\b/gi, "send")
        .replace(/\b(?:drop(?:ping)? off|deliver(?:ed|ing)?|shuttl(?:e|ing)|haul(?:ing)?|ferry(?:ing)?|bring(?:ing)?|forward(?:ing)?|mov(?:e|ing)|transport(?:ing)?|rout(?:e|ing)|carry(?:ing)?|transfer)\b/gi, "send")
        .replace(/\b(?:over to|bound for|headed (?:to|for)|destined for)\b/gi, "to")
        .replace(/\bthe (first|second) (forklift|carrier)\b/gi, (_, n, family) => family + (n.toLowerCase() === "first" ? " 1" : " 2"))
        .replace(/\bthirty(?:[ -]three)?(?=\s*(?:kg|kilos?|kilograms?)\b)/gi, s => s.toLowerCase() === "thirty" ? "30" : "33");
      if (paraphrase !== text) result = parse(paraphrase, catalogue);
    }
    if (result.ok && /\bboth\b/i.test(text) && result.legs.length !== 2) {
      return fail("Give a destination for each of the two jobs.");
    }
    if (result.ok && result.legs.length > 1 && /\b(?:one|1)\b/i.test(text) &&
        !/\b(?:each|another|the other|second)\b|(?:\band\b|\bplus\b|[,;])\s+(?:send|deliver|one|two|a\b|an\b|fl\d|cv\d|forklift|carrier|scout|\d)/i.test(text)) {
      return fail("Your instruction specifies one load and multiple receivers. Give a load for each destination.");
    }
    return result;
  }

  const fields = (object, names) => object && typeof object === "object" &&
    Object.keys(object).length === names.length && names.every(name => Object.hasOwn(object, name));

  function validate(body, intent, catalogue) {
    if (fields(body, ["ok", "message"]) && body.ok === false && typeof body.message === "string" &&
        body.message.trim() && body.message.length <= 240 && !/[\x00-\x1f]/.test(body.message)) {
      return fail(body.message);
    }
    if (!fields(body, ["ok", "legs"]) || body.ok !== true || !Array.isArray(body.legs) ||
        !body.legs.length || body.legs.length > Math.min(5, catalogue.vehicles.length)) {
      return fail("The API returned an unreadable draft. Try again or use on-device mode.");
    }
    const used = new Set();
    for (const leg of body.legs) {
      if (!fields(leg, ["vehicle", "task", "destination"])) return fail("The API returned an unsupported order field.");
      const task = catalogue.tasks.find(t => t.id === leg.task);
      if (!task?.destinations.includes(leg.destination)) return fail("The proposed load or receiver is outside this map.");
      if (leg.vehicle !== null) {
        const vehicle = catalogue.vehicles.find(v => v.id === leg.vehicle);
        if (!vehicle || taskByKind[vehicle.kind] !== task.id || used.has(vehicle.id)) {
          return fail("Check the proposed vehicles. Each order needs a distinct, compatible vehicle.");
        }
        used.add(vehicle.id);
      }
    }
    if (!intent.ok) return fail(intent.message);
    if (body.legs.length !== intent.legs.length || body.legs.some((leg, i) =>
      ["vehicle", "task", "destination"].some(key => leg[key] !== intent.legs[i][key]))) {
      return fail("The API draft differs from your instruction. Specify one vehicle or load and destination per job.");
    }
    return {ok:true, legs:body.legs};
  }

  async function readReply(response) {
    const limit = 4096;
    if (!/^application\/json\b/i.test(response.headers.get("content-type") || "") ||
        Number(response.headers.get("content-length")) > limit || !response.body) throw new Error("reply");
    const reader = response.body.getReader(), decoder = new TextDecoder("utf-8", {fatal:true});
    let size = 0, json = "";
    try {
      for (;;) {
        const {done, value} = await reader.read();
        if (done) break;
        size += value.byteLength;
        if (size > limit) throw new Error("reply");
        json += decoder.decode(value, {stream:true});
      }
      return JSON.parse(json + decoder.decode());
    } finally { reader.releaseLock(); }
  }

  async function parse(input, catalogue, options = {}) {
    const url = endpoint();
    if (!url) return fail("API mode has no configured endpoint. Use on-device mode.");
    const {signal,personalKey} = options;
    const personal = Object.hasOwn(options,"personalKey");
    const config = configuration(url);
    if (!personal && !config.teamAvailable) {
      return fail(config.teamExpired ? teamEnded : "Team API is unavailable. Choose Local AI or My API key.");
    }
    if (personal) {
      if (!config.personalAvailable) return fail("A trusted interpretation endpoint is required for your key.");
      if (typeof personalKey !== "string" || personalKey.length < 16 || personalKey.length > 512 ||
          !/^[A-Za-z0-9._~+\/-]+=*$/.test(personalKey) || /\s/.test(personalKey)) {
        return fail("Enter a valid API key for this preview or select another mode.");
      }
    }
    const text = typeof input === "string" ? input.trim() : "";
    if (!text || text.length > 350 || /[\x00-\x08\x0b\x0c\x0e-\x1f]/.test(text)) {
      return fail("Enter a delivery instruction of up to 350 characters.");
    }
    if (signal?.aborted) return fail("Draft cancelled.");
    const controller = new AbortController(), abort = () => controller.abort();
    const timeout = setTimeout(abort, 16000);
    signal?.addEventListener("abort", abort, {once:true});
    try {
      const map = {
        stations:catalogue.stations.map(({id,name,department}) => ({id,name,department})),
        vehicles:catalogue.vehicles.map(({id,name,code,kind,station,available}) => ({id,name,code,kind,station,available})),
        tasks:catalogue.tasks.map(({id,label,mass_kg,destinations}) => ({id,label,mass_kg,destinations}))
      };
      const payload = {text, catalogue:map};
      const headers = {"Content-Type":"application/json"};
      if (personal) {
        payload.credential = "personal";
        headers.Authorization = "Bearer " + personalKey;
      }
      const body = JSON.stringify(payload);
      if (personal && body.includes(personalKey)) return fail("Keep your API key in the key field only.");
      if (body.length > 12288) return fail("This map catalogue is too large for API mode.");
      const response = await fetch(url, {
        method:"POST", headers, body,
        signal:controller.signal, mode:"cors", credentials:"omit", redirect:"error", cache:"no-store", referrerPolicy:"no-referrer"
      });
      if (!personal && response.status === 410) {
        endedTeamOffer = {url, expiresAt:config.teamExpiresAt};
        return fail(teamEnded);
      }
      if (!personal && response.status === 503) return fail("Team API is unavailable. Choose Local AI or My API key.");
      if (personal && response.status === 401) return fail("OpenAI could not authorize your key. Check the key or switch to Local AI.");
      if (response.status === 429) return fail("The interpretation service is busy. Retry or use on-device mode.");
      if (!response.ok && response.status !== 422) return fail("The interpretation service is unavailable. Use on-device mode.");
      const reply = await readReply(response);
      if (personal && (response.status === 422 || reply?.ok === false)) {
        return fail("OpenAI could not interpret this request. Name each load and destination, then preview again.");
      }
      if (response.status === 422 && reply?.ok !== false) return fail("The service could not interpret that instruction.");
      return validate(reply, groundedIntent(text, map), map);
    } catch {
      if (signal?.aborted) return fail("Draft cancelled.");
      if (controller.signal.aborted) return fail("API mode timed out. Retry or use on-device mode.");
      return fail("No usable reply from the interpretation service. Retry or use on-device mode.");
    } finally {
      clearTimeout(timeout);
      signal?.removeEventListener("abort", abort);
      controller.abort();
    }
  }

  globalThis.LoadWiseDispatchAPI = Object.freeze({configuration:() => configuration(), groundedIntent, parse});
})();
