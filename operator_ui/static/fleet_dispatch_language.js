/* Offline dispatch intent recognition. Examples are authored for this operator map.
   A character n-gram nearest-neighbour classifier distinguishes instructions from
   questions and controls. Only the supplied live catalogue can ground its slots. */
(() => {
  "use strict";

  const examples = {
    dispatch: [
      "send two pallets one to shipping and one to packing", "deliver a load to each destination",
      "dispatch forklifts one and two to their stations", "please take a parts case to the conveyor",
      "move the pallets to packing and outbound", "route the trucks to zones f and d",
      "assign forklift 01 to shipping and forklift 02 to packing", "fl2 to e and fl1 to a",
      "ship one pallet each to packing and shipping", "bring the parts to storage", "scout visit to packing",
      "run the scout to service bay", "transport a pallet to shipping and a parts case to the conveyor", "deliver one to the lower shelf and another to the conveyor",
    ],
    other: [
      "where is my pallet", "why is a forklift waiting at shipping", "how much does this weigh",
      "show the route from packing to storage", "which truck should I send", "do not dispatch a forklift",
      "stop both trucks", "cancel the shipment", "what if we send two forklifts to packing",
      "what is the fastest forklift", "is the pallet ready", "change the speed at shipping",
    ],
  };

  function features(text) {
    const clean = " " + text.toLowerCase().replace(/[^a-z]+/g, " ").trim() + " ";
    const grams = new Set();
    for (let i = 0; i + 2 < clean.length; i++) grams.add(clean.slice(i, i + 3));
    return grams;
  }

  const training = Object.entries(examples).flatMap(([intent, phrases]) =>
    phrases.map(phrase => ({intent, grams:features(phrase)})));

  function isDispatch(text) {
    const input = features(text);
    const best = {dispatch:0, other:0};
    for (const item of training) {
      let shared = 0;
      for (const feature of item.grams) if (input.has(feature)) shared++;
      const cosine = shared / Math.sqrt(Math.max(1, input.size * item.grams.size));
      best[item.intent] = Math.max(best[item.intent], cosine);
    }
    return best.dispatch >= .10 && best.dispatch > best.other;
  }

  const wording = {
    language:"Write the dispatch request in English. Use the vehicle and destination names on the map.",
    intent:"Describe a delivery, for example “Send a pallet to Shipping F and another to Packing D”.",
    unknown:"I could not match part of the request. Use the vehicle and destination names on the map.",
    constraints:"Use this field for deliveries. Change a current job in its controls.",
    destination:"Give each job a destination, such as Shipping F or Packing D.",
    assignment:"Pair each vehicle with its destination, for example “FL1 to Shipping F and FL2 to Packing D”.",
    count:"List one destination per requested vehicle or load.",
    weight:"The requested weight must match the selected task in the factory catalogue.",
    route:"Check the available receivers for this load in the delivery form.",
    shelf:"For a parts case going to storage, specify the lower or upper shelf.",
    vehicle:"Check the vehicle names and use a distinct vehicle for each job.",
  };
  const stationWords = {
    dispatch:["outbound"], conveyor:["production","conveyor"], service:["service bay"],
  };
  const numbers = {one:1,two:2,three:3,four:4,five:5};
  const taskForKind = {forklift:"loaded-pallet",carrier:"parts-case",scout:"scout-visit"};
  const filler = /^(?:please|kindly|can you|could you|would you|the other|the|another|an|a second|a|me|my|our|with|of|at|per|each|one each|one|both|loads?|trucks?|vehicles?|units?|jobs?|points?|destinations?)\b/i;
  const direction = /^(?:to|into|towards?)\b/i;
  const action = /^(?:send|deliver|dispatch|assign|move|take|bring|route|ship|visit|transport|run)\b/i;
  const joining = /^(?:and|plus|also)\b/i;

  function match(text, pattern) {
    const hit = pattern.exec(text);
    if (!hit) return null;
    const next = text[hit[0].length] || "";
    return /[a-z\d]$/iu.test(hit[0]) && /^[a-z\d]/iu.test(next) ? null : hit;
  }

  function lex(text, catalogue) {
    const aliases = [];
    const departments = new Map();
    for (const station of catalogue.stations) {
      const dept = String(station.department).toLowerCase();
      departments.set(dept, station.id);
      for (const alias of [station.name, ...(stationWords[station.id] || []), station.id]) {
        if (!alias || alias === "dispatch") continue; // "dispatch" alone is an imperative.
        aliases.push({name:alias.toLowerCase(), station:station.id, dept});
      }
    }
    aliases.sort((a,b) => b.name.length-a.name.length);
    const tokens = [];
    let tail = text;
    function take(raw, kind, value = raw) {
      if (kind) tokens.push({kind,value});
      tail = tail.slice(raw.length);
    }
    while (tail.length) {
      let m = /^[\s:.!?]+/u.exec(tail);
      if (m) { take(m[0]); continue; }
      m = /^[,;]/u.exec(tail);
      if (m) { take(m[0],"join"); continue; }
      m = match(tail, /^(\d+(?:\.\d+)?)\s*(?:kilogrammes?|kilograms?|kilos?|kgs?)/iu);
      if (m) { take(m[0], "weight", Number(m[1])); continue; }
      m = match(tail, /^(forklifts?|fl|endurance|carriers?|cv|scout|sc)(?:\s*[-#]?\s*(?:no\.?\s*)?(\d+|one|two))?/i);
      if (m) {
        const family = /^(forklift|fl)/i.test(m[1]) ? "forklift" : /^sc/i.test(m[1]) ? "scout" : "carrier";
        if (m[2] && /^\s*(?:kg|kilo)/i.test(tail.slice(m[0].length))) {
          take(m[1], "task", taskForKind[family]);
        } else if (m[2] !== undefined) {
          const index = numbers[m[2]] ?? Number(m[2]);
          take(m[0], "vehicle", index === 1 ? family : family + "-" + index);
        } else {
          take(m[0], "task", taskForKind[family]);
        }
        continue;
      }
      m = match(tail, /^(?:loaded[ -])?pallets?/iu);
      if (m) { take(m[0], "task", "loaded-pallet"); continue; }
      m = match(tail, /^(?:parts[ -]?(?:cases?|boxes?)|cases?)/iu);
      if (m) { take(m[0], "task", "parts-case"); continue; }
      m = match(tail, /^(lower|upper|low|high)(?:\s+shel(?:f|ves))?/iu);
      if (m) { take(m[0], "shelf", /^(lower|low)$/iu.test(m[1]) ? "low" : "raised"); continue; }
      const place = aliases.find(({name}) => tail.startsWith(name) &&
        !(/[a-z\d]$/u.test(name) && /^[a-z\d]/u.test(tail.slice(name.length))));
      if (place) {
        let used = place.name;
        const code = new RegExp("^\\s*(?:(?:zone|section)\\s*)?" + place.dept + "(?![a-z0-9])", "iu")
          .exec(tail.slice(used.length));
        if (code) used += code[0];
        if (place.station === "storage" && tokens.at(-1)?.kind === "shelf") {
          used += /^\s+shelf\b/iu.exec(tail.slice(used.length))?.[0] || "";
        }
        take(used, "destination", place.station);
        continue;
      }
      m = match(tail, /^(?:zone|section|department)\s*([a-f])/iu);
      if (!m) {
        const letter = /^([a-f])(?![a-z0-9])/iu.exec(tail);
        if (letter && (letter[1] !== "a" || tokens.at(-1)?.kind === "to")) m = letter;
      }
      if (m) {
        const code = m[1];
        if (!departments.has(code)) return null;
        take(m[0], "destination", departments.get(code));
        continue;
      }
      m = match(tail, /^(?:respectively)/iu);
      if (m) { take(m[0], "respectively"); continue; }
      m = match(tail, /^(?:truck\s+(?:number\s+)?)(\d+|one|two)/iu);
      if (m) {
        const prior = tokens.filter(t => t.kind === "vehicle").at(-1);
        if (!prior) return null;
        const family = prior.value.split("-")[0];
        const index = numbers[m[1]] ?? Number(m[1]);
        take(m[0], "vehicle", index === 1 ? family : family + "-" + index);
        continue;
      }
      m = match(tail, /^(\d+|two|three|four|five)/iu);
      if (m) { take(m[0], "count", numbers[m[1]] ?? Number(m[1])); continue; }
      m = match(tail, joining);
      if (m) { take(m[0], "join"); continue; }
      m = match(tail, direction);
      if (m) { take(m[0], "to"); continue; }
      m = match(tail, action);
      if (m) { take(m[0], "action"); continue; }
      m = match(tail, filler);
      if (m) { take(m[0], "filler"); continue; }
      return null;
    }
    return tokens;
  }

  function parse(input, catalogue) {
    const text = String(input ?? "").trim().toLowerCase().replace(/[’‘]/gu,"'");
    const fail = code => ({ok:false,code,message:wording[code]});
    if (!text || text.length > 350) return fail("intent");
    if (/[^\x00-\x7f]/u.test(text)) return fail("language");
    if (/\b(?:not|never|don't|dont|avoid|instead|unless|if|except|from|via|before|after|then|stop|cancel|reverse|without|or)\b/.test(text)) return fail("constraints");
    const tokens = lex(text,catalogue);
    if (!tokens) return fail("unknown");
    if (!tokens.some(t => t.kind === "action" || t.kind === "to") || !isDispatch(text)) return fail("intent");
    // Expand "FL1 and 2" as two named trucks. Without "respectively" the
    // existing assignment check below will ask the operator to pair them.
    for (let i = 2; i < tokens.length; i++) {
      if (tokens[i].kind === "count" && tokens[i-1].kind === "join" && tokens[i-2].kind === "vehicle") {
        const family = tokens[i-2].value.split("-")[0];
        const index = tokens[i].value;
        tokens[i] = {kind:"vehicle",value:index === 1 ? family : family + "-" + index};
      }
    }
    // Bind adjacent shelf qualifiers before breaking the sentence into destination legs.
    for (let i = 0; i < tokens.length; i++) {
      if (tokens[i].kind !== "shelf") continue;
      const station = [tokens[i-1],tokens[i+1]].find(t => t?.kind === "destination" && t.value === "storage");
      if (!station) return fail("shelf");
      station.value += "-" + tokens[i].value;
      tokens.splice(i--,1);
    }
    const groups = [];
    let pending = [];
    for (const token of tokens) {
      if (token.kind === "destination") {
        if (groups.length && !pending.some(t => ["join","action","task","vehicle"].includes(t.kind) ||
            ["another","the other","a second"].includes(t.value))) return fail("assignment");
        groups.push({to:token.value, parts:pending});
        pending = [];
      } else pending.push(token);
    }
    if (!groups.length) return fail("destination");
    if (pending.some(t => !["filler","respectively"].includes(t.kind) && !(t.kind === "count" && t.value === 1))) return fail("destination");
    if (pending.some(t => ["another","the other","a second"].includes(t.value))) return fail("destination");
    const quantity = tokens.filter(t => t.kind === "count" && t.value !== 1);
    if (quantity.length && (quantity.length !== 1 || quantity[0].value !== groups.length ||
        !groups[0].parts.includes(quantity[0]))) return fail("count");
    const distributesOne = parts => parts.some(t => t.value === "one" || t.value === "another" ||
      (t.kind === "count" && t.value === 1));
    if (quantity.length && !distributesOne(groups[0].parts) && groups.slice(1).some(g => distributesOne(g.parts))) {
      return fail("count");
    }
    const values = (parts,kind) => parts.filter(t => t.kind === kind).map(t => t.value);
    let named = values(groups[0].parts,"vehicle");
    if (named.length > 1 && (!tokens.some(t => t.kind === "respectively") || named.length !== groups.length ||
        groups.slice(1).some(g => values(g.parts,"vehicle").length))) return fail("assignment");
    if (named.length < 2) named = null;
    const legs = [];
    const reserved = new Set();
    for (const [i, group] of groups.entries()) {
      const vehicles = values(group.parts,"vehicle");
      if (!named && vehicles.length > 1) return fail("assignment");
      const vehicle = named ? named[i] : vehicles[0] ?? null;
      const spec = catalogue.vehicles.find(item => item.id === vehicle);
      if (vehicle && (!spec || reserved.has(vehicle))) return fail("vehicle");
      if (vehicle) reserved.add(vehicle);
      const tasks = new Set(values(group.parts,"task"));
      if (spec) tasks.add(taskForKind[spec.kind]);
      const masses = values(group.parts,"weight");
      if (masses.length) {
        const matching = catalogue.tasks.filter(t => Number.isFinite(t.mass_kg) && t.mass_kg === masses[0]);
        if (masses.length !== 1 || matching.length !== 1) return fail("weight");
        tasks.add(matching[0].id);
      }
      if (tasks.size > 1) return fail(masses.length ? "weight" : "assignment");
      const task = [...tasks][0] || legs.at(-1)?.task || "loaded-pallet";
      const destination = group.to;
      if (task === "parts-case" && destination === "storage") return fail("shelf");
      if (!catalogue.tasks.find(t => t.id === task)?.destinations.includes(destination)) return fail("route");
      legs.push({task,destination,vehicle});
    }
    return {ok:true,legs};
  }

  globalThis.LoadWiseDispatchLanguage = Object.freeze({parse});
})();
