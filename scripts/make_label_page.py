"""Build a local labelling page for one meeting (Task 3 hand labels).

Creates labelling/<meeting>.html - open it in a browser straight from the
project folder (no server needed). It shows:
  - the meeting audio (or the side-by-side video, if data/av_check/<m>_offset+0.mp4 exists),
    played from a louder, levelled copy in labelling/media/ (made with ffmpeg)
  - the transcript, scrolling with playback; click a line to jump there
  - the captured screen at the current moment (with a slide-offset box to try
    other offsets), its type, and whether the whiteboard is being drawn on
  - a label form: press L (or the button) to log the current moment; time,
    speaker, utterance and on-screen file are filled in for you
Labels are kept in the browser between sessions and exported with
"Export CSV" (save it into labels/deixis/).

Needs outputs/timeline/<meeting>/screen_timeline.json and the transcript
(run scripts/build_timeline.py first).

Usage:
    python scripts/make_label_page.py --meeting ES2002c
    python scripts/make_label_page.py --meeting ES2002c --source large-v3-turbo
"""

import argparse
import csv
import json
import shutil
import subprocess
from pathlib import Path


# Even out the level (quiet speakers and quiet stretches brought up a lot, loud
# parts much less), then cap peaks so nothing clips. On ES2002a this raises the
# average level by ~21 dB. Only for listening - scoring never uses this copy.
BOOST_FILTER = "dynaudnorm=f=150:g=15:p=0.95:m=20,alimiter=limit=0.97"


def boost(src: Path, dst: Path, video: bool) -> bool:
    """Write a louder copy of src's audio to dst (once). False if ffmpeg is missing."""
    if dst.exists() and dst.stat().st_mtime >= src.stat().st_mtime:
        return True
    if not shutil.which("ffmpeg"):
        print("ffmpeg not found - using the original (quiet) audio")
        return False
    dst.parent.mkdir(parents=True, exist_ok=True)
    cmd = ["ffmpeg", "-v", "error", "-y", "-i", str(src), "-af", BOOST_FILTER]
    cmd += (["-c:v", "copy"] if video else ["-vn", "-ac", "1"])
    cmd += ["-c:a", "aac", "-b:a", "96k", str(dst)]
    print(f"Making a louder copy of the audio -> {dst} (takes a few seconds)")
    subprocess.run(cmd, check=True)
    return True


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--meeting", required=True)
    p.add_argument("--source", default="reference",
                   help="'reference' (AMI, default) or an ASR model folder name")
    p.add_argument("--timeline", type=Path, default=Path("outputs/timeline"))
    p.add_argument("--transcripts", type=Path, default=Path("outputs/transcripts"))
    p.add_argument("--reference", type=Path, default=Path("data/reference"))
    p.add_argument("--data", type=Path, default=Path("data/ami/meetings"))
    p.add_argument("--out", type=Path, default=Path("labelling"))
    p.add_argument("--no-boost", action="store_true",
                   help="use the original audio instead of a louder, levelled copy")
    args = p.parse_args()
    m = args.meeting

    seg_csv = (args.reference if args.source == "reference"
               else args.transcripts / args.source) / f"{m}.segments.csv"
    with open(seg_csv, encoding="utf-8") as f:
        segments = [{"id": r["segment_id"], "start": float(r["start"]), "end": float(r["end"]),
                     "speaker": r.get("speaker", ""), "role": r.get("role", ""),
                     "text": r["text"]} for r in csv.DictReader(f)]
    segments.sort(key=lambda s: s["start"])

    tl = json.loads((args.timeline / m / "screen_timeline.json").read_text())
    rel = Path("..")  # page lives in labelling/, media paths are relative to it
    screens = []
    for s in tl["screens"]:
        if s["kind"] != "capture":
            continue
        screens.append({"file_start": s["file_start"], "file_end": s["file_end"],
                        "image": str(rel / args.data / m / "slidesBackUp" / s["files"][0]).replace("\\", "/"),
                        "file": s["files"][0], "type": s.get("type"), "app": s.get("app"),
                        "group": s.get("group_id")})
    av = Path("data/av_check") / f"{m}_offset+0.mp4"
    wav = args.data / m / "audio" / f"{m}.Mix-Headset.wav"
    args.out.mkdir(parents=True, exist_ok=True)
    if av.exists():
        kind, src = "video", av
        boosted = args.out / "media" / f"{m}_av.mp4"
    else:
        kind, src = "audio", wav
        boosted = args.out / "media" / f"{m}.m4a"
    if not args.no_boost and boost(src, boosted, video=(kind == "video")):
        media = {"kind": kind, "src": str(boosted.relative_to(args.out)).replace("\\", "/")}
    else:
        media = {"kind": kind, "src": str(rel / src).replace("\\", "/")}
    wb_img = args.data / m / "whiteboard" / f"{m}.strokes.avi.jpg"
    data = {"meeting": m, "source": args.source, "media": media, "segments": segments,
            "screens": screens, "whiteboard": tl.get("whiteboard_sessions", []),
            "whiteboard_image": str(rel / wb_img).replace("\\", "/") if wb_img.exists() else None,
            "whiteboard_offset": tl.get("whiteboard_offset_s")}

    html = TEMPLATE.replace("__DATA__", json.dumps(data).replace("</", "<\\/")) \
                   .replace("__MEETING__", m)
    out = args.out / f"{m}.html"
    out.write_text(html, encoding="utf-8")
    print(f"Wrote {out}  ({len(segments)} segments, {len(screens)} screens, {media['kind']})")
    print(f"Open it in your browser: {out.resolve()}")


TEMPLATE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Label __MEETING__</title>
<style>
:root{--bg:#f6f6f4;--panel:#fff;--ink:#1f1f1f;--muted:#6b6b6b;--line:#e3e3e0;--accent:#257de0;
--hi:#e8f1fc;--slide:#257de0;--shot:#f47230;--blank:#3d3d3d;--wb:#00b894}
@media (prefers-color-scheme:dark){:root{--bg:#161616;--panel:#212121;--ink:#ececec;--muted:#a3a3a3;
--line:#333;--hi:#1d2c40}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);
font:14px/1.45 system-ui,-apple-system,Segoe UI,sans-serif}
header{display:flex;gap:16px;align-items:center;padding:10px 16px;border-bottom:1px solid var(--line);flex-wrap:wrap}
header h1{font-size:16px;margin:0}header .k{color:var(--muted);font-size:12px}
main{display:grid;grid-template-columns:minmax(320px,1fr) minmax(320px,1.1fr);gap:12px;padding:12px 16px;height:calc(100vh - 54px)}
.col{display:flex;flex-direction:column;gap:12px;min-height:0}
.card{background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:10px}
video,audio{width:100%}
.ctl{display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin-top:6px}
button{font:inherit;padding:5px 10px;border:1px solid var(--line);border-radius:6px;background:var(--panel);color:var(--ink);cursor:pointer}
button.primary{background:var(--accent);border-color:var(--accent);color:#fff}
#clock{font-variant-numeric:tabular-nums;font-weight:600}
#screen img{width:100%;border-radius:4px;border:1px solid var(--line);background:#000}
#screen .meta{display:flex;gap:8px;align-items:center;margin-bottom:6px;flex-wrap:wrap}
.badge{font-size:12px;padding:1px 8px;border-radius:10px;color:#fff}
.none{color:var(--muted);padding:30px;text-align:center;border:1px dashed var(--line);border-radius:4px}
#transcript{overflow:auto;flex:1;min-height:0}
.seg{display:grid;grid-template-columns:52px 70px 1fr;gap:8px;padding:4px 6px;border-radius:4px;cursor:pointer}
.seg:hover{background:var(--hi)}.seg.now{background:var(--hi);outline:1px solid var(--accent)}
.seg .t{color:var(--muted);font-variant-numeric:tabular-nums}.seg .s{color:var(--muted);font-size:12px}
.seg.labelled .x::after{content:" ●";color:var(--accent)}
#labels{max-height:30vh;overflow:auto}
table{border-collapse:collapse;width:100%;font-size:12px}td,th{border-bottom:1px solid var(--line);padding:3px 4px;text-align:left;vertical-align:top}
dialog{border:1px solid var(--line);border-radius:10px;background:var(--panel);color:var(--ink);width:min(560px,94vw)}
dialog label{display:block;font-size:12px;color:var(--muted);margin-top:8px}
dialog input,dialog textarea,dialog select{width:100%;font:inherit;padding:5px;border:1px solid var(--line);border-radius:5px;background:var(--bg);color:var(--ink)}
.row{display:flex;gap:8px}.row>div{flex:1}
small{color:var(--muted)}
@media (max-width:800px){main{grid-template-columns:1fr;height:auto}}
</style></head><body>
<header><h1>Labelling __MEETING__</h1>
<span class="k">Space play/pause · ← → 5 s · [ ] speed · L add label · click a line to jump</span>
<span class="k" id="src"></span></header>
<main>
<div class="col">
  <div class="card"><div id="player"></div>
    <div class="ctl"><span id="clock">0:00</span>
      <button id="back">−5 s</button><button id="fwd">+5 s</button>
      <button id="slower">slower</button><span id="rate">1.0×</span><button id="faster">faster</button>
      <button class="primary" id="addBtn">Add label (L)</button></div></div>
  <div class="card" id="transcript"></div>
</div>
<div class="col">
  <div class="card" id="screen">
    <div class="meta"><strong>On screen</strong><span id="stype"></span><span id="sfile" class="k"></span>
      <span style="margin-left:auto"><small>slide offset (s)</small>
      <input id="offset" type="number" value="0" step="5" style="width:70px"></span></div>
    <div id="simg"></div>
    <div class="meta" style="margin-top:6px"><span id="wb"></span></div>
  </div>
  <div class="card"><div class="ctl" style="margin:0 0 6px"><strong>Labels</strong><span id="count" class="k"></span>
    <span style="margin-left:auto"></span><button id="exportBtn">Export CSV</button>
    <label style="cursor:pointer"><button onclick="document.getElementById('imp').click()">Import CSV</button></label>
    <input id="imp" type="file" accept=".csv" hidden></div>
    <div id="labels"><table><thead><tr><th>time</th><th>trigger</th><th>refers to</th><th>category</th><th>conf</th><th></th></tr></thead><tbody id="lt"></tbody></table></div>
  </div>
</div>
</main>
<dialog id="dlg"><form method="dialog" id="form">
  <strong id="dtitle">New label</strong>
  <div class="row"><div><label>time (s)</label><input id="f_time" type="number" step="0.1"></div>
    <div><label>speaker</label><input id="f_speaker"></div></div>
  <label>utterance</label><textarea id="f_utt" rows="3"></textarea>
  <label>trigger (the vague words)</label><input id="f_trigger" placeholder='e.g. "that one"'>
  <label>refers to (describe the thing)</label><input id="f_ref" placeholder="e.g. power button on the remote image">
  <label>category (leave blank until your groups emerge)</label><input id="f_cat" list="cats">
  <datalist id="cats"></datalist>
  <div class="row"><div><label>confidence</label><select id="f_conf"><option value="3">3 – sure</option>
    <option value="2">2 – probably</option><option value="1">1 – unsure</option></select></div>
    <div><label>pass</label><select id="f_pass"><option>1</option><option>2</option></select></div></div>
  <label>notes</label><textarea id="f_notes" rows="2"></textarea>
  <div class="ctl" style="justify-content:flex-end;margin-top:12px">
    <button value="cancel">Cancel</button><button class="primary" id="saveBtn" value="default">Save</button></div>
</form></dialog>
<script>
const D = __DATA__;
const KEY = "labels:" + D.meeting;
document.getElementById("src").textContent = "transcript: " + D.source;
const pl = document.getElementById("player");
const media = document.createElement(D.media.kind); media.src = D.media.src; media.controls = true;
media.preload = "auto"; pl.appendChild(media);
media.addEventListener("error", () => pl.insertAdjacentHTML("beforeend",
  `<p class="none">Couldn't load ${D.media.src}. Open this page from the project's labelling folder.</p>`));

const fmt = t => { t = Math.max(0, t); const m = Math.floor(t / 60), s = Math.floor(t % 60);
  return m + ":" + String(s).padStart(2, "0"); };
const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));

// transcript
const tr = document.getElementById("transcript");
tr.innerHTML = D.segments.map((s, i) => `<div class="seg" data-i="${i}"><span class="t">${fmt(s.start)}</span>
  <span class="s">${esc(s.role || s.speaker)}</span><span class="x">${esc(s.text)}</span></div>`).join("");
const segEls = [...tr.children];
tr.addEventListener("click", e => { const el = e.target.closest(".seg"); if (!el) return;
  media.currentTime = D.segments[+el.dataset.i].start; });

function segAt(t) { let best = -1;
  for (let i = 0; i < D.segments.length; i++) { const s = D.segments[i];
    if (s.start <= t && t < s.end + 0.3) best = i; if (s.start > t) break; }
  if (best < 0) for (let i = D.segments.length - 1; i >= 0; i--) if (D.segments[i].start <= t) return i;
  return best; }
const off = () => parseFloat(document.getElementById("offset").value) || 0;
const screenAt = t => D.screens.find(s => s.file_start + off() <= t && t < s.file_end + off());
const colours = {slide: "var(--slide)", screenshot: "var(--shot)", blank: "var(--blank)"};

let lastSeg = -1, lastScreen;
function tick() {
  const t = media.currentTime;
  document.getElementById("clock").textContent = fmt(t);
  const i = segAt(t);
  if (i !== lastSeg) { segEls[lastSeg]?.classList.remove("now");
    if (i >= 0) { segEls[i].classList.add("now"); segEls[i].scrollIntoView({block: "center", behavior: "smooth"}); }
    lastSeg = i; }
  const sc = screenAt(t);
  if (sc !== lastScreen) { lastScreen = sc;
    document.getElementById("simg").innerHTML = sc ? `<img src="${esc(sc.image)}" alt="screen capture">`
      : `<div class="none">No screen capture at this moment</div>`;
    document.getElementById("stype").innerHTML = sc ? `<span class="badge" style="background:${colours[sc.type] || "#888"}">${esc(sc.type)}</span>` +
      (sc.app ? ` <small>${esc(sc.app)}</small>` : "") : "";
    document.getElementById("sfile").textContent = sc
      ? `${sc.group} · on screen ${fmt(sc.file_start + off())}–${fmt(sc.file_end + off())}` : ""; }
  const drawing = D.whiteboard.some(w => w.start <= t && t <= w.end);
  const strokes = D.whiteboard.filter(w => w.start <= t).length;
  document.getElementById("wb").innerHTML = D.whiteboard.length
    ? `<span class="badge" style="background:${drawing ? "var(--wb)" : "#999"}">whiteboard ${drawing ? "being drawn on" : "idle"}</span>
       <small>${strokes} drawing session(s) so far` + (D.whiteboard_image ? ` · <a href="${esc(D.whiteboard_image)}" target="_blank">final board</a>` : "") + `</small>`
    : `<small>no whiteboard strokes logged for this meeting</small>`;
  requestAnimationFrame(tick);
}
requestAnimationFrame(tick);
document.getElementById("offset").addEventListener("input", () => { lastScreen = undefined; });

// controls
const rates = [0.75, 1, 1.25, 1.5, 1.75, 2];
const setRate = d => { let k = rates.indexOf(media.playbackRate); if (k < 0) k = 1;
  k = Math.min(rates.length - 1, Math.max(0, k + d)); media.playbackRate = rates[k];
  document.getElementById("rate").textContent = rates[k].toFixed(2).replace(/0$/, "") + "×"; };
document.getElementById("back").onclick = () => media.currentTime -= 5;
document.getElementById("fwd").onclick = () => media.currentTime += 5;
document.getElementById("slower").onclick = () => setRate(-1);
document.getElementById("faster").onclick = () => setRate(1);
document.addEventListener("keydown", e => {
  if (e.target.matches("input,textarea,select") || document.getElementById("dlg").open) return;
  if (e.code === "Space") { e.preventDefault(); media.paused ? media.play() : media.pause(); }
  else if (e.key === "ArrowLeft") media.currentTime -= 5;
  else if (e.key === "ArrowRight") media.currentTime += 5;
  else if (e.key === "[") setRate(-1); else if (e.key === "]") setRate(1);
  else if (e.key.toLowerCase() === "l") { e.preventDefault(); openForm(); } });

// labels
let labels = []; try { labels = JSON.parse(localStorage.getItem(KEY) || "[]"); } catch (e) {}
const save = () => { try { localStorage.setItem(KEY, JSON.stringify(labels)); } catch (e) {} render(); };
const FIELDS = ["label_id","meeting","time_s","time_mmss","speaker","segment_id","utterance","trigger",
  "refers_to","category","true_screen","confidence","pass","notes","slide_offset_used","screen_group_at_time","screen_file_at_time",
  "screen_type_at_time","whiteboard_drawing_at_time","transcript_source","labelled_at"];
let editing = null;
function openForm(existing) {
  media.pause();
  const dlg = document.getElementById("dlg"); editing = existing || null;
  let L = existing;
  if (!L) { const t = media.currentTime, i = segAt(t), s = D.segments[i] || {};
    L = {time_s: t.toFixed(1), speaker: s.role || s.speaker || "", segment_id: s.id || "", utterance: s.text || "",
         trigger: (getSelection().toString() || "").trim(), refers_to: "", category: "", confidence: "3", pass: "1", notes: ""}; }
  document.getElementById("dtitle").textContent = existing ? "Edit label" : "New label";
  document.getElementById("f_time").value = L.time_s; document.getElementById("f_speaker").value = L.speaker;
  document.getElementById("f_utt").value = L.utterance; document.getElementById("f_trigger").value = L.trigger;
  document.getElementById("f_ref").value = L.refers_to; document.getElementById("f_cat").value = L.category;
  document.getElementById("f_conf").value = L.confidence; document.getElementById("f_pass").value = L.pass;
  document.getElementById("f_notes").value = L.notes;
  document.getElementById("cats").innerHTML = [...new Set(labels.map(l => l.category).filter(Boolean))]
    .map(c => `<option value="${esc(c)}">`).join("");
  dlg.dataset.segment = L.segment_id || "";
  dlg.showModal(); document.getElementById("f_trigger").focus();
}
document.getElementById("addBtn").onclick = () => openForm();
document.getElementById("dlg").addEventListener("close", () => {
  const dlg = document.getElementById("dlg"); if (dlg.returnValue !== "default") return;
  const t = parseFloat(document.getElementById("f_time").value) || 0;
  const sc = screenAt(t), drawing = D.whiteboard.some(w => w.start <= t && t <= w.end);
  const L = Object.assign(editing || {label_id: D.meeting + "-" + Date.now().toString(36)}, {
    meeting: D.meeting, time_s: t.toFixed(1), time_mmss: fmt(t),
    speaker: document.getElementById("f_speaker").value, segment_id: dlg.dataset.segment,
    utterance: document.getElementById("f_utt").value, trigger: document.getElementById("f_trigger").value,
    refers_to: document.getElementById("f_ref").value, category: document.getElementById("f_cat").value,
    confidence: document.getElementById("f_conf").value, pass: document.getElementById("f_pass").value,
    notes: document.getElementById("f_notes").value, slide_offset_used: off(),
    screen_group_at_time: sc ? sc.group : "", screen_file_at_time: sc ? sc.file : "", screen_type_at_time: sc ? sc.type : "no_capture",
    whiteboard_drawing_at_time: drawing ? "yes" : "no", transcript_source: D.source,
    labelled_at: new Date().toISOString()});
  if (!editing) labels.push(L);
  labels.sort((a, b) => a.time_s - b.time_s); save();
});
function render() {
  document.getElementById("count").textContent = labels.length + " label(s)";
  document.getElementById("lt").innerHTML = labels.map((l, k) => `<tr>
    <td><a href="#" data-seek="${l.time_s}">${l.time_mmss}</a></td><td>${esc(l.trigger)}</td><td>${esc(l.refers_to)}</td>
    <td>${esc(l.category)}</td><td>${esc(l.confidence)}</td>
    <td><button data-edit="${k}">edit</button> <button data-del="${k}">×</button></td></tr>`).join("");
  const segs = new Set(labels.map(l => l.segment_id));
  segEls.forEach((el, i) => el.classList.toggle("labelled", segs.has(D.segments[i].id)));
}
document.getElementById("lt").addEventListener("click", e => {
  const t = e.target;
  if (t.dataset.seek) { e.preventDefault(); media.currentTime = parseFloat(t.dataset.seek); }
  if (t.dataset.edit) openForm(labels[+t.dataset.edit]);
  if (t.dataset.del && confirm("Delete this label?")) { labels.splice(+t.dataset.del, 1); save(); } });
const csvCell = v => { v = String(v ?? ""); return /[",\n]/.test(v) ? '"' + v.replace(/"/g, '""') + '"' : v; };
document.getElementById("exportBtn").onclick = () => {
  const rows = [FIELDS.join(",")].concat(labels.map(l => FIELDS.map(f => csvCell(l[f])).join(",")));
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([rows.join("\r\n")], {type: "text/csv"}));
  a.download = D.meeting + "_labels.csv"; a.click(); };
function parseCSV(text) { const out = []; let row = [], cell = "", q = false;
  for (let i = 0; i < text.length; i++) { const c = text[i];
    if (q) { if (c === '"' && text[i + 1] === '"') { cell += '"'; i++; } else if (c === '"') q = false; else cell += c; }
    else if (c === '"') q = true; else if (c === ",") { row.push(cell); cell = ""; }
    else if (c === "\n" || c === "\r") { if (c === "\r" && text[i + 1] === "\n") i++; row.push(cell); out.push(row); row = []; cell = ""; }
    else cell += c; }
  if (cell || row.length) { row.push(cell); out.push(row); } return out; }
document.getElementById("imp").onchange = async e => {
  const f = e.target.files[0]; if (!f) return; const rows = parseCSV(await f.text()); const head = rows.shift();
  const incoming = rows.filter(r => r.length > 1).map(r => Object.fromEntries(head.map((h, k) => [h, r[k] ?? ""])));
  const ids = new Set(labels.map(l => l.label_id));
  labels = labels.concat(incoming.filter(l => !ids.has(l.label_id))); labels.sort((a, b) => a.time_s - b.time_s); save();
  e.target.value = ""; };
render();
</script></body></html>
"""


if __name__ == "__main__":
    main()
