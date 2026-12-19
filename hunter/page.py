import json
import os

OUT = os.path.join(os.path.dirname(__file__), "..", "docs", "index.html")

KEEP = ["id", "source", "url", "title", "rent", "total", "fees_estimated", "area", "layout", "district",
        "private", "outdoor", "garden", "image", "score", "score_parts", "first_seen", "last_seen",
        "active", "available_from", "price_history", "floor", "also_on"]


def build(state, out=OUT):
    rows = [{k: it.get(k) for k in KEEP} for it in state["listings"].values() if not it.get("reject")]
    rows.sort(key=lambda r: (-r["active"], -r["score"]))
    html = TEMPLATE.replace("__DATA__", json.dumps(rows, ensure_ascii=False).replace("</", "<\\/"))
    updated = state["runs"][-1]["at"][:16].replace("T", " ") if state.get("runs") else "never"
    html = html.replace("__UPDATED__", updated)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        f.write(html)
    return out


TEMPLATE = r"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex">
<title>Brno flats</title>
<style>
:root{--bg:#FBF6EC;--card:#FFFDF8;--line:#EADFC8;--ink:#2B2418;--muted:#7A6A52;--amber:#C9820A;--amber-soft:#F6E3B8;--green:#3F7D4E;--red:#A8442E}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.45 system-ui,-apple-system,Segoe UI,Roboto,sans-serif}
header{padding:20px 24px 8px;max-width:1100px;margin:auto}h1{margin:0;font-size:24px}
.sub{color:var(--muted);font-size:13px}
.bar{display:flex;flex-wrap:wrap;gap:8px;padding:10px 24px;max-width:1100px;margin:auto;align-items:center}
.bar button,.bar select{border:1px solid var(--line);background:var(--card);color:var(--ink);padding:6px 12px;border-radius:999px;font:inherit;cursor:pointer}
.bar button.on{background:var(--amber);border-color:var(--amber);color:#fff}
main{max-width:1100px;margin:auto;padding:8px 24px 40px;display:grid;gap:12px}
.card{display:grid;grid-template-columns:150px 1fr auto;gap:14px;background:var(--card);border:1px solid var(--line);border-radius:14px;padding:12px;align-items:start}
.card.gone{opacity:.45}.card.no{opacity:.35}
.card img{width:150px;height:110px;object-fit:cover;border-radius:10px;background:var(--amber-soft)}
.t{font-weight:600}.t a{color:inherit;text-decoration:none}.t a:hover{text-decoration:underline}
.meta{color:var(--muted);font-size:13px;margin-top:2px}
.chips{display:flex;flex-wrap:wrap;gap:6px;margin-top:8px}
.chip{color:inherit;text-decoration:none;font-size:12px;padding:2px 8px;border-radius:999px;background:var(--amber-soft)}
.chip.new{background:var(--green);color:#fff}.chip.rk{background:#EBD9D2;color:var(--red)}
.score{font-size:26px;font-weight:700;color:var(--amber);text-align:right;cursor:help}
.price{text-align:right;font-weight:600;margin-top:2px}.price small{display:block;font-weight:400;color:var(--muted)}
.status{margin-top:8px;display:flex;gap:4px;justify-content:flex-end}
.status button{border:1px solid var(--line);background:#fff;border-radius:8px;padding:3px 7px;cursor:pointer;font-size:12px}
.status button.on{background:var(--ink);color:#fff;border-color:var(--ink)}
textarea{width:100%;margin-top:8px;border:1px solid var(--line);border-radius:8px;padding:6px;font:inherit;font-size:13px;background:#fff;resize:vertical;min-height:32px}
.empty{color:var(--muted);text-align:center;padding:40px}
@media(max-width:640px){.card{grid-template-columns:1fr}.card img{width:100%;height:180px}.score,.price,.status{text-align:left;justify-content:flex-start}}
</style></head><body>
<header><h1>Brno flats</h1><div class="sub">Updated __UPDATED__ UTC · rent + fees, all in · your marks stay in this browser</div></header>
<div class="bar">
 <button data-f="all" class="on">All active</button>
 <button data-f="new">New (24 h)</button>
 <button data-f="fav">Shortlist</button>
 <button data-f="contacted">Contacted</button>
 <button data-f="gone">Gone</button>
 <label style="margin-left:auto;font-size:13px"><input type="checkbox" id="rk"> show agencies</label>
 <select id="sort"><option value="score">Best score</option><option value="new">Newest</option><option value="price">Cheapest</option><option value="area">Biggest</option></select>
</div>
<main id="list"></main>
<script>
const DATA = __DATA__;
const KEY = "brno-flats-v1";
const marks = JSON.parse(localStorage.getItem(KEY) || "{}");
const save = () => localStorage.setItem(KEY, JSON.stringify(marks));
let filter = "all";
const n = x => Math.round(x).toLocaleString("cs-CZ");
const isNew = r => Date.now() - Date.parse(r.first_seen) < 864e5;
const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
const STATUSES = [["fav","★ shortlist"],["contacted","contacted"],["visited","visited"],["no","not for me"]];

function render(){
  const showRk = document.getElementById("rk").checked;
  const sort = document.getElementById("sort").value;
  let rows = DATA.filter(r => {
    const m = marks[r.id] || {};
    if (!showRk && r.private === false) return false;
    if (filter === "gone") return !r.active;
    if (!r.active) return false;
    if (filter === "new") return isNew(r);
    if (filter === "fav") return m.s === "fav";
    if (filter === "contacted") return m.s === "contacted" || m.s === "visited";
    return true;
  });
  const by = {score:(a,b)=>b.score-a.score, new:(a,b)=>b.first_seen.localeCompare(a.first_seen),
              price:(a,b)=>a.total-b.total, area:(a,b)=>(b.area||0)-(a.area||0)}[sort];
  rows.sort((a,b) => ((marks[a.id]||{}).s==="no") - ((marks[b.id]||{}).s==="no") || by(a,b));
  const el = document.getElementById("list");
  if (!rows.length){ el.innerHTML = '<div class="empty">Nothing here yet.</div>'; return; }
  el.innerHTML = rows.map(r => {
    const m = marks[r.id] || {};
    const why = (r.score_parts||[]).map(p => p[0]+": "+p[1]).join("\n");
    const drops = (r.price_history||[]).length > 1 ? `<span class="chip">price changed</span>` : "";
    return `<div class="card ${r.active?"":"gone"} ${m.s==="no"?"no":""}">
      ${r.image ? `<img loading="lazy" src="${esc(r.image)}" alt="">` : `<img alt="">`}
      <div>
        <div class="t"><a href="${esc(r.url)}" target="_blank" rel="noopener">${esc(r.layout)} · ${r.area?Math.round(r.area):"?"} m² · ${esc(r.district)}</a></div>
        <div class="meta">${esc(r.title)} · ${esc(r.source)} · first seen ${r.first_seen.slice(0,10)}${r.available_from?" · free from "+esc(r.available_from):""}</div>
        <div class="chips">
          ${isNew(r)?'<span class="chip new">new</span>':""}
          ${r.garden?'<span class="chip">garden</span>':r.outdoor?'<span class="chip">balcony</span>':""}
          ${r.private===false?'<span class="chip rk">agency</span>':'<span class="chip">no agency</span>'}
          ${drops}
          ${(r.also_on||[]).map(a => `<a class="chip" href="${esc(a.url)}" target="_blank" rel="noopener">also on ${esc(a.source)}</a>`).join("")}
        </div>
        <textarea placeholder="notes" data-id="${esc(r.id)}">${esc(m.note)}</textarea>
      </div>
      <div>
        <div class="score" title="${esc(why)}">${r.score}</div>
        <div class="price">${n(r.total)} Kč<small>rent ${n(r.rent)}${r.fees_estimated?" · fees estimated":""}</small></div>
        <div class="status">${STATUSES.map(([k,l]) => `<button data-id="${esc(r.id)}" data-s="${k}" class="${m.s===k?"on":""}">${l}</button>`).join("")}</div>
      </div></div>`;
  }).join("");
}
document.querySelectorAll(".bar button").forEach(b => b.onclick = () => {
  document.querySelectorAll(".bar button").forEach(x => x.classList.remove("on"));
  b.classList.add("on"); filter = b.dataset.f; render();
});
document.getElementById("rk").onchange = render;
document.getElementById("sort").onchange = render;
document.getElementById("list").addEventListener("click", e => {
  const b = e.target.closest(".status button"); if (!b) return;
  const m = marks[b.dataset.id] = marks[b.dataset.id] || {};
  m.s = m.s === b.dataset.s ? null : b.dataset.s; save(); render();
});
document.getElementById("list").addEventListener("change", e => {
  if (e.target.tagName !== "TEXTAREA") return;
  (marks[e.target.dataset.id] = marks[e.target.dataset.id] || {}).note = e.target.value; save();
});
render();
</script></body></html>
"""
