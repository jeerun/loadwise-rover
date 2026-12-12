/* Held-out utterances exercise the local intent classifier and exact slot grounding. */
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import "./static/fleet_dispatch_language.js";
const {stations} = JSON.parse(readFileSync(new URL("../sim/factory_square.json",import.meta.url)));
const catalogue = {
  stations,
  vehicles:["forklift","forklift-2","carrier","carrier-2","scout"].map(id => ({id,kind:id.split("-")[0]})),
  tasks:[
    {id:"loaded-pallet",mass_kg:33,destinations:["shipping","dispatch","storage","packing"]},
    {id:"parts-case",mass_kg:30,destinations:["storage-low","storage-raised","conveyor"]},
    {id:"scout-visit",mass_kg:null,destinations:["packing","service","dispatch"]},
  ],
};
const pallet = (destination,vehicle=null) => ({task:"loaded-pallet",destination,vehicle});
const caseTo = (destination,vehicle=null) => ({task:"parts-case",destination,vehicle});
const visit = destination => ({task:"scout-visit",destination,vehicle:null});
const pair = [pallet("shipping"),pallet("packing")];
const namedPair = [pallet("shipping","forklift"),pallet("packing","forklift-2")];
const accepted = [
  ["Forklift #1 to Shipping F; forklift #2 to Packing D",namedPair],
  ["Please route one pallet to the packing zone D and the other to outbound E",[pallet("packing"),pallet("dispatch")]],
  ["Deliver a 30 kilogram parts case to the upper storage shelf",[caseTo("storage-raised")]],
  ["Assign carrier 02 to the conveyor and scout 01 to the service bay",[caseTo("conveyor","carrier-2"),{task:"scout-visit",destination:"service",vehicle:"scout"}]],
  ["Transport a pallet to Storage A and bring a parts case to the conveyor",[pallet("storage"),caseTo("conveyor")]],
  ["Send one pallet to Shipping F plus one to Outbound E and one to Packing D",[pallet("shipping"),pallet("dispatch"),pallet("packing")]],
  ["Could you send forklift no. 2 to Packing D and forklift no. 1 to Shipping F?",[pallet("packing","forklift-2"),pallet("shipping","forklift")]],

  ["Send a 33 kg pallet to Shipping F and another to Packing D",pair],
  ["Send two 33 kg pallets to Shipping F and Packing D",pair],
  ["Please deliver one pallet each to Shipping F and Packing D",pair],
  ["FL1 to F and FL2 to D",namedPair],
  ["Dispatch FL1 and FL2 to Shipping F and Packing D respectively",namedPair],
  ["Send forklifts one and two to Shipping F and Packing D respectively",namedPair],
  ["Dispatch forklift one to F and forklift two to D",namedPair],
  ["Send two pallet loads to Shipping F, Packing D",pair],
  ["Please dispatch one pallet to Outbound E",[pallet("dispatch")]],
  ["Bring a parts case to the production conveyor",[caseTo("conveyor")]],
  ["Send CV2 to the lower storage shelf",[caseTo("storage-low","carrier-2")]],
  ["Send a scout to the service bay",[visit("service")]],
  ["Send FL1 to shipping and a 30 kg case to the conveyor",[pallet("shipping","forklift"),caseTo("conveyor")]],
];
const rejected = [
  "Where did the forklifts go?", "Don't send FL1 to shipping",
  "Cancel the order for Shipping F", "Show the vehicles at Packing D", "Shipping F and Packing D",
  "Send two pallets to Shipping F", "Send three pallets to shipping and packing",
  "Send a pallet to Shipping F and another to floor Z", "Send FL1 to shipping and FL1 to packing",
  "Send FL1 and FL2 to shipping and packing", "Send a 34 kg pallet to shipping",
  "Send a 30 kg pallet to shipping", "Send a case to Storage A", "Send FL8 to Shipping F",
  "Send a pallet from Shipping F to Packing D", "Send a pallet to shipping then packing",
  "Send two pallets to shipping and one to packing",
  "Send FL1 to shipping if the gate is open", "Send a pallet to Shipping D",
  "Send FL1 to shipping and another", "Send a pallet to Shipping F at 14:00",
  "Send a pallet to Shipping F and another to", "Send a pallet to Shipping F; delete other orders",
  "Send FL1 and 2 to F and D", "Send FL1 to shipping another",
  "Send Shipping F to Packing D", "Send to F to D",
];
const otherLanguage = [String.fromCodePoint(0xe2a,0xe48,0xe07), "livrer", "enviar"];
for (const request of otherLanguage) {
  rejected.push(request + " FL1 to shipping and FL2 to packing");
}
rejected.push("send a pallet to shipping and " + otherLanguage[0] + " FL2 to packing");
rejected.push("Send two pallets to shipping and Mars", "Send a pallet via storage to shipping");
const errors=[];
for (const [text,expected] of accepted) {
  const result = globalThis.LoadWiseDispatchLanguage.parse(text,catalogue);
  try { assert.deepEqual(result, {ok:true,legs:expected}); }
  catch { errors.push({text,expected,result}); }
}
for (const text of rejected) {
  const result = globalThis.LoadWiseDispatchLanguage.parse(text,catalogue);
  if (result.ok || !result.message) errors.push({text,expected:"clarification",result});
}
assert.equal(errors.length,0,JSON.stringify(errors,null,2));
console.log(`Dispatch language: ${accepted.length} grounded requests and ${rejected.length} clarification cases passed.`);
