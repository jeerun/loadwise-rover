"""Small public station summaries for historic links in the two released factory pages."""
from html import escape
import json


ALIASES = {
    "index.html": "A", "Scout-Factory.html": "C", "Industrial-Scout.html": "C",
    "Packing-Fleet.html": "D", "Mixed-Floor.html": "directory", "Mixed-Floor-3D.html": "E",
    "Mobile-Battery.html": "battery", "Forklift-Replay.html": "forklift",
}
MARKS = {
    "A": ("Parts storage","A · Receiving","The carrier transferred its case to a fixed shelf and withdrew. The independent shelf then supported the load.",
          "results/endurance-v2/shelf/raised/trial.json","square"),
    "B": ("Production conveyor","B · Infeed","The native interlock admitted a clear outfeed. Gazebo recorded the loose case moving onto the line and the carrier withdrawing.",
          "results/endurance-v2/shelf/conveyor/trial.json","square"),
    "C": ("Two-wheel service Scout","C · Service","The two-wheel Scout picked up a 1 kg case, carried it to a second fixed stand and opened its jaws after depositing it. QNX governed wheel torque.",
          "results/shoulder-transfer/native/nominal/motion/receipt.json","scout"),
    "D": ("Packing handoff","D · Packing","One carrier crossed the registered doorway with a 30 kg case while three other carriers remained parked.",
          "results/endurance-v2/portal-fleet/trial.json","court"),
    "E": ("Outbound dispatch","E · Outbound","A loaded four-wheel carrier reached the shipping checkpoint in the outbound study. QNX governed its travel and Gazebo measured the arrival.",
          "results/endurance-v2/outbound-dispatch/shipping/trial.json","square"),
    "forklift": ("Pallet forklift","D · Packing equipment","Both fork tines supported an independent loaded pallet. A four-wheel carrier and two-wheel Scout occupied the same recorded physical scene.",
               "results/endurance-v2/mixed-floor/trial.json","court"),
    "arm": ("Two-station handling arm","E · Tooling bench","The arm transferred a loose part between the two bench fixtures and returned it. Native permissions checked the transfer and release conditions.",
            "results/endurance-v2/outbound-arm/native/trial.json","square"),
    "lift": ("Vehicle lift table","E · Service equipment","The station raised a whole vehicle on its floor-mounted platform. The local actuators applied finite force under the recorded station permissions.",
             "results/endurance-v2/floor-lift/nominal/trial.json","square"),
    "battery": ("Battery exchange","E · Energy dock","The mobile carrier arrived with one 6 kg pack and departed with the independently supported replacement after the station approved release.",
                "results/endurance-v2/mobile-battery/native/trial.json","square"),
}


def card_files(root, scout_photo="scout", *, section_replay=False):
    cards={}
    for key,(title,department,description,src,lens) in MARKS.items():
        raw=(root/src).read_bytes()
        record=json.loads(raw)
        # Only reviewed identity and scope are public. The original journal stays in its release kit.
        cards[key]=dict(title=title,department=department,description=description,run=record["run_id"],
                        lens=lens if lens!="scout" else scout_photo)
    data=json.dumps(cards,separators=(",",":"),ensure_ascii=True)
    template='''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Factory workcells · LoadWise</title><style>
*{box-sizing:border-box}body{margin:0;color:#192923;background:#f5f3eb;font:16px/1.55 system-ui,sans-serif}header,main{width:min(1040px,100%);margin:auto;padding:18px clamp(18px,4vw,44px)}header{display:flex;justify-content:space-between;border-bottom:1px solid #c4c8bb}a{color:inherit;text-underline-offset:3px}h1{font:500 clamp(36px,5vw,65px)/1.05 Georgia,serif;letter-spacing:-.05em;margin:.14em 0}p{max-width:64ch}small{color:#54635a}nav{display:flex;flex-wrap:wrap;gap:8px 20px;margin:11px 0 25px}nav a{font-size:.9rem}a:focus-visible{outline:3px solid #ba8233;outline-offset:4px}figure{margin:20px 0 10px}img{display:block;width:100%;max-height:43vh;object-fit:contain;background:#28322f}figcaption{color:#59665c;font-size:12px;margin-top:5px}code{overflow-wrap:anywhere}
</style></head><body><header><a href="Factory-Photographs.html">LoadWise Rover</a><a href="Factory-Square.html#drive">Drive the carrier ↗</a></header>
<main><p id="department">Recorded factory studies</p><h1 id="title">Workcell directory</h1><p id="description">Choose a station to inspect its recorded experiment.</p><nav aria-label="Factory workcells">@@NAV@@</nav>
<p id="receipt"></p><figure><img id="photo" src="../results/endurance-review/factory-square/isaac/square.jpg" alt="Registered factory layout"><figcaption>Factory-layout photograph. Experiments retain the original coordinates and timing of their own workcell.</figcaption></figure>
<a href="Factory-Square.html">Return to the factory map</a></main>
<script>const cards=@@DATA@@,aliases={shelftransfer:"A",conveyor:"B",packing:"D","native-transfer":"C",scout:"C",forklift:"forklift",arm:"arm",lift:"lift",battery:"battery"};
function show(){const hash=location.hash.slice(1),key=aliases[hash]||Object.hasOwn(cards,hash)&&hash||"@@DEFAULT@@",s=cards[key];
if(!s){document.getElementById("title").textContent="Workcell directory";document.getElementById("department").textContent="Recorded factory studies";document.getElementById("description").textContent="Choose a station to inspect its recorded experiment.";document.getElementById("receipt").textContent="";document.getElementById("photo").src="../results/endurance-review/factory-square/isaac/square.jpg";return}
for(const id of ["department","title","description"])document.getElementById(id).textContent=s[id];document.getElementById("receipt").textContent="Recorded run · "+s.run;document.getElementById("photo").src="../results/endurance-review/factory-square/isaac/"+s.lens+".jpg";document.getElementById("photo").alt=s.lens==="square"?"Oblique factory layout":s.lens==="scout"?"Two-wheel Scout in its registered workcell":"Packing court";}
show();addEventListener("hashchange",show);</script></body></html>'''
    if section_replay:
        template = template.replace('<p id="receipt">', '''<p id="receivingReplay" hidden><a href="Mixed-Floor-3D.html#endurance">Inspect recorded shelf handoffs</a>. Choose <b>Receiving A · shelf</b> under Destination, select Level 1 or Level 2, then open the handoff. Scrub the recording to see the receiver take the load.</p>
<p id="liftReplay" hidden><a href="Mixed-Floor-3D.html#lift">Replay the whole-vehicle lift</a>. Switch between the 950 mm shelf and the 1,200 mm request to inspect the QNX decision and measured deck height.</p>
<p id="receipt">''')
        template = template.replace('if(!s){', '''document.getElementById("receivingReplay").hidden=key!=="A";
document.getElementById("liftReplay").hidden=key!=="E"&&key!=="lift";
if(!s){''')
    nav="".join(f'<a href="#{k}">{escape(v["title"])}</a>' for k,v in cards.items())+'<a href="Shipping-F.html">Shipping door ↗</a>'
    return {name:template.replace("@@NAV@@",nav).replace("@@DATA@@",data).replace("@@DEFAULT@@",selected).encode()
            for name,selected in ALIASES.items()}
