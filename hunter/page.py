import json
import os
from datetime import datetime

from .store import prague

OUT = os.path.join(os.path.dirname(__file__), "..", "docs", "index.html")

KEEP = ["id", "source", "url", "title", "rent", "total", "fees_estimated", "area", "layout", "district",
        "private", "outdoor", "garden", "image", "score", "score_parts", "first_seen", "last_seen",
        "active", "available_from", "price_history", "floor", "also_on", "lat", "lon", "listed", "listed_known", "furnished"]


def _labels(state):
    """Where each neighbourhood sits, worked out from the adverts themselves.

    Only drawn when the page has no street map behind the pins.
    """
    spots = {}
    for it in state["listings"].values():
        if it["source"] == "ulovdomov" and it.get("lat") and it.get("lon") and it.get("district"):
            spots.setdefault(it["district"].split(",")[0].strip(), []).append((it["lat"], it["lon"]))
    return [
        {"name": name, "lat": sum(p[0] for p in pts) / len(pts), "lon": sum(p[1] for p in pts) / len(pts)}
        for name, pts in spots.items() if len(pts) >= 3
    ]


def build(state, out=OUT, tiles=True, photos=True, cfg=None, basemap=None, marks=None):
    """Write the page. tiles/photos off is for hosts that block pictures from other sites.

    basemap: packed OpenStreetMap streets to draw in place of the tiles (see README).
    """
    rows = [{k: it.get(k) for k in KEEP} for it in state["listings"].values() if not it.get("reject")]
    rows.sort(key=lambda r: (-r["active"], -r["score"]))
    updated = "never"
    if state.get("runs"):
        updated = prague(datetime.fromisoformat(state["runs"][-1]["at"])).strftime("%d.%m. %H:%M")
    loc = (cfg or {}).get("location", {})
    opts = {
        "tiles": tiles, "photos": photos, "updated": updated,
        "center": loc.get("center", [49.1951, 16.6078]),
        "rings": [km for km, _ in loc.get("distance_points", [])],
        "labels": [] if tiles or basemap else _labels(state),
        "base": None if tiles else basemap,
        # Places of your own to show as a red dot: [{"name": ..., "lat": ..., "lon": ...}]
        "marks": marks if marks is not None else (cfg or {}).get("page", {}).get("marks", []),
    }
    dump = lambda x: json.dumps(x, ensure_ascii=False).replace("</", "<\\/")  # noqa: E731
    html = TEMPLATE.replace("__DATA__", dump(rows)).replace("__OPTS__", dump(opts))
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        f.write(html)
    return out


TEMPLATE = r"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex">
<title>Brno flats</title>
<meta name="claude:search" content="A flat search page for renting in Brno: a map with a pin for every flat next to a ranked list. Each flat has a score from 0 to 100, its all-in monthly cost, when the advert was published and how many days it has been on offer. You filter by price, size, layout, agency, balcony and age, sort the list, shortlist flats and keep notes. Also called an apartment finder or rental map.">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Bricolage+Grotesque:opsz,wght@12..96,600;12..96,700&family=IBM+Plex+Sans:wght@400;500;600&display=swap" rel="stylesheet">
<link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/leaflet.min.css">
<style>
/* Layout: a search site. Filters and the ranked list in a column on the left, the map fills the rest. On a phone the map sits on top. */
:root{
  --bg:#EEF1EE;--surface:#FFFFFF;--ink:#15201C;--muted:#5A6A63;--line:#D3DBD5;
  --accent:#1F7A4D;--on-accent:#FFFFFF;--good:#1F7A4D;--good-soft:#DDEFE5;--warn:#8A5A00;--warn-soft:#F5E8C8;
  --display:"Bricolage Grotesque","Segoe UI",system-ui,sans-serif;
  --body:"IBM Plex Sans","Segoe UI",system-ui,sans-serif;
}
@media (prefers-color-scheme: dark){:root:not([data-theme="light"]){color-scheme:dark;
  --bg:#0F1513;--surface:#171F1C;--ink:#E5ECE8;--muted:#94A39B;--line:#2A3531;
  --accent:#5FCB93;--on-accent:#0B1A12;--good:#5FCB93;--good-soft:#173326;--warn:#E5B454;--warn-soft:#362B10}}
:root[data-theme="dark"]{color-scheme:dark;
  --bg:#0F1513;--surface:#171F1C;--ink:#E5ECE8;--muted:#94A39B;--line:#2A3531;
  --accent:#5FCB93;--on-accent:#0B1A12;--good:#5FCB93;--good-soft:#173326;--warn:#E5B454;--warn-soft:#362B10}
*{box-sizing:border-box}
html,body{height:100%}
body{margin:0;background:var(--bg);color:var(--ink);font:14px/1.45 var(--body)}
.app{display:grid;grid-template-columns:minmax(360px,460px) 1fr;height:100%}
.side{display:flex;flex-direction:column;min-height:0;min-width:0;border-right:1px solid var(--line);background:var(--bg)}
.head{padding:14px 16px 10px;display:flex;flex-direction:column;gap:10px;border-bottom:1px solid var(--line);background:var(--surface)}
h1{font:700 24px/1.1 var(--display);margin:0}
.sub{color:var(--muted);font-size:12px}
.tabs,.lay{display:flex;flex-wrap:wrap;gap:6px}
.tabs button,.lay button{font:inherit;font-size:13px;color:var(--ink);background:var(--surface);border:1px solid var(--line);border-radius:999px;padding:4px 11px;cursor:pointer}
.tabs button.on,.lay button.on{background:var(--ink);color:var(--surface);border-color:var(--ink)}
details.filters summary{cursor:pointer;font-weight:600;font-size:13px}
.fgrid{display:grid;grid-template-columns:1fr 1fr;gap:10px 14px;margin-top:10px}
.fgrid label,.fgrid .rng{display:flex;flex-direction:column;gap:3px;font-size:12px;color:var(--muted);min-width:0}
.fgrid label b,.fgrid .rng b{color:var(--ink);font-weight:600;font-variant-numeric:tabular-nums}
.fgrid label.chk{flex-direction:row;align-items:center;gap:7px;color:var(--ink);font-size:13px;cursor:pointer}
.fgrid .wide{grid-column:1/-1}
.dual{position:relative;height:22px;display:block}
.dual::before{content:"";position:absolute;left:0;right:0;top:9px;height:4px;border-radius:2px;background:var(--line)}
.dual .fill{position:absolute;top:9px;height:4px;border-radius:2px;background:var(--accent)}
.dual input{position:absolute;left:0;top:0;width:100%;height:22px;margin:0;background:none;pointer-events:none;-webkit-appearance:none;appearance:none}
.dual input::-webkit-slider-runnable-track{background:none;height:22px}
.dual input::-moz-range-track{background:none}
.dual input::-webkit-slider-thumb{-webkit-appearance:none;pointer-events:auto;width:18px;height:18px;border-radius:50%;background:var(--surface);border:2px solid var(--accent);margin-top:2px;cursor:grab}
.dual input::-moz-range-thumb{pointer-events:auto;width:14px;height:14px;border-radius:50%;background:var(--surface);border:2px solid var(--accent);cursor:grab}
.ends{display:flex;justify-content:space-between;font-size:11px;font-variant-numeric:tabular-nums}
input[type=checkbox]{accent-color:var(--accent);width:16px;height:16px;margin:0}
select{font:inherit;color:var(--ink);background:var(--surface);border:1px solid var(--line);border-radius:8px;padding:5px 8px;min-width:0}
:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
.count{padding:8px 16px;font-size:12px;color:var(--muted);display:flex;justify-content:space-between;gap:10px}
.count button{font:inherit;font-size:12px;color:var(--accent);background:none;border:0;padding:0;cursor:pointer;text-decoration:underline}
#list{flex:1;min-height:0;overflow-y:auto;padding:0 10px 24px;display:flex;flex-direction:column;gap:8px}
.card{background:var(--surface);border:1px solid var(--line);border-radius:10px;padding:10px;display:grid;grid-template-columns:auto minmax(0,1fr) auto;gap:10px;cursor:pointer}
.card.sel{border-color:var(--accent);box-shadow:0 0 0 1px var(--accent)}
.card.gone{opacity:.5}.card.no{opacity:.4}
.card img{width:84px;height:66px;object-fit:cover;border-radius:6px;background:var(--line);display:block}
.t a{color:var(--ink);font-weight:600;font-size:15px;text-decoration:none;overflow-wrap:anywhere}
.t a:hover{text-decoration:underline;text-decoration-color:var(--accent)}
.meta{color:var(--muted);font-size:12px;overflow-wrap:anywhere}
.meta .old{color:var(--warn);font-weight:600}
.chips{display:flex;flex-wrap:wrap;gap:5px;margin-top:6px}
.chip{font-size:11px;padding:0 7px;border-radius:999px;border:1px solid var(--line);color:var(--muted);text-decoration:none;line-height:18px}
.chip.new{background:var(--good-soft);color:var(--good);border-color:transparent;font-weight:600}
.chip.rk{background:var(--warn-soft);color:var(--warn);border-color:transparent}
.chip.nomap{border-style:dashed}
a.chip:hover{color:var(--ink);border-color:var(--muted)}
.right{text-align:right;white-space:nowrap;font-variant-numeric:tabular-nums}
.score{display:inline-block;font:700 22px/1 var(--display);padding:5px 9px;border-radius:9px;border:1px solid rgba(0,0,0,.22);cursor:help}
.price{font-weight:600;margin-top:4px}
.price small{display:block;font-weight:400;color:var(--muted);font-size:11px}
.why{grid-column:1/-1;font-size:12px;color:var(--muted);font-variant-numeric:tabular-nums;display:grid;grid-template-columns:auto 1fr;gap:3px 8px}
.why b{width:18px;height:18px;border-radius:50%;text-align:center;line-height:18px;font-weight:700}
.why b.p{background:var(--good-soft);color:var(--good)}.why b.m{background:var(--line);color:var(--ink)}
.why span span{white-space:nowrap}.why i{font-style:normal;opacity:.75}.why .sum{grid-column:2;font-size:11px}
.foot{grid-column:1/-1;display:flex;flex-wrap:wrap;gap:6px;align-items:flex-start}
.foot button{font:inherit;font-size:12px;border:1px solid var(--line);background:var(--surface);color:var(--ink);border-radius:7px;padding:2px 8px;cursor:pointer}
.foot button.on{background:var(--ink);color:var(--surface);border-color:var(--ink)}
.foot textarea{flex:1 1 100%;border:1px solid var(--line);border-radius:7px;padding:5px 7px;font:inherit;font-size:12px;background:var(--bg);color:var(--ink);resize:vertical;min-height:28px;height:28px}
.empty{color:var(--muted);text-align:center;padding:36px 16px}
#map{min-height:0;background:var(--surface);z-index:0}
.nomapmsg{display:flex;align-items:center;justify-content:center;color:var(--muted);padding:24px;text-align:center}
.pin{display:block;min-width:30px;height:22px;padding:0 5px;border-radius:11px;font:600 12px/20px var(--body);text-align:center;font-variant-numeric:tabular-nums;
  background:#fff;color:#15201C;border:1px solid rgba(0,0,0,.4);box-shadow:0 1px 3px rgba(0,0,0,.3)}
.pin.fav{outline:2px solid #E0A100;outline-offset:1px}
.mark{display:block;width:14px;height:14px;border-radius:50%;background:#E02424;border:2px solid #fff;box-shadow:0 0 0 1px rgba(0,0,0,.45),0 1px 4px rgba(0,0,0,.4)}
.pin.sel{transform:scale(1.35);outline:2px solid var(--ink);outline-offset:1px}
.pin.dim{opacity:.45}
.place,.street,.poi{font:500 11px/1 var(--body);color:var(--muted);white-space:nowrap;transform:translate(-50%,-50%);display:inline-block;
  text-shadow:0 0 3px var(--surface),0 0 3px var(--surface),0 0 3px var(--surface);pointer-events:none}
.poi{font-size:11px;font-weight:600;color:var(--ink)}
.place{text-transform:uppercase;letter-spacing:.06em;font-weight:600}.street{font-size:10px;color:var(--ink);opacity:.8}
.leaflet-container{font:inherit;background:var(--surface)}
.leaflet-popup-content-wrapper,.leaflet-popup-tip{background:var(--surface);color:var(--ink)}
.leaflet-popup-content{margin:10px 12px;font-size:13px;line-height:1.4}
.leaflet-popup-content a{color:var(--accent);font-weight:600}
.legend{background:var(--surface);border:1px solid var(--line);border-radius:8px;padding:6px 9px;font-size:11px;color:var(--muted);display:flex;gap:10px;align-items:center}
.legend .grad{display:inline-block;width:110px;height:10px;border-radius:5px;border:1px solid rgba(0,0,0,.3);background:linear-gradient(90deg,#FFFFFF,#CFE2F5,#8EC5DE,#54B286,#167A48)}
@media (max-width:820px){
  .app{grid-template-columns:1fr;grid-template-rows:40% minmax(0,1fr)}
  #map{grid-row:1}.side{grid-row:2;border-right:0;border-top:1px solid var(--line)}
  .card img{width:64px;height:52px}
}
</style></head><body>
<div class="app">
 <aside class="side">
  <div class="head">
   <div><h1>Brno flats</h1><div class="sub" id="sub"></div></div>
   <div class="tabs" id="tabs">
    <button data-f="all">On offer</button><button data-f="new">New (24 h)</button><button data-f="fav">Shortlist</button>
    <button data-f="contacted">Contacted</button><button data-f="gone">Gone</button>
   </div>
   <details class="filters" id="filters" open>
    <summary>Filters and sorting</summary>
    <div class="fgrid">
     <div class="rng">All in per month<b id="vTotal"></b>
      <span class="dual"><i class="fill" id="fTotal"></i><input type="range" id="minTotal" step="500" aria-label="Lowest monthly price"><input type="range" id="maxTotal" step="500" aria-label="Highest monthly price"></span>
      <span class="ends"><span id="loTotal"></span><span id="hiTotal"></span></span></div>
     <div class="rng">Size<b id="vArea"></b>
      <span class="dual"><i class="fill" id="fArea"></i><input type="range" id="minArea" step="1" aria-label="Smallest size"><input type="range" id="maxArea" step="1" aria-label="Biggest size"></span>
      <span class="ends"><span id="loArea"></span><span id="hiArea"></span></span></div>
     <label class="wide">Layout<span class="lay" id="lay"></span></label>
     <label>On offer for<select id="maxDays"><option value="0">any time</option><option value="3">3 days or less</option><option value="7">7 days or less</option><option value="14">14 days or less</option><option value="30">30 days or less</option></select></label>
     <label class="wide">Furniture<select id="furn"><option value="any">any</option><option value="no">unfurnished only</option><option value="nopart">unfurnished or partly furnished</option><option value="notfull">everything except fully furnished</option></select></label>
     <label>Sort by<select id="sort"><option value="score">Best score</option><option value="fresh">Newest advert</option><option value="price">Cheapest all in</option><option value="area">Biggest</option><option value="centre">Closest to centre</option></select></label>
     <label class="chk"><input type="checkbox" id="agencies"> Include agencies</label>
     <label class="chk"><input type="checkbox" id="outdoor"> Balcony or garden</label>
     <label class="chk wide"><input type="checkbox" id="inView"> Only flats inside the map view</label>
    </div>
   </details>
  </div>
  <div class="count"><span id="count"></span><button type="button" id="reset">Clear filters</button></div>
  <div id="list"></div>
 </aside>
 <div id="map"></div>
</div>
<script src="https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/leaflet.min.js"></script>
<script>
const DATA = __DATA__;
const OPT = __OPTS__;
const KEY = "brno-flats-v1";
let marks = {};
try { marks = JSON.parse(localStorage.getItem(KEY) || "{}") || {}; } catch (e) {}
const save = () => { try { localStorage.setItem(KEY, JSON.stringify(marks)); } catch (e) {} };
// The sliders run from the lowest to the highest value found among the flats on offer.
const _on = DATA.filter(r => r.active), _t = _on.map(r => r.total).filter(Boolean), _a = _on.map(r => r.area).filter(Boolean);
const FOUND = {pMin:_t.length ? Math.min(..._t) : 15000, pMax:_t.length ? Math.max(..._t) : 28000, aMin:_a.length ? Math.min(..._a) : 50, aMax:_a.length ? Math.max(..._a) : 110};
const LIM = {pLo:Math.floor(FOUND.pMin / 500) * 500, pHi:Math.ceil(FOUND.pMax / 500) * 500, aLo:Math.floor(FOUND.aMin), aHi:Math.ceil(FOUND.aMax)};
const DEFAULTS = {tab:"all", agencies:false, minTotal:LIM.pLo, maxTotal:LIM.pHi, minArea:LIM.aLo, maxArea:LIM.aHi, layouts:[], outdoor:false, maxDays:0, furn:"any", inView:false, sort:"score"};
// Pin and score colour: green for the best, through pale blue, to white for the lowest.
const STOPS = [[40,[255,255,255]],[50,[207,226,245]],[60,[142,197,222]],[70,[84,178,134]],[80,[22,122,72]]];
const tone = s => { s = Math.max(40, Math.min(80, s)); let i = 1; while (s > STOPS[i][0]) i++;
  const [s0, c0] = STOPS[i - 1], [s1, c1] = STOPS[i], f = (s - s0) / (s1 - s0), c = c0.map((v, k) => Math.round(v + (c1[k] - v) * f));
  return `background:rgb(${c});color:${(.299 * c[0] + .587 * c[1] + .114 * c[2]) > 150 ? "#15201C" : "#fff"}`; };
const pm = r => { const ps = r.score_parts || [], f = p => `<span>${esc(p[0])} <i>${p[1]}${p[2] ? "/" + p[2] : ""}</i></span>`;
  const plus = ps.filter(p => !p[2] || p[1] / p[2] >= .5), minus = ps.filter(p => p[2] && p[1] / p[2] < .5);
  const got = ps.reduce((a, p) => a + p[1], 0), max = ps.reduce((a, p) => a + (p[2] || 0), 0);
  return {html:(plus.length ? `<b class="p">+</b><span>${plus.map(f).join(" · ")}</span>` : "") + (minus.length ? `<b class="m">−</b><span>${minus.map(f).join(" · ")}</span>` : "") +
      (max ? `<span class="sum">${got} of ${max} points = score ${r.score}</span>` : ""),
    text:ps.map(p => p[0] + " " + p[1] + (p[2] ? "/" + p[2] : "")).join("\n")}; };
let st = {...DEFAULTS, layouts:[]};
let selected = null;
const NOW = Date.now();
const $ = id => document.getElementById(id);
const n = x => Math.round(x).toLocaleString("cs-CZ").replace(/\u00a0/g, " ");
const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
const isNew = r => NOW - Date.parse(r.first_seen) < 864e5;
const days = r => r.listed ? Math.max(0, Math.floor((NOW - Date.parse(r.listed)) / 864e5)) : null;
const day = iso => new Date(iso).toLocaleDateString("en-GB", {day:"numeric", month:"short", timeZone:"UTC"});
const km = r => { if (!r.lat || !r.lon) return null;
  const R = 6371, p = Math.PI / 180, a = Math.sin((r.lat - OPT.center[0]) * p / 2) ** 2 +
    Math.cos(r.lat * p) * Math.cos(OPT.center[0] * p) * Math.sin((r.lon - OPT.center[1]) * p / 2) ** 2;
  return 2 * R * Math.asin(Math.sqrt(a)); };
const SITES = {bezrealitky:"bezrealitky.cz", sreality:"sreality.cz", ulovdomov:"ulovdomov.cz", bazos:"bazos.cz"};
const STATUSES = [["fav","★ shortlist"],["contacted","contacted"],["visited","visited"],["no","not for me"]];
const LAYOUTS = [...new Set(DATA.map(r => r.layout))].filter(Boolean).sort();
const age = r => { const d = days(r); if (d === null) return "";
  const txt = (r.listed_known ? "published " : "first seen ") + day(r.listed) + " · " + (d === 0 ? "today" : d + (d === 1 ? " day" : " days") + (r.listed_known ? "" : " or more") + " on offer");
  return d > 30 ? `<span class="old">${txt}</span>` : txt; };

let map = null, layer = null, pins = {};
function initMap(){
  if (!window.L) { $("map").className = "nomapmsg"; $("map").textContent = "The map could not load. The list still works."; return; }
  map = L.map("map", {zoomSnap:.5}).setView(OPT.center, 13);
  if (OPT.tiles) {
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {maxZoom:19, attribution:'&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'}).addTo(map);
  } else if (OPT.base) {
    drawBase();
  } else {
    map.attributionControl.setPrefix(false);
    const line = getComputedStyle(document.documentElement).getPropertyValue("--line").trim() || "#ccc";
    OPT.rings.forEach(k => {
      L.circle(OPT.center, {radius:k * 1000, color:line, weight:1, fill:false, interactive:false}).addTo(map);
      L.marker([OPT.center[0] + k / 111.2, OPT.center[1]], {interactive:false, icon:L.divIcon({className:"", html:`<span class="place">${k} km</span>`, iconSize:[0,0]})}).addTo(map);
    });
    L.marker(OPT.center, {interactive:false, icon:L.divIcon({className:"", html:'<span class="place">✛ nám. Svobody</span>', iconSize:[0,0]})}).addTo(map);
    OPT.labels.forEach(l => L.marker([l.lat, l.lon], {interactive:false, icon:L.divIcon({className:"", html:`<span class="place">${esc(l.name)}</span>`, iconSize:[0,0]})}).addTo(map));
  }
  const legend = L.control({position:"bottomleft"});
  legend.onAdd = () => { const d = L.DomUtil.create("div", "legend");
    d.innerHTML = '<span>lowest score</span><span class="grad"></span><span>top score</span>'; return d; };
  legend.addTo(map);
  (OPT.marks || []).forEach(m => L.marker([m.lat, m.lon], {zIndexOffset:20000, title:m.name || "", icon:L.divIcon({className:"", html:'<span class="mark"></span>', iconSize:[14,14], iconAnchor:[7,7]})})
    .bindTooltip(esc(m.name || ""), {direction:"top", offset:[0,-8]}).addTo(map));
  layer = L.layerGroup().addTo(map);
  map.on("moveend", () => { if (st.inView) render(); });
}

// Streets, water, parks and rail from OpenStreetMap, packed into the page, for hosts that block map tiles.
function drawBase(){
  const B = OPT.base, th = document.documentElement.dataset.theme, dark = th ? th === "dark" : matchMedia("(prefers-color-scheme: dark)").matches;
  const C = dark ? {land:"#1A2320", minor:"#2F3B37", mid:"#44534D", major:"#7A6A3A", water:"#1F3F5C", park:"#1F3D2B", wood:"#1A3324", rail:"#55625C"}
                 : {land:"#EAE7DF", minor:"#FFFFFF", mid:"#FFFFFF", major:"#F6D98A", water:"#A8D0EC", park:"#D2EBC9", wood:"#C2E0B8", rail:"#9AA59F"};
  $("map").style.background = C.land;
  map.attributionControl.setPrefix(false);
  map.attributionControl.addAttribution("Map data © OpenStreetMap contributors");
  map.setMinZoom(11); map.setMaxZoom(18); map.setMaxBounds([[49.06,16.36],[49.35,16.84]]);
  const rd = L.canvas({padding:.4});
  const dec = a => { const o = []; let x = 0, y = 0; for (let i = 0; i < a.length; i += 2) { x += a[i]; y += a[i + 1]; o.push([x / 1e5, y / 1e5]); } return o; };
  const area = (k, c) => L.polygon(B[k].map(dec), {renderer:rd, interactive:false, stroke:false, fillColor:c, fillOpacity:1}).addTo(map);
  const line = (k, c, w, extra) => { const l = L.polyline(B[k].map(dec), {renderer:rd, interactive:false, color:c, weight:w, ...extra}); l._w = w; return l; };
  area("wood", C.wood); area("park", C.park); area("water", C.water);
  const river = line("river", C.water, 4).addTo(map);
  const edge = dark ? null : line("minor", "#D5D8D2", 2.2), minor = line("minor", C.minor, 1.2);
  const rail = line("rail", C.rail, 1.4, {dashArray:"7 5"}).addTo(map), tram = line("tram", C.rail, .8);
  const midEdge = dark ? null : line("mid", "#C9CEC8", 3.4).addTo(map), mid = line("mid", C.mid, 2.2).addTo(map);
  const major = line("major", C.major, 3.2).addTo(map);
  const names = L.layerGroup().addTo(map), pois = L.layerGroup().addTo(map);
  const ICON = {train:"🚆", bus:"🚌", hospital:"🏥", uni:"🎓", mall:"🛍️", stadium:"🏟️", castle:"🏰", zoo:"🦁", pool:"🏊", sport:"⚽", theatre:"🎭",
    cinema:"🎬", museum:"🏛️", hall:"🏢", library:"📚", market:"🧺", park:"🌳", water:"💧", sight:"⭐"};
  const label = (p, cls) => L.marker([p[0], p[1]], {interactive:false, keyboard:false, zIndexOffset:-2000, icon:L.divIcon({className:"", html:`<span class="${cls}">${esc(p[2])}</span>`, iconSize:[0,0]})});
  const places = L.layerGroup(B.places.map(p => label(p, "place"))).addTo(map);
  L.marker(OPT.center, {interactive:false, keyboard:false, zIndexOffset:-2000, icon:L.divIcon({className:"", html:'<span class="place">✛ nám. Svobody</span>', iconSize:[0,0]})}).addTo(map);
  const fresh = () => { const z = map.getZoom(), f = z >= 16.5 ? 3.2 : z >= 15.5 ? 2.3 : z >= 14.5 ? 1.6 : z >= 13.5 ? 1.2 : 1;
    [river, edge, minor, rail, tram, midEdge, mid, major].forEach(l => l && l.setStyle({weight:l._w * f}));
    [edge, minor, tram].forEach(l => { if (l) { if (z >= 12.5) { if (!map.hasLayer(l)) { l.addTo(map); } } else map.removeLayer(l); } });
    if (map.hasLayer(minor)) { [midEdge, mid, major].forEach(l => l && l.bringToFront()); }
    if (z >= 15.5) map.removeLayer(places); else if (!map.hasLayer(places)) places.addTo(map);
    // Labels never sit on top of each other: places go first, street names fill the gaps.
    names.clearLayers(); pois.clearLayers();
    const b = map.getBounds(), taken = [];
    const fits = (p, text) => { const c = map.latLngToContainerPoint([p[0], p[1]]), w = text.length * 6.6 + 14;
      const box = [c.x - w / 2, c.y - 9, c.x + w / 2, c.y + 9];
      if (taken.some(t => box[0] < t[2] && box[2] > t[0] && box[1] < t[3] && box[3] > t[1])) return false;
      taken.push(box); return true; };
    const min = z >= 15.5 ? 0 : z >= 14.5 ? 1 : z >= 13.5 ? 2 : 3;
    const put = top => { if (z >= 12.5) (B.poi || []).filter(p => (p[4] === 3) === top && p[4] >= min && b.contains([p[0], p[1]])).sort((a, c) => c[4] - a[4]).forEach(p => {
      const text = (ICON[p[3]] || "•") + " " + p[2]; if (fits(p, text)) label([p[0], p[1], text], "poi").addTo(pois); }); };
    put(true);   // main stations, hospitals, castles win over neighbourhood names
    if (z < 15.5) B.places.forEach(p => b.contains([p[0], p[1]]) && fits(p, p[2] + "    "));
    put(false);
    if (z >= 14) { const min = z >= 15.5 ? 0 : z >= 14.5 ? 1 : 2;
      B.names.filter(p => p[3] >= min && b.contains([p[0], p[1]])).sort((a, c) => c[3] - a[3]).forEach(p => { if (fits(p, p[2])) label(p, "street").addTo(names); }); } };
  map.on("zoomend moveend", fresh); fresh();
}

function rowsNow(){
  const b = st.inView && map ? map.getBounds() : null;
  const rows = DATA.filter(r => {
    const m = marks[r.id] || {};
    if (st.tab === "gone") return !r.active;
    if (!r.active) return false;
    if (st.tab === "new" && !isNew(r)) return false;
    if (st.tab === "fav") return m.s === "fav";
    if (st.tab === "contacted") return m.s === "contacted" || m.s === "visited";
    if (!st.agencies && r.private === false) return false;
    if (r.total < st.minTotal || r.total > st.maxTotal) return false;
    const anyArea = st.minArea <= LIM.aLo && st.maxArea >= LIM.aHi;
    if (!anyArea && (!r.area || r.area < st.minArea || r.area > st.maxArea)) return false;
    if (st.layouts.length && !st.layouts.includes(r.layout)) return false;
    if (st.outdoor && !r.outdoor && !r.garden) return false;
    if (st.maxDays && (days(r) === null || days(r) > st.maxDays)) return false;
    if (st.furn === "no" && r.furnished !== "no") return false;
    if (st.furn === "nopart" && r.furnished !== "no" && r.furnished !== "part") return false;
    if (st.furn === "notfull" && r.furnished === "yes") return false;
    if (b && !(r.lat && r.lon && b.contains([r.lat, r.lon]))) return false;
    return true;
  });
  const by = {score:(a,b)=>b.score-a.score, fresh:(a,b)=>(days(a)??1e6)-(days(b)??1e6) || b.score-a.score,
              price:(a,b)=>a.total-b.total, area:(a,b)=>(b.area||0)-(a.area||0), centre:(a,b)=>(km(a)??1e6)-(km(b)??1e6)}[st.sort];
  return rows.sort((a,b) => ((marks[a.id]||{}).s==="no") - ((marks[b.id]||{}).s==="no") || by(a,b));
}

function drawPins(rows){
  if (!map) return;
  layer.clearLayers(); pins = {};
  rows.forEach(r => {
    if (!r.lat || !r.lon) return;
    const m = marks[r.id] || {};
    const cls = ["pin", m.s === "fav" ? "fav" : "", m.s === "no" ? "dim" : "", r.id === selected ? "sel" : ""].join(" ");
    const pin = L.marker([r.lat, r.lon], {zIndexOffset:(r.id === selected ? 5000 : 0) + r.score * 10, title:`${r.layout}, ${Math.round(r.area||0)} m², ${n(r.total)} Kč`,
      icon:L.divIcon({className:"", html:`<span class="${cls}" style="${tone(r.score)}">${r.score}</span>`, iconSize:[30,22], iconAnchor:[15,11]})});
    pin.bindPopup(`<b>${esc(r.layout)} · ${r.area ? Math.round(r.area) : "?"} m²</b><br>${esc(r.district)}<br>${n(r.total)} Kč all in · score ${r.score}<br><a href="${esc(r.url)}" target="_blank" rel="noopener">Open on ${SITES[r.source] || esc(r.source)}</a>`, {offset:[0,-6]});
    pin.on("click", () => select(r.id, true));
    pin.addTo(layer); pins[r.id] = pin;
  });
}

function select(id, fromMap){
  selected = id;
  document.querySelectorAll(".card.sel").forEach(c => c.classList.remove("sel"));
  document.querySelectorAll(".pin.sel").forEach(c => c.classList.remove("sel"));
  const card = document.querySelector(`.card[data-id="${CSS.escape(id)}"]`);
  if (card) { card.classList.add("sel"); if (fromMap) card.scrollIntoView({block:"nearest", behavior:"smooth"}); }
  const pin = pins[id];
  if (pin) { pin.getElement()?.querySelector(".pin")?.classList.add("sel"); pin.setZIndexOffset(9000);
    if (!fromMap) { if (!map.getBounds().pad(-0.1).contains(pin.getLatLng())) map.panTo(pin.getLatLng()); pin.openPopup(); } }
}

function render(){
  const rows = rowsNow();
  const onMap = rows.filter(r => r.lat && r.lon).length;
  $("count").textContent = `${rows.length} flats` + (rows.length - onMap ? ` · ${rows.length - onMap} without a map position` : "");
  $("list").innerHTML = rows.length ? rows.map(r => {
    const m = marks[r.id] || {};
    const why = pm(r);
    return `<div class="card ${r.active?"":"gone"} ${m.s==="no"?"no":""} ${r.id===selected?"sel":""}" data-id="${esc(r.id)}">
      ${OPT.photos && r.image ? `<img loading="lazy" src="${esc(r.image)}" alt="">` : `<span></span>`}
      <div>
        <div class="t"><a href="${esc(r.url)}" target="_blank" rel="noopener">${esc(r.layout)} · ${r.area?Math.round(r.area):"?"} m² · ${esc(r.district)}</a></div>
        <div class="meta">${SITES[r.source] || esc(r.source)} · ${age(r)}${r.available_from?" · free from "+esc(r.available_from):""}</div>
        <div class="chips">
          ${isNew(r)?'<span class="chip new">new</span>':""}
          ${r.garden?'<span class="chip">garden</span>':r.outdoor?'<span class="chip">balcony</span>':""}
          ${r.furnished==="no"?'<span class="chip new">unfurnished</span>':r.furnished==="part"?'<span class="chip">partly furnished</span>':r.furnished==="yes"?'<span class="chip rk">furnished</span>':'<span class="chip nomap">furniture not stated</span>'}
          ${r.private===false?'<span class="chip rk">agency</span>':'<span class="chip">no agency</span>'}
          ${(r.price_history||[]).length > 1 ? '<span class="chip">price changed</span>' : ""}
          ${r.lat && r.lon ? "" : '<span class="chip nomap">not on the map</span>'}
          ${(r.also_on||[]).map(a => `<a class="chip" href="${esc(a.url)}" target="_blank" rel="noopener">also on ${SITES[a.source] || esc(a.source)}</a>`).join("")}
        </div>
      </div>
      <div class="right">
        <div class="score" style="${tone(r.score)}" title="${esc(why.text)}">${r.score}</div>
        <div class="price">${n(r.total)} Kč<small>rent ${n(r.rent)}${r.fees_estimated?" · fees est.":""}</small></div>
      </div>
      <div class="why">${why.html}</div>
      <div class="foot">${STATUSES.map(([k,l]) => `<button type="button" data-s="${k}" class="${m.s===k?"on":""}">${l}</button>`).join("")}
        <textarea placeholder="notes" aria-label="Notes">${esc(m.note)}</textarea></div>
    </div>`; }).join("") : '<div class="empty">No flat matches. Loosen a filter or press Clear filters.</div>';
  drawPins(rows);
  document.querySelectorAll("#tabs button").forEach(b => b.classList.toggle("on", b.dataset.f === st.tab));
  document.querySelectorAll("#lay button").forEach(b => b.classList.toggle("on", st.layouts.includes(b.dataset.l)));
  const dual = (lo, hi, a, b, k) => { const span = Math.max(1, hi - lo);
    [["min" + k, a], ["max" + k, b]].forEach(([id, v]) => { const el = $(id); el.min = lo; el.max = hi; el.value = v; });
    $("min" + k).style.zIndex = a > (lo + hi) / 2 ? 3 : 1;
    $("f" + k).style.left = (a - lo) / span * 100 + "%"; $("f" + k).style.width = (b - a) / span * 100 + "%"; };
  dual(LIM.pLo, LIM.pHi, st.minTotal, st.maxTotal, "Total"); dual(LIM.aLo, LIM.aHi, st.minArea, st.maxArea, "Area");
  $("vTotal").textContent = `${n(st.minTotal)} to ${n(st.maxTotal)} Kč`; $("vArea").textContent = `${st.minArea} to ${st.maxArea} m²`;
  $("loTotal").textContent = `lowest found ${n(FOUND.pMin)}`; $("hiTotal").textContent = `highest ${n(FOUND.pMax)}`;
  $("loArea").textContent = `smallest found ${Math.round(FOUND.aMin)} m²`; $("hiArea").textContent = `biggest ${Math.round(FOUND.aMax)} m²`;
  $("maxDays").value = st.maxDays; $("sort").value = st.sort; $("furn").value = st.furn;
  $("agencies").checked = st.agencies; $("outdoor").checked = st.outdoor; $("inView").checked = st.inView;
}

function start(saved){
  if (saved && typeof saved === "object") st = {...st, ...saved, layouts:Array.isArray(saved.layouts) ? saved.layouts : []};
  const fit = (v, lo, hi, d) => Number.isFinite(+v) ? Math.max(lo, Math.min(hi, +v)) : d;
  st.minTotal = fit(st.minTotal, LIM.pLo, LIM.pHi, LIM.pLo); st.maxTotal = fit(st.maxTotal, st.minTotal, LIM.pHi, LIM.pHi);
  st.minArea = fit(st.minArea, LIM.aLo, LIM.aHi, LIM.aLo); st.maxArea = fit(st.maxArea, st.minArea, LIM.aHi, LIM.aHi);
  const active = DATA.filter(r => r.active).length;
  $("sub").textContent = `${active} flats on offer · updated ${OPT.updated} Prague time · price is rent, fees and energy together`;
  $("lay").innerHTML = LAYOUTS.map(l => `<button type="button" data-l="${esc(l)}">${esc(l)}</button>`).join("");
  if (matchMedia("(max-width:820px)").matches) $("filters").open = false;
  initMap();
  render();
  if (map) { const pts = DATA.filter(r => r.active && r.lat && r.lon).map(r => [r.lat, r.lon]); if (pts.length) map.fitBounds(pts, {padding:[24,24]}); }
}

$("tabs").onclick = e => { const b = e.target.closest("button"); if (b) { st.tab = b.dataset.f; render(); } };
$("lay").onclick = e => { const b = e.target.closest("button"); if (!b) return; e.preventDefault();
  st.layouts = st.layouts.includes(b.dataset.l) ? st.layouts.filter(x => x !== b.dataset.l) : [...st.layouts, b.dataset.l]; render(); };
$("minTotal").oninput = e => { st.minTotal = Math.min(+e.target.value, st.maxTotal); render(); };
$("maxTotal").oninput = e => { st.maxTotal = Math.max(+e.target.value, st.minTotal); render(); };
$("minArea").oninput = e => { st.minArea = Math.min(+e.target.value, st.maxArea); render(); };
$("maxArea").oninput = e => { st.maxArea = Math.max(+e.target.value, st.minArea); render(); };
$("maxDays").onchange = e => { st.maxDays = +e.target.value; render(); };
$("furn").onchange = e => { st.furn = e.target.value; render(); };
$("sort").onchange = e => { st.sort = e.target.value; render(); };
$("agencies").onchange = e => { st.agencies = e.target.checked; render(); };
$("outdoor").onchange = e => { st.outdoor = e.target.checked; render(); };
$("inView").onchange = e => { st.inView = e.target.checked; render(); };
$("reset").onclick = () => { st = {...DEFAULTS, layouts:[], tab:st.tab}; render(); };
$("list").addEventListener("click", e => {
  const card = e.target.closest(".card"); if (!card) return;
  const id = card.dataset.id, b = e.target.closest(".foot button");
  if (b) { const m = marks[id] = marks[id] || {}; m.s = m.s === b.dataset.s ? null : b.dataset.s; save(); render(); return; }
  if (e.target.closest("a,textarea")) return;
  select(id, false);
});
$("list").addEventListener("change", e => {
  if (e.target.tagName !== "TEXTAREA") return;
  const id = e.target.closest(".card").dataset.id;
  (marks[id] = marks[id] || {}).note = e.target.value; save();
});
addEventListener("claude:export", e => e.detail.setRows("#list", rowsNow().map((r, i) => ({
  "Rank": String(i + 1), "Score": String(r.score), "Flat": `${r.layout}, ${r.area ? Math.round(r.area) : "?"} m²`, "Where": r.district || "Brno",
  "All in per month": n(r.total) + " Kč" + (r.fees_estimated ? " (fees estimated)" : ""), "Rent": n(r.rent) + " Kč",
  "Published": r.listed ? (r.listed_known ? "" : "first seen ") + r.listed : "", "Days on offer": days(r) === null ? "" : String(days(r)) + (r.listed_known ? "" : "+"),
  "Furniture": {no:"unfurnished", part:"partly furnished", yes:"furnished"}[r.furnished] || "not stated", "Agency": r.private === false ? "yes" : "no", "Outdoor": r.garden ? "garden" : r.outdoor ? "balcony" : "",
  "Status": (marks[r.id] || {}).s || "", "Notes": (marks[r.id] || {}).note || "", "Site": SITES[r.source] || r.source, "Link": r.url,
  "Points": (r.score_parts || []).map(p => p[0] + " " + p[1] + (p[2] ? "/" + p[2] : "")).join(", ")
}))));
const hot = window.claude?.hot;
hot?.snapshot?.(() => st);
if (hot?.ready) hot.ready(start); else start(hot?.data ?? {});
</script></body></html>
"""
