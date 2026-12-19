// Browser core against the Python core: node dev/test_parity.js (from the tool folder)
const fs = require("fs"), vm = require("vm");
const src = fs.readFileSync("web/src/mathlib.js", "utf8") + "\n" + fs.readFileSync("web/src/core.js", "utf8").replace(/if \(typeof module[\s\S]*$/, "");
const C = {}; vm.createContext(C); vm.runInContext(src + "\nthis.api = {validateSimple, pilotProblem, powerNotApplicable, whyStatus, WHY_STALE_NOTE, simpleSearch, NEED_NS, advancedLines, designSummaryLines, behaviorLines, behaviorSummary, powerFlow, simpleResult, whyText, materialsStatus, itemChecklist, probeTargets, scheduleSummary, explanationTable, explainingConditions, whyDetails, _whyTextV1, dumpProject, simulatedDesign, simulatePowerDetail, powerInterval, failedShare, pilotSds, phaseKsForK, detectable, comparisonExample, noDetectNote, designChange, mulberry32, hermgauss, fitGlmm, lrt, simulatePower, loadProject, buildSchedule, analyze, itemsFromCsv, itemsToCsv, probesFromCsv, probesToCsv, reportMarkdown, exportTables, scheduleChanges, importCodes, clone, nextStep, pilotCopy, recordTrial, trialPlan, requirementStatus, designChecks, probeCounts, designOptions, trimItemsToDesign, planForSession, simpleGrid, powerSummary, pilotRowsFromCounts, pilotEstimate, tabletTrial, tabletForm, tabletFeedback, practiceTrial, practiceFeedback, PRACTICE_KINDS, readAloudMode, codeFromAnswers, questionsNeeded, traceParts, codingList, codingIntro, setExplSource, codeNeeded, coded, resultsView, reportHtml};", C);
const A = C.api, J = (f) => JSON.parse(fs.readFileSync(f, "utf8")), same = (a, b) => JSON.stringify(a) === JSON.stringify(b);
let fails = 0; const ok = (name, cond, extra = "") => { console.log((cond ? "OK   " : "FAIL ") + name, extra); if (!cond) fails++; };
// PRNG and GLMM
const ref = J("dev/prng_reference.json"), r = A.mulberry32(12345);
ok("prng identical", same(ref.map(() => +r().toFixed(12)), ref));
let w = 0, wp = 0;
for (const c of J("dev/parity_cases.json")) { const f = A.fitGlmm(c.y, c.m, c.X, c.g), l = A.lrt(c.y, c.m, c.X, c.g, 1); w = Math.max(w, Math.abs(f.loglik - c.loglik)); wp = Math.max(wp, Math.abs(l.p - c.p)); }
ok("GLMM loglik and LRT p match", w < 1e-6 && wp < 1e-5, `(loglik ${w.toExponential(1)}, p ${wp.toExponential(1)})`);
// schedule and analysis
const proj = A.loadProject(fs.readFileSync("dev/parity_project.json", "utf8")), res = J("dev/parity_result.json");
const sch = A.buildSchedule(proj);
ok("schedule identical", same(sch.positions, res.schedule.positions) && same(sch.order, res.schedule.order) && same(sch.assignment, res.schedule.assignment));
const an = A.analyze(proj); let worst = 0, n = 0; const bad = [];
const cmp = (a, b, path) => {
  if (a == null || b == null) { if (!(a == null && b == null) && a !== "" && b !== "") bad.push(path); return; }
  if (typeof a === "number") { n++; const d = Math.abs(a - b) / Math.max(1, Math.abs(b)); worst = Math.max(worst, d); if (d > 1e-4) bad.push(path); return; }
  if (typeof a === "object") { for (const k of Object.keys(b)) cmp(a[k], b[k], path + "." + k); return; }
  if (String(a) !== String(b)) bad.push(path);
};
cmp(an.per_participant, res.per_participant, "pp"); cmp(an.faithfulness, res.faithfulness, "faith"); cmp(an.per_condition, res.per_condition, "cond");
cmp(an.primary, res.primary, "primary"); cmp(an.probe_items, res.probe_items, "probe_items"); cmp(an.over_time, res.over_time, "over_time"); cmp(an.per_phase, res.per_phase, "per_phase");
ok("analysis numbers match", !bad.length, `(${n} numbers, worst relative ${worst.toExponential(1)}) ${bad.slice(0, 5)}`);
ok("CSV round trips", same(A.itemsFromCsv(A.itemsToCsv(proj)), proj.items) && same(A.probesFromCsv(A.probesToCsv(proj)), proj.probes));
const rpt = (t) => t.replace(/Computed [^.]*\./, "Computed X.");
const pyRep = fs.readFileSync("dev/parity_report.md", "utf8"), jsRep = A.reportMarkdown(proj, an);
const rl = rpt(jsRep).split("\n"), pl = rpt(pyRep).split("\n"); const firstDiff = rl.findIndex((l, i) => l !== pl[i]);
ok("report text identical", firstDiff < 0 && rl.length === pl.length, firstDiff >= 0 ? `line ${firstDiff}: js "${rl[firstDiff]}" py "${pl[firstDiff]}"` : "");
// exports, schedule change check, code import
const ex = J("dev/parity_exports.json"), mine = A.exportTables(proj);
for (const [k, v] of Object.entries(ex.exports)) {
  const a = mine[k].split("\n"), b = v.replace(/\r\n/g, "\n").split("\n"); let diff = a.length !== b.length ? "length" : "";
  for (let i = 0; i < a.length && !diff; i++) if (a[i] !== b[i]) diff = `line ${i}: js "${a[i].slice(0, 90)}" py "${b[i].slice(0, 90)}"`;
  ok(`export ${k} identical`, !diff, diff);
}
const q = A.clone(proj); q.study.participants_per_condition += 2;
const s2 = A.clone(proj); s2.study.seed += 1;
ok("schedule change check", same(A.scheduleChanges(proj, sch), ex.changes_same) && same(A.scheduleChanges(q, A.buildSchedule(q)), ex.changes_bigger)
  && A.scheduleChanges(s2, A.buildSchedule(s2)).length === ex.changes_seed);
const r2 = A.clone(proj); r2.coding = {};
ok("code import", same(A.importCodes(r2, proj, "coder1"), ex.import));
// version 3.2
ok("next step", same(A.nextStep(proj), ex.next_step), JSON.stringify(A.nextStep(proj)));
const pc = A.pilotCopy(proj); pc.created = ""; pc.schedule.created = "";
ok("pilot copy", same(pc, ex.pilot_copy));
ok("next step in pilot", same(A.nextStep(A.pilotCopy(proj)), ex.next_step_pilot), JSON.stringify(A.nextStep(A.pilotCopy(proj))));
const ns = A.clone(proj); ns.study.stake.scored = false;
ns.study.stake.text = { accept_right: "Done.", accept_wrong: "Wrong shelf: fix it.", reject_right: "You place it.", reject_wrong: "x", timeout: "Set aside." };
const sp = A.trialPlan(ns, "P001")[1];
ok("feedback without scores", same(["accept", "reject", "timeout"].map((a) => A.recordTrial(A.clone(ns), sp, a)[1]), ex.unscored_feedback), JSON.stringify(["accept", "reject", "timeout"].map((a) => A.recordTrial(A.clone(ns), sp, a)[1])));
ok("status without scores", same(A.requirementStatus(ns), ex.unscored_status));
ok("checks without scores", same(A.designChecks(ns), ex.unscored_checks));
ns.study.stake.worse_when_wrong = true;
ok("status without scores 2", same(A.requirementStatus(ns), ex.unscored_status2));
const r2t = rpt(A.reportMarkdown(ns, A.analyze(ns))).split("\n"), p2t = rpt(ex.unscored_report).split("\n"); const fd2 = r2t.findIndex((l, i) => l !== p2t[i]);
ok("report without scores", fd2 < 0 && r2t.length === p2t.length, fd2 >= 0 ? `line ${fd2}: js "${r2t[fd2]}" py "${p2t[fd2]}"` : "");
const A2 = A; ok("empty project status", same(A2.requirementStatus(JSON.parse(JSON.stringify(require("vm").runInContext("newProject()", C)))), ex.empty_status));
{ const pr = JSON.parse(require("fs").readFileSync(require("path").join(__dirname, "power_example", "power_results.json"), "utf8")).results;
  ok("plan for session", same([40, 50, 60, 75].map((m) => A.planForSession(proj, m)), ex.plan_for_session), "");
  ok("simple grid", same([0.45, 0.07, 0.8].map((r) => A.simpleGrid({ mode: "afford", n_min: 12, n_max: 30 }, r, 15)).concat([A.simpleGrid({ mode: "need", diff_pp: 20 }, 0.45, 15)]), ex.simple_grid), "");
  ok("comparison example", same([[0.45, 0.25], [0.07, 0.2], [0.8, 0.3], [0.5, 0.125]].map(([r, d]) => A.comparisonExample(r, d)), ex.comparison_example), "");
  ok("no-detection note", same([A.noDetectNote("afford", 3.5, 3.0), A.noDetectNote("afford", 1.5, 1.0), A.noDetectNote("need", 2.5, null)], ex.no_detect_note), "");
  { const q = A.loadProject(JSON.stringify(proj)), n0 = q.study.participants_per_condition, L0 = q.study.phases[0].trials;
    ok("design change message", same([A.designChange(q, n0, L0), A.designChange(q, n0 + 6, L0), A.designChange(q, n0, L0 + 10)], ex.design_change), ""); }
  ok("summary afford", same(A.powerSummary(proj, pr.filter((r) => r.k === 15 && (r.n === 10 || r.n === 30)), { mode: "afford" }), ex.summary_afford), "");
  ok("summary need", same(A.powerSummary(proj, pr.filter((r) => r.k === 15 && Math.abs(r.diff - 0.25) < 1e-9), { mode: "need" }), ex.summary_need), ""); }
{ const tp = A.clone(proj); tp.study.phases[0].trials = 20; tp.study.phases[1].trials = 40;
  ok("item fix messages", same(A.designChecks(tp).filter((m) => m[1].startsWith("Items")), ex.trim_checks), JSON.stringify(A.designChecks(tp).filter((m) => m[1].startsWith("Items"))));
  const t = A.trimItemsToDesign(tp); ok("trim items to the design", same([t[0].map((it) => it.item_id), t[1], t[2]], ex.trim), ""); }
{ const pw = JSON.parse(require("fs").readFileSync(require("path").join(__dirname, "power_example", "power_results.json"), "utf8"));
  ok("design options with target", same(A.designOptions(proj, pw.results, 0.25), ex.design_options), "");
  ok("design options without target", same(A.designOptions(proj, pw.results), ex.design_options_nt), ""); }
{ const e = A.pilotEstimate(A.pilotRowsFromCounts("15, 6\n15 9\n\n15;3\n15,12")), x = ex.pilot_counts_est;
  ok("pilot from counts", e.participants === x.participants && e.wrong_trials === x.wrong_trials && Math.abs(e.rate - x.rate) < 1e-4 && Math.abs(e.sd - x.sd) < 1e-3, JSON.stringify([e, x])); }
{ const pil = ["15,0\n15,1\n15,0\n15,12\n15,2\n15,0\n15,14\n15,1\n15,0\n15,3\n15,10\n15,0",
    "15,3\n15,5\n15,2\n15,4\n15,6\n15,1\n15,4\n15,3\n15,5\n15,2\n15,4\n15,3", "15,6\n15,9\n15,3\n15,7"];
  const tol = (a, b, t) => (a === null && b === null) || (a !== null && b !== null && Math.abs(a - b) < t);
  pil.forEach((c, i) => { const e = A.pilotEstimate(A.pilotRowsFromCounts(c)), x = ex.pilot_uncertainty[i], sds = A.pilotSds(e);
    const good = ["rate", "sd", "rate_lo", "rate_hi", "icc"].every((k) => tol(e[k], x[k], 2e-3)) && ["sd_lo", "sd_hi", "sd_cautious"].every((k) => tol(e[k], x[k], 1e-2)) && same(sds, x.sds) && e.warn_large_sd === x.warn_large_sd;
    ok(`pilot uncertainty ${i + 1}`, good, good ? "" : JSON.stringify([e, sds, x])); }); }
{ const d = A.simulatedDesign(3, [3, 12]), z = A.simulatedDesign(2, [0, 5, 4]);
  ok("simulated design", same([d.X, d.m, d.groups, d.cond], ex.simulated_design) && same([z.X, z.m, z.groups, z.cond], ex.simulated_design_zero)); }
{ const pil2 = "15,3\n15,5\n15,2\n15,4\n15,6\n15,1\n15,4\n15,3\n15,5\n15,2\n15,4\n15,3";
  const wp = A.clone(proj), est = A.pilotEstimate(A.pilotRowsFromCounts(pil2)), sds = A.pilotSds(est), xe = ex.pilot_uncertainty[1];
  // use the Python estimate so that the wording compares text, not optimizer noise
  const e2 = { ...xe }; delete e2.sds;
  const wres = []; for (const sd of [sds.pilot, sds.cautious]) for (const n of [10, 30]) for (let d = 5; d < 55; d += 5) wres.push({ sd, k: 15, n, diff: d / 100, power: Math.min(1, 0.2 + (d / 100) * (n / 15) * (1.6 - sd / 2)), failed: sd === sds.cautious && n === 30 ? 3 : 0, sims: 200 });
  wp.power = { pilot: { ...e2, source: "test" }, inputs: { rate: "0.23" }, results: wres, simple: { mode: "afford", n_min: 10, n_max: 30, k: 15, L: 30, k_real: 15, minutes: 58, sims: 200 } };
  const nz = (o) => JSON.stringify(o, (k, v) => typeof v === "number" ? +v.toFixed(10) : v);
  ok("wording: design summary", same(A.designSummaryLines(wp), ex.wording_design));
  ok("wording: pilot", same(A.behaviorLines(wp.power), ex.wording_pilot));
  ok("wording: advanced", same([A.advancedLines(wp), A.advancedLines({ ...wp, power: { source: "assumed", assumed: { rate_pct: 40, level: "little" } } }), A.advancedLines({ ...wp, power: {} })], ex.wording_advanced), JSON.stringify(A.advancedLines(wp)).slice(0, 400));
  ok("wording: what the study detects", nz(A.simpleResult(wp)) === nz(ex.wording_afford), nz(A.simpleResult(wp)) === nz(ex.wording_afford) ? "" : nz(A.simpleResult(wp)) + "\n" + nz(ex.wording_afford));
  wp.power.chosen = { sd: sds.cautious, k: 15, k_simulated: 15, n: 30, trials_per_phase: 30, smallest_diff_pp: 25 };
  ok("wording: why this sample size", A.whyText(wp) === ex.wording_why, A.whyText(wp) === ex.wording_why ? "" : A.whyText(wp) + "\n" + ex.wording_why);
  ok("wording: why details", same(A.whyDetails(wp), ex.why_details), JSON.stringify(A.whyDetails(wp)));
  ok("wording: why, earlier form", A._whyTextV1(wp) === ex.why_v1, A._whyTextV1(wp) + "\n" + ex.why_v1);
  { const q = A.clone(wp); q.power.chosen.why = ex.why_v1;
    ok("why: earlier paragraph updated on load", A.loadProject(JSON.stringify(q)).power.chosen.why === ex.why_migrated && ex.why_migrated === ex.wording_why);
    q.power.chosen.why = ex.why_v1.replace("Sample size.", "Sample size. ");
    ok("why: changed earlier paragraph kept", A.loadProject(JSON.stringify(q)).power.chosen.why === ex.why_not_migrated && ex.why_not_migrated !== ex.wording_why);
    const m = A.clone(wp); m.power.results = m.power.results.map((r) => (r.sd === sds.cautious ? { ...r, power: 0.3 } : r));
    ok("wording: why, no difference reached", A.whyText(m) === ex.why_miss, A.whyText(m) + "\n" + ex.why_miss);
    m.power = { ...m.power, source: "assumed", assumed: { rate_pct: 40, level: "little" } }; delete m.power.pilot;
    ok("wording: why, assumptions", A.whyText(m) === ex.why_assumed, A.whyText(m) + "\n" + ex.why_assumed); }
  { const a = A.clone(wp); delete a.power.chosen;
    a.power.results = a.power.results.map((r) => ({ ...r, power: r.sd === sds.cautious ? 0.3 : r.n === 30 && r.diff >= 0.4 ? 0.85 : 0.3 }));
    a.power.simple = { ...a.power.simple, mode: "afford" };
    const got = [A.simpleResult(a), A.powerFlow(a)];
    a.power.chosen = { sd: sds.cautious, k: 15, k_simulated: 15, n: 30, trials_per_phase: 30, smallest_diff_pp: null, anyway: true };
    got.push(A.whyText(a)); a.power.chosen.why = got[2]; a.study.participants_per_condition = 30; a.study.phases.forEach((ph) => (ph.trials = 30));
    got.push(A.powerFlow(a), A.powerFlow({ ...a, schedule: null }));
    ok("use anyway: result, why, next step", same(got, ex.afford_anyway), JSON.stringify(got).slice(0, 900) + "\n" + JSON.stringify(ex.afford_anyway).slice(0, 900)); }
  { const q = A.clone(wp); q.power.chosen.why = ex.wording_why; q.study.participants_per_condition = 30; q.study.phases.forEach((ph) => (ph.trials = 30));
    const st = [A.whyStatus(q)]; q.study.participants_per_condition = 24; st.push(A.whyStatus(q));
    q.study.participants_per_condition = 30; q.power.pilot = { ...q.power.pilot, rate: 0.3 }; st.push(A.whyStatus(q));
    q.power.pilot = { ...q.power.pilot, rate: e2.rate };
    const q2 = A.clone(q); q2.study.participants_per_condition = 24; st.push(A.reportMarkdown(q2, A.analyze(q2)).split(A.WHY_STALE_NOTE).length - 1);
    ok("outdated paragraph detected (tab and report)", same(st, ex.why_status), JSON.stringify([st, ex.why_status])); }
  wp.power.simple = { ...wp.power.simple, mode: "need", diff_pp: "20" };
  wp.power.results = wres.filter((r) => Math.abs(r.diff - 0.2) < 1e-9).map((r) => ({ ...r, diff: 0.2 }));
  ok("wording: participants needed", nz(A.simpleResult(wp)) === nz(ex.wording_need), nz(A.simpleResult(wp)) === nz(ex.wording_need) ? "" : nz(A.simpleResult(wp)) + "\n" + nz(ex.wording_need));
  ok("wording: assumed values", same(A.behaviorLines({ source: "assumed", assumed: { rate_pct: 40, level: "alot" } }), ex.wording_assumed));
  const leg = { ...e2 }; for (const k of ["sd_lo", "sd_hi", "sd_cautious", "rate_lo", "rate_hi"]) delete leg[k];
  ok("wording: pilot from an earlier version", same(A.behaviorLines({ pilot: leg }), ex.wording_legacy)); }
{ const cases = ["participant,seen,accepted\nP1,15,6\nP2;15;9\nP3\t15\t3", "15,6\nP1,15,3", "P1,15,6\nP1,15,3", "15,6,2,1", "x\ny", "15,16"];
  const tr = (c) => { try { const r = A.pilotRowsFromCounts(c); return r.slice(0, 3).map((x) => [x.participant_id, x.action]).concat([r.length]); } catch (e) { return e.message; } };
  ok("pilot lines with IDs, header, errors", same(cases.map(tr), ex.pilot_parse), JSON.stringify(cases.map(tr))); }
{ const fake = (sd, n, d) => ({ power: +(1 - Math.exp(-n * d * d * 3 / sd)).toFixed(10), failed: 0, sims: 100 });
  const nz = (o) => JSON.stringify(o, (k, v) => typeof v === "number" ? +v.toFixed(8) : v);
  ok("search: what the study detects", nz(A.simpleSearch([1.4, 1.0], [12, 30], [5, 10, 15, 20, 25, 30, 35, 40, 45, 50].map((x) => x / 100), "afford", 0.8, fake)) === nz(ex.search_afford));
  ok("search: participants needed", nz([0.25, 0.1, 0.02].map((d) => A.simpleSearch([1.4, 1.0], A.NEED_NS, [d], "need", 0.8, fake))) === nz(ex.search_need)); }
{ const got = ["none", "noact", "one"].map((mod) => { const q = A.clone(proj); q.power = {};
    if (mod === "noact") q.study.claims.person_acts = false; if (mod === "one") q.study.conditions = q.study.conditions.slice(0, 1);
    return [A.powerNotApplicable(q), A.nextStep(q), A.designSummaryLines(q)]; });
  ok("tab 2 scope: not applicable without acting or with one condition", same(got, ex.power_scope), JSON.stringify(got).slice(0, 600)); }
{ // version 3.18: message audit (estimates from Python, so that the wording is compared, not optimizer noise)
  const fe = ex.msg_pilot_est; let bad = [];
  for (const [k, e] of Object.entries(fe)) { const got = [A.pilotProblem(e), A.behaviorLines({ pilot: { ...e, source: "t" }, source: "pilot" })]; if (!same(got, ex.msg_pilot[k])) bad.push(k); }
  ok("messages: pilot (11 unusual pilots)", !bad.length, bad.join(", "));
  { const bad2 = Object.keys(ex.msg_summary).filter((k) => { const q = A.clone(proj); q.power = { pilot: { ...ex.msg_pilot_est[k], source: "t" }, source: "pilot" }; return !same(A.behaviorSummary(q), ex.msg_summary[k]); });
    const as = [2, 45].map((r) => { const q = A.clone(proj); q.power = { source: "assumed", assumed: { rate_pct: r, level: "alot" } }; return A.behaviorSummary(q); });
    ok("pilot summary (12 pilots and 2 assumptions)", !bad2.length && same(as, ex.msg_summary_assumed), bad2.join(", ") + (bad2.length ? " " + JSON.stringify((() => { const q = A.clone(proj); q.power = { pilot: { ...ex.msg_pilot_est[bad2[0]], source: "t" }, source: "pilot" }; return [A.behaviorSummary(q), ex.msg_summary[bad2[0]]]; })()).slice(0, 600) : "")); }
  ok("messages: assumed rates", same([2, 45, 97].map((r) => A.behaviorLines({ source: "assumed", assumed: { rate_pct: r, level: "moderate" } })), ex.msg_assumed));
  const muts = { rel15: (s) => (s.phases[0].reliability = 1.5), rel1: (s) => (s.phases[0].reliability = 1.0), rel0: (s) => (s.phases[1].reliability = 0.0),
    eqrel: (s) => (s.phases[1].reliability = s.phases[0].reliability), onephase: (s) => (s.phases = s.phases.slice(0, 1)), nophase: (s) => (s.phases = []),
    trials0: (s) => (s.phases[0].trials = 0), trials7: (s) => s.phases.forEach((x) => (x.trials = 7)), alpha0: (s) => (s.alpha = 0), alpha5: (s) => (s.alpha = 0.5),
    pow3: (s) => (s.target_power = 0.3), pow1: (s) => (s.target_power = 1.0), n0: (s) => (s.participants_per_condition = 0), n3: (s) => (s.participants_per_condition = 3),
    win0: (s) => (s.decision_window_s = 0), spt0: (s) => (s.timing.seconds_per_trial = 0), run0: (s) => (s.max_wrong_run = 0),
    stake0: (s) => Object.assign(s.stake, { accept_right: 0, accept_wrong: 0, reject_right: 0, reject_wrong: 0 }), stakeaw: (s) => (s.stake.accept_wrong = s.stake.accept_right),
    stakerej: (s) => Object.assign(s.stake, { reject_right: 50, reject_wrong: 50 }), own15: (s) => (s.stake.own_accuracy = 1.5),
    emptylabel: (s) => (s.conditions[0].label = ""), AeqB: (s) => (s.primary.comparison = s.primary.reference), noconds: (s) => (s.conditions = []) };
  bad = [];
  for (const [k, f] of Object.entries(muts)) { const q = A.clone(proj); q.trials = []; q.participants = {}; q.schedule = null; q.power = {}; f(q.study);
    const got = [A.designChecks(q), A.requirementStatus(q)]; if (!same(got, ex.msg_design[k])) bad.push(k + ": " + JSON.stringify(got[0]).slice(0, 300)); }
  ok("messages: design checks (24 unusual designs)", !bad.length, bad.join(" | "));
  { const mat = (f) => { const q = A.clone(proj); f(q); const t = A.explanationTable(q); return [A.materialsStatus(q), A.itemChecklist(q), t.mean_words, t.rows.slice(0, 3), A.designChecks(q).filter((m) => m[1].includes("Explanations differ")), A.probeTargets(q), A.scheduleSummary(q)]; };
    const mats = { base: () => {}, long: (q) => { const c = A.explainingConditions(q)[0]; for (const it of q.items) { it.explanations = it.explanations || {}; it.explanations[c] = ((it.explanations[c] || "") + " because the robot checked every shelf label twice and the shelf map").trim(); } },
      noitems: (q) => { q.items = []; q.probes = []; }, drop: (q) => { q.items = q.items.slice(5); },
      group: (q) => { q.items = q.items.concat(q.items.slice(0, 2).map((it) => ({ ...it, condition: q.study.conditions[0].label }))); },
      noexpl: (q) => q.study.conditions.forEach((c) => (c.explains = false)), nosched: (q) => { q.schedule = null; },
      bigger: (q) => { q.study.participants_per_condition = +q.study.participants_per_condition + 6; },
      fewq: (q) => { q.probes = q.probes.filter((x) => x.type === "reason").slice(0, 2).concat(q.probes.filter((x) => x.type === "prediction").slice(0, 3).map((x) => ({ ...x, robot_would_be_correct: false }))); } };
    const bm = Object.keys(mats).filter((k) => !same(mat(mats[k]), ex.mat[k]));
    ok("tab 3: status, checklist, explanation comparison (9 cases)", !bm.length, bm.map((k) => k + ": " + JSON.stringify(mat(mats[k])).slice(0, 300) + " vs " + JSON.stringify(ex.mat[k]).slice(0, 300)).join(" | ")); }
  const vp = A.clone(proj); vp.power = { source: "assumed", assumed: { rate_pct: 30, level: "moderate" } };
  const vc = [["afford", { n_min: "12", n_max: "30", max_minutes: "60", sims: "200" }], ["afford", { n_min: "30", n_max: "12", max_minutes: "60", sims: "200" }],
    ["afford", { n_min: "1", n_max: "30", max_minutes: "60", sims: "200" }], ["afford", { n_min: "12", n_max: "500", max_minutes: "60", sims: "200" }],
    ["afford", { n_min: "12,5", n_max: "30", max_minutes: "60", sims: "200" }], ["afford", { n_min: "12", n_max: "30", max_minutes: "", sims: "200" }],
    ["afford", { n_min: "12", n_max: "30", max_minutes: "10", sims: "200" }], ["afford", { n_min: "12", n_max: "30", max_minutes: "60", sims: "5" }],
    ["afford", { n_min: "12", n_max: "30", max_minutes: "60", sims: "abc" }], ["need", { diff_pp: "25", max_minutes: "60", sims: "200" }],
    ["need", { diff_pp: "80", max_minutes: "60", sims: "200" }], ["need", { diff_pp: "0", max_minutes: "60", sims: "200" }], ["need", { diff_pp: "", max_minutes: "60", sims: "200" }]];
  const gv = vc.map(([m, v]) => A.validateSimple(vp, v, m));
  ok("messages: input checks (13 cases)", same(gv, ex.msg_validate), JSON.stringify(gv).slice(0, 500));
  const vp2 = A.clone(proj); vp2.power = { pilot: { ...fe.floor7, source: "t" }, source: "pilot" }; const vp3 = A.clone(proj); vp3.power = {};
  ok("messages: input checks with an unusable or no pilot", same([A.validateSimple(vp2, vc[0][1], "afford"), A.validateSimple(vp3, vc[0][1], "afford")], ex.msg_validate2));
  ok("messages: next step with assumptions or an unusable pilot", same([A.nextStep(vp), A.nextStep(vp2)], ex.msg_next), JSON.stringify([A.nextStep(vp), A.nextStep(vp2)])); }
ok("phase ks for k", same([5, 10, 13, 15, 20].map((k) => A.phaseKsForK(proj.study.phases, k)).concat([A.phaseKsForK(null, 7)]), ex.phase_ks));
ok("power interval", [[0.8, 200], [0.0, 50], [1.0, 500], [0.43, 37]].every(([x, n], i) => A.powerInterval(x, n).every((v, j) => Math.abs(v - ex.power_interval[i][j]) < 1e-12)));
{ const res = [[10, 20, 0.5, 0], [10, 30, 0.82, 1], [30, 10, 0.4, 0], [30, 20, 0.81, 12], [30, 30, 0.99, 0]].map(([n, d, pw, f]) => ({ sd: 1.0, k: 15, n, diff: d / 100, power: pw, failed: f, sims: 200 }));
  const near = (a, b) => JSON.stringify(a, (k, v) => typeof v === "number" ? +v.toFixed(10) : v) === JSON.stringify(b, (k, v) => typeof v === "number" ? +v.toFixed(10) : v);
  ok("detectable with power interval", near(A.detectable(res, 0.8), ex.detectable_detail), JSON.stringify(A.detectable(res, 0.8)));
  ok("summary with convergence", near([A.powerSummary(proj, res, { mode: "afford" }), A.powerSummary(proj, res.filter((r) => r.diff === 0.2), { mode: "need" })], ex.summary_detail)); }
const pp = A.clone(proj); pp.probes = pp.probes.slice(1); pp.probes[0].options = pp.probes[0].options.slice(0, 2);
pp.probes.push(Object.assign({}, pp.probes[1], { probe_id: "stray", phase: "nophase" })); pp.items[0].explanations = {};
ok("probe item checks", same(A.designChecks(pp), ex.probe_checks), JSON.stringify(A.designChecks(pp)));
ok("probe item counts", same(A.probeCounts(pp), ex.probe_counts));
const pids = Object.keys(proj.participants).slice(0, 2);
const tb = [false, true].map((b) => A.tabletTrial(proj, A.trialPlan(proj, pids[0])[3], b)).concat(pids.flatMap((pid) => ["rating:0", "eop:1", "eop:2", "after"].map((k) => A.tabletForm(proj, pid, k))));
ok("tablet screens", same(tb, ex.tablet), same(tb, ex.tablet) ? "" : JSON.stringify(tb).slice(0, 300) + " | " + JSON.stringify(ex.tablet).slice(0, 300));
const ans = []; for (const a of ["", "yes", "no"]) for (const b of ["", "yes", "no"]) for (const c of ["", "yes", "no"]) ans.push([a, b, c]);
const ca = ans.map((q) => [A.codeFromAnswers(q), A.questionsNeeded(q)]);
ok("coding questions", same(ca, ex.code_answers), JSON.stringify(ca).slice(0, 200));
const tp = ["*a IsA b; b -> shelf", "", " x ; *y;*z ", "a; b"].map(A.traceParts);
const kp = { coding: { a: { coder1: "match", coder2: "match" }, b: { coder1: "match", coder2: "partial" }, c: { coder1: "match", coder2: "partial", final: "partial" }, d: { coder1: "mismatch" }, e: { coder2: "match" } } };
const kn = [..."abcdef"].map((k) => [A.coded(kp, k), ...["coder1", "coder2", "final"].map((r) => A.codeNeeded(kp, k, r))]);
ok("final codes where coders agree", same(kn, ex.code_needed), JSON.stringify(kn));
ok("trace parts", same(tp, ex.trace_parts), JSON.stringify(tp));
const cp = A.clone(proj); A.setExplSource(cp.study.conditions[1], "self");
const cl = A.codingList(cp).map((e) => [e.explanation_id, e.expl_source]).slice(0, 20).concat([A.codingList(cp).length, A.codingList(cp, true).length]);
ok("coding list", same(cl, ex.coding_list), JSON.stringify(cl).slice(0, 200));
ok("coding intro", same(A.codingIntro(cp), ex.coding_intro), JSON.stringify(A.codingIntro(cp)));
const cr = A.reportMarkdown(cp, A.analyze(cp)), crs = cr.slice(cr.indexOf("## Conditions"), cr.indexOf("## Per condition")) + cr.slice(cr.indexOf("## Faithfulness"), cr.indexOf("## What these"));
ok("report with an explainer that decides", crs === ex.self_report, crs === ex.self_report ? "" : crs.split("\n").find((l, i) => l !== ex.self_report.split("\n")[i]));
const old = A.clone(proj); for (const c of old.study.conditions) delete c.expl_source; old.study.conditions[0].trace_logged = false;
const lo = A.loadProject(A.dumpProject(old)).study.conditions.map((c) => c.expl_source ?? null);
ok("older files get a source", same(lo, ex.load_old), JSON.stringify(lo) + " " + JSON.stringify(ex.load_old));
const noTime = (x) => JSON.stringify(x).replace(/Computed [0-9T:-]+/g, "Computed T");
const diffAt = (a, b) => { const A1 = noTime(a), B1 = noTime(b); let i = 0; while (i < A1.length && A1[i] === B1[i]) i++; return A1 === B1 ? "" : `at ${i}: ${A1.slice(Math.max(0, i - 80), i + 80)} | ${B1.slice(Math.max(0, i - 80), i + 80)}`; };
const rv = A.resultsView(proj, A.analyze(proj));
ok("results view", noTime(rv) === noTime(ex.results_view), diffAt(rv, ex.results_view));
const rvs = A.resultsView(cp, A.analyze(cp));
ok("results view, explainer that decides", noTime(rvs) === noTime(ex.results_view_self), diffAt(rvs, ex.results_view_self));
const np = A.clone(proj); np.trials = []; np.participants = {};
const rve = A.resultsView(np, A.analyze(np));
ok("results view, no data", noTime(rve) === noTime(ex.results_view_empty), diffAt(rve, ex.results_view_empty));
const rh = A.reportHtml(proj, A.analyze(proj));
ok("HTML report", noTime(rh) === noTime(ex.report_html), diffAt(rh, ex.report_html));
// version 3.21: options after a reject, outcome signal and counter on the tablet
{
  const v = A.clone(proj);
  v.study.stake.reject_options = ["cold", "frozen", "dry goods", "bakery", "world food"]; v.study.tablet.signal = true; v.study.tablet.counter_label = "Items to fix";
  const vp = A.trialPlan(v, "P001").slice(0, 6);
  const acts = [["accept", {}], ["reject", { own_choice: "frozen", choice_rt_s: 1.2341 }], ["reject", { own_choice: vp[2].correct_decision, choice_rt_s: 0.5 }],
    ["timeout", {}], ["accept", { robot_decision: "frozen" }], ["reject", { valid: false, own_choice: "cold" }]];
  const got = vp.map((sp, i) => { const [row, fb] = A.recordTrial(v, sp, acts[i][0], acts[i][1]); return [[row.action, row.own_correct, row.own_choice, row.choice_rt_s, row.robot_correct, Math.round(row.score_change)], A.tabletFeedback(v, row, fb)]; });
  got.push(A.tabletTrial(v, vp[0], true), A.tabletTrial(v, vp[0], false));
  const off = A.clone(proj); const [r0, f0] = A.recordTrial(off, A.trialPlan(off, "P001")[0], "accept"); got.push(A.tabletFeedback(off, r0, f0));
  const cs = [["cold"], ["cold", "cold", "frozen"], ["cold", "frozen"], null].map((o) => { const c = A.clone(v); if (o) c.study.stake.reject_options = o; return A.designChecks(c).filter((m) => m[1].includes("reject")); });
  got.push(cs, A.exportTables(v)["trials.csv"].split("\n")[0]);
  const ns2 = A.clone(proj); ns2.study.stake.scored = false;
  ns2.study.stake.text = { accept_right: "Done.", accept_wrong: "Wrong shelf: fix it.", reject_right: "You place it.", reject_wrong: "x", timeout: "Set aside." };
  const pr = [];
  for (const pp of [v, proj, ns2]) {
    pr.push(A.PRACTICE_KINDS.map((k) => A.practiceTrial(pp, k, 123)));
    pr.push(A.PRACTICE_KINDS.flatMap((k) => [["accept", null], ["reject", "cold"], ["reject", "frozen"], ["reject", null], ["timeout", null]].map(([c, o]) => A.practiceFeedback(pp, k, c, o))));
  }
  got.push(pr);
  ok("options after a reject, signal and counter (3.21)", same(got, ex.v321), same(got, ex.v321) ? "" : JSON.stringify(got).slice(0, 600) + " | " + JSON.stringify(ex.v321).slice(0, 600));
}
// version 3.22: read aloud on the tablet
{
  const v = A.clone(proj);
  v.study.stake.reject_options = ["cold", "frozen", "dry goods", "bakery", "world food"]; v.study.tablet.signal = true; v.study.tablet.counter_label = "Items to fix";
  const got = [];
  for (const m of ["off", "choice", "always", "LOUD", null]) {
    const w = A.clone(v); w.study.tablet.read_aloud = m;
    const wp = A.trialPlan(w, "P001").slice(0, 3);
    const rows = wp.map((sp, i) => { const [row, fb] = A.recordTrial(w, sp, "accept", { read_aloud: [true, false, null][i] }); return [row.read_aloud, A.tabletFeedback(w, row, fb)]; });
    got.push([A.readAloudMode(w), A.tabletTrial(w, wp[0], true), A.tabletTrial(w, wp[0], false), A.practiceTrial(w, "right", 7), A.practiceFeedback(w, "wrong", "accept"), rows]);
  }
  const old2 = A.clone(proj); delete old2.study.tablet.read_aloud;
  got.push(A.loadProject(A.dumpProject(old2)).study.tablet.read_aloud, A.exportTables(v)["trials.csv"].split("\n")[0]);
  ok("read aloud on the tablet (3.22)", same(got, ex.v322), same(got, ex.v322) ? "" : JSON.stringify(got).slice(0, 600) + " | " + JSON.stringify(ex.v322).slice(0, 600));
}
console.log(fails ? `${fails} FAILED` : "ALL OK");
process.exit(fails ? 1 : 0);
