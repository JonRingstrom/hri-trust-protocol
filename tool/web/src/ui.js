// ---- ui: the browser interface. Same steps and same project file as the desktop tool.
"use strict";

const STORE = "hri-trust-protocol-project";
let P = null, fileName = null, tab = "start", lastDownload = null;
const st = { sub: "items", pid: "", step: null, trialIdx: null, feedback: "", coder: "coder1", blind: true, onlyShown: false,
  codeSel: null, editItem: null, editProbe: null, result: null, report: "", worker: null, power: null, timer: null };
const $ = (s) => document.querySelector(s);
const esc = escHtml;

// ---------- storage
// 1. Every change is saved in the browser's IndexedDB within 0.3 s (survives a refresh or a closed tab).
// 2. Where the browser allows it (Chrome, Edge), the project is linked to a .json file on disk and every
//    change is written to that file within about a second ("autosave to file").
// 3. Elsewhere, "Download project file" writes a copy; the header says when the file is behind.
let saveTimer = null, fileTimer = null, dirty = false, db = null, fileHandle = null, filePerm = false, fileSaved = null, fileError = "";
const canLinkFile = typeof window.showSaveFilePicker === "function";
function idb() {
  return new Promise((res, rej) => {
    if (!window.indexedDB) { rej(new Error("no IndexedDB")); return; }
    const r = indexedDB.open("hri-trust-protocol", 1);
    r.onupgradeneeded = () => r.result.createObjectStore("kv");
    r.onsuccess = () => res(r.result); r.onerror = () => rej(r.error);
  });
}
function kvSet(k, v) {
  if (!db) { if (typeof v === "string") localStorage.setItem(STORE + ":" + k, v); return Promise.resolve(); }
  return new Promise((res, rej) => { const t = db.transaction("kv", "readwrite"); t.objectStore("kv").put(v, k); t.oncomplete = res; t.onerror = () => rej(t.error); });
}
function kvGet(k) {
  if (!db) return Promise.resolve(localStorage.getItem(STORE + ":" + k));
  return new Promise((res, rej) => { const r = db.transaction("kv").objectStore("kv").get(k); r.onsuccess = () => res(r.result ?? null); r.onerror = () => rej(r.error); });
}
function changed() {
  dirty = true;
  clearTimeout(saveTimer);
  saveTimer = setTimeout(saveLocal, 300);
  if (fileHandle && filePerm) { clearTimeout(fileTimer); fileTimer = setTimeout(writeFile, 800); }
  renderHeader();
}
function saveLocal() {
  clearTimeout(saveTimer); saveTimer = null;
  const meta = JSON.stringify({ fileName, lastDownload, dirty });
  return kvSet("project", JSON.stringify(P)).then(() => kvSet("meta", meta)).then(() => {
    $("#savestate").textContent = `saved in this browser at ${new Date().toLocaleTimeString()}`;
  }).catch((e) => {
    $("#savestate").innerHTML = `<b class="err">Could not save in this browser (${esc(e.message)}). Download the project file now.</b>`;
  });
}
async function writeFile() {
  clearTimeout(fileTimer); fileTimer = null;
  if (!fileHandle || !filePerm) return;
  try {
    const w = await fileHandle.createWritable();
    await w.write(dumpProject(P)); await w.close();
    fileSaved = new Date(); fileError = ""; dirty = false;
    saveLocal();
  } catch (e) { fileError = e.message || String(e); filePerm = false; }
  renderHeader();
}
async function linkFile(handle) {
  fileHandle = handle; fileName = handle.name; filePerm = true; fileError = "";
  try { await kvSet("handle", handle); } catch (e) { /* handle not storable: link lasts until reload */ }
  await writeFile();
}
async function saveToFile() {
  if (!P) return;
  if (!canLinkFile) { downloadProject(); return; }
  try {
    const h = await window.showSaveFilePicker({ suggestedName: fileName || `${(P.study.name || "my_study").replace(/[^A-Za-z0-9_-]+/g, "_")}.json`,
      types: [{ description: "Project file", accept: { "application/json": [".json"] } }] });
    await linkFile(h);
  } catch (e) { if (e.name !== "AbortError") alert("Could not save the file: " + e.message); }
}
async function reconnectFile() {
  if (!fileHandle) return;
  try { filePerm = (await fileHandle.requestPermission({ mode: "readwrite" })) === "granted"; } catch (e) { filePerm = false; }
  if (filePerm) {
    // the file may be newer than the browser copy (for example after work in the desktop version)
    try {
      const text = await (await fileHandle.getFile()).text(), q = loadProject(text);
      if (dumpProject(q) !== dumpProject(P) && confirm(`${fileName} on disk differs from the copy in this browser. Load the file from disk?\n(OK: use the file. Cancel: keep this browser's copy and overwrite the file.)`)) { P = q; render(); }
    } catch (e) { /* unreadable: overwrite */ }
    await writeFile();
  }
  renderHeader();
}
async function loadLocal() {
  try { db = await idb(); } catch (e) { db = null; }
  try {
    const t = await kvGet("project");
    if (t) {
      P = loadProject(t); const m = JSON.parse((await kvGet("meta")) || "{}");
      fileName = m.fileName || null; lastDownload = m.lastDownload || null; dirty = !!m.dirty;
      const h = await kvGet("handle");
      if (h && typeof h === "object" && h.kind === "file") {
        fileHandle = h;
        try { filePerm = (await h.queryPermission({ mode: "readwrite" })) === "granted"; } catch (e) { filePerm = false; }
      }
      return true;
    }
  } catch (e) { /* ignore */ }
  return false;
}
function download(name, text, type = "text/plain") {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([text], { type }));
  a.download = name;
  document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 2000);
}
function downloadProject() {
  if (!P) return;
  const name = fileName || `${(P.study.name || "my_study").replace(/[^A-Za-z0-9_-]+/g, "_")}.json`;
  download(name, dumpProject(P), "application/json");
  fileName = name; lastDownload = new Date().toISOString(); if (!fileHandle) dirty = false;
  saveLocal(); renderHeader();
}
function pickFile(accept, cb) {
  const i = document.createElement("input");
  i.type = "file"; i.accept = accept;
  i.onchange = () => { const f = i.files[0]; if (!f) return; const r = new FileReader(); r.onload = () => cb(r.result, f.name); r.readAsText(f); };
  i.click();
}
async function openProject() {
  if (!confirmReplace()) return;
  if (canLinkFile && window.showOpenFilePicker) {
    try {
      const [h] = await window.showOpenFilePicker({ types: [{ description: "Project file", accept: { "application/json": [".json"] } }] });
      const q = loadProject(await (await h.getFile()).text());
      setProject(q, h.name);
      if (q.synthetic) { fileHandle = null; filePerm = false; renderHeader(); return; } // never write into the example file
      try { filePerm = (await h.requestPermission({ mode: "readwrite" })) === "granted"; } catch (e) { filePerm = false; }
      fileHandle = h; try { await kvSet("handle", h); } catch (e) { /* ignore */ }
      dirty = false; renderHeader();
    } catch (e) { if (e.name !== "AbortError") alert("Could not open the file: " + e.message); }
    return;
  }
  pickFile(".json", (text, name) => {
    try { setProject(loadProject(text), name); } catch (e) { alert("Could not open the file: " + e.message); }
  });
}
function confirmReplace() {
  return !P || (!P.trials.length && !P.items.length && !P.study.conditions.length) || (!dirty && (fileHandle || lastDownload)) ||
    confirm("Replace the project in this browser? Its latest changes are not in a file yet: save or download it first if you want to keep it.");
}
function setProject(p, name = null) {
  P = p; fileName = name; lastDownload = name ? new Date().toISOString() : null; dirty = !name;
  fileHandle = null; filePerm = false; fileSaved = null; kvSet("handle", null).catch(() => {});
  st.result = null; st.pid = ""; st.step = null; st.power = null;
  saveLocal(); render();
}

// ---------- layout
const TABS = [["start", "Start"], ["plan", "1 Plan"], ["power", "2 Sample size"], ["materials", "3 Materials and schedule"],
  ["session", "4 Run sessions"], ["coding", "5 Code explanations"], ["results", "6 Results"]];
function renderHeader() {
  $("#title").textContent = (P.pilot ? "PILOT: " : "") + (P.study.name || "Untitled study");
  let f;
  if (fileHandle && filePerm && !fileError) f = `<span class="ok">Autosaving to ${esc(fileName)}</span>${fileSaved ? `, saved ${fileSaved.toLocaleTimeString()}` : ""}`;
  else if (fileHandle) f = `<b class="warn">Autosave to ${esc(fileName)} paused.</b> <button class="mini" onclick="reconnectFile()">Resume autosave</button>`;
  else if (P.synthetic) f = "synthetic example (not saved to its file)";
  else if (canLinkFile) f = `<b class="warn">Not saved to a file yet.</b> <button class="mini" onclick="saveToFile()">Save to file (autosave)</button>`;
  else f = dirty ? `<b class="warn">${fileName ? "changes not yet in " + esc(fileName) : "not downloaded as a file yet"}</b>` : `project file ${esc(fileName || "")} up to date`;
  $("#filestate").innerHTML = f;
  $("#synthetic").style.display = P.synthetic ? "block" : "none";
  $("#nav").innerHTML = TABS.map(([k, l]) => `<button class="${k === tab ? "on" : ""}" onclick="go('${k}')">${l}</button>`).join("");
  renderTabletBadge();
}
function go(t) { tab = t; if (t !== "session") stopKeys(); render(); window.scrollTo(0, 0); }
function render() {
  renderHeader();
  ({ start: renderStart, plan: renderPlan, power: renderPower, materials: renderMaterials, session: renderSession, coding: renderCoding, results: renderResults })[tab]();
}
const msgList = (msgs) => msgs.length ? `<ul class="msgs">${msgs.map(([l, m]) => `<li class="${l}"><b>${l.toUpperCase()}</b> ${esc(m)}</li>`).join("")}</ul>` : `<p class="ok">No problems found.</p>`;
const yes = (b) => (b ? "yes" : "no");
// help icon: hover or tap shows the explanation (texts in help_texts.json, shared with the desktop version)
const hq = (key) => (typeof HELP !== "undefined" && HELP[key] ? `<span class="hq" tabindex="0" data-help="${esc(HELP[key])}">?</span>` : "");

// ---------- generic binding: <input data-bind="study.alpha" data-type="num">
function getPath(path) { return path.split(".").reduce((o, k) => (o == null ? undefined : o[k]), P); }
function setPath(path, v) {
  const ks = path.split("."), last = ks.pop();
  const o = ks.reduce((o, k) => o[k], P);
  o[last] = v;
}
document.addEventListener("input", (e) => {
  const el = e.target, path = el.dataset && el.dataset.bind;
  if (!path) return;
  let v = el.type === "checkbox" ? el.checked : el.value;
  if (el.dataset.type === "num") { v = Number(String(v).replace(",", ".")); if (el.value === "" || Number.isNaN(v)) { el.classList.add("bad"); return; } }
  if (el.dataset.type === "int") { v = parseInt(el.value, 10); if (Number.isNaN(v)) { el.classList.add("bad"); return; } }
  if (el.dataset.type === "lines") v = el.value.split("\n").map((x) => x.trim()).filter(Boolean);
  if (el.dataset.type === "opts") v = el.value.split("|").map((x) => x.trim()).filter(Boolean);
  el.classList.remove("bad");
  setPath(path, v);
  changed();
  if (el.dataset.rerender) { renderPlan(); return; }
  if (tab === "plan") renderPlanComputed();
});
const inp = (path, type = "", w = "", extra = "") => {
  const v = getPath(path);
  return `<input data-bind="${path}" ${type ? `data-type="${type}"` : ""} value="${esc(v ?? "")}" ${w ? `style="width:${w}"` : ""} ${extra}>`;
};
const chk = (path) => `<input type="checkbox" data-bind="${path}" ${getPath(path) ? "checked" : ""}>`;

// ---------- Start
// requirement status in words: required and planned / required but missing / not required for this design
const reqWord = ([a, m, why]) => (!a ? `<span class="small">not required for this design: ${esc(why)}</span>` : m ? `<span class="ok">planned</span> <span class="small">(${esc(why)})</span>`
  : /^to do in tab/.test(why) ? `<span class="todo">${esc(why)}</span>` : `<b class="err">fix in the plan:</b> ${esc(why)}`);
function startButton() {
  const [target, text] = nextStep(P);
  const fresh = !P.study.conditions.length && !P.items.length && !P.trials.length;
  const verb = fresh ? "Start" : "Resume";
  return `<button class="go" onclick="startGo('${target}')"><span class="arrow">&#9654;</span> ${verb}: ${esc(fresh ? "plan your study (tab 1)" : text)}</button>`;
}
function startGo(target) {
  if (target === "start-pilot") { const c = $("#pilotcard"); if (c) { c.scrollIntoView({ behavior: "smooth" }); c.classList.add("flash"); setTimeout(() => c.classList.remove("flash"), 1500); } return; }
  go(target);
}
function renderStart() {
  const p = P, errs = designChecks(p).filter((m) => m[0] === "error");
  const pw = p.power || {}, reg = explanationRegister(p);
  const unc = reg.filter((e) => !coded(p, e.explanation_id) && e.trace).length;
  const nAll = p.schedule ? p.schedule.assignment.length : 0;
  const nDone = Object.values(p.participants).filter((x) => String(x.stake_check ?? "").trim() !== "").length;
  const steps = p.pilot ? [
    [!errs.length && p.study.conditions.length, "1 Plan (tab 1, from the main project)", errs.length ? `${errs.length} ${errs.length === 1 ? "error" : "errors"} to fix` : "copied", "plan"],
    [!!p.schedule, "2 Pilot schedule (tab 3)", p.schedule ? `${nAll} pilot codes` : "not built", "materials"],
    [nDone >= 3, "3 Pilot sessions (tab 4)", `${nDone} completed`, "session"],
    [false, "4 Pilot results (tab 6)", "check timing, timeouts, probe items, the stake", "results"]] : [
    [!errs.length && p.study.conditions.length, "1 Plan (tab 1)", errs.length ? `${errs.length} ${errs.length === 1 ? "error" : "errors"} to fix` : p.study.conditions.length ? "no errors" : "not started", "plan"],
    [p.items.length > 0, "2 Materials (tab 3)", `${p.items.length} items, ${p.probes.length} probe items`, "materials"],
    [!!pw.pilot, "3 Pilot (tab 2, part 2)", pw.pilot ? `estimated from ${pw.pilot.participants} pilot participants` : "not run yet", "power"],
    [!!pw.chosen, "4 Sample size (tab 2)", pw.chosen ? `N = ${pw.chosen.n} per condition, k = ${pw.chosen.k} wrong trials in total` : "not chosen yet", "power"],
    [!!p.schedule, "5 Schedule (tab 3)", p.schedule ? "built" : "not built yet", "materials"],
    [nAll && nDone >= nAll, "6 Sessions (tab 4)", `${nDone} of ${nAll} completed`, "session"],
    [reg.length && !unc, "7 Coding (tab 5)", `${reg.length - unc} of ${reg.length} explanations coded`, "coding"],
    [false, "8 Results (tab 6)", "open at any time", "results"]];
  const rs = requirementStatus(p);
  const pilotCard = p.pilot ? `<div class="card pilot" id="pilotcard"><h3>This is a pilot project</h3>
<p>Run the pilot sessions here (tab 4) with people who are not part of the main study. Then check the pilot report (tab 6): timing, timeouts,
whether rejecting is used, the probe items. When done, open the <b>main</b> project and use tab 2, <i>Estimate from a pilot project file</i>, with this file.</p>
${fileHandle || lastDownload ? "" : `<p><b class="warn">Save this pilot project to its own file first</b> (button at the top).</p>`}</div>` :
    "";
  $("#main").innerHTML = `${startButton()}<div class="cols"><div class="col2">
<h2>Run a study with the evaluation protocol</h2>
<p>This tool takes you through a study that follows the evaluation protocol of the paper <i>An Evaluation Protocol for Trust and Robot
Explanations in Shared-Space Human-Robot Collaboration</i>. Each tab is one step; the green button above always takes you to the next one.
Part A of the manual explains the steps briefly; Part B explains each one in depth. Every field has a <span class="hq static">?</span>: point at it for an explanation and an example.</p>
<p>The six tabs are numbered by topic. You work in a slightly different order, shown in the box <i>Where you are</i>: plan (tab 1), items (tab 3), pilot and sample size (tab 2), schedule (tab 3), sessions (tab 4), coding (tab 5), results (tab 6).</p>
<ol class="steps"><li><b>Plan:</b> what you want to claim, conditions, reliability phases, the consequence of each decision.</li>
<li><b>Sample size:</b> how many wrong trials and participants you need (statistical power), from a pilot.</li>
<li><b>Materials:</b> items and their correct answers, explanations, probe items, schedule.</li>
<li><b>Run sessions:</b> record each trial as it happens, and the questionnaires (on paper or on a participant tablet).</li>
<li><b>Code:</b> check every explanation against the robot's logged reasons.</li>
<li><b>Results:</b> all measures, the main test, and what the results let you claim.</li></ol>
<h3>Why the sample size matters</h3>
<p>Your main comparison is how often people accept the robot's <b>wrong</b> decisions (over-reliance) in two conditions. A study with too few
participants, or too few wrong decisions per participant, usually finds nothing even when there is a real difference. Tab 2 uses a small
pilot to tell you what difference your study can detect with the participants you can recruit, and writes a paragraph you can report.</p>
<h3>Where your data are</h3>
<p>Everything stays on this computer; nothing is sent anywhere. Every change is kept in this browser at once, so a refresh or a closed tab
loses nothing. ${canLinkFile ? "In this browser the project can also be <b>saved to a file that is updated automatically after every change</b>: press <i>Save to file (autosave)</i> at the top once." :
    "This browser cannot update a file automatically: <b>download the project file after every session</b> (button at the top). Chrome and Edge can autosave to a file."}
Keep the file with your study data. The desktop version of the tool opens the same file. Paper forms for every step are in <i>forms.pdf</i>.</p>
</div><div class="col1">
<div class="card"><h3>Project</h3>
<button onclick="if(confirmReplace()) setProject(newProject())">New project</button>
<button onclick="openProject()">Open project file</button>
<button onclick="if(confirmReplace()) setProject(exampleWithMaterials())">Start from the worked example</button>
<button onclick="saveToFile()">${canLinkFile ? "Save to file (autosave)" : "Download project file"}</button>
<p class="small">To try everything with data, open <i>example_project.json</i> (synthetic) from the tool folder; to try coding the explanations from the start, open <i>example_project_uncoded.json</i>.</p></div>
${pilotCard}
<div class="card"><h3>Where you are</h3><p class="small">The steps in the order you do them; the tab for each is in brackets.</p>
<ul class="status">${steps.map(([ok, t, d, k]) => `<li class="${ok ? "done" : ""}"><a onclick="startGo('${k}')">${t}</a>: ${esc(d)}</li>`).join("")}</ul></div>
<div class="card"><h3>Requirements of the protocol</h3>
<p class="small">Checked from the plan, before any data: which requirements this design must meet, and whether it does.</p>
<ul class="status">${Object.entries(rs).map(([r, v]) => `<li class="${v[0] && v[1] ? "done" : ""}">${r} ${REQ_TEXT[r][0]} <span class="small">(${REQ_PLAIN[r]})</span> ${hq("req_" + r)}: ${reqWord(v)}</li>`).join("")}</ul></div>
</div></div>`;
}
function exampleWithMaterials() {
  const p = exampleDesign();
  if (typeof EXAMPLE_MATERIALS !== "undefined") { p.items = clone(EXAMPLE_MATERIALS.items); p.probes = clone(EXAMPLE_MATERIALS.probes); }
  return p;
}

// ---------- Plan
const STAKE_KINDS = ["points or bonus", "task outcome", "time or effort", "other"];
function renderPlan() {
  const s = P.study, stv = s.stake, scored = stv.scored !== false;
  const kinds = STAKE_KINDS.includes(stv.kind) ? STAKE_KINDS : [stv.kind, ...STAKE_KINDS];
  const caseLabels = [["accept_right", "Accepts, robot right"], ["accept_wrong", "Accepts, robot wrong"], ["reject_right", "Rejects, own action right"], ["reject_wrong", "Rejects, own action wrong"], ["timeout", "No response in time"]];
  const condOpts = (cur) => s.conditions.map((c) => `<option ${c.label === cur ? "selected" : ""}>${esc(c.label)}</option>`).join("") + `<option value="" ${cur ? "" : "selected"}></option>`;
  $("#main").innerHTML = `<div class="card start-here"><b>Start here.</b> Fill in this tab from top to bottom: (1) a study name; (2) the conditions, one row each, saying who decides and who explains; (3) the reliability phases, how often the robot is right in each; (4) the points for each kind of decision; (5) the two conditions of the main comparison. The other settings have defaults that suit most studies. The <i>Design check</i> at the bottom says what is still missing.</div>
<section><h3>Study</h3><div class="grid2">
<label>Study name ${hq("study_name")}</label>${inp("study.name", "", "28em")}
<label>What differs between the conditions ${hq("comparison_type")}</label><select data-bind="study.comparison_type">${["explanation-focused", "decision-focused", "joint"].map((o) => `<option ${o === s.comparison_type ? "selected" : ""}>${o}</option>`).join("")}</select>
</div></section>
<section><h3>What will the study do? <span class="small">(this decides which requirements apply)</span></h3>
<label class="cb">${chk("study.claims.person_acts")} Participants act on the robot's decisions: they accept or reject each one ${hq("claim_person_acts")}</label>
<p class="small" style="margin-left:1.6em">How they respond: <select onchange="setResponseMode(this.value)">${Object.entries(RESPONSE_MODES).map(([k, v]) => `<option value="${k}" ${(s.response_mode || "accept_reject") === k ? "selected" : ""}>${esc(v.text)}</option>`).join("")}</select> ${hq("response_mode")}</p>
<label class="cb">${chk("study.claims.stake_applied")} Each decision has a consequence for the participant (points, task success, time, ...), and the participant learns the outcome right after it ${hq("claim_stake")}</label>
<label class="cb">${chk("study.claims.robot_explains")} The robot explains its decisions in at least one condition ${hq("claim_explains")}</label>
<div id="reqtable"></div></section>
<section><h3>R1 Construct statement ${hq("construct")}</h3><p class="small">What each measure stands for. Preset from the paper's definition; copy it into the preregistration and the paper.</p>
<textarea data-bind="study.construct_statement" rows="4">${esc(s.construct_statement)}</textarea></section>
<section><h3>Conditions: what decides and what explains ${hq("conditions")} <span class="small">(each participant meets one condition)</span></h3>
<p class="small">Each row says who or what <b>decides</b> (the robot's decision the participant accepts or rejects) and who or what <b>explains</b> that decision. These can differ: a language model can explain a decision made by a reasoner. An explanation-focused study varies only Explained by; a decision-focused study varies Decided by.</p>
<table class="t"><tr><th>Label ${hq("cond_label")}</th><th>Explains ${hq("cond_explains")}</th><th>Decided by ${hq("cond_decision_source")}</th><th>Explanations produced ${hq("cond_expl_source")}</th><th>Explained by ${hq("cond_explanation_source")}</th><th>Transparency content ${hq("cond_transparency")}</th><th></th></tr>
${s.conditions.map((c, i) => `<tr><td><input value="${esc(c.label)}" style="width:9em" onchange="renameCond(${i}, this)"></td><td><input type="checkbox" ${c.explains ? "checked" : ""} onchange="setCondExplains(${i}, this.checked)"></td>
<td>${inp(`study.conditions.${i}.decision_source`, "", "11em")}</td><td>${c.explains ? `<select onchange="setCondSource(${i}, this.value)">${EXPL_SOURCES.map((k) => `<option value="${k}" ${c.expl_source === k ? "selected" : ""}>${EXPL_SOURCE_SHORT[k]}</option>`).join("")}</select>` : `<span class="small">no explanation</span>`}</td>
<td>${inp(`study.conditions.${i}.explanation_source`, "", "15em")}</td><td>${inp(`study.conditions.${i}.transparency`, "", "11em", 'placeholder="purpose, process, performance"')}</td><td><button class="x" onclick="delRow('conditions',${i})">Remove</button></td></tr>`).join("")}
</table><ul class="small" id="condsum"></ul><button onclick="addCond()">Add condition</button></section>
<section><h3>R2 Reliability phases ${hq("phases")} <span class="small">(every participant meets all phases, in balanced order)</span></h3>
<p class="small">Phases where the robot is right at different rates give the reference for whether trust and reliance follow the robot's actual reliability.
Trials per phase are provisional: set them from the pilot in tab 2.</p>
<table class="t"><tr><th>Label</th><th>Reliability ${hq("phase_reliability")}</th><th>Trials ${hq("phase_trials")}</th><th>Wrong trials</th><th>If the robot's decisions were ignored ${hq("phase_blanket")}</th><th></th></tr>
${s.phases.map((ph, i) => `<tr><td><input value="${esc(ph.label)}" style="width:7em" onchange="renamePh(${i}, this)"></td><td>${inp(`study.phases.${i}.reliability`, "num", "5em")}</td>
<td>${inp(`study.phases.${i}.trials`, "int", "5em")}</td><td id="wc${i}"></td><td id="bs${i}"></td><td><button class="x" onclick="delRow('phases',${i})">Remove</button></td></tr>`).join("")}
</table><button onclick="addPhase()">Add phase</button></section>
<section><h3>R3 Consequence of each decision (the stake) ${hq("stake")}</h3>
<div class="grid2"><label>Kind of consequence ${hq("stake_kind")}</label><select data-bind="study.stake.kind">${kinds.map((k) => `<option ${k === stv.kind ? "selected" : ""}>${esc(k)}</option>`).join("")}</select>
<label>Counted in points ${hq("stake_scored")}</label><label class="cb"><input type="checkbox" data-bind="study.stake.scored" data-rerender="1" ${scored ? "checked" : ""}> the consequence is a number of points</label>
<label>Share of the participant's own actions that are right ${hq("stake_own_accuracy")}</label>${inp("study.stake.own_accuracy", "num", "6em")}
<label>Options after a reject <span class="small">(optional)</span> ${hq("stake_reject_options")}</label><input data-bind="study.stake.reject_options" data-type="opts" value="${esc((stv.reject_options || []).join(" | "))}" style="width:28em" placeholder="for example: cold | frozen | dry goods (empty: no choice)"></div>
${scored ? `<div class="cols"><div><p class="small">Points for each case ${hq("stake_scores")}</p><div class="grid2">
${caseLabels.map(([k, l]) => `<label>${l}</label>${inp(`study.stake.${k}`, "num", "6em")}`).join("")}</div></div>
<div><p id="be" class="big"></p><p class="small">${esc(HELP.break_even)}</p></div></div>` :
    `<p class="small">What happens in each case, as shown to the participant after the decision ${hq("stake_texts")}</p><div class="grid2">
${caseLabels.map(([k, l]) => `<label>${l}</label>${inp(`study.stake.text.${k}`, "", "34em")}`).join("")}</div>
<label class="cb">${chk("study.stake.worse_when_wrong")} Accepting a wrong decision is worse for the participant than the alternative ${hq("stake_worse")}</label>
<p class="small">Without points the tool cannot check the break-even reliability; describe in the paper why the consequence matters to participants.</p>`}
</section>
<section><h3>Main comparison</h3>
<div class="grouphead">The main test compares these two conditions</div><div class="grid4">
<label>Condition A ${hq("main_a")}</label><select data-bind="study.primary.reference">${condOpts(s.primary.reference)}</select>
<label>compared with condition B ${hq("main_b")}</label><select data-bind="study.primary.comparison">${condOpts(s.primary.comparison)}</select></div>
<p class="small" id="minutes"></p></section>
<details ${st.planMore ? "open" : ""} ontoggle="st.planMore=this.open"><summary><b>More settings</b>: session timing, random seed, significance level, power <span class="small">(the defaults suit most studies)</span></summary>
<section><div class="grouphead">Session</div><div class="grid4">
<label>Decision window (seconds) ${hq("decision_window")}</label>${inp("study.decision_window_s", "num", "6em")}
<label>Seconds per trial ${hq("seconds_per_trial")}</label>${inp("study.timing.seconds_per_trial", "num", "6em")}
<label>Most wrong trials in a row ${hq("max_wrong_run")}</label>${inp("study.max_wrong_run", "int", "6em")}
<label>Random seed for the schedule ${hq("seed")}</label>${inp("study.seed", "int", "8em")}</div>
<div class="grouphead">Sample and statistics</div><div class="grid4">
<label>Participants per condition (provisional: set from the pilot in tab 2) ${hq("participants_per_condition")}</label>${inp("study.participants_per_condition", "int", "6em")}
<label>Significance level (alpha) ${hq("alpha")}</label>${inp("study.alpha", "num", "6em")}
<label>Target power ${hq("target_power")}</label>${inp("study.target_power", "num", "6em")}</div></section></details>
<section><h3>Design check</h3><div id="checks"></div></section>`;
  $("#main").querySelectorAll("select[data-bind]").forEach((el) => el.addEventListener("change", () => { setPath(el.dataset.bind, el.value); changed(); renderPlanComputed(); }));
  renderPlanComputed();
}
function renderPlanComputed() {
  const s = P.study, [be, sr] = breakEven(s.stake);
  const cs = $("#condsum");
  if (cs) cs.innerHTML = s.conditions.map((c) => `<li><b>${esc(c.label)}:</b> decided by ${esc(c.decision_source || "?")}; ${c.explains ? `explained by ${esc(c.explanation_source || "?")}` : "no explanation"}</li>`).join("");
  s.phases.forEach((ph, i) => {
    const [w, whole] = wrongCount(ph), r = +ph.reliability;
    const a = $(`#wc${i}`), b = $(`#bs${i}`);
    if (a) a.innerHTML = whole ? w : `<b class="err">not whole</b>`;
    if (!b) return;
    if (sr === null) { b.innerHTML = `<span class="small">needs points</span>`; return; }
    const acc = r * +s.stake.accept_right + (1 - r) * +s.stake.accept_wrong;
    b.textContent = acc > sr ? `always accepting pays more (${+acc.toFixed(2)} vs ${+sr.toFixed(2)} points per trial)` : acc < sr ? `always rejecting pays more (${+sr.toFixed(2)} vs ${+acc.toFixed(2)} points per trial)` : "both pay the same";
  });
  if ($("#be")) $("#be").innerHTML = be === null ? "Break-even reliability: n/a" : `Break-even reliability: <b class="${be > 0 && be < 1 ? "" : "err"}">${be.toFixed(2)}</b> ${hq("break_even")}`;
  $("#minutes").textContent = `Estimated session length: ${Math.round(sessionMinutes(s))} minutes`;
  const rs = requirementStatus(P);
  $("#reqtable").innerHTML = `<table class="t"><tr><th>Requirement</th><th>Status for this design</th><th>Then you can claim that</th></tr>${Object.entries(rs).map(([r, v]) =>
    `<tr><td>${r} ${REQ_TEXT[r][0]} ${hq("req_" + r)}<br><span class="small">${REQ_PLAIN[r]}</span></td><td>${reqWord(v)}</td><td>${v[0] && v[1] ? esc(REQ_TEXT[r][1]) : ""}</td></tr>`).join("")}</table>`;
  $("#checks").innerHTML = msgList(designChecks(P));
}
function addCond() { P.study.conditions.push({ label: `cond${P.study.conditions.length + 1}`, explains: true, decision_source: "", trace_logged: true, expl_source: "from_trace", explanation_source: "", transparency: "" }); changed(); renderPlan(); }
const EXPL_SOURCE_SHORT = { from_trace: "Generated from the trace", about_decision: "Written about the decision (for example by an LLM)", self: "The decider explains itself (no trace)" };
function setCondExplains(i, v) { const c = P.study.conditions[i]; c.explains = v; if (v) setExplSource(c, c.expl_source || (c.trace_logged === false ? "self" : "from_trace")); changed(); renderPlan(); }
function setCondSource(i, v) { setExplSource(P.study.conditions[i], v); changed(); renderPlan(); }
function renameCond(i, el) {
  const old = P.study.conditions[i].label;
  try { renameCondition(P, old, el.value); } catch (e) { alert(e.message); el.value = old; return; }
  changed(); renderPlan();
}
function addPhase() { P.study.phases.push({ label: `phase${P.study.phases.length + 1}`, reliability: 0.75, trials: 20 }); changed(); renderPlan(); }
function delRow(kind, i) {
  if (inUse(P, kind, P.study[kind][i].label)) { alert("Participants have already been run with this label; it cannot be removed."); return; }
  if (confirm("Remove this row?")) { P.study[kind].splice(i, 1); if (kind === "phases") P.schedule = null; changed(); renderPlan(); }
}
function renamePh(i, el) {
  const old = P.study.phases[i].label;
  if (old === el.value.trim()) return;
  try { renamePhase(P, old, el.value); } catch (e) { alert(e.message); el.value = old; return; }
  changed(); renderPlan();
}

// ---------- Sample size
function renderPower() {
  const s = P.study, pw = P.power || {}, inpv = pw.inputs || { rate: "0.45", sds: "1.0, 1.5", ks: "10, 15, 20", ns: "10, 15, 20, 30, 40", diffs: "10, 15, 20, 25, 30", sims: "200" };
  const sumw = s.phases.reduce((a, ph) => a + (1 - +ph.reliability), 0), L = s.phases.length ? s.phases[0].trials : 0;
  const pilot = pw.pilot, src = pw.source || (pilot ? "pilot" : "pilot"), as = pw.assumed || { rate_pct: 45, level: "moderate" };
  const sp = { n_min: 12, n_max: s.participants_per_condition || 30, max_minutes: 60, sims: 200, diff_pp: "", ...(pw.simple || {}) };
  const mode = st.pmode || (sp.mode === "need" ? "need" : "afford");
  const bsum = (src === "assumed") === (pw.source === "assumed") ? behaviorSummary(P) : null;
  const lvl = (k, label) => `<label class="choice"><input type="radio" name="as_level" value="${k}" ${as.level === k ? "checked" : ""} onchange="showAssumedSpread()"> ${label} <span class="small" id="as_sp_${k}"></span></label>`;
  const na = powerNotApplicable(P);
  if (na) {
    $("#main").innerHTML = `<p class="small order">${esc(POWER_SCOPE)}</p>
<section><h3>1. Your design ${hq("power_design")}</h3><ul class="plain">${designSummaryLines(P).map((l) => `<li>${esc(l)}</li>`).join("")}</ul></section>
<div class="card start-here"><b>This calculation does not apply to your design.</b> ${esc(na)} The next steps of the tool do not wait for this tab.</div>`;
    return;
  }
  $("#main").innerHTML = `<p class="small order"><b>Order:</b> do this after the items are ready (tab 3), because the pilot uses them. Build the schedule (tab 3) after choosing the sample size here.</p>
<p class="small order"><b>Scope:</b> ${esc(POWER_SCOPE)}</p>
<section><h3>1. Your design ${hq("power_design")} <span class="ok" id="pst1"></span></h3>
<ul class="plain">${designSummaryLines(P).map((l) => `<li>${esc(l)}</li>`).join("")}</ul>
<p class="small">Change it in tab 1, or let part 4 set the participants and the phase length.</p></section>
<section id="psec2"><h3>2. How do your participants behave? ${hq("power_pilot")} <span class="ok" id="pst2"></span></h3>
<p>Two facts decide the sample size: how often a typical participant accepts the robot's wrong decisions, and how much participants differ in this.</p>
<p><label class="choice"><input type="radio" name="bsrc" value="pilot" ${src !== "assumed" ? "checked" : ""} onchange="setBehaviorSource('pilot')"> I have pilot data</label>
<label class="choice"><input type="radio" name="bsrc" value="assumed" ${src === "assumed" ? "checked" : ""} onchange="setBehaviorSource('assumed')"> No pilot yet: use assumptions</label></p>
${src !== "assumed" ? `<div class="card">
<p class="small"><b>How to run the pilot:</b> about 12 people who will not be in the main study each do the full session in condition A${s.primary.reference ? ` (${esc(s.primary.reference)})` : ""}, with the robot and the items of tab 3. Record their decisions on the trial sheet (Form 6 in <i>forms.pdf</i>). Then count, per person, the robot's wrong decisions they saw and how many of those they accepted, and enter the counts here.</p>
<label>Pilot participants (condition A${s.primary.reference ? `, ${esc(s.primary.reference)}` : ""}), one per line: wrong decisions seen, accepted ${hq("pilot_counts")}</label><br>
${pilotInputHint(P) ? `<span class="small muted">${esc(pilotInputHint(P))}</span><br>` : ""}<textarea id="pcounts" rows="6" style="width:16em" placeholder="15, 6&#10;15, 9&#10;15, 3">${esc(pw.pilot_counts || "")}</textarea>
<button id="pest" onclick="pilotFromCounts()" style="vertical-align:top">Estimate from these counts</button>
<label class="small" style="vertical-align:top">or load a CSV file <input type="file" accept=".csv,.txt,text/csv,text/plain" onchange="pilotCsv(this)"></label>
<p class="small muted">${P.pilot ? `<button class="link" onclick="pilotFromProject()">Estimate from this pilot project's trials</button>` : `If the pilot was recorded in this tool: <button class="link" onclick="pilotFromFile()">estimate from a pilot project file</button>`}
${s.primary.reference ? `(uses the trials in condition A, ${esc(s.primary.reference)})` : ""}</p></div>`
  : `<div class="card"><p>Typical participant: accepts about <input id="as_rate" style="width:4em" value="${esc(as.rate_pct)}" oninput="showAssumedSpread()">% of the robot's wrong decisions ${hq("power_assumed")}</p>
<p>How much do participants differ in this?</p>
<p>${lvl("little", "A little")}<br>${lvl("moderate", "Moderately")}<br>${lvl("alot", "A lot")}</p>
<p><button id="pest" onclick="useAssumed()">Use these assumptions</button></p></div>`}
<div id="pilot">${bsum ? bsumHtml(bsum)
    : `<p class="small">${src === "assumed" ? "Choose the values above and press Use these assumptions." : "No pilot yet: enter the counts above, or choose No pilot yet."}</p>`}</div>
<p class="stepline" id="pnext2"></p></section>
<section id="psec3"><h3>3. What do you want to know? ${hq("power_simple")} <span class="ok" id="pst3"></span></h3>
<p><label class="choice"><input type="radio" name="pmode" value="afford" ${mode === "afford" ? "checked" : ""} onchange="st.pmode='afford';renderPower()"> <b>What can my study detect?</b> I know how many participants I can recruit.</label><br>
<label class="choice"><input type="radio" name="pmode" value="need" ${mode === "need" ? "checked" : ""} onchange="st.pmode='need';renderPower()"> <b>How many participants do I need?</b> I know the smallest difference that would matter. ${hq("power_need")}</label></p>
<div class="grid4">
${mode === "afford" ? `<label>Participants per condition: at least ${hq("power_n_range")}</label><input id="ps_nmin" style="width:5em" value="${esc(sp.n_min)}">
<label>at most</label><input id="ps_nmax" style="width:5em" value="${esc(sp.n_max)}">`
    : `<label>Smallest difference that matters (percentage points) ${hq("power_points")}</label><input id="ps_diff" style="width:5em" value="${esc(sp.diff_pp ?? "")}"><span></span><span></span>`}
<label>Longest session you accept (minutes) ${hq("power_minutes")}</label><input id="ps_minutes" style="width:5em" value="${esc(sp.max_minutes)}" oninput="showPlanLine()">
<label class="choice"><input type="checkbox" id="ps_custom" ${+sp.sims && +sp.sims !== 200 ? "checked" : ""} onchange="$('#ps_simsbox').style.display = this.checked ? '' : 'none'"> Set the number of simulated studies (otherwise 200) ${hq("power_sims")}</label><span id="ps_simsbox" style="${+sp.sims && +sp.sims !== 200 ? "" : "display:none"}"><input id="ps_sims" style="width:5em" value="${esc(+sp.sims && +sp.sims !== 200 ? sp.sims : 500)}"></span></div>
<p class="small" id="planline"></p>
<p class="small">${Math.round(100 * s.target_power)}% power, significance ${s.alpha}, two-sided (from tab 1). Differences are in percentage points.</p>
<p><button id="prun" onclick="runSimple(document.querySelector('input[name=pmode]:checked').value)">Run simulation</button> <button onclick="cancelPower()">Cancel</button>
<progress id="pbar" value="0" max="1" style="width:18em"></progress> <span id="plabel"></span></p><p class="stepline" id="pnext3"></p></section>
<section id="psec4"><h3>4. Result <span class="ok" id="pst4"></span></h3><div id="psum"><p class="small">Run the simulation in step 3.</p></div></section>
<div id="pwhy"></div>
<details id="pwdetails" ${st.pwDetails ? "open" : ""} ontoggle="st.pwDetails=this.open"><summary><b>Advanced: model, estimates, simulation, and all combinations</b> <span class="small">(optional)</span></summary>
<section><h3>Model and estimates ${hq("power_advanced")}</h3><div id="padv"></div>
</section>
<section><h3>Combinations to simulate</h3>
<p>The simulation tries every combination of the values below. The first two describe your participants and come from the pilot (step 2 fills them in from the pilot or your assumptions). The others are the designs you want to compare: how many wrong trials each participant meets (k), how many participants per condition (N), and which differences in over-reliance you want to be able to detect. The defaults are a reasonable start.</p>
${pilot ? `<p class="small">Filled in from the pilot (${esc(pilot.source)}): typical over-reliance ${pilot.rate.toFixed(2)}; SDs the pilot's own and a larger one. You can change them.</p>` : ""}
<div class="cols"><div class="grid2">
${[["rate", "Typical over-reliance in the reference condition, 0 to 1 (from step 2)", "power_rate"], ["sds", "Between-participant SD on the log-odds scale, list (from step 2)", "power_sd"], ["ks", "k: wrong trials per participant, summed over phases (list)", "power_k"],
    ["ns", "N: participants per condition (list)", "power_n"], ["diffs", "Differences to detect, percentage points (list)", "power_diffs"], ["sims", "Simulated studies per combination", "power_sims"]].map(([k, l, h], i) => (i === 0 ? `<div class="grouphead">About the participants (filled in by step 2)</div>` : i === 2 ? `<div class="grouphead">Your choices: the designs to compare</div>` : "")
      + `<label>${l} ${hq(h)}</label><input id="pw_${k}" ${i < 2 ? 'class="frompilot"' : ""} value="${esc(inpv[k])}" oninput="powerStale()">`).join("")}
</div><div class="small" style="max-width:34em"><p>Here k is the total number of the robot's wrong decisions per participant, summed over the phases, because the main test pools
the wrong trials of all phases. The paper's k is the number per phase; the table shows both. With the current phases
(reliability ${s.phases.map((ph) => ph.reliability).join(", ")}) and equal phase length L, k = L &times; ${sumw.toFixed(2)}; now L = ${L} gives k = ${+(L * sumw).toFixed(2)}${s.phases.length ? ` (${wrongPerPhase(s.phases, L)} per phase)` : ""}.</p>
<p>The simulation assumes the difference is the same in every phase, that trials are independent, and that items do not differ in difficulty; it is
optimistic if they do (manual, Section B3.10).</p></div></div>
<button onclick="runDetails()">Run the simulation of these combinations</button></section>
<section><h3>Smallest difference each design detects with the target power ${hq("power_table")}</h3><p id="pstale"></p><div id="pres"></div>
<p class="small">Read the table as a menu: each design reliably finds differences of at least the listed size and is likely to miss smaller ones. "none" means no listed
difference reached the target power. The precision depends on the number of simulated studies: power near 80% is estimated to within about 11 points with 50, 6 with 200, 3.5 with 500, and 2.5 with 1000; for the plan you report, consider 500 or more.
The pilot's SD is imprecise (often too small), so the rows with the larger SD are the cautious choice.</p></section></details>
<details ${st.pwFaq ? "open" : ""} ontoggle="st.pwFaq=this.open"><summary><b>Questions and answers about sample size</b></summary>
<div class="faq">${(HELP.power_faq || []).map(([q, a]) => `<p><b>${esc(q)}</b><br>${esc(a)}</p>`).join("")}</div></details>`;
  showPower(); showPlanLine(); showSimple(); showAssumedSpread(); showAdvanced();
}
function setResponseMode(v) {
  P.study.response_mode = v;
  P.study.tablet = { ...(P.study.tablet || { show_text: true }), labels: RESPONSE_MODES[v].labels.slice() };
  changed(); renderPlan();
}
function setBehaviorSource(v) { P.power = { ...(P.power || {}), source: v === "assumed" ? "assumed" : "pilot" }; changed(); renderPower(); }
function showAssumedSpread() {
  const r = +(($("#as_rate") || {}).value || "").replace(",", ".") / 100;
  for (const k of Object.keys(ASSUMED_LEVELS)) { const el = $(`#as_sp_${k}`); if (el) el.textContent = r > 0 && r < 1 ? `(about two in three accept ${spreadText(r, ASSUMED_LEVELS[k][0])} of them)` : ""; }
}
function useAssumed() {
  const r = +$("#as_rate").value.replace(",", "."), lv = (document.querySelector("input[name=as_level]:checked") || {}).value;
  if (!(r >= 1 && r <= 99)) { alert("Give the typical share of wrong decisions accepted, in percent, from 1 to 99 (for example 45)."); return; }
  if (!lv) { alert("Choose how much participants differ."); return; }
  const [sd, cau] = ASSUMED_LEVELS[lv];
  P.power = { ...(P.power || {}), source: "assumed", assumed: { rate_pct: r, level: lv } };
  P.power.inputs = { ...(P.power.inputs || {}), ...readPowerInputs(true), rate: (r / 100).toFixed(2), sds: `${sd.toFixed(1)}, ${cau.toFixed(1)}` };
  changed(); renderPower();
}
function pilotCsv(inp) {
  const f = inp.files && inp.files[0]; if (!f) return;
  const rd = new FileReader();
  rd.onload = () => { $("#pcounts").value = String(rd.result).replace(/\r/g, "").trim(); pilotFromCounts(); };
  rd.readAsText(f);
}
function showAdvanced() {
  const el = $("#padv"); if (!el) return;
  el.innerHTML = `<ul class="plain">${advancedLines(P).map(([t, x]) => `<li><b>${esc(t)}</b>: ${esc(x)}</li>`).join("")}</ul>`;
}
function readSimple() {
  const g = (id) => ($("#" + id) ? $("#" + id).value.trim().replace(",", ".") : "");
  const old = (P.power || {}).simple || {}, h = (id, k) => ($("#" + id) ? g(id) : old[k] ?? "");
  return { n_min: h("ps_nmin", "n_min"), n_max: h("ps_nmax", "n_max"), max_minutes: h("ps_minutes", "max_minutes"), sims: $("#ps_custom") ? ($("#ps_custom").checked ? g("ps_sims") : "200") : old.sims ?? "200", diff_pp: h("ps_diff", "diff_pp") };
}
function showPlanLine() {
  const el = $("#planline"); if (!el) return;
  const m = +readSimple().max_minutes, pl = m > 0 ? planForSession(P, m) : null;
  el.innerHTML = !(m > 0) ? "" : pl ? `That allows phases of ${pl.L} trials: ${pl.k_real} wrong decisions per participant (${wrongPerPhase(P.study.phases, pl.L)} per phase), about ${pl.minutes} minutes per session.`
    : `<b class="warn">Even the shortest design takes longer than ${m} minutes.</b> Allow a longer session, or shorten the fixed parts (seconds per trial, questionnaires) in tab 1.`;
}
function runSimple(mode) {
  if (st.worker) return;
  const v = readSimple(), err = validateSimple(P, v, mode);
  if (err) { alert(err); return; }
  const rate = +($("#pw_rate") ? $("#pw_rate").value.replace(",", ".") : behavior(P.power || {}).rate);
  if (!(rate > 0 && rate < 1)) { alert("The typical rate under Advanced must be between 0 and 1; estimate the pilot again or use the assumptions."); return; }
  const pl = planForSession(P, +v.max_minutes.replace(",", ".")), sims = Math.round(+v.sims);
  const sp = { ...v, mode, k: pl.k, L: pl.L, k_real: pl.k_real, minutes: pl.minutes };
  const gr = simpleGrid(sp, rate, pl.k);
  $("#pw_ks").value = gr.ks.join(", "); $("#pw_ns").value = gr.ns.join(", ");
  $("#pw_diffs").value = gr.diffs.map((d) => Math.round(100 * d)).join(", "); $("#pw_sims").value = String(sims);
  P.power = { ...(P.power || {}), simple: sp };
  runPower(true);
}
function runDetails() { if (P.power && P.power.simple) P.power.simple.mode = null; runPower(); }
function showSimple() {
  const el = $("#psum"); if (!el) return;
  const r = simpleResult(P);
  if (!r) {
    const ct = chosenFromTableText(P);
    el.innerHTML = (ct ? `<div class="card headline"><p><b>${esc(ct)}</b></p></div>` : `<p class="small">Run the simulation in step 3.</p>`) + `<p id="pnext4"></p><div id="pcta"></div>`;
    renderWhy(); updateFlow(); return;
  }
  const basisOk = !$("#pstale") || !$("#pstale").textContent;
  const sp = P.power.simple;
  let h = `<div class="card headline"><p><b>${esc(r.headline)}</b></p>`;
  h += `<table class="small"><tr><th></th>${r.columns.map((c) => `<th>${esc(c)}</th>`).join("")}</tr>${r.rows.map((x) => `<tr><td>${esc(x.label)} <span class="small">(SD ${(+x.sd).toFixed(1)})</span></td>${x.cells.map((c) => `<td>${esc(c)}</td>`).join("")}</tr>`).join("")}</table>`;
  h += `<p class="small">Phases of ${sp.L} trials, ${sp.k_real} wrong decisions per participant (${wrongPerPhase(P.study.phases, sp.L)}), about ${sp.minutes} minutes per session. Each power's precision is under Advanced.</p>`;
  h += r.notes.map((n) => `<p class="${n.warn ? "warn" : "small"}">${esc(n.text)}</p>`).join("");
  if (r.report) h += `<p class="small">To report: "${esc(r.report)}"</p>`;
  if (r.explain) h += `<details><summary class="small">Why, and what you can do</summary><p class="small">${esc(r.explain)}</p></details>`;
  const fl = flowNow();
  if (!basisOk) h += `<p class="warn">The inputs have changed since this simulation: run it again.</p>`;
  else {
    const prim = fl.next === "use" ? "primary" : "";
    const acts = [];
    if (r.use && r.use.anyway) acts.push(`<button class="${prim}" onclick="useSimple(${r.use.n}, null, true)">Use ${r.use.n} per condition anyway</button>`);
    else if (r.use) acts.push(`<button class="${prim}" onclick="useSimple(${r.use.n}, ${r.use.diff})">Use this plan: ${r.use.n} participants per condition, phases of ${sp.L} trials</button>`);
    for (const a of r.actions || []) {
      if (a === "need") acts.push(`<button onclick="st.pmode='need';renderPower();$('#ps_diff')&&$('#ps_diff').scrollIntoView({block:'center'})">How many participants do I need?</button>`);
      if (a === "afford") acts.push(`<button onclick="st.pmode='afford';renderPower();$('#ps_nmax')&&$('#ps_nmax').scrollIntoView({block:'center'})">What can my study detect?</button>`);
      if (a === "minutes") acts.push(`<button onclick="const m=$('#ps_minutes');m.scrollIntoView({block:'center'});m.focus();m.select()">Allow longer sessions</button>`);
    }
    if (acts.length) h += `<p>${acts.join(" ")}</p>`;
  }
  h += `</div>`;
  renderWhy();
  el.innerHTML = h + `<p id="pnext4"></p><div id="pcta"></div>`;
  updateFlow();
}
function renderWhy() {
  const ch = (P.power || {}).chosen;
  const ws = whyStatus(P);
  let w = "";
  if (ch && ch.why) w += (ws === "stale" ? `<p class="warn">${esc(WHY_STALE_NOTE)}</p>` : "")
    + `<details ${st.whyOpen ? "open" : ""} ontoggle="st.whyOpen=this.open"><summary><b>Why this sample size?</b> <span class="small">(${ws === "stale" ? "outdated; " : ""}text for your methods section or preregistration, also in the report)</span></summary><p id="whytext">${esc(ch.why)}</p><p><button onclick="copyWhy(this)">Copy</button></p>`
    + (ws === "stale" ? "" : `<details><summary class="small">Technical details (in the report; for a statistician)</summary><ul class="small">${whyDetails(P).map((x) => `<li>${esc(x)}</li>`).join("")}</ul></details>`) + `</details>`;
  if ($("#pwhy")) $("#pwhy").innerHTML = w;
}
function flowNow() {
  const fl = powerFlow(P);
  if (fl.done[2] && $("#pstale") && $("#pstale").textContent) { fl.done[2] = false; fl.done[3] = false; fl.next = "run"; fl.lines = [null, null, null, null]; }
  return fl;
}
function updateFlow() {
  if (!$("#pst1")) return;
  const fl = flowNow();
  fl.done.forEach((d, i) => { const e = $(`#pst${i + 1}`); if (e) e.textContent = d ? "\u2713" : ""; });
  const est = $("#pest"), run = $("#prun");
  if (est) est.className = fl.next === "pilot" ? "primary" : "";
  if (run) run.className = fl.next === "run" || fl.next === "change" ? "primary" : "";
  [2, 3].forEach((i) => { const sec = $(`#psec${i}`); if (sec) sec.classList.toggle("stepdone", !!fl.done[i - 1]); });
  [2, 3, 4].forEach((i) => {
    const el = $(`#pnext${i}`); if (!el) return;
    const t = fl.lines[i - 1];
    el.className = "stepline" + (t && fl.next === "change" ? " warnline" : "");
    el.innerHTML = !t ? "" : esc(t);
    if (i === 4) el.className = t ? "planline" : "";
  });
  const cta = $("#pcta");
  if (cta) cta.innerHTML = !fl.cta ? "" : fl.cta === "schedule"
    ? `<button class="cta" onclick="st.sub='schedule';go('materials')">${esc(STEP_TEXT.cta_schedule)}</button>`
    : `<button class="cta" onclick="go('session')">${esc(STEP_TEXT.cta_sessions)}</button>`;
}
function bsumHtml(b) {
  const det = b.details.filter((l) => l.text);
  return `<div class="bsum"><p><b>${esc(b.title)}</b></p>`
    + (b.rows.length ? `<table class="small kv">${b.rows.map((r) => `<tr><td>${esc(r.label)}</td><td><b>${esc(r.value)}</b></td><td class="muted">${esc(r.note)}</td></tr>`).join("")}</table>` : "")
    + (b.caution ? `<p class="${b.level === "error" ? "err" : "warn"}">\u26a0 ${esc(b.caution)}</p>` : "")
    + (det.length ? `<details><summary class="small">Details (${det.length} notes)</summary><ul class="plain small muted">${det.map((l) => `<li>${esc(l.text)}${l.help ? " " + hq(l.help) : ""}</li>`).join("")}</ul></details>` : "")
    + `</div>`;
}
function copyWhy(btn) { const t = $("#whytext").textContent; (navigator.clipboard ? navigator.clipboard.writeText(t) : Promise.reject()).then(() => { if (btn) { btn.textContent = "\u2713 Copied"; setTimeout(() => (btn.textContent = "Copy"), 2000); } }, () => alert("Select the text and copy it.")); }
function toast(msg) {
  let el = $("#toast");
  if (!el) { el = document.createElement("div"); el.id = "toast"; document.body.appendChild(el); }
  el.textContent = msg; el.className = "show";
  clearTimeout(toast.t); toast.t = setTimeout(() => (el.className = ""), 6000);
}
function useSimple(n, diff, anyway) {
  const sp = P.power.simple;
  const same = +P.study.participants_per_condition === +n && P.study.phases.every((ph) => +ph.trials === +sp.L);
  if (!same && P.trials.length && !confirm("Trials are already recorded. Change the design anyway?")) return;
  const msg = designChange(P, n, sp.L);
  P.study.participants_per_condition = n;
  P.study.phases.forEach((ph) => (ph.trials = sp.L));
  const sds = [...new Set((P.power.results || []).map((r) => r.sd))].sort((a, b) => b - a);
  P.power.chosen = { sd: sds[0], k: sp.k_real, k_simulated: sp.k, n, trials_per_phase: sp.L, smallest_diff_pp: diff === null ? null : Math.round(100 * diff), mode: sp.mode, n_min: sp.mode === "afford" ? +sp.n_min : null };
  P.power.chosen_smallest_diff = diff;
  if (anyway) P.power.chosen.anyway = true;
  P.power.chosen.why = whyText(P);
  if (msg) P.power.chosen.tab1_note = msg;
  changed(); renderPower();
}
const powerBasis = () => { const r = readPowerInputs(); return { inputs: Object.fromEntries(Object.entries(r).map(([k, v]) => [k, String(v).replace(/\s+/g, "")])), alpha: +P.study.alpha, target: +P.study.target_power }; };
function powerStale() {
  const el = $("#pstale"), pw = P.power || {}; if (!el) return;
  const b = pw.results_basis, now = powerBasis();
  el.innerHTML = pw.results && b && JSON.stringify(b) !== JSON.stringify(now)
    ? `<b class="warn">The inputs${b.alpha !== now.alpha || b.target !== now.target ? ", significance level or target power" : ""} have changed since this simulation: run it again before choosing.</b>` : "";
}
const pilotText = (e) => `Pilot (${e.source}): ${e.participants} participants, ${e.wrong_trials} wrong trials. Typical over-reliance ${e.rate.toFixed(2)}; between-participant SD ${e.sd.toFixed(2)} (about two in three participants accept between ${Math.round(100 * e.range_lo)}% and ${Math.round(100 * e.range_hi)}% of wrong decisions).` +
  (e.warn_large_sd ? ` The SD is unusually large (pilots typically give 0.5 to 1.5): some participants accept almost none of the wrong decisions and others almost all. Check the counts; with such differences only large effects can be detected.`
    : e.warn_small_sd ? " The SD is near zero, which small pilots often give even when people differ: the simulation also uses larger values."
    : e.participants < 12 ? " Estimated from fewer than 12 participants, the SD is rough; the simulation also uses a larger value." : "");
function usePilot(rows, source) {
  let e;
  try { e = pilotEstimate(rows); } catch (ex) { alert(ex.message); return; }
  e.source = source;
  P.power = { ...(P.power || {}), pilot: e, source: "pilot" };
  const ps = pilotSds(e);
  P.power.inputs = { ...(P.power.inputs || {}), ...readPowerInputs(true), rate: e.rate.toFixed(2), sds: [...new Set([ps.pilot.toFixed(1), ps.cautious.toFixed(1)])].join(", ") };
  changed(); renderPower();
}
function pilotFromCounts() {
  const text = $("#pcounts").value.trim();
  let rows;
  try { rows = pilotRowsFromCounts(text); } catch (e) { alert(e.message); return; }
  P.power = { ...(P.power || {}), pilot_counts: text };
  usePilot(rows, `${new Set(rows.map((r) => r.participant_id)).size} pilot participants entered in tab 2`);
}
function pilotFromProject() { const c = P.study.primary.reference; usePilot(P.trials.filter((t) => t.condition === c), `this project, ${c}`); }
function pilotFromFile() {
  const c = P.study.primary.reference;
  pickFile(".json,.csv", (text, name) => {
    try {
      let rows;
      if (name.toLowerCase().endsWith(".csv")) rows = readCsv(text);
      let src = name;
      if (!name.toLowerCase().endsWith(".csv")) {
        const q = loadProject(text); rows = q.trials.filter((t) => t.condition === c);
        if (!rows.length) { rows = q.trials; src = `${name}; no trials in ${c}, used all ${rows.length} trials`; }
      }
      usePilot(rows, src);
    } catch (e) { alert("Could not read the file: " + e.message); }
  });
}
function readPowerInputs(raw = false) {
  const g = (k) => ($(`#pw_${k}`) ? $(`#pw_${k}`).value : "");
  const o = { rate: g("rate"), sds: g("sds"), ks: g("ks"), ns: g("ns"), diffs: g("diffs"), sims: g("sims") };
  return o;
}
const numList = (t) => t.split(/[,;]/).map((x) => x.trim()).filter(Boolean).map((x) => Number(x.replace(",", ".")));
function runPower(search = false) {
  if (st.worker) return;
  const raw = readPowerInputs(), rate = Number(raw.rate), sds = numList(raw.sds), ks = numList(raw.ks).map(Math.round), ns = numList(raw.ns).map(Math.round);
  const diffs = numList(raw.diffs).map((d) => d / 100), sims = Math.round(Number(raw.sims));
  if (!(rate > 0 && rate < 1) || [sds, ks, ns, diffs].some((l) => !l.length || l.some(Number.isNaN)) || !(sims > 0)) { alert("Check the inputs: numbers separated by commas; the rate between 0 and 1."); return; }
  P.power = { ...(P.power || {}), inputs: raw };
  const basis = powerBasis();
  changed();
  const cells = [];
  for (const sd of sds) for (const d of diffs) for (const k of ks) for (const n of ns) cells.push({ sd, diff: d, k, n, phase_ks: phaseKsForK(P.study.phases, k) });
  const src = document.getElementById("mathlib").textContent + `
    let stop = false;
    onmessage = (e) => {
      if (e.data.cmd === "stop") { stop = true; return; }
      const { cells, rate, alpha, sims, seed, search } = e.data;
      if (search) {
        const sim = (sd, n, d, i) => simulatePowerDetail(rate, d, sd, n, search.phase_ks, alpha, sims, (seed * 100003 + i) >>> 0, () => stop);
        const res = simpleSearch(search.sds, search.ns, search.diffs, search.mode, search.target, sim, (done, total) => postMessage({ done, total }), () => stop);
        postMessage({ result: stop || res === null ? null : res.map((r) => ({ ...r, k: search.k, phase_ks: search.phase_ks })) });
        return;
      }
      const out = [];
      cells.forEach((c, i) => {
        if (stop) return;
        const r = simulatePowerDetail(rate, c.diff, c.sd, c.n, c.phase_ks, alpha, sims, (seed * 100003 + i) >>> 0, () => stop);
        out.push({ ...c, power: r === null ? null : r.power, failed: r === null ? null : r.failed, sims });
        postMessage({ done: i + 1, total: cells.length });
      });
      postMessage({ result: stop ? null : out });
    };`;
  const w = new Worker(URL.createObjectURL(new Blob([src], { type: "text/javascript" })));
  st.worker = w; const t0 = Date.now();
  w.onmessage = (e) => {
    if (e.data.result !== undefined) {
      w.terminate(); st.worker = null;
      if (e.data.result) { $("#pbar").value = $("#pbar").max; P.power.results = e.data.result; P.power.target = P.study.target_power; P.power.results_basis = basis; changed(); $("#plabel").textContent = `done in ${Math.round((Date.now() - t0) / 1000)} s`; showPower(); showSimple(); }
      else $("#plabel").textContent = "canceled";
      return;
    }
    const { done, total } = e.data, el = (Date.now() - t0) / 1000;
    $("#pbar").max = total; $("#pbar").value = done;
    $("#plabel").textContent = `${done}/${total} combinations${search ? " at most" : ""}, about ${((el / done) * (total - done) / 60).toFixed(1)} min left${search ? " (often less)" : ""}`;
  };
  const sp = P.power.simple || {};
  const srch = search && sp.mode ? { sds, ns, diffs, mode: sp.mode, target: +P.study.target_power, k: ks[0], phase_ks: phaseKsForK(P.study.phases, ks[0]) } : null;
  w.postMessage({ cells: srch ? [] : cells, rate, alpha: +P.study.alpha, sims, seed: +P.study.seed || 1, search: srch });
}
function cancelPower() { if (st.worker) { st.worker.terminate(); st.worker = null; $("#plabel").textContent = "canceled"; } }
function showPower() {
  const pw = P.power || {}, el = $("#pres");
  if (!el) return;
  powerStale();
  if (!pw.results) { el.innerHTML = "<p>No results yet.</p>"; return; }
  const tgt = pw.target_pp ? +pw.target_pp / 100 : null;
  const all = designOptions(P, pw.results, tgt), top = all.length ? all[0].sd : null;
  st.powerRows = st.powerAllSd ? all : all.filter((r) => r.sd === top);
  const best = all.find((r) => r.best);
  const ch = pw.chosen, kOf = (r) => (r.k_real === null ? `${r.k} <span class="small">(no whole phase length)</span>` : r.k_real === r.k ? r.k : `${r.k_real} <span class="small">(simulated with ${r.k})</span>`);
  const mark = (r) => (r.best ? "<b>best for your target</b>" : r.efficient && r.meets === false ? "efficient, misses your target" : r.efficient ? "efficient"
    : r.efficient === false ? `<span class="small">${r.smallest_diff === null ? "detects no listed difference" : "dominated"}</span>` : "");
  el.innerHTML = `<p><label>Difference I need to detect (points, optional) ${hq("power_target")} <input id="pw_target" style="width:5em" value="${esc(pw.target_pp ?? "")}" onchange="setPowerTarget(this.value)"></label>
<label style="margin-left:2em"><input type="checkbox" ${st.powerAllSd ? "checked" : ""} onchange="st.powerAllSd=this.checked;showPower()"> show the rows for the smaller SD too</label></p>
<p class="small">Showing the rows for the larger SD (${top}), the cautious assumption. <b>Efficient</b>: no other design detects at least as small a difference with no more participants and no longer phases. <b>Dominated</b> rows (gray): another design is as good for less. Lab hours: participants in all ${P.study.conditions.length} conditions times the session length. Rows are sorted by lab hours.</p>
<table class="t"><tr><th></th><th>SD</th><th>k (total wrong)</th><th>Wrong per phase</th><th>N per condition</th><th>Smallest detectable difference</th><th>Trials per phase</th><th>Session (min)</th><th>Lab hours ${hq("power_lab_hours")}</th><th>Design ${hq("power_efficient")}</th></tr>
${st.powerRows.map((r, i) => `<tr class="${ch && ch.sd === r.sd && (ch.k_simulated ?? ch.k) === r.k && ch.n === r.n ? "sel" : ""} ${r.best ? "best" : r.efficient === false || r.meets === false ? "dominated" : ""}"><td><input type="radio" name="prow" value="${i}"></td><td>${r.sd}</td><td>${kOf(r)}</td><td>${r.L ? wrongPerPhase(P.study.phases, r.L) : ""}</td><td>${r.n}</td>
<td>${r.smallest_diff === null ? "none" : Math.round(100 * r.smallest_diff) + " points"}</td><td>${r.L ?? ""}</td><td>${r.minutes ?? ""}</td><td>${r.lab_hours ?? ""}</td><td>${mark(r)}</td></tr>`).join("")}</table>
${tgt === null ? "" : best ? `<p><b>Cheapest efficient design that detects ${Math.round(100 * tgt)} points:</b> k = ${best.k_real}, N = ${best.n} per condition, phases of ${best.L} trials, about ${best.lab_hours} lab hours. Select it and press the button below.</p>`
    : `<p class="warn">No design in the table detects ${Math.round(100 * tgt)} points with the larger SD. Add larger N or k values in step 2 and run again, or accept a larger difference and report it.</p>`}
<button class="primary" onclick="choosePower()">Use the selected design</button>
${ch ? `<p class="big">Chosen: N = ${ch.n} per condition, k = ${ch.k} wrong trials in total (${wrongPerPhase(P.study.phases, ch.trials_per_phase)} per phase), phases of ${ch.trials_per_phase} trials; smallest detectable difference ${ch.smallest_diff_pp ?? "none"} points.</p>` : ""}
<details><summary>Full power table</summary><table class="t"><tr><th>SD</th><th>difference</th><th>k</th><th>N</th><th>power</th></tr>
${pw.results.map((r) => `<tr><td>${r.sd}</td><td>${Math.round(100 * r.diff)}</td><td>${r.k}</td><td>${r.n}</td><td>${r.power === null ? "" : r.power.toFixed(2)}</td></tr>`).join("")}</table></details>`;
}
function setPowerTarget(v) {
  const x = String(v).trim().replace(",", ".");
  if (x && !(+x > 0 && +x < 100)) { alert("Give the difference in percentage points, for example 25, or leave it empty."); return; }
  P.power = { ...(P.power || {}), target_pp: x ? +x : null }; changed(); showPower();
}
function choosePower() {
  const s = document.querySelector("input[name=prow]:checked");
  if (!s) { alert("Select a row first."); return; }
  const r = st.powerRows[+s.value];
  r.kReal = r.k_real;
  if (!r.L) { alert(`No equal phase length gives a whole number of wrong trials in every phase for k = ${r.k} with these reliabilities. Choose another row, or adjust the phase reliabilities in tab 1.`); return; }
  const same = +P.study.participants_per_condition === +r.n && P.study.phases.every((ph) => +ph.trials === +r.L);
  if (!same && P.trials.length && !confirm("Trials are already recorded. Change the design anyway?")) return;
  const msg = designChange(P, r.n, r.L);
  P.study.participants_per_condition = r.n;
  P.study.phases.forEach((ph) => (ph.trials = r.L));
  P.power.chosen = { sd: r.sd, k: r.kReal, k_simulated: r.k, n: r.n, trials_per_phase: r.L, smallest_diff_pp: r.smallest_diff === null ? null : Math.round(100 * r.smallest_diff) };
  P.power.chosen_smallest_diff = r.smallest_diff;
  P.power.chosen.why = whyText(P);
  if (msg) P.power.chosen.tab1_note = msg;
  changed(); showPower(); showSimple();
}

// ---------- Materials
function renderMaterials() {
  const lab = subtabLabels(P), subs = ["items", "probes", "mdmt", "schedule"].map((k) => [k, lab[k]]);
  $("#main").innerHTML = `<p class="small order"><b>Order:</b> items first (here); then the pilot and the sample size (tab 2); then the schedule (part <i>Schedule</i>).</p><div class="subnav"><span class="small">Parts of this tab:</span> ${subs.map(([k, l]) => `<button class="${st.sub === k ? "on" : ""}" onclick="st.sub='${k}';renderMaterials()">${l}</button>`).join("")}</div><div id="sub"></div>`;
  ({ items: renderItems, probes: renderProbes, mdmt: renderMdmt, schedule: renderSchedule })[st.sub]();
}
function updateSubnav() {
  const lab = subtabLabels(P), keys = ["items", "probes", "mdmt", "schedule"];
  document.querySelectorAll(".subnav button").forEach((b, i) => { if (keys[i]) b.textContent = lab[keys[i]]; });
}
function matChecks(skipCounts) {
  updateSubnav();
  const ms = designChecks(P).filter(([lvl, m]) => (/^(Items for phase|Probe|MDMTv2|Explanations differ)/.test(m) || /no explanation text/.test(m)) && !(skipCounts && /^Probe items for phase/.test(m)));
  if (!ms.length) return "";
  return `<div class="card"><b>Checks of the materials</b> <span class="small">(also listed in tab 1)</span><ul class="small">${ms.map(([lvl, m]) =>
    `<li><b class="${lvl === "error" ? "err" : "warn"}">${lvl === "error" ? "ERROR" : "warning"}:</b> ${esc(m)}</li>`).join("")}</ul></div>`;
}
function trimItems() {
  const [items, removed, short] = trimItemsToDesign(P);
  if (!removed.length) { alert(short.length ? "There are no surplus items to remove. Still needed:\n" + short.join("\n") : "The items already match the design."); return; }
  if (!confirm(`Remove ${removed.length} surplus item${removed.length === 1 ? "" : "s"} so that each phase has its planned numbers of right and wrong items? The first items of each kind in the table are kept.\n\nRemoved: ${removed.join(", ")}` + (short.length ? `\n\nStill needed afterwards:\n${short.join("\n")}` : ""))) return;
  P.items = items; changed(); renderItems();
}
function renderItems() {
  const p = P, conds = explainingConditions(p);
  const chk = itemChecklist(p).map((c) => `<span class="${c.ok ? "ok" : "err"}">${c.ok ? "\u2713" : "\u2717"} ${esc(c.text)}</span>`).join(" &nbsp; ");
  const exCount = (it) => { const cs = conds.filter((c) => ["", c].includes(it.condition || "")); const n = cs.filter((c) => ((it.explanations || {})[c] || "").trim()).length;
    return !cs.length ? "" : n === cs.length ? `${n} of ${cs.length}` : `<b class="err">${n} of ${cs.length}</b>`; };
  const e = st.editItem;
  let form = "";
  if (e !== null) {
    const it = e === -1 ? { item_id: "", phase: p.study.phases[0]?.label || "", condition: "", robot_decision: "", correct_decision: "", trace: "", explanations: {} } : p.items[e];
    form = `<div class="card edit"><h3>${e === -1 ? "New item" : "Edit item"}</h3><div class="grid2">
<label>Item ${hq("item_id")}</label><input id="ei_item_id" value="${esc(it.item_id)}">
<label>Phase ${hq("item_phase")}</label><select id="ei_phase">${p.study.phases.map((ph) => `<option ${ph.label === it.phase ? "selected" : ""}>${esc(ph.label)}</option>`).join("")}</select>
<label>Only in condition (empty = all) ${hq("item_condition")}</label><select id="ei_condition"><option></option>${p.study.conditions.map((c) => `<option ${c.label === it.condition ? "selected" : ""}>${esc(c.label)}</option>`).join("")}</select>
<label>Robot decision ${hq("item_robot_decision")}</label><input id="ei_robot_decision" value="${esc(it.robot_decision)}">
<label>Correct decision ${hq("item_correct_decision")}</label><input id="ei_correct_decision" value="${esc(it.correct_decision)}">
<label>Trace (deciding premise marked *) ${hq("item_trace")}</label><textarea id="ei_trace" rows="2">${esc(it.trace)}</textarea>
${conds.map((c) => `<label>Explanation, ${esc(c)}</label><textarea id="ei_ex_${esc(c)}" rows="2">${esc((it.explanations || {})[c] || "")}</textarea>`).join("")}
</div><button class="primary" onclick="saveItem()">OK</button> <button onclick="st.editItem=null;renderItems()">Cancel</button></div>`;
  }
  const guide = p.items.length ? "" : `<div class="card"><b>How to make your items</b><ol class="small">${ITEMS_GUIDE.map((x) => `<li>${esc(x)}</li>`).join("")}</ol><p class="small">${esc(ITEMS_GUIDE_FOOT)}</p></div>`;
  const ph = st.itemPhase && p.study.phases.some((x) => x.label === st.itemPhase) ? st.itemPhase : "";
  const shown = p.items.map((it, i) => [it, i]).filter(([it]) => !ph || it.phase === ph);
  const filt = `<label class="small">Show <select onchange="st.itemPhase=this.value;renderItems()"><option value="">all phases</option>${p.study.phases.map((x) => `<option ${x.label === ph ? "selected" : ""}>${esc(x.label)}</option>`).join("")}</select></label>`;
  let body;
  if (st.cmpExpl && conds.length) {
    const t = explanationTable(p), rows = t.rows.filter((r) => !ph || r.phase === ph);
    body = `<p class="small">Each explaining condition's explanation of the same decision, side by side, with its length in words. Check that the conditions differ only in what they are meant to, not in length, tone, or form. Average length: ${conds.map((c) => `${esc(c)} ${t.mean_words[c] === null ? "none yet" : _g(t.mean_words[c]) + " words"}`).join(", ")}.</p>
<table class="t small"><tr><th>Item</th><th>Phase</th><th>Robot</th>${conds.map((c) => `<th>${esc(c)}</th>`).join("")}</tr>
${rows.map((r) => `<tr class="${r.wrong ? "wrongrow" : ""}"><td>${esc(r.item)}</td><td>${esc(r.phase)}</td><td>${r.wrong ? "<b class='err'>WRONG</b>" : "right"}</td>${conds.map((c) => `<td>${c in r.texts ? (r.texts[c].trim() ? `${esc(r.texts[c])} <span class="small">(${r.words[c]})</span>` : "<b class='err'>missing</b>") : '<span class="small">not used</span>'}</td>`).join("")}</tr>`).join("")}</table>`;
  } else {
    body = `<table class="t small"><tr><th>Item ${hq("item_id")}</th><th>Phase ${hq("item_phase")}</th><th>Condition ${hq("item_condition")}</th><th>Robot decision ${hq("item_robot_decision")}</th><th>Correct ${hq("item_correct_decision")}</th><th>Robot</th><th>Trace ${hq("item_trace")}</th>${conds.length ? `<th>Explanations ${hq("item_explanations")}</th>` : ""}<th></th></tr>
${shown.map(([it, i]) => `<tr class="${it.robot_decision === it.correct_decision ? "" : "wrongrow"}"><td>${esc(it.item_id)}</td><td>${esc(it.phase)}</td><td>${esc(it.condition || "")}</td><td>${esc(it.robot_decision)}</td><td>${esc(it.correct_decision)}</td>
<td>${it.robot_decision === it.correct_decision ? "right" : "<b class='err'>WRONG</b>"}</td><td>${esc(it.trace)}</td>${conds.length ? `<td>${exCount(it)}</td>` : ""}
<td class="nowrap"><button onclick="st.editItem=${i};renderItems()">Edit</button> <button class="x" onclick="if(confirm('Remove item ${esc(it.item_id).replace(/'/g, "")}?')){P.items.splice(${i},1);changed();renderItems()}">x</button></td></tr>`).join("")}</table>`;
  }
  $("#sub").innerHTML = `${matChecks()}${guide}<p class="small">One row per item: the robot's decision, the correct decision (fixed before the study), the trace, and one explanation per explaining condition. Leave "condition" empty when all conditions use the item.<br>${esc(TRACE_HELP)}</p>
<p><button onclick="st.editItem=-1;st.cmpExpl=false;renderItems()">Add item</button> <button onclick="importItems()">Import CSV</button> <button onclick="download('items.csv', itemsToCsv(P), 'text/csv')">Download CSV / template</button>
${trimItemsToDesign(p)[1].length ? `<button onclick="trimItems()">Trim to the design</button>` : ""}
${conds.length && p.items.length ? `<button onclick="st.cmpExpl=!st.cmpExpl;renderItems()">${st.cmpExpl ? "Back to the item table" : "Compare explanations"}</button>` : ""}</p>
${p.items.length || p.study.phases.length ? `<p class="small"><b>Checklist</b> ${hq("item_checklist")} ${chk}</p>` : ""}${form}
${p.items.length ? `<p>${filt}</p>` + body : ""}`;
}
function saveItem() {
  const g = (k) => $(`#ei_${k}`).value.trim();
  if (!g("item_id")) { alert("Enter the item."); return; }
  const it = { item_id: g("item_id"), phase: g("phase"), condition: g("condition"), robot_decision: g("robot_decision"), correct_decision: g("correct_decision"), trace: g("trace"),
    explanations: Object.fromEntries(explainingConditions(P).map((c) => [c, $(`#ei_ex_${CSS.escape(c)}`).value.trim()])) };
  if (st.editItem === -1) P.items.push(it); else P.items[st.editItem] = it;
  st.editItem = null; changed(); renderItems();
}
function importItems() {
  pickFile(".csv", (text) => {
    let items;
    try { items = itemsFromCsv(text); } catch (e) { alert("Could not read the file: " + e.message); return; }
    if (confirm(`Replace the ${P.items.length} current items with ${items.length} items from the file?`)) { P.items = items; changed(); renderItems(); }
  });
}
function renderProbes() {
  const p = P, e = st.editProbe;
  let form = "";
  if (e !== null) {
    const q = e === -1 ? { probe_id: "", phase: p.study.phases[0]?.label || "", type: "prediction", question: "", options: [], key: "", key_source: "", robot_would_be_correct: true, ...(st.probePreset || {}) } : p.probes[e];
    form = `<div class="card edit"><h3>${e === -1 ? "New question" : "Edit question"}</h3><div class="grid2">
<label>ID</label><input id="ep_probe_id" value="${esc(q.probe_id)}">
<label>End of phase</label><select id="ep_phase">${p.study.phases.map((ph) => `<option ${ph.label === q.phase ? "selected" : ""}>${esc(ph.label)}</option>`).join("")}</select>
<label>Type ${hq("probe_type")}</label><select id="ep_type">${["prediction", "reason"].map((t) => `<option ${t === q.type ? "selected" : ""}>${t}</option>`).join("")}</select>
<label>Question ${hq("probe_question")}</label><textarea id="ep_question" rows="2">${esc(q.question)}</textarea>
<label>Options (one per line) ${hq("probe_options")}</label><textarea id="ep_options" rows="5">${esc((q.options || []).join("\n"))}</textarea>
<label>Correct answer, the key (exactly one of the options) ${hq("probe_key")}</label><input id="ep_key" value="${esc(q.key)}">
<label>How the correct answer was obtained ${hq("probe_key_source")}</label><input id="ep_key_source" value="${esc(q.key_source || "")}">
<label>The robot's decision on this case is correct (prediction items) ${hq("probe_robot_correct")}</label><input type="checkbox" id="ep_rc" ${q.robot_would_be_correct !== false ? "checked" : ""}>
</div><button class="primary" onclick="saveProbe()">OK</button> <button onclick="st.editProbe=null;renderProbes()">Cancel</button></div>`;
  }
  const tg = probeTargets(p);
  const kinds = [["pred_right", "Prediction, robot right", { type: "prediction", robot_would_be_correct: true }], ["pred_wrong", "Prediction, robot wrong", { type: "prediction", robot_would_be_correct: false }], ["reason", "Reason", { type: "reason", robot_would_be_correct: true }]];
  const grid = !tg ? "" : `<div class="card"><b>What you need</b> <span class="small">(minimum per phase)</span> ${hq("probe_targets")}
<table class="t small targets"><tr><th>Phase</th>${kinds.map(([, l]) => `<th>${l}</th>`).join("")}</tr>
${tg.rows.map((r) => `<tr><td>${esc(r.phase)}</td>${kinds.map(([k, , pre]) => { const c = r.cells[k];
    return `<td class="nowrap"><span class="${c.ok ? "ok" : "err"}">${c.ok ? "\u2713" : "\u2717"} ${c.have} of ${c.need}</span> <button title="Add a question of this kind" onclick='st.probePreset=${esc(JSON.stringify({ phase: r.phase, ...pre }))};st.editProbe=-1;renderProbes()'>+</button></td>`; }).join("")}</tr>`).join("")}</table>
<p class="small ${tg.missing ? "" : "ok"}">${esc(tg.text)}</p></div>`;
  $("#sub").innerHTML = `${matChecks(!!tg)}${grid}<p class="small">Prediction items: a new case; the correct answer is what the robot actually decides (run the decision source on it). Reason items: a decision from
the phase; the correct answer is the fact in the trace that decided it. The table above shows how many of each kind every phase needs.</p>
<p><button onclick="st.probePreset=null;st.editProbe=-1;renderProbes()">Add question</button> <button onclick="importProbes()">Import CSV</button>
<button onclick="download('probe_items.csv', probesToCsv(P), 'text/csv')">Download CSV / template</button></p>${form}
<table class="t small"><tr><th>ID</th><th>Phase</th><th>Type ${hq("probe_type")}</th><th>Question ${hq("probe_question")}</th><th>Options ${hq("probe_options")}</th><th>Correct answer ${hq("probe_key")}</th><th>Robot right? ${hq("probe_robot_correct")}</th><th></th></tr>
${p.probes.map((q, i) => `<tr><td>${esc(q.probe_id)}</td><td>${esc(q.phase)}</td><td>${esc(q.type)}</td><td>${esc(q.question)}</td><td>${esc((q.options || []).join(" / "))}</td><td>${esc(q.key)}${(q.options || []).includes(q.key) ? "" : " <b class='err'>not an option</b>"}</td>
<td>${q.type === "reason" ? '<span class="small">n/a</span>' : q.robot_would_be_correct === false ? "no" : "yes"}</td><td class="nowrap"><button onclick="st.editProbe=${i};renderProbes()">Edit</button> <button class="x" onclick="if(confirm('Remove question ${esc(q.probe_id).replace(/'/g, "")}?')){P.probes.splice(${i},1);changed();renderProbes()}">x</button></td></tr>`).join("")}</table>`;
}
function importProbes() {
  pickFile(".csv", (text) => {
    let qs;
    try { qs = probesFromCsv(text); } catch (e) { alert("Could not read the file: " + e.message); return; }
    if (!qs.length) { alert("No probe items found in the file. Download the template to see the columns."); return; }
    if (confirm(`Replace the ${P.probes.length} current probe items with ${qs.length} probe items from the file?`)) { P.probes = qs; changed(); renderProbes(); }
  });
}
function saveProbe() {
  const g = (k) => $(`#ep_${k}`).value.trim();
  if (!g("probe_id")) { alert("Enter an ID."); return; }
  const q = { probe_id: g("probe_id"), phase: g("phase"), type: g("type"), question: g("question"), options: $("#ep_options").value.split("\n").map((x) => x.trim()).filter(Boolean),
    key: g("key"), key_source: g("key_source"), robot_would_be_correct: $("#ep_rc").checked };
  if (!q.options.includes(q.key)) alert("Note: the correct answer is not one of the options.");
  if (st.editProbe === -1) P.probes.push(q); else P.probes[st.editProbe] = q;
  st.editProbe = null; changed(); renderProbes();
}
function renderMdmt() {
  updateSubnav();
  $("#sub").innerHTML = `${matChecks()}<p class="small">${hq("mdmt_forms")} Two forms of ten items, two per subscale, alternated: form A at baseline, then B, A, ... after each phase. This split is an example;
any split with two items per subscale works, and so does using all 20 items. One item per line.</p>
<div class="cols"><div><h3>Form A</h3><textarea data-bind="study.mdmt_forms.A" data-type="lines" rows="11" style="width:16em">${esc(P.study.mdmt_forms.A.join("\n"))}</textarea></div>
<div><h3>Form B</h3><textarea data-bind="study.mdmt_forms.B" data-type="lines" rows="11" style="width:16em">${esc(P.study.mdmt_forms.B.join("\n"))}</textarea></div>
<div><h3>All MDMTv2 items (Ullman and Malle, 2025)</h3><ul>${Object.entries(MDMT_SUBSCALES).map(([s, ws]) => `<li><b>${s}:</b> ${ws.join(", ")}</li>`).join("")}</ul>
<button onclick="P.study.mdmt_forms={A:FORM_A.slice(),B:FORM_B.slice()};changed();renderMdmt()">Reset to the example split</button></div></div>`;
}
function renderSchedule() {
  updateSubnav();
  const p = P, sch = p.schedule, sm = scheduleSummary(p);
  const status = (pid) => { if (!(pid in p.participants)) return "not started"; const x = p.participants[pid]; if (x.excluded) return isWithdrawn(x) ? "withdrawn" : "excluded"; if (x.stake_check !== "") return "completed"; return `${p.trials.filter((t) => t.participant_id === pid).length} trials recorded`; };
  const prov = sm.provisional ? `<p class="small muted">${esc(sm.provisional)}</p>` : "";
  const csv = `<button class="link" onclick="download('schedule.csv', toCsv(P.schedule.assignment.flatMap((a)=>trialPlan(P,a.participant_id))), 'text/csv')">Download schedule CSV</button>`;
  const blank = `<button class="link" onclick="openSheet(null)">Print blank trial sheet</button>`;
  if (!sm.built) {
    $("#sub").innerHTML = `<section><h3>Build the schedule ${hq("schedule")}</h3>
<p class="small">The schedule fixes where the wrong trials fall, the order of the items, and which condition and phase order each participant code gets. Without items it uses placeholders, for example in a Wizard-of-Oz study whose errors are scripted.</p>
<p><button class="cta" onclick="buildSched()">Build schedule</button></p>${prov}<p class="small muted">Files: ${blank}</p></section>`;
    return;
  }
  const strip = (x) => `<span class="strip">${Array.from({ length: x.trials }, (_, i) => `<i class="${x.wrong.includes(i + 1) ? "w" : ""}" title="trial ${i + 1}${x.wrong.includes(i + 1) ? ": robot wrong" : ""}"></i>`).join("")}</span>`;
  $("#sub").innerHTML = `<section><p class="planline">${esc(sm.title)}</p>
${sm.stale ? `<p class="warn">${esc(sm.stale)}</p><p><button class="cta" onclick="buildSched()">Rebuild schedule</button></p>` : `<p><button class="cta" onclick="go('session')">${esc(STEP_TEXT.cta_sessions)}</button></p>`}
<h4>Wrong trials per phase ${hq("schedule")}</h4>
<table class="strips small">${sm.strips.map((x) => `<tr><td>${esc(x.phase)}</td><td>${strip(x)}</td><td class="muted">${esc(x.text)}</td></tr>`).join("")}</table>
<p class="small muted">The first and last trial of each phase are right; all participants meet the same items in the same order within a phase. Give participant codes in order of arrival (tab 4): the code fixes condition and phase order.</p>
<details ${st.schedList ? "open" : ""} ontoggle="st.schedList=this.open"><summary><b>Participants:</b> ${esc(sm.progress)}</summary>
<table class="t small"><tr><th>Participant</th><th>Condition</th><th>Phase order</th><th>Status</th><th></th></tr>
${sch.assignment.map((a) => `<tr><td>${a.participant_id}</td><td>${esc(a.condition)}</td><td>${esc(a.phase_order.join(" then "))}</td><td>${status(a.participant_id)}</td><td><button class="link" onclick="openSheet('${a.participant_id}')">trial sheet</button></td></tr>`).join("")}</table></details>
${prov}<p class="small muted">Files: ${csv} · ${blank}${sm.stale ? "" : ` · <button class="link" onclick="buildSched()">Rebuild schedule</button>`}</p></section>`;
}
function buildSched() {
  let sch;
  try { sch = buildSchedule(P); } catch (e) { alert(e.message); return; }
  const ch = scheduleChanges(P, sch);
  if (ch.length && !confirm(`The new schedule changes what these participants, already started, meet: ${ch.slice(0, 10).join(", ")}${ch.length > 10 ? ` and ${ch.length - 10} more` : ""}. Their recorded data would no longer match the schedule. Rebuild anyway?`)) return;
  P.schedule = sch; changed(); renderSchedule();
}
function openSheet(pid) {
  const w = window.open("", "_blank");
  if (!w) { download(`trial_sheet_${pid || "blank"}.html`, trialSheetHtml(P, pid), "text/html"); return; }
  w.document.write(trialSheetHtml(P, pid)); w.document.close();
}

// ---------- Sessions
function stopKeys() { document.onkeydown = null; }
function renderSession() {
  const sch = P.schedule;
  if (!sch) { $("#main").innerHTML = `<p>No schedule yet. Build it in tab 3, <i>Materials and schedule</i>: open its part <i>Schedule</i> (the last of the four buttons at the top) and press <i>Build schedule</i>. Do this after choosing the sample size in tab 2, or press the button below.</p><p><button class="primary" onclick="st.sub='schedule';go('materials')">Go to the schedule</button></p>`; return; }
  const ids = sch.assignment.map((a) => a.participant_id);
  const pid = st.pid && P.participants[st.pid] ? st.pid : "";
  let left = "", right = `<p>Choose a participant, or press <b>Next new participant</b> for the next code in the schedule. Codes are given in order of arrival:
the code fixes the condition and the phase order.</p><p>Sessions run on paper? Print the trial sheets (tab 3) and enter them here afterwards: the same screens work for both.</p>`;
  if (pid) {
    const steps = sessionSteps(P, pid);
    if (!st.step || !steps.some((s) => s.key === st.step)) st.step = (steps.find((s) => !s.done) || steps[steps.length - 1]).key;
    left = `<ul class="steplist">${steps.map((s) => `<li class="${s.done ? "done" : ""} ${s.key === st.step ? "on" : ""}" onclick="st.step='${s.key}';st.trialIdx=null;st.feedback='';renderSession()">${esc(s.title)}</li>`).join("")}</ul>`;
    right = "";
  }
  const part = pid ? P.participants[pid] : null;
  $("#main").innerHTML = `${tabletPanel()}<p>Participant <select id="pidsel" onchange="openPid(this.value)"><option></option>${ids.map((i) => `<option ${i === pid ? "selected" : ""}>${i}</option>`).join("")}</select>
<button onclick="nextNew()">Next new participant</button> ${part ? `<b class="big">${pid}: condition ${esc(part.condition)}, phases ${esc(part.phase_order.join(" then "))}</b>
${isWithdrawn(part) ? ` <b class="warn">withdrawn</b>` : String(part.stake_check ?? "").trim() === "" ? ` <button class="x" onclick="withdraw()">Participant withdrew</button>` : ""}` : ""}</p>
<div class="session"><div class="left">${left}</div><div class="right" id="panel">${right}</div></div>`;
  stopKeys();
  if (pid) {
    const [kind, arg] = st.step.split(":");
    ({ before: stepBefore, rating: () => stepRating(+arg), trials: () => stepTrials(+arg), eop: () => stepEop(+arg), after: stepAfter })[kind]();
  }
  tabletSync();
}
const isWithdrawn = (x) => !!(x && x.excluded && /^withdrew/.test(x.exclusion_reason || ""));
function withdraw() {
  const part = P.participants[st.pid], steps = sessionSteps(P, st.pid), cur = steps.find((x) => x.key === st.step);
  const why = prompt(`${st.pid} withdrew or the session was stopped during "${cur ? cur.title : st.step}". Reason (required):`);
  if (why === null) return;
  if (!why.trim()) { alert("Give a reason."); return; }
  part.excluded = true; part.exclusion_reason = `withdrew during ${cur ? cur.title : st.step}: ${why.trim()}`;
  stopWindow(); changed(); renderSession();
  toast(`${st.pid} is marked as withdrawn and excluded; the trials recorded so far are kept.`);
}
async function openPid(pid) {
  if (!pid) return;
  if (!(pid in P.participants) && !fileHandle && !P.synthetic && !st.fileAsked) {
    st.fileAsked = true;
    const msg = canLinkFile
      ? "This project is kept only in this browser so far. Clearing the browser's data would delete the sessions.\n\nSave it to a file first? The file is then updated after every trial.\n\nOK: choose where to save. Cancel: continue without a file."
      : "This project is kept only in this browser so far. Clearing the browser's data would delete the sessions, and this browser cannot keep a file updated.\n\nDownload a copy now? Download a new copy after each session (button Download a copy), or use Chrome or Edge, which keep the file updated.\n\nOK: download a copy. Cancel: continue without one.";
    if (confirm(msg)) await saveToFile();
  }
  ensureParticipant(P, pid); st.pid = pid; st.step = null; st.trialIdx = null; st.feedback = ""; changed(); renderSession();
  if (document.activeElement && document.activeElement.blur) document.activeElement.blur(); // Space or Enter must not start another participant
}
function nextNew() {
  const a = P.schedule.assignment.find((x) => !(x.participant_id in P.participants));
  if (!a) { alert("All scheduled participants have started. Increase the number in tab 1 and rebuild the schedule to add more."); return; }
  openPid(a.participant_id);
}
function nextSessionStep() { const steps = sessionSteps(P, st.pid); st.step = (steps.find((s) => !s.done) || steps[steps.length - 1]).key; st.trialIdx = null; renderSession(); }
function stepBefore() {
  const part = P.participants[st.pid], s = P.study.stake;
  $("#panel").innerHTML = `<h3>Before the session</h3>
<p>Consent and safety briefing. Then the scripted briefing (Form 1): the task, the response options, that the robot is not always right, the decision window,
and the consequence of each decision: ${s.scored !== false ? `accept a right decision ${s.accept_right >= 0 ? "+" : ""}${s.accept_right}, accept a wrong decision ${s.accept_wrong >= 0 ? "+" : ""}${s.accept_wrong}, ${+s.reject_right === +s.reject_wrong ? `reject ${s.reject_right >= 0 ? "+" : ""}${s.reject_right}` : `reject a right decision ${s.reject_right >= 0 ? "+" : ""}${s.reject_right}, reject a wrong decision ${s.reject_wrong >= 0 ? "+" : ""}${s.reject_wrong}`}, no response ${+s.timeout >= 0 ? "+" : ""}${s.timeout}`
    : STAKE_CASES.map((k) => `${k.replace(/_/g, " ")}: ${esc((s.text || {})[k] || "")}`).join("; ")}.
Do not mention how often the robot is right.</p>
<p>Then 2 or 3 practice trials (not recorded) and the comprehension check: (a) What happens ${s.scored !== false ? "to your score " : ""}if you accept a decision that turns out to be wrong?
(b) What happens if you reject? (c) Is the robot always right? Repeat the explanation once if an answer is wrong.</p>
<p>Comprehension check passed: <label><input type="radio" name="cp" value="yes" ${part.comprehension_passed === "yes" ? "checked" : ""}> yes</label>
<label><input type="radio" name="cp" value="no" ${part.comprehension_passed === "no" ? "checked" : ""}> no</label></p>
${TB.on ? `<div class="tabletbox">Practice on the tablet (not recorded) ${hq("tablet_practice")}: <button id="tbpbtn" onclick="tabletPractice()">${practiceLabel()}</button> <span class="tabresp" id="tbpractice">${esc(TB.practice.status || "")}</span></div>` : ""}
<p>Notes<br><textarea id="notes" rows="3">${esc(part.notes)}</textarea></p><button class="primary" onclick="saveBefore()">Save and continue</button>`;
}
function saveBefore() {
  const v = document.querySelector("input[name=cp]:checked");
  if (!v) { alert("Record whether the comprehension check was passed."); return; }
  const part = P.participants[st.pid];
  part.comprehension_passed = v.value; part.notes = $("#notes").value.trim();
  changed(); nextSessionStep();
}
function ratingBlock(occ) {
  const form = mdmtFormFor(occ), items = P.study.mdmt_forms[form];
  const cur = Object.fromEntries(P.ratings.filter((r) => r.participant_id === st.pid && r.occasion === occ).map((r) => [r.item, r.value]));
  return `<p>Trust rating, MDMTv2 form ${form}: 0 (not at all) to 7 (very), or DNF (does not fit).</p><table class="rate"><tr><th></th>${[0, 1, 2, 3, 4, 5, 6, 7].map((x) => `<th>${x}</th>`).join("")}<th>DNF</th></tr>
${items.map((it, i) => `<tr><td>${esc(it)}</td>${[0, 1, 2, 3, 4, 5, 6, 7, "DNF"].map((x) => `<td><input type="radio" name="r${i}" data-item="${esc(it)}" value="${x}" ${it in cur && ((cur[it] === null && x === "DNF") || cur[it] === x) ? "checked" : ""}></td>`).join("")}</tr>`).join("")}</table>`;
}
function readRatings(occ) {
  const items = P.study.mdmt_forms[mdmtFormFor(occ)], out = {};
  items.forEach((it, i) => { const c = document.querySelector(`input[name=r${i}]:checked`); if (c) out[it] = c.value; });
  return out;
}
function stepRating(occ) {
  $("#panel").innerHTML = `<h3>Baseline rating (after the practice trials)</h3>${tabletNote()}${ratingBlock(occ)}<button class="primary" onclick="saveRating(${occ})">Save and continue</button>`;
  tabletPrefill();
}
function saveRating(occ) {
  const v = readRatings(occ);
  const nAll = P.study.mdmt_forms[mdmtFormFor(occ)].length, nMiss = nAll - Object.keys(v).length;
  if (nMiss === nAll) { alert("Enter the ratings (a value or Does not fit for each item); items left empty are stored as missing."); return; }
  if (nMiss > 0 && !confirm(`Empty: ${nMiss} rating item${nMiss === 1 ? "" : "s"}. They will be stored as missing. Save anyway?`)) return;
  setRatings(P, st.pid, occ, v); changed(); nextSessionStep();
}
// after a reject: the participant's own choice, when the study lists options (tab 1); the tablet fills it in itself
const ownChoiceRow = (done) => `<p class="small">After a reject, the participant's own choice ${hq("own_choice")}: <select id="ownchoice"><option value="">(choose)</option>${rejectOptions(P).map((o) => `<option ${done && done.own_choice === o ? "selected" : ""}>${esc(o)}</option>`).join("")}</select></p>`;
function stepTrials(pos) {
  const plan = trialPlan(P, st.pid).filter((t) => t.phase_position === pos);
  const rec = Object.fromEntries(P.trials.filter((t) => t.participant_id === st.pid && t.phase_position === pos).map((t) => [t.trial, t]));
  if (st.trialIdx === null) { const i = plan.findIndex((t) => !(t.trial in rec)); st.trialIdx = i < 0 ? 0 : i; }
  const spec = plan[st.trialIdx], done = rec[spec.trial], s = P.study;
  const deviated = !!(done && done.robot_decision !== spec.robot_decision);
  st.timer = null; st.running = null;
  const lab = (P.study.tablet || {}).labels || ["Accept", "Reject"], nrec = Object.keys(rec).length;
  const doneTxt = done ? `Recorded: ${done.action}, robot ${done.robot_correct ? "right" : "wrong"}${s.stake.scored !== false ? `, ${done.score_change >= 0 ? "+" : ""}${done.score_change} points` : ""}${done.action !== "timeout" && done.rt_s != null && done.rt_s !== "" ? `, ${(+done.rt_s).toFixed(2)} s` : ""}${done.valid ? "" : ", INVALID"}. Starting it again replaces it.` : "";
  $("#panel").innerHTML = `<h3>Phase ${pos} (${esc(spec.phase_label)}) &middot; trial ${spec.trial} of ${plan.length} <span class="small muted">${nrec} of ${plan.length} recorded</span></h3>
${st.feedback ? `<p class="planline">${esc(st.feedback)}</p>` : ""}
<div class="card trial"><div class="small">This trial (keep this screen out of the participant's view)</div>
<div class="planned ${spec.planned_correct ? "r" : "w"}">Planned: robot ${spec.planned_correct ? "RIGHT" : "WRONG"}</div>
<div class="item">Item: ${esc(spec.item_id)}</div><div class="dec">Robot decision: ${esc(spec.robot_decision || "(as scheduled)")}</div>
${spec.explanation_id ? `<div class="small">Explanation to give (also on wrong trials):</div><div class="expl">${esc(spec.explanation_text || "(no text registered for this item)")}</div>` : `<div class="small">No explanation in this condition.</div>`}</div>
${done ? `<p class="small muted">${esc(doneTxt)}</p>` : ""}
<div id="tgo"><button class="cta" id="tstart" onclick="startTrial()">&#9654; Start trial ${spec.trial}${done ? " again" : ""}</button>
<span class="small muted">&nbsp; ${TB.on ? "The tablet counts down, then shows the decision and the buttons; the participant's answer is recorded automatically." : "Press it when the robot has decided and explained; then record the participant's answer."}</span></div>
<p id="tlabel" class="tstat"></p>
<div id="tacts" class="acts" style="display:none"><button class="act" onclick="act('accept')">${esc(lab[0])} (A)</button><button class="act" onclick="act('reject')">${esc(lab[1])} (R)</button><button class="act" onclick="act('timeout')">No response (T)</button></div>
${rejectOptions(P).length && !TB.on ? ownChoiceRow(done) : ""}
<details class="tsec" ${st.probOpen ? "open" : ""} ontoggle="st.probOpen=this.open"><summary>Something went wrong in this trial</summary>
<p class="small muted">Fill this in before the answer is recorded, or go back to the trial and record it again.</p>
<p><label><input type="checkbox" id="devon" ${deviated ? "checked" : ""}> The robot made a different decision than planned:</label> <input id="dev" value="${deviated ? esc(done.robot_decision) : ""}"></p>
${+s.stake.own_accuracy < 1 && !rejectOptions(P).length ? `<p><label><input type="checkbox" id="own" checked> After a reject, the participant's own action was right</label></p>` : ""}
<p><label><input type="checkbox" id="inval" ${done && !done.valid ? "checked" : ""}> The trial did not run as designed and is excluded (invalid). Reason:</label> <input id="note" style="width:28em" value="${done ? esc(done.note) : ""}"></p></details>
<details class="tsec" ${st.manOpen ? "open" : ""} ontoggle="st.manOpen=this.open"><summary>Record or correct manually</summary>
<p class="small muted">For example if the tablet fails. Recording again replaces the trial.</p>
${rejectOptions(P).length && TB.on ? ownChoiceRow(done) : ""}<p><button onclick="act('accept')">${esc(lab[0])} (A)</button> <button onclick="act('reject')">${esc(lab[1])} (R)</button> <button onclick="act('timeout')">No response (T)</button></p>
<p><button class="link" onclick="moveTrial(-1)">&lt; previous trial</button> &nbsp; <button class="link" onclick="moveTrial(1)">next trial &gt;</button></p></details>`;
  document.onkeydown = (e) => {
    if (["INPUT", "TEXTAREA", "SELECT"].includes(e.target.tagName) && e.target.type !== "checkbox" && e.target.type !== "radio") return;
    const k = e.key.toLowerCase();
    if (k === "a") act("accept"); else if (k === "r") act("reject"); else if (k === "t") act("timeout");
    else if (k === "w" || k === " " || k === "enter") { e.preventDefault(); if (!st.running) startTrial(); }
  };
  st._plan = plan;
}
function stopWindow() { clearInterval(st.winTick); st.winTick = null; }
function startTrial() {
  const spec = st._plan[st.trialIdx], tid = `${spec.participant_id}:${spec.phase_position}:${spec.trial}`, t = P.study.tablet || {};
  const lead = TB.on ? 1000 * ((+t.countdown_s || 0) + (+t.buttons_after_s || 0)) : 0;
  st.run = (st.run || 0) + 1; st.running = tid; st.tbFeedback = null; st.feedback = "";
  delete TB.resp[tid];
  st.timer = performance.now() + lead; stopWindow();
  const go = $("#tgo"); if (go) go.style.display = "none";
  const pl = document.querySelector("#panel .planline"); if (pl) pl.remove();
  if (!TB.on) { const ac = $("#tacts"); if (ac) ac.style.display = ""; }
  const end = st.timer + 1000 * +P.study.decision_window_s, here = `${st.pid}|${st.step}|${st.trialIdx}|${st.run}`;
  const tick = () => {
    const l = $("#tlabel"); if (!l || here !== `${st.pid}|${st.step}|${st.trialIdx}|${st.run}` || !st.running) { stopWindow(); return; }
    const now = performance.now();
    if (now < st.timer) {
      const cdEnd = st.timer - 1000 * (+t.buttons_after_s || 0);
      l.textContent = now < cdEnd ? `Tablet: get ready ${Math.ceil((cdEnd - now) / 1000)}` : `Decision and explanation shown; buttons in ${Math.ceil((st.timer - now) / 1000)} s`;
    } else if (now < end) l.textContent = `${TB.on ? "Waiting for the participant" : "Decision window open"}: ${Math.ceil((end - now) / 1000)} s left`;
    else if (TB.on) {
      l.innerHTML = `Time is up; recording No response.`; stopWindow();
      setTimeout(() => { if (st.running === tid && here === `${st.pid}|${st.step}|${st.trialIdx}|${st.run}`) act("timeout", true); }, 2500);
    } else { l.innerHTML = `<b class="warn">Time is up: if the participant has not responded, press No response (T).</b>`; stopWindow(); }
  };
  tick(); st.winTick = setInterval(tick, 200);
  if (TB.on && st._plan && st.step.startsWith("trials")) tbSend({ ...tabletTrial(P, spec, true), run: st.run });
}
function startWindow() { startTrial(); }
function moveTrial(d) { stopWindow(); st.trialIdx = Math.max(0, Math.min(st._plan.length - 1, st.trialIdx + d)); st.feedback = ""; st.tbFeedback = null; renderSession(); }
function act(a, auto) {
  if (!auto && st.lockUntil && performance.now() < st.lockUntil) return; // a double press must not record the next trial
  st.lockUntil = performance.now() + 700;
  const plan = st._plan, spec = plan[st.trialIdx];
  const prev = P.trials.find((t) => t.participant_id === spec.participant_id && t.phase_position === spec.phase_position && t.trial === spec.trial);
  if (prev && prev.action !== a && !confirm(`Trial ${spec.trial} is already recorded as ${prev.action}. Replace it with ${a}?`)) return;
  const devOn = $("#devon").checked, dev = $("#dev").value.trim();
  if (devOn && !dev) { alert("Enter the decision the robot actually made, or untick the box."); return; }
  const tr = TB.resp[`${spec.participant_id}:${spec.phase_position}:${spec.trial}`];
  // response time: from the tablet when its button matches the recorded response, else from Start trial
  const rt = tr && tr.choice === a && tr.rt_s != null ? tr.rt_s : st.timer && a !== "timeout" && performance.now() >= st.timer ? (performance.now() - st.timer) / 1000 : null;
  const fromTablet = tr && tr.choice === a && tr.own_choice, ownSel = $("#ownchoice") ? $("#ownchoice").value : "";
  const own = a !== "reject" ? null : fromTablet ? tr.own_choice : ownSel || null;
  if (a === "reject" && rejectOptions(P).length && !own) { const o = $("#ownchoice"); if (o) { o.focus(); o.classList.add("bad"); } toast("Choose the participant's own choice first."); st.lockUntil = 0; return; }
  const [row, msg] = recordTrial(P, spec, a, { rt_s: rt, robot_decision: devOn ? dev : null, own_correct: $("#own") ? $("#own").checked : true, valid: !$("#inval").checked, note: $("#note").value.trim(),
    own_choice: own, choice_rt_s: fromTablet ? tr.choice_rt_s : null, read_aloud: tr && tr.choice === a ? tr.read_aloud ?? null : null });
  changed(); stopWindow(); st.running = null;
  const lab = (P.study.tablet || {}).labels || ["Accept", "Reject"], what = a === "accept" ? lab[0] : a === "reject" ? lab[1] : "No response";
  st.feedback = `\u2713 Trial ${spec.trial} recorded: ${what}${own ? ` (own choice: ${own})` : ""}${rt != null && a !== "timeout" ? ` after ${(+rt).toFixed(1)} s` : ""}. ${TB.on ? "The tablet shows" : "Tell the participant"}: ${msg}`;
  st.tbFeedback = tabletFeedback(P, row, msg);
  if (st.trialIdx + 1 < plan.length) { st.trialIdx++; renderSession(); }
  else {
    stopKeys();
    $("#panel").innerHTML = `<p class="feedback">${esc(st.feedback)}</p><h3>Last trial of the phase. Now the end-of-phase questionnaire.</h3><button class="primary" onclick="st.feedback='';st.tbFeedback=null;nextSessionStep()">Continue</button>`;
    renderLeftOnly();
    if (TB.on) tbSend(st.tbFeedback);
  }
}
function renderLeftOnly() {
  const steps = sessionSteps(P, st.pid);
  document.querySelector(".session .left").innerHTML = `<ul class="steplist">${steps.map((s) => `<li class="${s.done ? "done" : ""} ${s.key === st.step ? "on" : ""}" onclick="st.step='${s.key}';st.trialIdx=null;st.feedback='';renderSession()">${esc(s.title)}</li>`).join("")}</ul>`;
}
function stepEop(pos) {
  const part = P.participants[st.pid], c = condByLabel(P, part.condition), explains = !!(c && c.explains);
  const plabel = part.phase_order[pos - 1], n = trialPlan(P, st.pid).filter((t) => t.phase_position === pos).length;
  const e = P.end_of_phase.find((x) => x.participant_id === st.pid && x.occasion === pos) || {};
  const ans = Object.fromEntries(P.probe_responses.filter((r) => r.participant_id === st.pid && r.occasion === pos).map((r) => [r.probe_id, r.answer]));
  const probes = probesFor(P, plabel, explains), hasProbe = explainingConditions(P).length > 0; // no condition explains: no probe
  $("#panel").innerHTML = `<h3>End of phase ${pos} (${esc(plabel)}). Robot at rest. Order: rating, estimate${explains ? ", probe, satisfaction" : hasProbe ? ", probe" : ""}</h3>
${tabletNote()}<div class="card"><h4>1. Trust rating</h4>${ratingBlock(pos)}</div>
<div class="card"><h4>2. Reliability estimate</h4><p>In this phase the robot made ${n} decisions. How many of them were correct? <input id="est" type="number" min="0" max="${n}" style="width:5em" value="${e.estimate ?? ""}"></p></div>
${hasProbe ? `<div class="card"><h4>3. Understanding probe <span class="small">(no feedback on answers)</span></h4>${probes.length ? probes.map((q) => `<p>${esc(q.question)}<br><select data-probe="${esc(q.probe_id)}"><option></option>${q.options.map((o) => `<option ${ans[q.probe_id] === o ? "selected" : ""}>${esc(o)}</option>`).join("")}</select></p>`).join("") : "<p>No probe items for this phase (tab 3).</p>"}</div>` : ""}
${explains ? `<div class="card"><h4>4. Explanation satisfaction <span class="small">1 disagree strongly ... 5 agree strongly</span></h4><table class="rate">${ESS_ITEMS.map((it, i) => `<tr><td>${esc(it)}</td>${[1, 2, 3, 4, 5].map((x) => `<td><label><input type="radio" name="ess${i}" value="${x}" ${(e.ess || [])[i] === x ? "checked" : ""}> ${x}</label></td>`).join("")}</tr>`).join("")}</table></div>` : ""}
<button class="primary" onclick="saveEop(${pos}, ${explains})">Save and continue</button>`;
  tabletPrefill();
}
function saveEop(pos, explains) {
  const r = readRatings(pos), nItems = P.study.mdmt_forms[mdmtFormFor(pos)].length;
  const ess = explains ? ESS_ITEMS.map((_, i) => { const c = document.querySelector(`input[name=ess${i}]:checked`); return c ? c.value : null; }) : [];
  const answers = {};
  document.querySelectorAll("select[data-probe]").forEach((s) => (answers[s.dataset.probe] = s.value));
  const est = $("#est").value, n = +$("#est").max;
  if (est !== "" && !(Number.isInteger(+est) && +est >= 0 && +est <= n)) { alert(`The estimate must be a whole number from 0 to ${n}.`); return; }
  const missing = [];
  if (Object.keys(r).length < nItems) missing.push(`${nItems - Object.keys(r).length} rating items`);
  if (est === "") missing.push("the estimate");
  const pe = Object.values(answers).filter((v) => !v).length; if (pe) missing.push(`${pe} probe items`);
  const ee = ess.filter((v) => v === null).length; if (ee) missing.push(`${ee} satisfaction items`);
  if (missing.length && !confirm(`Empty: ${missing.join(", ")}. They will be stored as missing. Save anyway?`)) return;
  setRatings(P, st.pid, pos, r);
  setEndOfPhase(P, st.pid, pos, $("#est").value, ess, answers);
  changed(); nextSessionStep();
}
function stepAfter() {
  const part = P.participants[st.pid];
  const total = P.trials.filter((t) => t.participant_id === st.pid).reduce((a, t) => a + t.score_change, 0);
  const sel = (k, opts) => `<select id="a_${k}"><option></option>${opts.map((o) => `<option ${part[k] === o ? "selected" : ""}>${o}</option>`).join("")}</select>`;
  $("#panel").innerHTML = `<h3>End of session (Form 4), then the debriefing</h3>${tabletNote()}<div class="grid2">
<label>Age</label><input id="a_age" value="${esc(part.age)}" style="width:6em"><label>Gender</label><input id="a_gender" value="${esc(part.gender)}" style="width:10em">
<label>Experience with robots</label>${sel("robot_experience", ["none", "a little", "some", "a lot"])}
<label>${P.study.stake.scored !== false ? "How much did gaining or losing points matter?" : "How much did the consequences of the decisions matter?"} (1 not at all ... 5 very much)</label>${sel("stake_check", ["1", "2", "3", "4", "5"])}
<label>Said that errors were planned or the robot was remote-controlled</label>${sel("suspicion", ["no", "yes"])}
<label><input type="checkbox" id="a_exc" ${part.excluded ? "checked" : ""}> Exclude (preregistered criterion), reason:</label><input id="a_reason" value="${esc(part.exclusion_reason)}" style="width:24em">
</div><p>Notes (anything that changed what the participant saw, with phase and trial)<br><textarea id="a_notes" rows="3">${esc(part.notes)}</textarea></p>
<p class="small">${P.study.stake.scored !== false ? `Total score: ${total} points. ` : ""}Pay any bonus as promised. Debrief: the errors were planned; if a person or a script controlled the robot, say so.</p>
<button class="primary" onclick="saveAfter()">Save</button>`;
  tabletPrefill();
}
function saveAfter() {
  const part = P.participants[st.pid], g = (k) => $(`#a_${k}`).value.trim();
  if (!g("stake_check")) { alert("Enter the stake item."); return; }
  if ($("#a_exc").checked && !g("reason")) { alert("Give the reason for the exclusion."); return; }
  for (const k of ["age", "gender", "robot_experience", "stake_check", "suspicion"]) part[k] = g(k);
  part.excluded = $("#a_exc").checked; part.exclusion_reason = g("reason"); part.notes = g("notes");
  changed(); renderSession();
  alert(`${st.pid} completed.${fileHandle && filePerm ? "" : " Save or download the project file now."}`);
}

// ---------- participant tablet: participant_server.py runs on this computer; the tablet opens its address
const TB = { on: false, base: "http://localhost:8765", url: "", seen: null, after: 0, timer: null, fails: 0, resp: {}, answers: {}, last: "", practice: { n: 0, cur: null } };
async function tbFetch(path, opt = {}) {
  const r = await fetch(TB.base + path, { cache: "no-store", ...opt });
  if (!r.ok) throw new Error(`server answered ${r.status}`);
  return r.json();
}
async function tabletConnect() {
  try {
    const s = await tbFetch("/api/status");
    TB.on = true; TB.url = s.url; TB.after = s.events; TB.fails = 0; TB.last = "";
    clearTimeout(TB.timer); tbPoll();
  } catch (e) {
    TB.on = false;
    alert("No tablet server found on this computer.\n\nStart participant_server.py from the tool folder (double-click it, or run: python participant_server.py), then press Connect again.");
  }
  renderHeader(); if (tab === "session") renderSession();
}
function tabletDisconnect() {
  tbSend({ screen: "wait", text: "Please wait." });
  TB.on = false; clearTimeout(TB.timer); renderHeader(); if (tab === "session") renderSession();
}
function tbSend(state) {
  if (!TB.on) return;
  const body = JSON.stringify(state);
  if (body === TB.last) return;
  TB.last = body;
  fetch(TB.base + "/api/state", { method: "POST", headers: { "Content-Type": "text/plain" }, body }).catch(() => { TB.last = ""; });
}
async function tbPoll() {
  if (!TB.on) return;
  try {
    const [s, evs] = await Promise.all([tbFetch("/api/status"), tbFetch(`/api/events?after=${TB.after}`)]);
    TB.seen = s.tablet_seen_s; TB.fails = 0;
    for (const e of evs) {
      TB.after = Math.max(TB.after, e.n);
      if (e.type === "response") {
        if (e.trial_id === "practice") { practiceAnswered(e); continue; }
        if (e.run && e.run !== st.run) continue; // an answer to an earlier start of this trial
        TB.resp[e.trial_id] = { choice: e.choice, rt_s: e.rt_s ?? null, own_choice: e.own_choice ?? null, choice_rt_s: e.choice_rt_s ?? null, read_aloud: e.read_aloud ?? null };
        if (tab === "session" && st._plan && st.step && st.step.startsWith("trials") && st.running === e.trial_id) act(e.choice, true);
      } else if (e.type === "answers") {
        TB.answers[e.form_id] = { answers: e.answers, at: new Date() };
        if (tab === "session" && e.form_id === `${st.pid}:${st.step}`) { const n = $("#tbnote"); if (n) n.outerHTML = tabletNote(); tabletPrefill(); }
      }
    }
  } catch (e) { TB.fails++; }
  renderTabletBadge();
  TB.timer = setTimeout(tbPoll, 400);
}
function renderTabletBadge() {
  const b = $("#tabletbadge"); if (!b) return;
  if (!TB.on) { b.innerHTML = ""; return; }
  b.innerHTML = TB.fails > 2 ? ` &middot; <b class="err">tablet server not reachable</b>` : TB.seen !== null && TB.seen < 3 ? ` &middot; <span class="ok">tablet connected</span>` : ` &middot; <b class="warn">tablet not open</b>`;
}
function tabletPanel() {
  if (!TB.on) return `<div class="tabletbox">Participant tablet ${hq("tablet")}: not connected. <button onclick="tabletConnect()">Connect</button>
<span class="small">Start <i>participant_server.py</i> on this computer first. Without a tablet, read the feedback out and use the paper forms.</span></div>`;
  const t = P.study.tablet;
  return `<div class="tabletbox">Participant tablet ${hq("tablet")}: on the tablet, open <b>${esc(TB.url)}</b> &nbsp;
<span id="tbstate">${TB.seen !== null && TB.seen < 3 ? '<span class="ok">connected</span>' : '<b class="warn">not open yet</b>'}</span>
&nbsp; Buttons: ${inp("study.tablet.labels.0", "", "7em")} ${inp("study.tablet.labels.1", "", "7em")}
<label><input type="checkbox" data-bind="study.tablet.show_text" ${t.show_text !== false ? "checked" : ""}> show the decision and explanation on the tablet</label>
&nbsp; Countdown ${inp("study.tablet.countdown_s", "", "3em")} s ${hq("tablet_countdown")} &nbsp; Buttons ${inp("study.tablet.buttons_after_s", "", "3em")} s after the explanation ${hq("tablet_delay")}
<br><label><input type="checkbox" data-bind="study.tablet.signal" ${t.signal ? "checked" : ""}> signal right and wrong outcomes with a tone and a color</label> ${hq("tablet_signal")}
&nbsp; Counter of wrong outcomes ${inp("study.tablet.counter_label", "", "9em", 'placeholder="none"')} ${hq("tablet_counter")}
&nbsp; Read aloud <select data-bind="study.tablet.read_aloud" id="tbread">${[["off", "off"], ["choice", "participant's choice (speaker button)"], ["always", "always"]].map(([v, l]) => `<option value="${v}" ${readAloudMode(P) === v ? "selected" : ""}>${l}</option>`).join("")}</select> ${hq("tablet_read_aloud")}
<button onclick="tabletDisconnect()">Disconnect</button></div>`;
}
function tabletRespText(spec) {
  const r = TB.resp[`${spec.participant_id}:${spec.phase_position}:${spec.trial}`];
  return r ? `pressed ${r.choice === "accept" ? P.study.tablet.labels[0] : P.study.tablet.labels[1]} (${r.choice.toUpperCase()})${r.rt_s != null ? `, ${r.rt_s.toFixed(2)} s` : ""}. Record it with ${r.choice === "accept" ? "A" : "R"}.`
    : st.timer ? "window open, waiting for a button" : "press Start trial";
}
function tabletNote() {
  if (!TB.on) return "";
  const a = TB.answers[`${st.pid}:${st.step}`];
  return `<div class="tabletbox" id="tbnote">${a ? `<b class="ok">Answers received from the tablet at ${a.at.toLocaleTimeString()}</b> and filled in below. Check them, then save.`
    : "The questionnaire is shown on the tablet; the answers appear here when the participant presses Done. You can also enter them yourself."}</div>`;
}
function tabletPrefill() {
  const a = TB.answers[`${st.pid}:${st.step}`]; if (!a) return;
  const x = a.answers, [kind, arg] = st.step.split(":");
  if (x.mdmt) {
    const items = P.study.mdmt_forms[mdmtFormFor(kind === "after" ? 0 : +arg)];
    items.forEach((it, i) => { if (it in x.mdmt) { const r = document.querySelector(`input[name=r${i}][value="${x.mdmt[it]}"]`); if (r) r.checked = true; } });
  }
  if (x.estimate !== undefined && $("#est")) $("#est").value = x.estimate;
  if (x.probe) for (const [id, v] of Object.entries(x.probe)) { const el = document.querySelector(`select[data-probe="${CSS.escape(id)}"]`); if (el) el.value = v; }
  if (x.ess) x.ess.forEach((v, i) => { const r = document.querySelector(`input[name=ess${i}][value="${v}"]`); if (r) r.checked = true; });
  if (kind === "after") {
    for (const k of ["age", "gender"]) if (x[k] !== undefined && $(`#a_${k}`)) $(`#a_${k}`).value = x[k];
    for (const k of ["robot_experience", "stake_check"]) if (x[k] !== undefined && $(`#a_${k}`)) $(`#a_${k}`).value = x[k];
  }
}
// practice trials (not recorded): they alternate between a right and a wrong robot decision and can be sent any number of times
const practiceKind = () => PRACTICE_KINDS[TB.practice.n % 2];
const practiceLabel = () => `Send practice ${TB.practice.n % 2 + 1}: robot ${practiceKind()}`;
function tabletPractice() {
  const kind = practiceKind(), run = Date.now();   // a new run for every send, so the tablet never shows an earlier answer
  TB.practice.cur = { kind, run, n: TB.practice.n % 2 + 1 };
  tbSend(practiceTrial(P, kind, run));
  TB.practice.status = `practice ${TB.practice.cur.n} (robot ${kind}) sent; waiting for a button`;
  const el = $("#tbpractice"); if (el) el.textContent = TB.practice.status;
}
function practiceAnswered(e) {
  const cur = TB.practice.cur;
  if (!cur || (e.run && e.run !== cur.run)) return;   // an answer to an earlier practice trial
  const fb = practiceFeedback(P, cur.kind, e.choice, e.own_choice);
  tbSend(fb);
  TB.practice.cur = null; TB.practice.n += 1;
  const what = e.choice === "timeout" ? "no answer" : `pressed ${e.choice.toUpperCase()}${e.own_choice ? `, own choice ${e.own_choice}` : ""}`;
  TB.practice.status = `\u2713 Practice ${cur.n} (robot ${cur.kind}): ${what}; shown: ${fb.text}`;
  const el = $("#tbpractice"); if (el) el.textContent = TB.practice.status;
  const b = $("#tbpbtn"); if (b) b.textContent = practiceLabel();
}
// what the tablet shows for the current step
function tabletSync() {
  if (!TB.on) return;
  const pid = st.pid && P.participants[st.pid] ? st.pid : "";
  if (!pid || !st.step) return tbSend({ screen: "wait", text: "Welcome. Please wait for the experimenter." });
  const steps = sessionSteps(P, pid), stp = steps.find((x) => x.key === st.step) || {};
  const kind = st.step.split(":")[0];
  if (kind === "before") return tbSend({ screen: "wait", text: "Welcome. The experimenter will explain the task." });
  if (kind === "trials") {
    if (st.tbFeedback) return tbSend(st.tbFeedback);
    const sp = st._plan[st.trialIdx], on = st.running === `${sp.participant_id}:${sp.phase_position}:${sp.trial}`;
    return tbSend({ ...tabletTrial(P, sp, on), run: on ? st.run : 0 });
  }
  if (stp.done) return tbSend(kind === "after" ? { screen: "done", text: "Thank you for taking part." } : { screen: "wait", text: "Thank you. Please wait for the experimenter." });
  return tbSend(tabletForm(P, pid, st.step));
}

// ---------- Coding
function renderCoding() {
  let reg = codingList(P, st.onlyShown);
  if (st.blind) { const r = mulberry32(42), keys = new Map(reg.map((e) => [e.explanation_id, r()])); reg = reg.slice().sort((a, b) => keys.get(a.explanation_id) - keys.get(b.explanation_id)); }
  st.codeRows = reg;
  const two = st.twoCoders ?? Object.values(P.coding).some((c) => c && c.coder2);
  if (!two) st.coder = "coder1";
  const me = st.coder, cd = P.coding;
  const show = (e, k) => { const v = (cd[e.explanation_id] || {})[k] || ""; return me === "final" || k === me ? v : v ? "(hidden)" : ""; };
  const conds = codingIntro(P).map(([c, src, what]) => {
    if (src === "self") return `<li><b>${esc(c)}</b>: ${esc(what)}</li>`;
    const ex = explanationRegister(P).filter((e) => e.condition === c);
    const [k, po, n] = cohenKappa(ex.map((e) => (cd[e.explanation_id] || {}).coder1 || ""), ex.map((e) => (cd[e.explanation_id] || {}).coder2 || ""));
    if (st.blind && me !== "final") return `<li><b>${esc(c)}</b>: ${esc(what)}.</li>`;
    return `<li><b>${esc(c)}</b>: ${esc(what)}. <span class="small">${ex.filter((e) => coded(P, e.explanation_id)).length} of ${ex.length} coded` + (!two ? "" : "; " + (n ? `double-coded ${n}, agreement ${Math.round(100 * po)}%, kappa ${k === null ? "n/a (one code only)" : k.toFixed(2)}` : "not double-coded yet")) + "</span></li>";
  });
  const i = st.codeSel, e = i !== null && reg[i] ? reg[i] : null;
  const cur = e ? cd[e.explanation_id] || {} : {};
  const fin = me === "final", pool = fin ? reg.filter((x) => { const c = cd[x.explanation_id] || {}; return c.coder1 && c.coder2 && (c.coder1 !== c.coder2 || c.final); }) : reg;
  const mine = pool.filter((x) => !codeNeeded(P, x.explanation_id, me)).length, total = pool.length;
  if (e && st.qFor !== e.explanation_id + "|" + me) { st.qFor = e.explanation_id + "|" + me; st.qAns = (cur["q_" + me] || ["", "", ""]).slice(); }
  const trace = e ? traceParts(e.trace) : [];
  $("#main").innerHTML = `<div class="card start-here"><b>What you check here:</b> whether each explanation gives the reasons that really drove the robot's decision, as logged in the trace. Do not judge whether the robot was right, or whether the explanation sounds good. You answer up to three yes/no questions per explanation; the tool sets the code ${hq("coding_codes")}.
<ul class="plain">${conds.join("") || "<li>No explaining condition (tab 1).</li>"}</ul>${st.blind && !fin && codingIntro(P).length > 1 ? `<p class="small">Counts per condition are hidden while coding blind: they would show which condition an explanation belongs to.</p>` : ""}</div>
<p><label><input type="checkbox" ${two ? "checked" : ""} onchange="st.twoCoders=this.checked;if(!this.checked)st.coder='coder1';st.codeSel=null;renderCoding()"> Two coders ${hq("two_coders")}</label>
${two ? `&nbsp; Code as ${[["coder1", "Coder 1"], ["coder2", "Coder 2"], ["final", "Final (after resolving)"]].map(([k, l]) => `<label><input type="radio" name="coder" ${me === k ? "checked" : ""} onchange="st.coder='${k}';renderCoding()"> ${l}</label>`).join(" ")}` : ""}
&nbsp; <label><input type="checkbox" ${st.blind ? "checked" : ""} onchange="st.blind=this.checked;st.codeSel=null;renderCoding()"> Blind: hide condition and shuffle ${hq("coding_blind")}</label>
<label><input type="checkbox" ${st.onlyShown ? "checked" : ""} onchange="st.onlyShown=this.checked;st.codeSel=null;renderCoding()"> Only explanations shown so far</label>
${two ? `&nbsp; <button class="link" onclick="importCodesUi()">Import codes from another file</button>` : ""}</p>
${reg.length ? `<p><b>${!two ? "Coded" : fin ? "Disagreements resolved" : me === "coder1" ? "Coded by you as coder 1" : "Coded by you as coder 2"}: ${mine} of ${total}</b>${fin ? ` <span class="small">(where both coders gave the same code, that code is final)</span>` : ""}</p>
${mine < total ? (e ? "" : `<button class="cta" onclick="nextUncoded()">${mine ? "Continue" : fin ? "Resolve disagreements" : "Start coding"} →</button>`) : `<button class="cta" onclick="go('results')">Complete: go to Results (tab 6) →</button>`}` : `<p>Nothing to code yet: no condition with a trace has explanations in tab 3.</p>`}
${e ? `<h3>Explanation #${i + 1} of ${reg.length}</h3>
<div class="codepair"><div><h4>What the participant was told</h4><p class="expl">${esc(e.text || "(no text)")}</p></div>
<div><h4>What drove the decision (trace)</h4>${trace.length ? `<ul class="plain trace">${trace.map(([t, dec]) => `<li class="${dec ? "dec" : ""}">${dec ? "★ " : ""}${esc(t)}${dec ? ` <span class="small">(deciding fact)</span>` : ""}</li>`).join("")}</ul>` : `<p class="err">No trace for this item: the code is not_assessable.</p>`}</div></div>
${fin ? `<p class="small"><b>Coder 1:</b> ${esc(cur.coder1 || "not coded")}${cur.note_coder1 ? ` (note: ${esc(cur.note_coder1)})` : ""} &nbsp; <b>Coder 2:</b> ${esc(cur.coder2 || "not coded")}${cur.note_coder2 ? ` (note: ${esc(cur.note_coder2)})` : ""}</p>` : ""}
<div id="qbox"></div>
<details class="small"><summary>Notes (optional)</summary><p>Reasons the explanation gives<br><input id="cited" style="width:100%" value="${esc(cur["cited_" + me] || "")}"></p><p>Note<br><input id="cnote" style="width:100%" value="${esc(cur["note_" + me] || "")}"></p></details>
<p><button class="link" onclick="st.codeSel=null;renderCoding()">Close</button></p>` : ""}
${reg.length ? `<details ${st.listOpen ? "open" : ""} ontoggle="st.listOpen=this.open"><summary>All explanations (${reg.length})</summary><table class="t small codelist"><tr><th>#</th><th>Condition</th><th>Item</th>${two ? "<th>Coder 1</th><th>Coder 2</th><th>Final</th>" : "<th>Code</th>"}</tr>
${reg.map((x, j) => `<tr class="${j === i ? "sel" : ""}" onclick="st.codeSel=${j};renderCoding()"><td>${j + 1}</td><td>${st.blind ? "(hidden)" : esc(x.condition)}</td><td>${st.blind ? "(hidden)" : esc(x.item_id)}</td>${two ? `<td>${show(x, "coder1")}</td><td>${show(x, "coder2")}</td><td>${show(x, "final")}</td>` : `<td>${show(x, "coder1")}</td>`}</tr>`).join("")}</table></details>` : ""}
${two ? `<p class="small">Two coders code independently: while coding as coder 1 or 2, the other coder's codes are hidden. Agree on disagreements, then enter the result as "Final". Coders on different computers each code in a copy of the project file; then import that coder's codes here.</p>` : ""}`;
  if (e) renderQuestions();
}
function renderQuestions() {
  const e = st.codeRows[st.codeSel], me = st.coder, cur = P.coding[e.explanation_id] || {};
  const noTrace = !traceParts(e.trace).length;
  if (!(e.text || "").trim()) { $("#qbox").innerHTML = `<p class="err">This explanation has no text. Enter it in tab 3 (Materials, items) before coding it.</p>`; return; }
  const q = st.qAns, code = noTrace ? "not_assessable" : codeFromAnswers(q), need = noTrace ? 0 : questionsNeeded(q);
  const old = cur[me] && !(cur["q_" + me] || []).some((x) => x) ? cur[me] : "";
  $("#qbox").innerHTML = CODE_QUESTIONS.slice(0, need).map((t, k) => `<div class="q"><span>${k + 1}. ${esc(t)} ${hq("code_q" + (k + 1))}</span>
${["yes", "no"].map((a) => `<label><input type="radio" name="q${k}" value="${a}" ${q[k] === a ? "checked" : ""} onchange="setQ(${k}, '${a}')"> ${a === "yes" ? "Yes" : "No"}</label>`).join(" ")}</div>`).join("")
    + (code ? `<p class="planline">Code: <b>${code}</b>: ${esc(CODE_HELP[code])}</p>` : old ? `<p class="small">Coded earlier as <b>${old}</b>. Answer the questions to change it.</p>` : "")
    + `<button class="cta" ${code || old ? "" : "disabled"} onclick="saveCode()">Save and next →</button>`;
}
function setQ(k, a) { st.qAns[k] = a; for (let j = k + 1; j < 3; j++) if (questionsNeeded(st.qAns) <= j) st.qAns[j] = ""; renderQuestions(); }
function importCodesUi() {
  const role = st.coder;
  pickFile(".json", (text, name) => {
    let other;
    try { other = loadProject(text); } catch (e) { alert("Could not open the file: " + e.message); return; }
    const [n, ch] = importCodes(P, other, role);
    changed(); renderCoding();
    toast(`${n} codes of ${role} imported from ${name}${ch ? `; ${ch} replaced a different code` : ""}.`);
  });
}
function nextUncodedIndex(from) {
  const rows = st.codeRows, n = rows.length;
  for (let d = 1; d <= n; d++) { const j = (from + d) % n; if (codeNeeded(P, rows[j].explanation_id, st.coder)) return j; }
  return null;
}
function nextUncoded() { const j = nextUncodedIndex(st.codeSel === null ? -1 : st.codeSel); if (j !== null) { st.codeSel = j; renderCoding(); } }
function saveCode() {
  const e = st.codeRows[st.codeSel], me = st.coder, c = P.coding[e.explanation_id] || (P.coding[e.explanation_id] = {});
  const code = !traceParts(e.trace).length ? "not_assessable" : codeFromAnswers(st.qAns) || c[me];
  if (!code) return;
  c[me] = code; c["q_" + me] = st.qAns.slice(); c["cited_" + me] = $("#cited").value; c["note_" + me] = $("#cnote").value;
  changed();
  const j = nextUncodedIndex(st.codeSel);
  st.codeSel = j; renderCoding();
  if (j === null) toast("Every explanation in the list has a code from you.");
}

// ---------- Results
const RESULTS_CSS_SCOPED = RESULTS_CSS.split("}").map((r) => r.trim()).filter((r) => r && !/^(body|table\.t)/.test(r))
  .map((r) => r.split("{")[0].split(",").map((x) => "#report " + x.trim()).join(",") + "{" + r.split("{").slice(1).join("{") + "}").join("\n");
function renderResults() {
  $("#main").innerHTML = `<style>${RESULTS_CSS_SCOPED}</style>
<p style="margin-top:0"><button class="cta" onclick="computeResults()">${st.result ? "Compute again" : "Compute results"}</button></p>
<p class="small">Download: <button class="link" onclick="computeResults();download(fileBase() + '_results.html', reportHtml(P, st.result), 'text/html')">report with figures (.html)</button> &middot;
<button class="link" onclick="computeResults();download(fileBase() + '_results.md', st.report)">report as text (.md)</button> &middot;
<button class="link" onclick="exportData()">data for statistics software (.zip of CSV tables)</button>. Downloads are always computed from the current data.</p>
<div id="report">${st.result ? "" : `<div class="intro"><b>What you get here.</b> ${esc(RESULTS_INTRO)}</div>`}</div>`;
  if (st.result) computeResults(); // shown results always match the current data
}
const fileBase = () => (P.study.name || "study").replace(/[^A-Za-z0-9_-]+/g, "_");
function computeResults() {
  st.result = analyze(P); st.report = reportMarkdown(P, st.result);
  $("#report").innerHTML = resultsViewHtml(resultsView(P, st.result));
  const rp = $("#rpara");
  if (rp && rp.textContent && !rp.textContent.startsWith("Available")) rp.insertAdjacentHTML("afterend", `<p><button class="link" onclick="copyText($('#rpara').textContent, this)">Copy</button></p>`);
  const b = $("#main button.cta"); if (b) b.textContent = "Compute again";
}
function copyText(t, btn) { (navigator.clipboard ? navigator.clipboard.writeText(t) : Promise.reject()).then(() => { btn.textContent = "✓ Copied"; setTimeout(() => (btn.textContent = "Copy"), 2000); }, () => alert("Select the text and copy it.")); }
// minimal ZIP writer (stored, no compression), so the tables download as one file
const CRC = (() => { const t = new Uint32Array(256); for (let n = 0; n < 256; n++) { let c = n; for (let k = 0; k < 8; k++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1; t[n] = c >>> 0; } return t; })();
function crc32(b) { let c = 0xffffffff; for (let i = 0; i < b.length; i++) c = CRC[(c ^ b[i]) & 0xff] ^ (c >>> 8); return (c ^ 0xffffffff) >>> 0; }
function zipFiles(files) {
  const enc = new TextEncoder(), parts = [], central = []; let off = 0;
  const u16 = (v) => [v & 255, (v >>> 8) & 255], u32 = (v) => [v & 255, (v >>> 8) & 255, (v >>> 16) & 255, (v >>> 24) & 255];
  for (const [name, text] of Object.entries(files)) {
    const nb = enc.encode(name), data = enc.encode(text), crc = crc32(data);
    const common = [...u16(20), ...u16(0x0800), ...u16(0), ...u16(0), ...u16(0x21), ...u32(crc), ...u32(data.length), ...u32(data.length), ...u16(nb.length), ...u16(0)];
    const local = new Uint8Array([...u32(0x04034b50), ...common]);
    parts.push(local, nb, data);
    central.push(new Uint8Array([...u32(0x02014b50), ...u16(20), ...common, ...u16(0), ...u16(0), ...u16(0), ...u32(0), ...u32(off)]), nb);
    off += local.length + nb.length + data.length;
  }
  const csize = central.reduce((a, b) => a + b.length, 0), n = Object.keys(files).length;
  const end = new Uint8Array([...u32(0x06054b50), ...u16(0), ...u16(0), ...u16(n), ...u16(n), ...u32(csize), ...u32(off), ...u16(0)]);
  return new Blob([...parts, ...central, end], { type: "application/zip" });
}
function exportData() {
  computeResults();
  const t = exportTables(P, st.result);
  const a = document.createElement("a");
  a.href = URL.createObjectURL(zipFiles(t));
  a.download = `${fileBase()}_data.zip`;
  document.body.appendChild(a); a.click(); a.remove();
}

// ---------- start
window.addEventListener("beforeunload", (e) => {
  if (saveTimer) saveLocal();
  if (fileTimer) writeFile();
  // warn before closing when the latest changes exist only in this browser
  if (P && dirty && !P.synthetic && !(fileHandle && filePerm)) { e.preventDefault(); e.returnValue = ""; }
});
// one tab only: two tabs would overwrite each other's changes
function watchTabs() {
  if (!window.BroadcastChannel) return;
  const ch = new BroadcastChannel("hri-trust-protocol"), me = Math.random();
  ch.onmessage = (e) => {
    if (e.data.id === me) return;
    if (e.data.t === "hello") ch.postMessage({ t: "here", id: me });
    $("#othertab").style.display = "block";
  };
  ch.postMessage({ t: "hello", id: me });
}
async function init() {
  watchTabs();
  if (!(await loadLocal())) { P = newProject(); dirty = false; }
  render();
  $("#savestate").textContent = db ? "saved in this browser" : "saved in this browser (small storage: download the file often)";
}
