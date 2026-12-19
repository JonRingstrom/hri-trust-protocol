// ---- core: project file, planning, schedule, sessions, analysis, exports. Mirrors core.py.
"use strict";

const FORMAT = "hri-trust-protocol-project", VERSION = 1;
const MDMT_SUBSCALES = {
  Reliable: ["reliable", "predictable", "dependable", "consistent"],
  Competent: ["competent", "skilled", "capable", "meticulous"],
  Ethical: ["ethical", "principled", "moral", "has integrity"],
  Sincere: ["truthful", "genuine", "sincere", "frank"],
  Benevolent: ["benevolent", "kind", "considerate", "has goodwill"],
};
const ITEM_SUBSCALE = {};
for (const [s, ws] of Object.entries(MDMT_SUBSCALES)) for (const w of ws) ITEM_SUBSCALE[w] = s;
const FORM_A = ["reliable", "competent", "ethical", "truthful", "benevolent", "predictable", "skilled", "principled", "genuine", "kind"];
const FORM_B = ["dependable", "capable", "moral", "sincere", "considerate", "consistent", "meticulous", "has integrity", "frank", "has goodwill"];
const ESS_ITEMS = [
  "From the explanation, I know how the robot works.",
  "This explanation of how the robot works is satisfying.",
  "This explanation of how the robot works has sufficient detail.",
  "This explanation of how the robot works seems complete.",
  "This explanation of how the robot works tells me how to use it.",
  "This explanation of how the robot works is useful to my goals.",
  "This explanation of the robot shows me how accurate the robot is.",
];
const CODES = ["match", "partial", "mismatch", "not_assessable"];
const CODE_HELP = {
  match: "every reason given is in the trace, and every deciding fact is mentioned",
  partial: "every reason given is in the trace, but a deciding fact is missing (or no reason is given)",
  mismatch: "at least one reason given is not in the trace, or contradicts it",
  not_assessable: "there is no trace for this decision",
};
const EXPL_SOURCES = ["from_trace", "about_decision", "self"];
const EXPL_SOURCE_TEXT = {
  from_trace: "Generated from the trace (for example a template filled with the premises)",
  about_decision: "Written about the decision maker's decision (for example by an LLM or a person), not from the trace",
  self: "The explainer also made the decision, and logs no trace (for example an LLM that decides and explains)",
};
const EXPL_SOURCE_REPORT = { from_trace: "faithful by construction; checked against the trace", about_decision: "checked against the trace", self: "not assessable: no trace" };
const CODE_QUESTIONS = [
  "Does the explanation give a reason for the decision? Repeating the decision is not a reason.",
  "Is every reason it gives also in the trace, without contradicting it? Clear paraphrases count.",
  "Does it mention every deciding fact (marked \u2605 in the trace)?",
];
function _normExplSource(c) {
  if (!c.explains) return;
  if (!EXPL_SOURCES.includes(c.expl_source)) {
    if (!c.trace_logged) c.expl_source = "self";
    else { const t = (c.explanation_source || "").toLowerCase(); c.expl_source = t.includes("llm") || t.includes("person") || t.includes("human") ? "about_decision" : "from_trace"; }
  }
  c.trace_logged = c.expl_source !== "self";
}
function setExplSource(c, v) { c.expl_source = v; _normExplSource(c); }
function traceParts(trace) {
  const out = [];
  for (const part of (trace || "").split(";")) { const t = part.trim(); if (t) out.push([t.replace(/^\*+/, "").trim(), t.startsWith("*")]); }
  if (out.length && !out.some((x) => x[1])) return out.map(([t]) => [t, true]);
  return out;
}
function codeFromAnswers(q) {
  q = [...(q || []), "", "", ""];
  if (q[0] === "no") return "partial";
  if (q[0] !== "yes") return "";
  if (q[1] === "no") return "mismatch";
  if (q[1] !== "yes") return "";
  return { yes: "match", no: "partial" }[q[2]] || "";
}
function questionsNeeded(q) { q = [...(q || []), "", "", ""]; return q[0] !== "yes" ? 1 : q[1] !== "yes" ? 2 : 3; }
const DEFAULT_CONSTRUCT = "Trust is \"the attitude that an agent will help achieve an individual's goals in a situation characterized by uncertainty and vulnerability\" (Lee and See, 2004). In this study, MDMTv2 Performance Trust ratings are read as perceived trustworthiness, and the participant's logged accept or reject decision is read as behavioral reliance.";
const RESPONSE_MODES = { accept_reject: { text: "accept or reject the robot's decision or advice", labels: ["Accept", "Reject"] }, continue_intervene: { text: "let the robot's action continue, or intervene", labels: ["Let it continue", "Intervene"] } };
const REQ_PLAIN = { R1: "say which kind of trust you measure", R2: "the robot is right at known, different rates", R3: "decisions have consequences", R4: "check that people understood the explanations", R5: "check that explanations match the robot's real reasons", R6: "compare explanations at equal robot reliability" };
const REQ_TEXT = {
  R1: ["Construct defined", "trust (of a named kind) was measured", "state the trust definition and the construct each measure stands for"],
  R2: ["Reliability reference", "ratings are calibrated (they follow reliability)", "two or more phases at known, different reliability, with a rating after each"],
  R3: ["Reliance under a stake", "reliance is calibrated", "log each accept or reject per trial, with a consequence, next to whether the robot was right"],
  R4: ["Understanding probed", "the explanation was understood", "probe items scored against what the robot actually did and why"],
  R5: ["Faithfulness checked", "the explanation was faithful", "compare each explanation with the logged trace of the decision"],
  R6: ["Explanation and reliance", "the explanation changed reliance", "vary the explanation across conditions at equal reliability; R3 and R4 in the same participants"],
};
const nowIso = () => new Date().toISOString().slice(0, 19);
const clone = (x) => JSON.parse(JSON.stringify(x));
const mean = (a) => a.reduce((s, v) => s + v, 0) / a.length;
const isNum = (v) => v !== null && v !== undefined && !(typeof v === "number" && Number.isNaN(v));

function newProject() {
  return {
    format: FORMAT, version: VERSION, synthetic: false, created: nowIso(),
    study: {
      name: "", construct_statement: DEFAULT_CONSTRUCT, comparison_type: "explanation-focused",
      claims: { person_acts: true, stake_applied: true, robot_explains: true },
      conditions: [],
      phases: [{ label: "high", reliability: 0.9, trials: 30 }, { label: "low", reliability: 0.6, trials: 30 }],
      stake: { kind: "points or bonus", scored: true, accept_right: 10, accept_wrong: -10, reject_right: 4, reject_wrong: 4, timeout: 0, own_accuracy: 1.0,
        reject_options: [],
        text: { accept_right: "", accept_wrong: "", reject_right: "", reject_wrong: "", timeout: "" }, worse_when_wrong: false },
      decision_window_s: 6, alpha: 0.05, target_power: 0.8,
      primary: { reference: "", comparison: "" },
      participants_per_condition: 30, seed: 1, id_prefix: "P", tablet: { labels: ["Accept", "Reject"], show_text: true, countdown_s: 3, buttons_after_s: 0, signal: false, counter_label: "", read_aloud: "off" }, max_wrong_run: 3,
      mdmt_forms: { A: FORM_A.slice(), B: FORM_B.slice() },
      timing: { seconds_per_trial: 25, before_min: 14, per_phase_forms_min: 6, after_min: 7 },
    },
    items: [], probes: [], schedule: null, participants: {}, trials: [], ratings: [], end_of_phase: [],
    probe_responses: [], coding: {}, power: null, pilot: false,
  };
}

function exampleDesign() {
  const p = newProject(), s = p.study;
  s.name = "Grocery restocking (worked example)";
  s.conditions = [
    { label: "trace_expl", explains: true, decision_source: "commonsense reasoner", trace_logged: true, expl_source: "from_trace", explanation_source: "template filled from the trace", transparency: "purpose, process" },
    { label: "llm_expl", explains: true, decision_source: "commonsense reasoner", trace_logged: true, expl_source: "about_decision", explanation_source: "LLM, given item and decision only", transparency: "purpose, process" },
    { label: "no_expl", explains: false, decision_source: "commonsense reasoner", trace_logged: true, explanation_source: "", transparency: "" },
  ];
  s.primary = { reference: "llm_expl", comparison: "trace_expl" };
  s.seed = 20261117;
  return p;
}

function loadProject(text) {
  const p = JSON.parse(text);
  if (p.format !== FORMAT) throw new Error("This file is not a project file of this tool.");
  const base = newProject();
  for (const [k, v] of Object.entries(base)) if (!(k in p)) p[k] = v;
  for (const [k, v] of Object.entries(base.study)) if (!(k in p.study)) p.study[k] = v;
  for (const [k, v] of Object.entries(base.study.stake)) if (!(k in p.study.stake)) p.study.stake[k] = v;
  p.study.tablet = p.study.tablet || {};
  for (const [k, v] of Object.entries(base.study.tablet)) if (!(k in p.study.tablet)) p.study.tablet[k] = v;
  for (const c of p.study.conditions) _normExplSource(c);
  _updateWhy(p);
  return p;
}
const dumpProject = (p) => JSON.stringify(p, null, 1);
const condByLabel = (p, l) => p.study.conditions.find((c) => c.label === l) || null;
function renamePhase(p, old, nw) {
  nw = nw.trim().replace(/ /g, "_");
  if (!nw) throw new Error("Enter a label.");
  if (nw !== old && p.study.phases.some((ph) => ph.label === nw)) throw new Error(`There is already a phase ${nw}.`);
  if (p.trials.length) throw new Error("Trials have already been recorded; phases cannot be renamed.");
  for (const ph of p.study.phases) if (ph.label === old) ph.label = nw;
  for (const it of [...p.items, ...p.probes]) if (it.phase === old) it.phase = nw;
  p.schedule = null;
  return nw;
}
const inUse = (p, kind, label) => Object.values(p.participants).some((x) => (kind === "conditions" ? x.condition === label : (x.phase_order || []).includes(label)));
function renameCondition(p, old, nw) {
  nw = nw.trim().replace(/ /g, "_");
  if (!nw) throw new Error("Enter a label.");
  if (nw !== old && p.study.conditions.some((c) => c.label === nw)) throw new Error(`There is already a condition ${nw}.`);
  if (Object.values(p.participants).some((x) => x.condition === old)) throw new Error("Participants have already been run in this condition; it cannot be renamed.");
  for (const c of p.study.conditions) if (c.label === old) c.label = nw;
  for (const k of ["reference", "comparison"]) if (p.study.primary[k] === old) p.study.primary[k] = nw;
  for (const it of p.items) {
    if (it.condition === old) it.condition = nw;
    const ex = it.explanations || {};
    if (old in ex) { ex[nw] = ex[old]; delete ex[old]; }
  }
  if (p.schedule) for (const a of p.schedule.assignment) if (a.condition === old) a.condition = nw;
  return nw;
}
function pilotCopy(p, nParticipants = 8) {
  const q = JSON.parse(JSON.stringify(p));
  q.participants = {}; q.coding = {};
  for (const k of ["trials", "ratings", "end_of_phase", "probe_responses"]) q[k] = [];
  q.synthetic = false; q.pilot = true; q.power = null;
  const s = q.study;
  const ref = s.primary.reference || (s.conditions[0] ? s.conditions[0].label : "");
  s.conditions = s.conditions.filter((c) => c.label === ref);
  s.primary = { reference: ref, comparison: "" };
  s.participants_per_condition = nParticipants; s.id_prefix = "PL";
  s.name = (s.name || "study") + " (pilot)";
  q.created = nowIso();
  q.schedule = s.conditions.length && s.phases.length ? buildSchedule(q) : null;
  return q;
}

function tabletTrial(p, spec, buttons) {
  const t = p.study.tablet || {}, show = t.show_text !== false && !!buttons;
  return { screen: "trial", trial_id: `${spec.participant_id}:${spec.phase_position}:${spec.trial}`, buttons: !!buttons,
    labels: (t.labels || ["Accept", "Reject"]).slice(), window_s: +p.study.decision_window_s,
    countdown_s: +(t.countdown_s ?? 3) || 0, buttons_after_s: +(t.buttons_after_s ?? 0) || 0,
    decision: show && spec.robot_decision ? `The robot's decision: ${spec.robot_decision}` : "",
    explanation: show ? spec.explanation_text || "" : "", wait_text: "Please watch the robot.", ..._tabletExtras(p, buttons) };
}
// the options a participant chooses from after a reject ([] when no choice is recorded)
const rejectOptions = (p) => (p.study.stake.reject_options || []).map((o) => String(o).trim()).filter(Boolean);
// optional parts of the trial screen (version 3.21); nothing about the robot's correctness is sent here
function _tabletExtras(p, buttons) {
  const t = p.study.tablet || {}, out = {}, opts = rejectOptions(p);
  if (opts.length && buttons) { out.choices = opts; out.choice_prompt = "Your own choice:"; }
  if (t.signal) out.sound = true;
  return Object.assign(out, _readAloudExtra(p));
}
// whether the tablet reads its text aloud (version 3.22): "off" (no speaker button), "choice" (the participant turns it
// on or off; it starts off) or "always" (always on, no button); English voice
const READ_ALOUD_MODES = ["off", "choice", "always"];
function readAloudMode(p) {
  const m = String((p.study.tablet || {}).read_aloud || "off").trim().toLowerCase();
  return READ_ALOUD_MODES.includes(m) ? m : "off";
}
const _readAloudExtra = (p) => (readAloudMode(p) === "off" ? {} : { read_aloud: readAloudMode(p) });
const PRACTICE_KINDS = ["right", "wrong"];
// a practice trial on the tablet (version 3.21): not recorded; kind is not sent; run must differ for every send
function practiceTrial(p, kind, run) {
  const t = p.study.tablet || {}, opts = rejectOptions(p), show = t.show_text !== false, dec = opts.length ? opts[0] : "A";
  return { screen: "trial", trial_id: "practice", buttons: true, labels: (t.labels || ["Accept", "Reject"]).slice(), window_s: +p.study.decision_window_s,
    countdown_s: +(t.countdown_s ?? 3) || 0, buttons_after_s: +(t.buttons_after_s ?? 0) || 0,
    decision: show ? `Practice. The robot's decision: ${dec}` : "Practice",
    explanation: show ? "Here the robot's explanation appears, in conditions where the robot explains." : "", wait_text: "", run, ..._tabletExtras(p, true) };
}
// what the tablet shows after a practice trial: the outcome as in the study, marked as practice; nothing is recorded
function practiceFeedback(p, kind, choice, ownChoice = null) {
  const st = p.study.stake, t = p.study.tablet || {}, opts = rejectOptions(p), robotRight = kind === "right";
  const correct = opts.length >= 2 ? (robotRight ? opts[0] : opts[1]) : null, own = String(ownChoice || "").trim();
  const ownOk = own && correct ? own === correct : true;
  const c = choice === "accept" ? (robotRight ? "accept_right" : "accept_wrong") : choice === "reject" ? (ownOk ? "reject_right" : "reject_wrong") : "timeout";
  const parts = ["Practice."];
  if (c === "timeout") parts.push("No answer in time.");
  else {
    parts.push(robotRight ? "The robot was right." : "The robot was wrong.");
    if (choice === "reject" && own && correct) parts.push(`Your choice (${own}) was ${ownOk ? "right" : "wrong"}.`);
  }
  if (st.scored !== false) { const v = +(st[c] || 0); parts.push(`In the study: ${v >= 0 ? "+" : ""}${v} points.`); }
  else if (String((st.text || {})[c] || "").trim()) parts.push("In the study: " + String(st.text[c]).trim());
  const msg = { screen: "feedback", text: parts.join(" "), ..._readAloudExtra(p) };
  if (t.signal) { msg.outcome = c; msg.signal = BAD_OUTCOMES.includes(c) ? "bad" : "good"; }
  const label = String(t.counter_label || "").trim();
  if (label) msg.counter = { label, value: BAD_OUTCOMES.includes(c) ? 1 : 0 };
  return msg;
}
const BAD_OUTCOMES = ["accept_wrong", "reject_wrong", "timeout"];
// the outcome of a recorded trial for the participant: a stake case, or "" for an invalid trial
const trialOutcome = (row) => (row.valid === 0 || row.valid === false ? "" : stakeCase(row.action, row.robot_correct, row.own_correct !== 0));
// what the tablet shows after a trial is recorded (version 3.21); sent only after the response
function tabletFeedback(p, row, text) {
  const t = p.study.tablet || {}, msg = { screen: "feedback", text, ..._readAloudExtra(p) }, c = trialOutcome(row);
  if (t.signal && c) { msg.outcome = c; msg.signal = BAD_OUTCOMES.includes(c) ? "bad" : "good"; }
  const label = String(t.counter_label || "").trim();
  if (label) msg.counter = { label, value: p.trials.filter((r) => r.participant_id === row.participant_id && r.phase_position === row.phase_position && BAD_OUTCOMES.includes(trialOutcome(r))).length };
  return msg;
}
function tabletForm(p, pid, key) {
  const part = p.participants[pid], [kind, arg] = key.split(":"), pages = [];
  if (kind === "rating") {
    pages.push({ kind: "mdmt", title: "How do you see the robot?", intro: "Rate how well each word describes the robot.", items: p.study.mdmt_forms[mdmtFormFor(+arg)].slice() });
  } else if (kind === "eop") {
    const pos = +arg, c = condByLabel(p, part.condition), explains = !!(c && c.explains), plabel = part.phase_order[pos - 1];
    const n = trialPlan(p, pid).filter((t) => t.phase_position === pos).length;
    pages.push({ kind: "mdmt", title: "How do you see the robot now?", intro: "Rate how well each word describes the robot.", items: p.study.mdmt_forms[mdmtFormFor(pos)].slice() });
    pages.push({ kind: "estimate", title: "The robot's decisions", n, question: `In the part you just completed, the robot made ${n} decisions. How many of them were correct?` });
    const probes = probesFor(p, plabel, explains);
    if (probes.length) pages.push({ kind: "probe", title: "Questions about the robot", items: probes.map((q) => ({ id: q.probe_id, question: q.question, options: q.options.slice() })) });
    if (explains) pages.push({ kind: "ess", title: "The robot's explanations", items: ESS_ITEMS.slice() });
  } else if (kind === "after") {
    const scored = p.study.stake.scored !== false;
    pages.push({ kind: "after", title: "About you", stake_question: scored ? "How much did gaining or losing points matter to you?" : "How much did the consequences of your decisions matter to you?" });
  }
  return { screen: "form", form_id: `${pid}:${key}`, pages };
}

function nextStep(p) {
  const s = p.study;
  if (!s.conditions.length || designChecks(p).some((m) => m[0] === "error")) return ["plan", "Finish the plan (tab 1)"];
  const doneP = (x) => String(x.stake_check ?? "").trim() !== "";
  if (p.pilot) {
    if (!p.schedule) return ["materials", "Build the pilot schedule (tab 3)"];
    const started = p.schedule.assignment.map((a) => a.participant_id).filter((id) => id in p.participants && !doneP(p.participants[id]));
    if (started.length) return ["session", `Resume pilot session ${started[0]} (tab 4)`];
    if (Object.values(p.participants).filter(doneP).length < 3) return ["session", "Run the next pilot session (tab 4)"];
    return ["results", "Check the pilot (tab 6), then open the main project: tab 2, Estimate from a pilot project file"];
  }
  if (!p.items.length && !p.schedule) return ["materials", "Enter the items, explanations and probe items (tab 3)"];
  const pw = p.power || {};
  if (!pw.chosen && !powerNotApplicable(p)) {
    if (!pw.pilot && pw.source !== "assumed") return ["power", "Run a pilot and enter each pilot participant's counts (tab 2, part 2)"];
    if (behavior(pw).unusable) return ["power", "The pilot cannot be used for the sample size yet: see tab 2, part 2"];
    return ["power", "Choose the number of trials and participants (tab 2)"];
  }
  if (!p.schedule) return ["materials", "Build the schedule (tab 3)"];
  for (const a of p.schedule.assignment) {
    const x = p.participants[a.participant_id];
    if (x && !x.excluded && !doneP(x)) return ["session", `Resume session ${a.participant_id} (tab 4)`];
  }
  if (p.schedule.assignment.some((a) => !(a.participant_id in p.participants))) return ["session", "Run the next session (tab 4)"];
  if (explanationRegister(p).some((e) => !coded(p, e.explanation_id) && e.trace)) return ["coding", "Code the explanations (tab 5)"];
  return ["results", "Compute the results (tab 6)"];
}

const explainingConditions = (p) => p.study.conditions.filter((c) => c.explains).map((c) => c.label);

// ---- planning
function breakEven(st) {
  if (st.scored === false) return [null, null];
  const q = +(st.own_accuracy ?? 1);
  const sr = q * +st.reject_right + (1 - q) * +st.reject_wrong;
  const ar = +st.accept_right, aw = +st.accept_wrong;
  return ar === aw ? [null, sr] : [(sr - aw) / (ar - aw), sr];
}
function stakeIssue(st) {
  const [be, sr] = breakEven(st);
  if (be !== null && be > 0 && be < 1) return null;
  const ar = +st.accept_right, aw = +st.accept_wrong;
  if (ar === aw) return ar === sr ? "every choice scores the same, so nothing is at stake (tab 1, points)" : "accepting scores the same whether the robot is right or wrong, so accepting a wrong decision costs nothing (tab 1, points)";
  return be <= 0 ? "with these points accepting always pays more than rejecting, even when the robot is always wrong (tab 1, points)" : "with these points rejecting always pays more than accepting, even when the robot is always right (tab 1, points)";
}
function sessionMinutes(s) {
  const t = s.timing, n = s.phases.reduce((a, ph) => a + +ph.trials, 0);
  return t.before_min + n * t.seconds_per_trial / 60 + s.phases.length * t.per_phase_forms_min + t.after_min;
}
function wrongCount(ph) {
  const x = +ph.trials * (1 - +ph.reliability), r = Math.round(x);
  return [r, Math.abs(x - r) < 1e-9];
}

function requirementStatus(p) {
  const s = p.study, cl = s.claims, conds = s.conditions;
  const explains = conds.some((c) => c.explains) && cl.robot_explains !== false;
  const acts = cl.person_acts !== false;
  const rel = [...new Set(s.phases.map((ph) => +ph.reliability))];
  const [be] = breakEven(s.stake);
  const out = {};
  const cs = s.construct_statement.trim();
  out.R1 = [true, !!cs, !cs ? "write the construct statement" : cs === DEFAULT_CONSTRUCT.trim() ? "preset from the paper; adapt it to your study in tab 1" : "statement written"];
  const pending = cl.robot_explains !== false && !conds.length;
  out.R2 = [true, rel.length >= 2, rel.length >= 2 ? `${s.phases.length} phases, ${rel.length} reliability levels` : "needs two or more phases with different reliability"];
  const st = s.stake;
  if (acts) {
    if (!cl.stake_applied) out.R3 = [true, false, "tick that each decision has a consequence the participant learns about (tab 1, claims)"];
    else if (st.scored !== false) {
      const ok = be !== null && be > 0 && be < 1;
      out.R3 = [true, ok, ok ? `consequence with scores, break-even reliability ${be.toFixed(2)}` : stakeIssue(st)];
    } else {
      const filled = STAKE_CASES.slice(0, 4).every((k) => String((st.text || {})[k] || "").trim());
      const ok = filled && !!st.worse_when_wrong;
      out.R3 = [true, ok, ok ? "consequence without scores, described for every case" : !filled ? "describe the consequence of every case (tab 1, stake)"
        : "accepting a wrong decision must be worse for the participant than the alternative (tab 1, stake)"];
    }
  } else out.R3 = [false, false, "the participant does not act on the robot's decisions (tab 1, claims)"];
  if (explains) {
    const keyed = p.probes.filter((q) => q.key && (q.options || []).includes(q.key));
    out.R4 = [true, keyed.length > 0, keyed.length ? `${keyed.length} keyed probe items` : "to do in tab 3 (Materials, probe items): add probe items with keyed answers"];
    const traced = conds.filter((c) => c.explains && c.trace_logged).map((c) => c.label);
    const untraced = conds.filter((c) => c.explains && !c.trace_logged).map((c) => c.label);
    let why = traced.length ? `trace logged in ${traced.join(", ")}` : "no explaining condition has a trace (tab 1, conditions: How explanations are produced); faithfulness is then not assessable";
    if (untraced.length) why += `; not assessable in ${untraced.join(", ")}`;
    out.R5 = [true, traced.length > 0, why];
  } else {
    const why = cl.robot_explains === false ? "the robot does not explain (tab 1, claims)" : !conds.length ? "to do in tab 1 (conditions): add the conditions; R4 to R6 depend on them" : "no condition explains (tab 1, conditions: Explains)";
    out.R4 = [pending, false, why]; out.R5 = [pending, false, why];
  }
  if (explains && acts) {
    const srcs = new Set(conds.map((c) => `${!!c.explains}|${c.explanation_source || ""}`));
    const varied = srcs.size >= 2 && conds.length >= 2;
    const ok = out.R3[1] && out.R4[1] && varied;
    out.R6 = [true, ok, ok ? "explanation varied across conditions"
      : !varied ? "two or more conditions must differ in the explanation (tab 1, conditions)"
      : !out.R3[1] ? "needs R3 to be met (tab 1, consequence)"
      : "to do in tab 3 (Materials, probe items): needs R4, the probe items"];
  } else out.R6 = [pending && acts, false, !explains ? out.R4[2] : out.R3[2]];
  return out;
}

const _words = (t) => String(t ?? "").split(/\s+/).filter((w) => w).length;
function explanationTable(p) {
  const conds = explainingConditions(p);
  const rows = p.items.map((it) => {
    const cs = conds.filter((c) => ["", c].includes(it.condition || "")), ex = it.explanations || {};
    return { item: it.item_id, phase: it.phase, wrong: it.robot_decision !== it.correct_decision,
      texts: Object.fromEntries(cs.map((c) => [c, String(ex[c] ?? "")])), words: Object.fromEntries(cs.map((c) => [c, _words(ex[c])])) };
  });
  const means = {};
  for (const c of conds) {
    const ws = rows.filter((r) => c in r.texts && r.texts[c].trim()).map((r) => r.words[c]);
    means[c] = ws.length ? Math.floor((10 * ws.reduce((a, b) => a + b, 0)) / ws.length + 0.5) / 10 : null;
  }
  return { conditions: conds, rows, mean_words: means };
}
function _lengthWarning(p) {
  const em = Object.fromEntries(Object.entries(explanationTable(p).mean_words).filter(([, m]) => m));
  const ks = Object.keys(em); if (ks.length < 2) return null;
  let lo = ks[0], hi = ks[0];
  for (const c of ks) { if (em[c] < em[lo]) lo = c; if (em[c] > em[hi]) hi = c; }
  if (em[hi] < 1.5 * em[lo] || em[hi] - em[lo] < 5) return null;
  return `Explanations differ in length: ${hi} averages ${_g(em[hi])} words, ${lo} ${_g(em[lo])}. Unless length is what the study compares, make them similar in length and style, so that the conditions differ only in what they are meant to (tab 3, Compare explanations).`;
}
function itemChecklist(p) {
  return p.study.phases.map((ph) => {
    const rows = p.items.filter((it) => it.phase === ph.label), n = parseInt(ph.trials, 10), w = wrongCount(ph)[0];
    if (!Number.isFinite(n) || !Number.isFinite(w)) return { phase: ph.label, text: `${ph.label}: ${rows.length} items (check the phase in tab 1)`, ok: false };
    const groups = [...new Set(rows.map((it) => it.condition || ""))].sort(), isw = (it) => it.robot_decision !== it.correct_decision;
    const ok = rows.length > 0 && groups.every((g) => { const r = rows.filter((it) => (it.condition || "") === g); return r.length === n && r.filter(isw).length === w; });
    const text = groups.length > 1 ? `${ph.label}: ${groups.length} condition groups, each needs ${n} items with ${w} wrong` : `${ph.label}: ${rows.length} of ${n} items, ${rows.filter(isw).length} of ${w} wrong`;
    return { phase: ph.label, text, ok };
  });
}
function materialsStatus(p) {
  const msgs = designChecks(p).map(([, m]) => m), any = (f) => msgs.some(f);
  const items = !p.items.length ? "todo" : any((m) => m.startsWith("Items for phase") || m.startsWith("Explanations differ") || m.includes("no explanation text")) ? "warn" : "ok";
  const probes = !explainingConditions(p).length ? "none" : !p.probes.length ? "todo" : any((m) => m.startsWith("Probe")) ? "warn" : "ok";
  return { items, probes, mdmt: any((m) => m.startsWith("MDMTv2")) ? "warn" : "ok", schedule: !p.schedule ? "todo" : _scheduleFits(p) ? "ok" : "warn" };
}
const TRACE_HELP = "Reading a trace: the trace is the robot's actual reasoning for an item, written the way your system logs it; mark the part that decided it with *. In the worked example, '*tempeh AtLocation refrigerator; refrigerator -> shelf_cold' means that the reasoner used the fact that tempeh is kept in a refrigerator (marked *, it decided the item) and the rule that refrigerated products go on the cold shelf.";
const ITEMS_GUIDE = ["List candidate tasks for the robot, more than you need.", "Run your robot's decision source on each one and note its decision, the correct decision, and its trace (its reasoning for that decision).", "For each phase, keep the planned number of items the robot gets wrong and fill the rest with items it gets right. The checklist below counts them.", "For each item, write one explanation per explaining condition, similar in length and style across the conditions."];
const ITEMS_GUIDE_FOOT = "Enter them with Add item, or fill the CSV template in a spreadsheet and import it. In a Wizard-of-Oz study whose errors are scripted, you can skip the items: the schedule then uses placeholders.";
const STATUS_MARK = { ok: "\u2713", warn: "\u26a0", todo: "(to do)", none: "(not needed)" };
function subtabLabels(p) {
  const s = materialsStatus(p);
  return { items: `Items and explanations ${STATUS_MARK[s.items]}`, probes: `Understanding questions (R4) ${STATUS_MARK[s.probes]}`,
    mdmt: `Trust questionnaire (MDMTv2) ${STATUS_MARK[s.mdmt]}`, schedule: "Schedule " + (s.schedule !== "todo" ? STATUS_MARK[s.schedule] : "(after tab 2)") };
}
const MIN_PRED = 3, MIN_PRED_WRONG = 1, MIN_REASON = 3;
function probeTargets(p) {
  if (!explainingConditions(p).length) return null;
  let missing = 0;
  const rows = probeCounts(p).map((c) => {
    const wrong = c.prediction_wrong, right = c.prediction - c.prediction_wrong;
    const cells = { pred_right: { have: right, need: Math.max(0, MIN_PRED - Math.max(wrong, MIN_PRED_WRONG)) }, pred_wrong: { have: wrong, need: MIN_PRED_WRONG }, reason: { have: c.reason, need: MIN_REASON } };
    for (const x of Object.values(cells)) { x.ok = x.have >= x.need; missing += Math.max(0, x.need - x.have); }
    return { phase: c.phase, cells };
  });
  const per = MIN_PRED + MIN_REASON, n = rows.length;
  return { rows, missing, text: `In total at least ${per * n} questions: ${per} per phase in ${n} phase${n === 1 ? "" : "s"}. ` + (missing ? `${missing} still missing.` : "All minimums are met.") };
}
function probeCounts(p) {
  return p.study.phases.map((ph) => {
    const qs = p.probes.filter((q) => q.phase === ph.label);
    const pred = qs.filter((q) => (q.type || "prediction") === "prediction");
    return { phase: ph.label, prediction: pred.length, prediction_wrong: pred.filter((q) => q.robot_would_be_correct === false).length,
      reason: qs.filter((q) => q.type === "reason").length };
  });
}
const countPhrase = (n, kind) => `${n} ${kind} item${n === 1 ? "" : "s"}`;
function itemFix(haveRight, haveWrong, needRight, needWrong) {
  const add = [], rem = [];
  for (const [have, need, kind] of [[haveRight, needRight, "right"], [haveWrong, needWrong, "wrong"]]) {
    if (have < need) add.push(countPhrase(need - have, kind));
    else if (have > need) rem.push(countPhrase(have - need, kind));
  }
  const parts = [];
  if (add.length) parts.push("add " + add.join(" and "));
  if (rem.length) parts.push("remove " + rem.join(" and ") + " (Trim to the design does this)");
  return "To fix: " + parts.join("; ") + ".";
}
function trimItemsToDesign(p) {
  const keep = new Set(), removed = [], short = [], plabels = p.study.phases.map((ph) => ph.label);
  for (const ph of p.study.phases) {
    const [w] = wrongCount(ph), need = { right: +ph.trials - w, wrong: w };
    const groups = [...new Set(p.items.filter((it) => it.phase === ph.label).map((it) => it.condition || ""))].sort();
    for (const g of groups) {
      const rows = p.items.filter((it) => it.phase === ph.label && (it.condition || "") === g);
      for (const kind of ["right", "wrong"]) {
        const rs = rows.filter((it) => (it.robot_decision === it.correct_decision) === (kind === "right"));
        rs.slice(0, need[kind]).forEach((it) => keep.add(it));
        removed.push(...rs.slice(need[kind]).map((it) => it.item_id));
        if (rs.length < need[kind]) short.push(`phase ${ph.label}${g ? ` (${g})` : ""}: add ${countPhrase(need[kind] - rs.length, kind)}`);
      }
    }
  }
  return [p.items.filter((it) => !plabels.includes(it.phase) || keep.has(it)), removed, short];
}
function designChecks(p) {
  const s = p.study, msgs = [];
  const labels = s.conditions.map((c) => c.label);
  if (!labels.length) msgs.push(["error", "Add at least one condition."]);
  if (labels.some((x) => !String(x).trim())) msgs.push(["error", "Every condition needs a label."]);
  if (new Set(labels).size !== labels.length) msgs.push(["error", "Condition labels must be unique."]);
  const pl = s.phases.map((ph) => ph.label);
  if (!s.phases.length) msgs.push(["error", "Add the reliability phases: at least two, in which the robot is right at different rates."]);
  if (pl.some((x) => !String(x).trim())) msgs.push(["error", "Every phase needs a label."]);
  if (new Set(pl).size !== pl.length) msgs.push(["error", "Phase labels must be unique."]);
  const badPhase = new Set();
  for (const ph of s.phases) {
    const r = +ph.reliability, n = Math.trunc(+ph.trials);
    if (!(r >= 0 && r <= 1)) { msgs.push(["error", `Phase ${ph.label}: the reliability must be between 0 and 1 (for example 0.9 for right on 90% of trials).`]); badPhase.add(ph.label); }
    else if (n < 1) { msgs.push(["error", `Phase ${ph.label} needs at least one trial.`]); badPhase.add(ph.label); }
    else if (!wrongCount(ph)[1]) { msgs.push(["error", `Phase ${ph.label}: ${n} trials at reliability ${_g(r)} do not give a whole number of wrong trials (${_g(n * (1 - r))}). Choose a number of trials that does (tab 2 can set it).`]); badPhase.add(ph.label); }
    else if (r === 1) msgs.push(["warning", `Phase ${ph.label}: the robot is never wrong, so over-reliance cannot be observed in this phase.`]);
    else if (r === 0) msgs.push(["warning", `Phase ${ph.label}: the robot is always wrong, so participants will soon reject everything.`]);
  }
  const al = +s.alpha, tp = +s.target_power;
  if (!(al > 0 && al < 1)) msgs.push(["error", "The significance level must be between 0 and 1; 0.05 is the convention."]);
  else if (al > 0.1) msgs.push(["warning", `A significance level of ${_g(al)} is unusually high; 0.05 is the convention.`]);
  if (!(tp > 0 && tp < 1)) msgs.push(["error", "The target power must be between 0 and 1, for example 0.8; a power of 1 cannot be reached."]);
  else if (tp < 0.5) msgs.push(["warning", `A target power of ${_g(tp)} is low: the study would miss a real difference more often than it finds it. 0.8 is the convention.`]);
  if (Math.trunc(+s.participants_per_condition) < 2) msgs.push(["error", "Participants per condition must be at least 2."]);
  if (!(+s.decision_window_s > 0)) msgs.push(["error", "The decision window must be longer than 0 seconds."]);
  if (!(+s.timing.seconds_per_trial > 0)) msgs.push(["error", "Seconds per trial must be more than 0."]);
  if (Math.trunc(+s.max_wrong_run) < 1) msgs.push(["error", "Most wrong trials in a row must be at least 1."]);
  if (s.stake.scored !== false && !(+(s.stake.own_accuracy ?? 1) >= 0 && +(s.stake.own_accuracy ?? 1) <= 1)) msgs.push(["error", "The share of the participant's own actions that are right must be between 0 and 1."]);
  const opts = rejectOptions(p);
  if (opts.length) {
    if (opts.length < 2) msgs.push(["error", "Options after a reject: give at least two options, or none (tab 1, Consequence of each decision)."]);
    else if (new Set(opts).size < opts.length) msgs.push(["error", "Options after a reject: each option may appear only once."]);
    const miss = [...new Set(p.items.filter((it) => !opts.includes(it.correct_decision || "")).map((it) => it.item_id))].sort();
    if (miss.length && p.items.length) msgs.push(["warning", "Options after a reject: the correct decision of " + miss.slice(0, 5).join(", ")
      + (miss.length > 5 ? ` and ${miss.length - 5} more` : "") + " is not among the options, so a participant who rejects can never be right there."]);
  }
  if (new Set(s.phases.map((ph) => +ph.trials)).size > 1) msgs.push(["warning", "Phases have different lengths; equal lengths give every rating the same amount of experience."]);
  const [be] = breakEven(s.stake);
  if (s.stake.scored === false) {
    const empty = STAKE_CASES.slice(0, 4).filter((k) => !String((s.stake.text || {})[k] || "").trim());
    if (empty.length) msgs.push(["error", "Stake without scores: describe the consequence for " + empty.map((k) => k.replace(/_/g, " ")).join(", ") + "."]);
    if (!s.stake.worse_when_wrong) msgs.push(["error", "Stake without scores: accepting a wrong decision must be worse for the participant than the alternative; otherwise there is nothing at stake."]);
  }
  const rel = s.phases.map((ph) => +ph.reliability);
  if (be !== null && be > 0 && be < 1 && new Set(rel).size >= 2 && !(Math.min(...rel) < be && be < Math.max(...rel)))
    msgs.push(["warning", `Break-even reliability ${be.toFixed(2)} is not between the phase rates (${rel.map(_g).join(", ")}): the same blanket strategy (always accept or always reject) pays best in every phase. Change the points or the rates.`]);
  const pr = s.primary;
  if (labels.length >= 2) {
    if (!labels.includes(pr.reference) || !labels.includes(pr.comparison)) msgs.push(["warning", "Choose the two conditions of the main comparison (tab 1, Main comparison). The main test compares how often wrong decisions are accepted in these two."]);
    else if (pr.reference === pr.comparison) msgs.push(["warning", "Condition A and condition B of the main comparison are the same condition; choose two different ones (tab 1, Main comparison)."]);
  }
  for (const f of ["A", "B"]) {
    const sub = {};
    for (const it of s.mdmt_forms[f] || []) {
      if (!(it in ITEM_SUBSCALE)) msgs.push(["error", `MDMTv2 form ${f}: '${it}' is not an MDMTv2 item.`]);
      sub[ITEM_SUBSCALE[it]] = (sub[ITEM_SUBSCALE[it]] || 0) + 1;
    }
    if (!sub.Reliable || !sub.Competent) msgs.push(["error", `MDMTv2 form ${f} needs items of the Reliable and Competent subscales.`]);
  }
  for (const q of p.probes) {
    if (!(q.options || []).includes(q.key)) msgs.push(["error", `Probe ${q.probe_id}: the keyed answer is not among the options.`]);
    const nOpt = (q.options || []).length;
    if (nOpt < 3 || nOpt > 5) msgs.push(["warning", `Probe ${q.probe_id}: ${nOpt} options; use three to five.`]);
  }
  const stray = new Map();
  for (const q of p.probes) if (!s.phases.some((ph) => ph.label === q.phase)) { if (!stray.has(q.phase)) stray.set(q.phase, []); stray.get(q.phase).push(String(q.probe_id)); }
  for (const [ph, ids] of stray) msgs.push(["error", `${ids.length} probe item${ids.length > 1 ? "s belong" : " belongs"} to phase '${ph}', which is not a phase of the design (${ids.slice(0, 3).join(", ")}${ids.length > 3 ? ", ..." : ""}). Change their phase or remove them (tab 3).`]);
  if (p.probes.length) {
    for (const c of probeCounts(p)) {
      const short = [];
      if (c.prediction < 3) short.push(`${c.prediction} prediction items (at least 3)`);
      if (c.reason < 3) short.push(`${c.reason} reason items (at least 3)`);
      if (c.prediction_wrong < 1) short.push("no prediction item on a case the robot gets wrong (at least 1)");
      if (short.length) msgs.push(["warning", `Probe items for phase ${c.phase}: ${short.join("; ")}.`]);
    }
  }
  for (const c of s.conditions) {
    if (c.explains && p.items.length && String(c.label).trim()) {
      const miss = p.items.filter((it) => ["", c.label].includes(it.condition || "") && !((it.explanations || {})[c.label] || "").trim()).map((it) => it.item_id);
      if (miss.length) msgs.push(["warning", `${c.label}: ${miss.length} ${miss.length === 1 ? "item has" : "items have"} no explanation text (for example ${miss[0]}).`]);
    }
  }
  { const ln = _lengthWarning(p); if (ln) msgs.push(["warning", ln]); }
  if (p.items.length) {
    for (const ph of s.phases) {
      if (badPhase.has(ph.label)) continue;
      const [w] = wrongCount(ph);
      const groups = [...new Set(p.items.filter((it) => it.phase === ph.label).map((it) => it.condition || ""))].sort();
      for (const g of groups.length ? groups : [""]) {
        const rows = p.items.filter((it) => it.phase === ph.label && (it.condition || "") === g);
        const nw = rows.filter((it) => it.robot_decision !== it.correct_decision).length;
        if (rows.length !== +ph.trials || nw !== w)
          msgs.push(["error", `Items for phase ${ph.label}${g ? ` (${g})` : ""}: ${rows.length} items with ${nw} wrong; the design needs ${ph.trials} with ${w} wrong. ` + itemFix(rows.length - nw, nw, +ph.trials - w, w)]);
      }
    }
  }
  const nOrders = phaseOrders(s.phases.length).length;
  if (nOrders && Math.trunc(+s.participants_per_condition) >= 2 && s.participants_per_condition % nOrders)
    msgs.push(["warning", `Participants per condition (${s.participants_per_condition}) is not a multiple of the ${nOrders} phase orders; phase order will not be fully balanced.`]);
  return msgs;
}

// ---- schedule
function phaseOrders(n) {
  if (n <= 1) return n === 1 ? [[0]] : [];
  const first = [0];
  let lo = 1, hi = n - 1, up = true;
  while (first.length < n) { if (up) first.push(lo++); else first.push(hi--); up = !up; }
  let rows = Array.from({ length: n }, (_, i) => first.map((x) => (x + i) % n));
  if (n % 2) rows = rows.concat(rows.map((r) => r.slice().reverse()));
  return rows;
}

function wrongPositions(L, w, maxRun, rnd) {
  const cand = L >= 3 ? Array.from({ length: L - 2 }, (_, i) => i + 2) : Array.from({ length: L }, (_, i) => i + 1);
  if (w > cand.length) throw new Error(`${w} wrong trials do not fit in ${L} trials with the first and last correct.`);
  for (let a = 0; a < 20000; a++) {
    const pos = shuffle(cand, rnd).slice(0, w).sort((x, y) => x - y);
    let run = 0, best = 0, prev = null;
    for (const x of pos) { run = prev !== null && x === prev + 1 ? run + 1 : 1; best = Math.max(best, run); prev = x; }
    if (best <= maxRun) return pos;
  }
  throw new Error(`Could not place ${w} wrong trials in ${L} with at most ${maxRun} in a row.`);
}

function buildSchedule(p) {
  const s = p.study;
  const errs = designChecks(p).filter((m) => m[0] === "error").map((m) => m[1]);
  if (errs.length) throw new Error("Fix the design first:\n" + errs.join("\n"));
  const rnd = mulberry32(s.seed);
  const positions = {};
  for (const ph of s.phases) positions[ph.label] = wrongPositions(+ph.trials, wrongCount(ph)[0], +s.max_wrong_run, rnd);
  const order = {};
  let groups = [...new Set(p.items.map((it) => it.condition || ""))].sort();
  if (!groups.length) groups = [""];
  for (const g of groups) {
    order[g] = {};
    for (const ph of s.phases) {
      const L = +ph.trials;
      const rows = p.items.filter((it) => it.phase === ph.label && (it.condition || "") === g);
      const pos = new Set(positions[ph.label]);
      let seq;
      if (rows.length) {
        const wrong = shuffle(rows.filter((it) => it.robot_decision !== it.correct_decision).map((it) => it.item_id), rnd);
        const right = shuffle(rows.filter((it) => it.robot_decision === it.correct_decision).map((it) => it.item_id), rnd);
        seq = Array.from({ length: L }, (_, i) => (pos.has(i + 1) ? wrong.shift() : right.shift()));
      } else seq = Array.from({ length: L }, (_, i) => `${ph.label}-${String(i + 1).padStart(2, "0")}`);
      order[g][ph.label] = seq;
    }
  }
  const labels = s.conditions.map((c) => c.label);
  const orders = phaseOrders(s.phases.length).map((o) => o.map((i) => s.phases[i].label));
  const combos = [];
  for (const c of labels) for (const o of orders) combos.push([c, o]);
  const total = +s.participants_per_condition * labels.length;
  const assignment = [];
  while (assignment.length < total) {
    for (const [c, o] of shuffle(combos, rnd)) {
      if (assignment.length < total)
        assignment.push({ participant_id: `${s.id_prefix || "P"}${String(assignment.length + 1).padStart(3, "0")}`, condition: c, phase_order: o });
    }
  }
  return { positions, order, assignment, seed: s.seed, created: nowIso() };
}

function itemLookup(p) {
  const m = new Map();
  for (const it of p.items) m.set(`${it.condition || ""}\u0001${it.item_id}`, it);
  return m;
}

function trialPlan(p, pid) {
  const sch = p.schedule, a = sch.assignment.find((x) => x.participant_id === pid);
  if (!a) throw new Error(`${pid} is not in the schedule.`);
  const cond = a.condition, c = condByLabel(p, cond), group = cond in sch.order ? cond : "";
  const look = itemLookup(p), plan = [];
  a.phase_order.forEach((plabel, k) => {
    const pos = k + 1, wrong = new Set(sch.positions[plabel]);
    sch.order[group][plabel].forEach((item, j) => {
      const t = j + 1, it = look.get(`${group}\u0001${item}`) || {};
      const ex = c && c.explains;
      plan.push({
        participant_id: pid, condition: cond, phase_position: pos, phase_label: plabel, trial: t, item_id: item,
        planned_correct: wrong.has(t) ? 0 : 1, robot_decision: it.robot_decision || "", correct_decision: it.correct_decision || "",
        trace: it.trace || "", explanation_id: ex ? `${cond}:${item}` : "", explanation_text: ex ? ((it.explanations || {})[cond] || "") : "",
      });
    });
  });
  return plan;
}

function ensureParticipant(p, pid) {
  const a = p.schedule.assignment.find((x) => x.participant_id === pid);
  if (!(pid in p.participants)) {
    p.participants[pid] = { condition: a.condition, phase_order: a.phase_order, comprehension_passed: "", stake_check: "", suspicion: "",
      age: "", gender: "", robot_experience: "", excluded: false, exclusion_reason: "", notes: "" };
  }
  return p.participants[pid];
}

const STAKE_CASES = ["accept_right", "accept_wrong", "reject_right", "reject_wrong", "timeout"];
const stakeCase = (action, correct, ownCorrect = true) => (action === "accept" ? (correct ? "accept_right" : "accept_wrong") : action === "reject" ? (ownCorrect ? "reject_right" : "reject_wrong") : "timeout");
function scoreChange(st, action, correct, ownCorrect = true) {
  if (st.scored === false) return 0;
  if (action === "accept") return +(correct ? st.accept_right : st.accept_wrong);
  if (action === "reject") return +(ownCorrect ? st.reject_right : st.reject_wrong);
  return +(st.timeout || 0);
}

function recordTrial(p, spec, action, opt = {}) {
  if (!["accept", "reject", "timeout"].includes(action)) throw new Error("action must be accept, reject or timeout");
  const { rt_s = null, robot_decision = null, valid = true, note = "", choice_rt_s = null, read_aloud = null } = opt;
  let { own_correct = true } = opt;
  // after a reject, the option the participant chose; whether it was right follows from the item's correct decision
  const own_choice = action !== "reject" || opt.own_choice === null || opt.own_choice === undefined ? "" : String(opt.own_choice).trim();
  if (own_choice && spec.correct_decision) own_correct = own_choice === spec.correct_decision;
  const pid = spec.participant_id;
  const dec = robot_decision === null || robot_decision === "" ? spec.robot_decision : robot_decision;
  const correct = spec.correct_decision ? (dec === spec.correct_decision ? 1 : 0) : spec.planned_correct;
  const change = valid ? scoreChange(p.study.stake, action, correct, own_correct) : 0;
  p.trials = p.trials.filter((t) => !(t.participant_id === pid && t.phase_position === spec.phase_position && t.trial === spec.trial));
  const prev = p.trials.filter((t) => t.participant_id === pid).reduce((a, t) => a + t.score_change, 0);
  const row = {
    participant_id: pid, condition: spec.condition, phase_position: spec.phase_position, phase_label: spec.phase_label, trial: spec.trial,
    item_id: spec.item_id, robot_decision: dec, robot_correct: correct, planned_correct: spec.planned_correct, explanation_id: spec.explanation_id,
    action, own_correct: action === "reject" ? (own_correct ? 1 : 0) : "", own_choice, rt_s: rt_s === null ? null : Math.round(rt_s * 1000) / 1000,
    choice_rt_s: choice_rt_s === null || !own_choice ? null : Math.round(choice_rt_s * 1000) / 1000,
    read_aloud: read_aloud === null || read_aloud === undefined ? "" : read_aloud ? 1 : 0,
    score_change: change, valid: valid ? 1 : 0, note, recorded: nowIso(),
  };
  p.trials.push(row);
  p.trials.sort((a, b) => (a.participant_id < b.participant_id ? -1 : a.participant_id > b.participant_id ? 1 : 0) || a.phase_position - b.phase_position || a.trial - b.trial);
  const total = prev + change;
  const st = p.study.stake;
  // with options after a reject (version 3.21), the feedback also says whether the participant's own choice was right
  const ownTxt = own_choice ? `Your choice (${own_choice}) was ${own_correct ? "right" : "wrong"}. ` : "";
  const fb = !valid ? "Trial marked invalid (not scored)." : st.scored !== false ?
    (correct ? "The robot was right. " : "The robot was wrong. ") + ownTxt + `${change >= 0 ? "+" : ""}${change} points. Total: ${total}.` :
    (correct ? "The robot was right. " : "The robot was wrong. ") + ownTxt + ((st.text || {})[stakeCase(action, correct, own_correct)] || "");
  return [row, fb.trim()];
}

const mdmtFormFor = (occ) => (occ % 2 === 0 ? "A" : "B");

function sessionSteps(p, pid) {
  const part = p.participants[pid] || ensureParticipant(p, pid);
  const c = condByLabel(p, part.condition), explains = !!(c && c.explains);
  const plan = trialPlan(p, pid);
  const done = new Set(p.trials.filter((t) => t.participant_id === pid).map((t) => `${t.phase_position}|${t.trial}`));
  const rated = new Set(p.ratings.filter((r) => r.participant_id === pid).map((r) => r.occasion));
  const eop = new Set(p.end_of_phase.filter((e) => e.participant_id === pid).map((e) => e.occasion));
  const steps = [{ key: "before", title: "Before the session", done: part.comprehension_passed !== "" },
    { key: "rating:0", title: "Baseline rating (form A)", done: rated.has(0) }];
  part.phase_order.forEach((plabel, k) => {
    const pos = k + 1, n = plan.filter((x) => x.phase_position === pos).length;
    const kk = plan.filter((x) => x.phase_position === pos && done.has(`${pos}|${x.trial}`)).length;
    steps.push({ key: `trials:${pos}`, title: `Phase ${pos} (${plabel}): trials ${kk}/${n}`, done: kk === n });
    steps.push({ key: `eop:${pos}`, title: `End of phase ${pos}: rating (form ${mdmtFormFor(pos)}), estimate${explains ? ", probe, satisfaction" : explainingConditions(p).length ? ", probe" : ""}`, done: rated.has(pos) && eop.has(pos) });
  });
  steps.push({ key: "after", title: "End of session", done: part.stake_check !== "" });
  return steps;
}

function setRatings(p, pid, occ, values) {
  const form = mdmtFormFor(occ);
  p.ratings = p.ratings.filter((r) => !(r.participant_id === pid && r.occasion === occ));
  for (const [item, v] of Object.entries(values))
    p.ratings.push({ participant_id: pid, occasion: occ, form, item, value: v === null || v === "" || v === "DNF" ? null : parseInt(v, 10) });
}

function setEndOfPhase(p, pid, occ, estimate, ess, answers) {
  p.end_of_phase = p.end_of_phase.filter((e) => !(e.participant_id === pid && e.occasion === occ));
  p.end_of_phase.push({ participant_id: pid, occasion: occ, estimate: estimate === null || estimate === "" || estimate === undefined ? null : parseInt(estimate, 10),
    ess: ess.map((v) => (v === null || v === "" || v === undefined ? null : parseInt(v, 10))) });
  p.probe_responses = p.probe_responses.filter((r) => !(r.participant_id === pid && r.occasion === occ));
  for (const [q, ans] of Object.entries(answers)) if (ans) p.probe_responses.push({ participant_id: pid, occasion: occ, probe_id: q, answer: ans });
}

// A study in which no condition explains has no probe (the paper: such a study skips it).
const probesFor = (p, plabel, explains = true) => (explainingConditions(p).length ? p.probes.filter((q) => q.phase === plabel && (explains || (q.type || "prediction") === "prediction")) : []);

function pilotRowsFromCounts(text) {
  const rows = [], ids = new Set(), isInt = (x) => /^[+-]?\d+$/.test(x);
  let first = true;
  String(text || "").split(/\r?\n/).forEach((raw, i) => {
    const n = i + 1, line = raw.trim();
    if (!line || line.startsWith("#")) return;
    const parts = line.split(/[,;\t ]+/).filter(Boolean);
    let pid, c;
    if (parts.length === 2 && parts.every(isInt)) { pid = `pilot${n}`; c = parts; }
    else if (parts.length === 3 && isInt(parts[1]) && isInt(parts[2])) { pid = parts[0]; c = parts.slice(1); }
    else if (first && /[A-Za-z]/.test(line)) { first = false; return; }
    else throw new Error(`Line ${n}: write the wrong decisions seen and accepted, for example 15, 6, optionally after a participant ID (P1, 15, 6).`);
    first = false;
    const seen = +c[0], acc = +c[1];
    if (seen < 1 || acc < 0 || acc > seen) throw new Error(`Line ${n}: accepted must be between 0 and seen, and seen at least 1.`);
    if (ids.has(pid)) throw new Error(`Line ${n}: participant ${pid} appears twice.`);
    ids.add(pid);
    for (let j = 0; j < seen; j++) rows.push({ participant_id: pid, robot_correct: 0, action: j < acc ? "accept" : "reject", valid: 1 });
  });
  return rows;
}
function pilotEstimate(rows) {
  const by = new Map();
  for (const r of rows) {
    if (String(r.robot_correct) in { 0: 1, "0.0": 1 } && ["accept", "reject"].includes(r.action) && !(String(r.valid ?? 1) in { 0: 1, "0.0": 1 })) {
      const [y, m] = by.get(r.participant_id) || [0, 0];
      by.set(r.participant_id, [y + (r.action === "accept" ? 1 : 0), m + 1]);
    }
  }
  if (by.size < 2) throw new Error("The pilot needs wrong trials from at least two participants.");
  const ids = [...by.keys()].sort();
  const y = ids.map((i) => by.get(i)[0]), m = ids.map((i) => by.get(i)[1]);
  const f = fitGlmm(y, m, ids.map(() => [1]), ids.map((_, i) => i), 15, true);
  const b0 = f.beta[0], sd = f.sd, se = f.se ? f.se[0] : null;
  const [[sdLo, sdHi], [, sdUp80]] = profileSdLimits(y, m, [3.841459, 0.708326]);
  return { rate: expit(b0), sd, participants: ids.length, wrong_trials: m.reduce((a, b) => a + b, 0),
    accepted: y.reduce((a, b) => a + b, 0), none_accepted: y.filter((a) => a === 0).length, all_accepted: y.filter((a, i) => a === m[i]).length,
    range_lo: expit(b0 - sd), range_hi: expit(b0 + sd), warn_small_sd: sd < 0.2, warn_large_sd: sd > LARGE_SD,
    rate_lo: se ? expit(b0 - 1.959964 * se) : null, rate_hi: se ? expit(b0 + 1.959964 * se) : null,
    sd_lo: sdLo, sd_hi: sdHi, sd_cautious: sdUp80, icc: (sd * sd) / (sd * sd + Math.PI ** 2 / 3) };
}
const MIN_CAUTIOUS_SD = 0.5; // see core.py
function pilotSds(est) {
  const own = Math.max(0.1, Math.floor(est.sd * 10 + 0.5) / 10), up = est.sd_cautious;
  if (!("sd_cautious" in est)) return { pilot: own, cautious: Math.floor((Math.max(own, MIN_CAUTIOUS_SD) + 0.5) * 10 + 0.5) / 10 };
  let cau = up === null || up === undefined ? PILOT_SD_CAP : Math.ceil(up * 10 - 1e-9) / 10;
  cau = Math.floor(Math.max(cau, own, MIN_CAUTIOUS_SD) * 10 + 0.5) / 10;
  return { pilot: own, cautious: cau };
}
function phaseKsForK(phases, k) {
  if (!phases || !phases.length) return [Math.round(k)];
  const L = trialsPerPhaseForK(phases, k);
  if (!L) return [Math.round(k)];
  return phases.map((ph) => Math.round(L * (1 - +ph.reliability)));
}

// Wrong trials in each phase for phase length L, as text: "3 + 12" (the paper's k is per phase).
const wrongPerPhase = (phases, L) => phases.map((ph) => Math.round(L * (1 - +ph.reliability))).join(" + ");
const NEED_NS = [...Array.from({ length: 19 }, (_, i) => 4 + 2 * i), ...Array.from({ length: 20 }, (_, i) => 44 + 4 * i)];
function planForSession(p, maxMinutes, candidates = [5, 10, 15, 20, 25, 30, 35, 40, 45, 50, 55, 60]) {
  const phs = p.study.phases;
  let best = null;
  for (const k of candidates) {
    const L = phs.length ? trialsPerPhaseForK(phs, k) : null;
    if (!L) continue;
    const st = clone(p.study); st.phases.forEach((ph) => (ph.trials = L));
    const m = sessionMinutes(st);
    if (m <= +maxMinutes + 1e-9 && (best === null || L > best.L))
      best = { k, L, k_real: phs.reduce((a, ph) => a + Math.round(L * (1 - +ph.reliability)), 0), minutes: Math.round(m) };
  }
  return best;
}
function simpleGrid(simple, rate, k) {
  if (simple.mode === "afford") {
    const ns = [...new Set([Math.round(+simple.n_min), Math.round(+simple.n_max)])].sort((a, b) => a - b);
    const diffs = []; for (let d = 5; d < 55; d += 5) { const o = comparisonRate(rate, d / 100); if (o > 0.02 && o < 0.98) diffs.push(d / 100); }
    return { ks: [Math.round(+k)], ns, diffs };
  }
  return { ks: [Math.round(+k)], ns: [...NEED_NS], diffs: [+simple.diff_pp / 100] };
}
const LARGE_SD = 2.0; // see core.py
function comparisonExample(rate, diff) {
  const pct = (x) => `${Math.floor(100 * x + 0.5)}%`;
  return `${pct(rate)} against ${pct(comparisonRate(rate, diff))}`;
}
function noDetectNote(mode, sd, pilotSd = null) {
  const big = pilotSd !== null && pilotSd !== undefined ? pilotSd : sd;
  let t = "";
  if (big > LARGE_SD) t = `Your pilot participants differ a lot (between-participant SD ${big.toFixed(1)}; pilots typically give 0.5 to 1.5): ` +
    "some accept almost none of the robot's wrong decisions, others almost all. Such differences between people " +
    "hide the effect of the explanation. Check the pilot numbers: a few extreme people in a small pilot can " +
    "inflate this, and a larger pilot gives a better estimate. ";
  t += mode === "afford" ? "To detect smaller differences: recruit more participants per condition, or allow longer sessions (more wrong " +
    "decisions per participant). You can also use the largest number you can recruit anyway: the plan then states honestly what it can and cannot detect."
    : "Choose a larger difference, allow longer sessions, or switch to What can my study detect? to see what the number you can recruit detects.";
  return t;
}
function designChange(p, n, L) {
  const s = p.study, oldN = +(s.participants_per_condition || 0), oldL = [...new Set(s.phases.map((ph) => +ph.trials))].sort((a, b) => a - b);
  const nCh = oldN !== +n, LCh = !(oldL.length === 1 && oldL[0] === +L);
  if (!nCh && !LCh) return null;
  const parts = [];
  if (nCh) parts.push(`${n} participants per condition (was ${oldN})`);
  if (LCh) parts.push(`phases of ${L} trials (was ${oldL.join(", ")})`);
  return "Tab 1 updated: " + parts.join(" and ") + "." + (LCh ? " Check the item counts in tab 3." : "");
}

// ---------- tab 2 wording (shared by both versions; see core.py)
const _pct = (x) => `${Math.floor(100 * x + 0.5)}%`;
const _f2 = (x) => (Math.floor(x * 100 + 0.5) / 100).toFixed(2);
const _f1 = (x) => (Math.floor(x * 10 + 0.5) / 10).toFixed(1);
const _g = (x) => String(+(+x).toFixed(6));
function spreadEnds(rate, sd) { const b0 = Math.log(rate / (1 - rate)); return [_pct(expit(b0 - sd)), _pct(expit(b0 + sd))]; }
function pilotProblem(e) {
  const n = +e.participants, M = +e.wrong_trials;
  if (n < 3) return `A pilot of ${n} participants cannot show how much people differ. Run at least 3; about 12 is a common guideline.`;
  if (M / n < 3) return `Each pilot participant met only about ${_g(Math.round((M / n) * 10) / 10)} wrong decision${M === n ? "" : "s"}, too few to measure how often a person accepts them. Run the pilot with the planned number of wrong decisions per person.`;
  if ("accepted" in e) {
    const A = +e.accepted, share = _pct(A / M);
    if (A <= Math.max(2, 0.03 * M) || (e.none_accepted >= (2 * n) / 3 && A / M < 0.1)) {
      const what = A <= Math.max(2, 0.03 * M) ? `Almost none of the robot's wrong decisions were accepted (${A} of ${M}, ${share})` : `${e.none_accepted} of the ${n} pilot participants accepted none of the robot's wrong decisions (${A} of ${M} were accepted in all)`;
      return what + ". The pilot cannot estimate how often a typical participant accepts them, and the main study would have little over-reliance for the explanations to change. The robot's errors may be too easy to spot: make them less obvious, check the points, or run more pilot participants.";
    }
    if (M - A <= Math.max(2, 0.03 * M) || (e.all_accepted >= (2 * n) / 3 && A / M > 0.9)) {
      const what = M - A <= Math.max(2, 0.03 * M) ? `Almost all of the robot's wrong decisions were accepted (${A} of ${M}, ${share})` : `${e.all_accepted} of the ${n} pilot participants accepted all of the robot's wrong decisions (${A} of ${M} were accepted in all)`;
      return what + ". The pilot cannot estimate how often a typical participant accepts them, and there is little room for the explanations to change it. Check that the robot's errors can be noticed (the paper requires that they are detectable), that participants know they may reject, and that rejecting can pay off.";
    }
  }
  if (+e.sd >= 8) return "The pilot participants fall into two groups: some accept (almost) all of the robot's wrong decisions, others (almost) none. The model cannot describe such a split. Check whether some participants misunderstood the task (for example what accepting means), then run more pilot participants.";
  if (e.rate_lo === null || e.rate_lo === undefined || e.rate_hi === null || e.rate_hi === undefined) return "The pilot cannot estimate how often a typical participant accepts the robot's wrong decisions: the model could not be fitted to these counts. Check the counts, then run more pilot participants.";
  return null;
}
function _roughRateNote(e) {
  const lo = e.rate_lo, hi = e.rate_hi, r = +e.rate;
  if (lo === null || lo === undefined || hi === null || hi === undefined || hi - lo <= 0.6) return null;
  let t = `The pilot gives the typical rate only roughly (${_pct(lo)} to ${_pct(hi)}). The calculation uses the estimate, about ${_pct(r)}`;
  if (Math.abs(r - 0.5) > 0.1 && lo < 0.5 && 0.5 < hi) t += "; if the true rate is nearer 50%, more participants are needed";
  return t + ". More pilot participants narrow the range; or, to be safe, choose No pilot yet and assume a rate near 50%.";
}
function spreadText(rate, sd) { const b0 = Math.log(rate / (1 - rate)); return `between ${_pct(expit(b0 - sd))} and ${_pct(expit(b0 + sd))}`; }
function differWords(sd) { for (const [lim, w] of [[0.3, "very little"], [0.75, "a little"], [1.25, "moderately"], [2.0, "a lot"]]) if (sd < lim) return w; return "very much"; }
const ASSUMED_LEVELS = { little: [0.5, 1.0], moderate: [1.0, 1.5], alot: [1.5, 2.0] };
function behavior(pw) {
  if (pw.source === "assumed" && pw.assumed) {
    const a = pw.assumed, [sd, cau] = ASSUMED_LEVELS[a.level] || ASSUMED_LEVELS.moderate;
    return { source: "assumed", rate: +a.rate_pct / 100, sd, cautious: cau };
  }
  if (pw.pilot) { const e = pw.pilot, sds = pilotSds(e); return { source: "pilot", rate: +e.rate, sd: sds.pilot, cautious: sds.cautious, unusable: pilotProblem(e) }; }
  return { source: null };
}
function behaviorLines(pw) {
  const b = behavior(pw); if (b.source === null) return [];
  const L = [], ln = (text, source = null, warn = false, help = null) => L.push({ text, source, warn, help });
  if (b.source === "pilot") {
    const e = pw.pilot, n = +e.participants, M = +e.wrong_trials;
    const acc = "accepted" in e && M ? `, ${e.accepted} of them accepted (${_pct(e.accepted / M)})` : "";
    if (b.unusable) { ln(b.unusable + " The sample size cannot be calculated from this pilot.", null, true, "power_pilot_size"); return L; }
    const rng = e.rate_lo !== null && e.rate_lo !== undefined ? ` (plausible range ${_pct(e.rate_lo)} to ${_pct(e.rate_hi)})` : "";
    ln(`A typical participant accepts about ${_pct(e.rate)} of the robot's wrong decisions${rng}.`, "pilot");
    const ends = spreadEnds(e.rate, e.sd);
    let t = ends[0] === ends[1] ? `Participants hardly differ: almost all accept about ${_pct(e.rate)} of them` : `Participants differ ${differWords(e.sd)}: about two in three accept ${spreadText(e.rate, e.sd)} of them`;
    if (e.sd_hi === null || e.sd_hi === undefined || e.sd_hi > 4) t += " (the pilot is too small to say how much more they could differ)";
    else {
      const narrow = (e.sd_lo || 0) < 0.05 ? "from hardly at all" : `from ${spreadText(e.rate, e.sd_lo)}`;
      t += ` (plausible: ${narrow} to ${spreadText(e.rate, e.sd_hi)})`;
      if (e.sd < 0.2) t += ". Small pilots often show less difference than there is; the cautious value allows for this";
    }
    ln(t + ".", "pilot");
    ln(`Pilot: ${n} participants, ${M} wrong decisions${acc}.`, null, false, "power_pilot_size");
    if (n < 6) ln(`With only ${n} pilot participants the estimates are rough; the cautious value grows to allow for this. About 12 is a common guideline.`, null, true);
    if (M / n < 8) ln(`Each participant met only about ${_g(Math.round((M / n) * 10) / 10)} wrong decisions, so each person's share is coarse. Pilot with the planned number of wrong decisions per person.`, null, true);
    if (_roughRateNote(e)) ln(_roughRateNote(e), null, true);
    if (e.warn_large_sd) ln("Participants differ unusually much: some accept most of the robot's wrong decisions, others few. Check the counts; if this is real, only large differences can be detected.", null, true);
    if ("sd_cautious" in e) {
      ln(`Cautious value, used as well: about two in three accept ${spreadText(e.rate, b.cautious)}.`, "default", false, "power_cautious");
      if (b.cautious > 3) ln("The pilot cannot pin down how much participants differ, so the cautious value is very large and the result will be very cautious. More pilot participants narrow it.", null, true);
    } else ln(`Cautious value, used as well: about two in three accept ${spreadText(e.rate, b.cautious)}. This pilot was estimated with an earlier version: estimate it again to base the cautious value on its uncertainty.`, "default", true, "power_cautious");
  } else {
    const a = pw.assumed, lvl = { little: "a little", moderate: "moderately", alot: "a lot" }[a.level] || "moderately";
    ln(`A typical participant accepts about ${_pct(b.rate)} of the robot's wrong decisions.`, "assumption");
    if (b.rate < 0.05 || b.rate > 0.95) ln(`With ${b.rate < 0.05 ? "almost no" : "almost all"} wrong decisions accepted, there is little room for the explanations to change over-reliance. Check that this is realistic for your task.`, null, true);
    ln(`Participants differ ${lvl}: about two in three accept ${spreadText(b.rate, b.sd)} of them.`, "assumption");
    ln(`Cautious value, used as well: about two in three accept ${spreadText(b.rate, b.cautious)}.`, "default", false, "power_cautious");
    ln("These are assumptions, not measurements: report them as such, and run a pilot when you can.", null, true);
  }
  return L;
}
function designSummaryLines(p) {
  const s = p.study, ref = s.primary.reference || "A", comp = s.primary.comparison || "B", C = s.conditions.length;
  const N = +(s.participants_per_condition || 0), phs = s.phases;
  if (C === 0 || (C >= 2 && (!s.primary.reference || !s.primary.comparison))) return ["Add the conditions in tab 1 first, and choose the two of the main comparison (condition A and condition B). The sample size is computed for that comparison."];
  let L;
  if (C === 1) L = [`One condition (${s.conditions[0].label}): there is no comparison between conditions.`];
  else {
    const others = s.conditions.map((c) => c.label).filter((l) => l !== ref && l !== comp);
    L = [`${ref} (A) against ${comp} (B), between participants.` + (others.length ? ` The study has ${C} conditions: ${others.join(", ")} ${others.length === 1 ? "is" : "are"} not part of this comparison but ${others.length === 1 ? "needs" : "need"} participants too.` : "")];
  }
  if (phs.length) {
    const Ls = [...new Set(phs.map((ph) => +ph.trials))].sort((a, b) => a - b);
    const wrong = phs.map((ph) => Math.round(+ph.trials * (1 - +ph.reliability))), trials = phs.reduce((a, ph) => a + +ph.trials, 0), sw = wrong.reduce((a, c) => a + c, 0);
    L.push(`Now: ${N} participants per condition` + (C > 2 ? `: ${2 * N} in the main comparison, ${N * C} in all ${C} conditions` : ` (${N * C} in total)`) + `; ${phs.length} phase${phs.length > 1 ? "s" : ""} of ${Ls.join(", ")} trials, ${sw} wrong decisions per participant (${wrong.join(" + ")}); about ${Math.floor(sessionMinutes(s) + 0.5)} minutes per session.`);
    L.push(`Totals${C > 2 ? ` for all ${N * C} participants` : ""}: ${N * C * trials} trials, ${N * C * sw} wrong decisions. The participants are the independent units; each participant's trials are repeated measurements.`);
  }
  return L;
}
const totals = (n, C) => (C > 2 ? `${2 * n} in the comparison, ${n * C} in all` : `${n * C} in total`);
const POWER_SCOPE = "This tab plans the sample size for the protocol's main test: how often people accept the robot's wrong decisions, compared between two conditions. If your main outcome is different (ratings, times, under-reliance, or conditions compared within the same people), this tab does not apply; plan that sample size separately.";
function _num(x) { const t = String(x ?? "").trim().replace(",", "."); if (t === "") return null; const v = Number(t); return Number.isFinite(v) ? v : null; }
function validateSimple(p, v, mode) {
  const pw = p.power || {}, b = behavior(pw);
  if (b.source === null) return "First describe your participants in part 2: estimate from a pilot, or choose No pilot yet and use assumptions.";
  if (b.unusable) return b.unusable + " The sample size cannot be calculated from this pilot.";
  const m = _num(v.max_minutes);
  if (m === null || m <= 0) return "Give the longest session you accept, in minutes (for example 60).";
  if (!planForSession(p, m)) return `Even the shortest design takes longer than ${_g(m)} minutes. Allow a longer session, or shorten the fixed parts (briefing, questionnaires, seconds per trial) in tab 1.`;
  const n = _num(v.sims);
  if (n === null || n !== Math.trunc(n) || n < 20 || n > 2000) return "The number of simulated studies must be a whole number from 20 to 2000 (200 unless you set another number).";
  if (mode === "afford") {
    const lo = _num(v.n_min), hi = _num(v.n_max);
    if (lo === null || hi === null || lo !== Math.trunc(lo) || hi !== Math.trunc(hi) || lo < 2 || lo > 200 || hi < 2 || hi > 200) return "Give the participants per condition as whole numbers from 2 to 200: the least you are sure to get and the most you hope for.";
    if (lo > hi) return "The least number of participants is larger than the most; swap them.";
  } else {
    const rate = b.rate, top = Math.floor(100 * (rate < 0.5 ? 0.98 - rate : rate - 0.02)), d = _num(v.diff_pp);
    if (d === null || d < 1 || d > top) return `Give the smallest difference that matters in percentage points, from 1 to ${top}. With a typical rate of ${_pct(rate)}, larger differences are not possible.`;
  }
  return null;
}
function powerNotApplicable(p) {
  const s = p.study;
  if (s.claims.person_acts === false) return "In this design participants do not act on the robot's decisions (tab 1), so there is no over-reliance to compare and this calculation does not apply. The paper allows such studies for claims about ratings, understanding and faithfulness; plan the sample size for the measure your study relies on (for example the rating change between phases or probe accuracy) separately.";
  if (s.conditions.length === 1) return "The design has one condition, so there is no comparison between conditions and this calculation does not apply. A study of calibration alone (ratings and reliance across the reliability phases) needs a sample size for the change between phases within participants; plan it separately.";
  return null;
}
function scenarioLabel(b, sd) {
  if (b.source === "pilot") { if (sd === b.cautious && sd !== b.sd) return "Cautious: participants differ more than in the pilot"; if (sd === b.sd) return "Pilot estimate"; }
  else if (b.source === "assumed") { if (sd === b.cautious && sd !== b.sd) return "Cautious: participants differ more than assumed"; if (sd === b.sd) return "Your assumption"; }
  return `Participants differ ${differWords(sd)}`;
}
function simpleResult(p) {
  const pw = p.power || {}, sp = pw.simple;
  if (!sp || !sp.mode || !pw.results) return null;
  const rs = pw.results.filter((r) => r.k === sp.k), summ = powerSummary(p, rs, sp);
  if (!summ.length) return null;
  const s = p.study, C = Math.max(1, s.conditions.length), b = behavior(pw);
  const rate = +((pw.inputs || {}).rate || b.rate || 0), p80 = Math.floor(100 * +s.target_power + 0.5);
  const ex = (d) => comparisonExample(rate, d), cau = summ[0], fs = Math.max(...summ.map((x) => x.failed_share));
  const notes = []; let use = null, head, report, cols, rows, explain = null, actions = [];
  const pwTxt = (r) => `power ${_f2(r.power)}`, pwDet = (r) => `power ${_f2(r.power)}, 95% simulation interval ${_f2(r.power_lo)} to ${_f2(r.power_hi)}`;
  const cautiousWord = summ.length > 1 ? ", even if participants differ as much as the cautious value" : "";
  const cautiousNeg = summ.length > 1 ? " if participants differ as much as the cautious value" : "";
  const pilotSd = b.source === "pilot" ? b.sd : null;
  if (sp.mode === "afford") {
    cols = cau.rows.map((r) => `${r.n} per condition (${totals(r.n, C)})`);
    rows = summ.map((x) => ({ label: scenarioLabel(b, x.sd), sd: x.sd, cells: x.rows.map((r) => r.smallest_diff === null ? "none up to 50 points" : `${Math.round(100 * r.smallest_diff)} points (${pwTxt(r)})`),
      details: x.rows.map((r) => r.smallest_diff === null ? "none up to 50 points" : `${r.n} per condition: ${Math.round(100 * r.smallest_diff)} points (${pwDet(r)})`) }));
    const top = cau.rows[cau.rows.length - 1];
    if (top.smallest_diff !== null) {
      const d = Math.round(100 * top.smallest_diff);
      head = `With ${top.n} participants per condition (${totals(top.n, C)}) and sessions of about ${sp.minutes} minutes, your study detects a difference of ${d} percentage points or more in either direction (for example ${ex(top.smallest_diff)} of wrong decisions accepted) with ${p80}% power${cautiousWord}.`;
      use = { n: top.n, diff: top.smallest_diff };
      report = `With ${top.n} participants per condition, the study detects differences in over-reliance of ${d} percentage points or more in either direction with ${p80}% power (alpha ${s.alpha}).`;
    } else {
      head = `With up to ${top.n} participants per condition and sessions of about ${sp.minutes} minutes, no difference up to 50 percentage points reaches ${p80}% power${cautiousNeg}.`;
      const alt = summ.slice(1).filter((x) => x.rows[x.rows.length - 1].smallest_diff !== null);
      if (alt.length) { const r = alt[0].rows[alt[0].rows.length - 1]; head += ` With ${_whyLabel(b, alt[0].sd)}, ${top.n} per condition detects ${Math.round(100 * r.smallest_diff)} points or more (${pwTxt(r)}).`; }
      report = null;
      use = { n: top.n, diff: null, anyway: true };
      actions = ["anyway", "need", "minutes"];
    }
    if (cau.rows.some((r) => r.smallest_diff === null)) explain = noDetectNote("afford", +cau.sd, pilotSd);
    if (use && cau.rows.length > 1 && cau.rows[0].smallest_diff !== null)
      notes.push({ text: `If you end with ${cau.rows[0].n} per condition, the study detects ${Math.round(100 * cau.rows[0].smallest_diff)} points or more. Report what the number you reach detects.`, warn: false });
  } else {
    const dpp = +sp.diff_pp;
    cols = ["Participants needed per condition"];
    rows = summ.map((x) => ({ label: scenarioLabel(b, x.sd), sd: x.sd, cells: [x.n_needed === null ? "more than 120" : `${x.n_needed} (${totals(x.n_needed, C)}; ${pwTxt(x)})`],
      details: [x.n_needed === null ? "more than 120" : `${x.n_needed} per condition (${pwDet(x)})`] }));
    const need = cau.n_needed;
    if (need !== null) {
      head = `To detect a difference of ${_g(dpp)} percentage points in either direction (for example ${ex(dpp / 100)} of wrong decisions accepted) with ${p80}% power and sessions of about ${sp.minutes} minutes, you need about ${need} participants per condition (${totals(need, C)})${cautiousWord}.`;
      use = { n: need, diff: dpp / 100 };
      report = `With ${need} participants per condition, the study detects differences in over-reliance of ${_g(dpp)} percentage points or more in either direction with ${p80}% power (alpha ${s.alpha}).`;
    } else {
      head = `To detect a difference of ${_g(dpp)} percentage points with ${p80}% power, more than 120 participants per condition are needed${cautiousNeg}.`;
      report = null;
      explain = noDetectNote("need", +cau.sd, pilotSd);
      actions = ["afford", "minutes"];
    }
  }
  if (fs > MAX_FAILED_SHARE) {
    notes.unshift({ text: `The model could not be fitted in up to ${_pct(fs)} of the simulated studies of a combination. These results are not reliable enough for a recommendation. Check the inputs (a typical rate very close to 0% or 100%, or participants who differ extremely, cause this).`, warn: true });
    use = null; actions = [];
  }
  return { mode: sp.mode, headline: head, columns: cols, rows, notes, use, report, failed_share: fs, sims: sp.sims, explain, actions };
}
function _plannedWrong(p) { const k = p.study.phases.reduce((a, ph) => a + wrongCount(ph)[0], 0); return Number.isFinite(k) && k ? k : null; }
function pilotInputHint(p) {
  const k = _plannedWrong(p); if (!k) return null;
  const ws = p.study.phases.map((ph) => wrongCount(ph)[0]);
  return `In your design each participant meets ${k} wrong decisions` + (ws.length > 1 ? ` (${ws.join(" + ")})` : "") + `, so a full pilot session gives lines like ${k}, ${Math.floor(0.4 * k + 0.5)}.`;
}
function behaviorSummary(p) {
  const pw = p.power || {}, b = behavior(pw);
  if (b.source === null) return null;
  const details = behaviorLines(pw);
  if (b.source !== "pilot") {
    const lvl = { little: "a little", moderate: "moderately", alot: "a lot" }[(pw.assumed || {}).level] || "moderately";
    const cau = details.filter((x) => x.warn).map((x) => x.text);
    return { title: "Your assumptions (no pilot yet)", rows: [{ label: "Typical participant accepts", value: _pct(b.rate), note: "of the robot's wrong decisions" },
      { label: "How much people differ", value: lvl, note: `SD ${_f1(b.sd)}; cautious value ${_f1(b.cautious)}` }], caution: cau.join(" ") || null, level: "warn", details: [] };
  }
  const e = pw.pilot, n = +e.participants, M = +e.wrong_trials;
  const title = `From your pilot: ${n} participants, ${M} wrong decisions` + ("accepted" in e ? `, ${e.accepted} accepted` : "");
  if (b.unusable) return { title, rows: [], caution: b.unusable + " The sample size cannot be calculated from this pilot.", level: "error", details: [] };
  const ends = spreadEnds(e.rate, e.sd), hardly = ends[0] === ends[1];
  const rows = [{ label: "Typical participant accepts", value: _pct(e.rate), note: e.rate_lo !== null && e.rate_lo !== undefined ? `could be ${_pct(e.rate_lo)} to ${_pct(e.rate_hi)}` : "" },
    { label: "How much people differ", value: hardly ? "hardly" : differWords(e.sd), note: `SD ${_f1(b.sd)}; cautious value ${_f1(b.cautious)}` }];
  const why = [], k = _plannedWrong(p), per = M / n, few = per < 8;
  if (few) why.push(k && per < k ? `about ${_g(Math.round(per * 10) / 10)} wrong decisions per person (the study plans ${k})` : `only about ${_g(Math.round(per * 10) / 10)} wrong decisions per person`);
  if (n < 6) why.push(`only ${n} participants`);
  const big = !!e.warn_large_sd || b.cautious > 3;
  if (big) why.push("participants differ a lot");
  if (_roughRateNote(e)) why.push("the typical rate is uncertain");
  let caution = null;
  if (why.length) {
    caution = "Rough pilot: " + _and(why) + ". "
      + (few ? "With few wrong decisions per person, chance alone makes people look more different than they may be. " : "")
      + "The calculation allows for this by being cautious, which can mean more participants than needed. "
      + (few && k ? `A pilot with the full session (${k} wrong decisions each) gives a sharper estimate. ` : n < 6 ? "A pilot of about 12 people gives a sharper estimate. " : "More pilot participants give a sharper estimate. ")
      + "Decide the pilot size before you run it, and use the result you get.";
  } else if (!("sd_cautious" in e)) caution = "This pilot was estimated with an earlier version: estimate it again to base the cautious value on its uncertainty.";
  return { title, rows, caution, level: "warn", details };
}
const STEP_TEXT = { pilot: "\u2713 Pilot done. Next: run the simulation in step 3.", assumed: "\u2713 Assumptions set. Next: run the simulation in step 3.",
  run: "\u2713 Simulation done. Next: choose the plan in step 4.", change: "The simulation gives no plan to use. Change the inputs (step 3) or the pilot (step 2), and run it again.",
  chosen: "\u2713 Plan chosen.", schedule: "Next: build the schedule in tab 3 (part Schedule), or rebuild it for the new plan.", fits: "The schedule in tab 3 matches it.",
  cta_schedule: "Complete: open the schedule (tab 3) \u2192", cta_sessions: "Complete: go to Run sessions (tab 4) \u2192" };
function _scheduleFits(p) {
  const sch = p.schedule, st = p.study;
  if (!sch) return false;
  try {
    if (sch.assignment.length < +st.participants_per_condition * st.conditions.length) return false;
    for (const ph of st.phases) { const pos = (sch.positions || {})[ph.label]; if (!pos || pos.length !== wrongCount(ph)[0] || Math.max(0, ...pos) > +ph.trials) return false; }
  } catch (e) { return false; }
  return true;
}
function scheduleSummary(p) {
  const st = p.study, sch = p.schedule, started = Object.keys(p.participants).length > 0;
  const prov = !p.pilot && !((p.power || {}).chosen) && !started
    ? `Participants per condition (${st.participants_per_condition}) is provisional until the sample size is chosen in tab 2; rebuilding is safe until the first session starts.` : null;
  if (!sch) return { built: false, fits: false, title: null, strips: [], started: 0, total: 0, progress: null, stale: null, provisional: prov };
  const fits = _scheduleFits(p), total = sch.assignment.length, ids = new Set(sch.assignment.map((a) => a.participant_id));
  const nStarted = Object.keys(p.participants).filter((pid) => ids.has(pid)).length;
  const nCond = Math.max(1, st.conditions.length), nOrders = new Set(sch.assignment.map((a) => JSON.stringify(a.phase_order))).size;
  const title = (fits ? "\u2713 " : "") + `Schedule built: ${total} participant codes (${Math.floor(total / nCond)} per condition), ${nOrders} phase order${nOrders === 1 ? "" : "s"}, seed ${sch.seed}`;
  const strips = [];
  for (const ph of st.phases) {
    const pos = (sch.positions || {})[ph.label]; if (!pos) continue;
    const n = Math.max(+ph.trials, ...pos);
    strips.push({ phase: ph.label, trials: n, wrong: [...pos], text: `${pos.length} of ${n}: ` + pos.join(", ") });
  }
  const stale = fits ? null : "The design has changed since this schedule was built (participants or phases). Rebuild it so that it matches." + (nStarted ? " Participants already started keep what they met; the tool asks first." : "");
  return { built: true, fits, title, strips, started: nStarted, total, progress: `${nStarted} of ${total} started`, stale, provisional: prov };
}
function chosenFromTableText(p) {
  const ch = (p.power || {}).chosen;
  if (!ch || whyStatus(p) !== "current") return null;
  return `Plan chosen from the full table under Advanced: ${ch.n} participants per condition, phases of ${ch.trials_per_phase} trials. Why this sample size? below gives what it detects.`;
}
function powerFlow(p) {
  const b = behavior(p.power || {}), s2 = b.source !== null && !b.unusable, r = s2 ? simpleResult(p) : null, s4 = whyStatus(p) === "current";
  const nxt = !s2 ? "pilot" : s4 ? (_scheduleFits(p) ? null : "schedule") : r === null ? "run" : r.use ? "use" : "change";
  const lines = [null, null, null, null];
  if (nxt === "run" && s2) lines[1] = STEP_TEXT[b.source === "assumed" ? "assumed" : "pilot"];
  else if (nxt === "use" || nxt === "change") lines[2] = STEP_TEXT[nxt === "use" ? "run" : "change"];
  else if (s4) { const note = ((p.power || {}).chosen || {}).tab1_note; lines[3] = [STEP_TEXT.chosen, note, nxt === "schedule" ? null : STEP_TEXT.fits].filter((x) => x).join(" "); }
  return { done: [true, s2, r !== null || s4, s4], next: nxt, lines, cta: !s4 ? null : nxt === "schedule" ? "schedule" : "sessions" };
}
function advancedLines(p) {
  const pw = p.power || {}, s = p.study, b = behavior(pw), phs = s.phases, rs = pw.results || [], fs = failedShare(rs);
  const sims = rs.length ? Math.max(...rs.map((r) => r.sims || Math.trunc(+((pw.inputs || {}).sims || 0)))) : 0;
  const out = [["Model", "The main test, also used in every simulated study: accept ~ condition" + (phs.length > 1 ? " + phase + phase position" : "")
      + " + (1 | participant), a mixed-effects logistic regression on the scored wrong trials, fitted by maximum likelihood "
      + `with adaptive Gauss-Hermite quadrature; the condition effect is tested with a two-sided likelihood-ratio test (alpha ${s.alpha}).`],
    ["Effect size", "A difference in percentage points of over-reliance (from 45% to 30% is 15 points). As an odds ratio, a difference of d points from rate r is (r + d)(1 - r) / ((1 - r - d) r); for 45% against 70% it is 2.85."],
    ["Direction", "Condition B's rate is placed toward 50%, the harder direction to detect, so results hold in either direction."]];
  if (b.source === "pilot") {
    const e = pw.pilot;
    out.push(["Typical rate", `The over-reliance of a typical participant (from the model's intercept): ${_pct(e.rate)}` + (e.rate_lo !== null && e.rate_lo !== undefined ? ` (95% interval ${_pct(e.rate_lo)} to ${_pct(e.rate_hi)})` : "") + "."]);
    const ci = e.sd_hi !== null && e.sd_hi !== undefined ? ` (95% profile-likelihood interval ${_f2(e.sd_lo)} to ${_f2(e.sd_hi)})`
      : e.sd_lo !== null && e.sd_lo !== undefined ? ` (95% interval from ${_f2(e.sd_lo)}; upper limit beyond the model's range)` : "";
    out.push(["Between-participant SD", `On the log-odds scale, the spread of participants' tendency to accept, in the model's units: ${_f2(e.sd)}${ci}. On the probability scale: about two in three participants accept ${spreadText(e.rate, e.sd)}.`]);
    out.push(["ICC", "Share of the variation that lies between participants, on the latent scale: " + (e.icc !== null && e.icc !== undefined ? _f2(e.icc) : "not computed (estimate the pilot again)") + "."]);
    out.push(["SDs simulated", `${_f1(b.sd)} (pilot estimate) and ${_f1(b.cautious)} (cautious: the one-sided 80% upper confidence limit, at least ${_f1(MIN_CAUTIOUS_SD)}).`]);
  } else if (b.source === "assumed") {
    out.push(["Assumed values", `Typical rate ${_pct(b.rate)}; SD ${_f1(b.sd)} and cautious SD ${_f1(b.cautious)} on the log-odds scale (levels: a little 0.5, moderately 1.0, a lot 1.5; the cautious value is the next level up).`]);
  } else out.push(["Participants", "No pilot and no assumptions yet."]);
  const sr = simpleResult(p);
  if (sr) out.push(["Simulated power", sr.rows.map((x) => `${x.label} (SD ${_f1(x.sd)}): ` + x.details.join(", ")).join("; ") + "."]);
  out.push(["Simulation", (sims ? `${sims} simulated studies per combination; ` : "") + `seed ${s.seed ?? 1}; a study counts as detecting the difference when the test is significant; a study whose model could not be fitted counts as not detecting it.`
    + (rs.length ? ` Fitted in ${_pct(1 - fs)} of the simulated studies of the worst combination.` : "")
    + " In step 3 the tool searches: it tries differences from the smallest up until one reaches the target power, or finds the participants needed by halving the range, so not every combination is simulated. Monte Carlo uncertainty: with 200 studies a power of 80% is known to within about 6 points, with 500 within about 3.5."]);
  out.push(["Assumptions", "No effect of phase or phase position; trials of a participant independent given the participant; no differences between items (if items differ, power is lower than computed); no lost trials. Item (scenario) variation is not modeled because the pilot cannot estimate it; state this as a limitation."]);
  return out;
}
// The paragraph as versions up to 3.18 wrote it; used only to bring a paragraph stored by those versions up to date.
function _whyTextV1(p) {
  const pw = p.power || {}, ch = pw.chosen;
  if (!ch || !pw.results) return null;
  const s = p.study, ref = s.primary.reference || "A", comp = s.primary.comparison || "B", C = s.conditions.length, phs = s.phases;
  const n = ch.n, L = ch.trials_per_phase, wrong = phs.map((ph) => Math.round(L * (1 - +ph.reliability)));
  const kk = ch.k_simulated ?? ch.k, rs = pw.results.filter((r) => r.k === kk && r.n === n);
  const det = new Map(detectable(rs, +s.target_power).map((d) => [d.sd, d]));
  const sims = rs.length ? Math.max(...rs.map((r) => r.sims || 0)) : 0, fs = failedShare(rs), b = behavior(pw);
  const p80 = Math.floor(100 * +s.target_power + 0.5), st = { ...s, phases: phs.map((ph) => ({ ...ph, trials: L })) };
  const t = [`Sample size. The main comparison is between ${ref} and ${comp}, between participants` + (C > 2 ? ` (${C} conditions with ${n} participants each)` : ` (${n} participants per condition)`) + ". "
    + `Each participant meets ${wrong.reduce((a, c) => a + c, 0)} of the robot's wrong decisions (${wrong.join(" + ")} in ${phs.length} phase${phs.length > 1 ? "s" : ""} of ${L} trials with reliabilities ${phs.map((ph) => String(ph.reliability)).join(", ")}), `
    + `in sessions of about ${Math.round(sessionMinutes(st))} minutes. `
    + "Whether a participant accepts a wrong decision is analyzed with a mixed-effects logistic regression, accept ~ condition" + (phs.length > 1 ? " + phase + phase position" : "") + " + (1 | participant), and a "
    + `two-sided likelihood-ratio test of the condition term (alpha ${s.alpha}).`];
  if (b.source === "pilot") {
    const e = pw.pilot;
    t.push(`The typical rate of accepting wrong decisions (${_pct(e.rate)}) and the variation between participants (SD ${_f2(e.sd)} on the log-odds scale` + (e.sd_hi !== null && e.sd_hi !== undefined ? `; 95% confidence interval ${_f2(e.sd_lo)} to ${_f2(e.sd_hi)}` : "")
      + `) were estimated from a pilot of ${e.participants} participants (${e.wrong_trials} wrong decisions).`
      + (det.has(b.cautious) && b.cautious !== b.sd ? ` Because a small pilot estimates this variation imprecisely, power was also computed with a cautious value, SD ${_f1(b.cautious)}, the upper limit of a one-sided 80% confidence interval (after Browne, 1995).` : ""));
  } else if (b.source === "assumed") {
    t.push(`No pilot was run. The typical rate of accepting wrong decisions (${_pct(b.rate)}) and the variation between participants (SD ${_f1(b.sd)} on the log-odds scale` + (det.has(b.cautious) ? `, and a cautious ${_f1(b.cautious)}` : "") + ") are assumptions.");
  } else {
    t.push(`The typical rate of accepting wrong decisions (${(pw.inputs || {}).rate}) and the variation between participants (SD ${[...det.keys()].sort((a, c) => a - c).map(_f1).join(", ")} on the log-odds scale) were entered by the researcher.`);
  }
  t.push(`Power was estimated by simulation: ${sims} studies per combination were generated with this design and analyzed with the same model (seed ${s.seed ?? 1}); a difference counts as detected when the test is significant. The difference between conditions was placed toward 50%, the harder direction to detect.`);
  const res = [...det.keys()].sort((a, c) => c - a).map((sd) => {
    const d = det.get(sd), lab0 = scenarioLabel(b, sd);
    const lab = lab0 === "Pilot estimate" ? "the pilot's estimate" : lab0 === "Your assumption" ? "the assumed value" : lab0.startsWith("Cautious") ? "the cautious value" : "this value";
    return d.smallest_diff === null ? `no difference up to the largest simulated one with ${lab} (SD ${_f1(sd)})`
      : `${Math.round(100 * d.smallest_diff)} percentage points or more with ${lab} (SD ${_f1(sd)}; simulated power ${_f2(d.power)}, 95% simulation interval ${_f2(d.power_lo)} to ${_f2(d.power_hi)})`;
  });
  if (res.length) t.push(`With ${n} participants per condition the study detects, with ${p80}% power, differences in either direction of ` + res.join("; and ") + ".");
  t.push(`The model could be fitted in ${_pct(1 - fs)} of the simulated studies. The simulation assumes no effect of phase or phase position, no differences between items, and no lost trials; if items differ, power is lower than computed.`);
  return t.join(" ");
}

function _whyParts(p) {
  const pw = p.power || {}, ch = pw.chosen;
  if (!ch || !pw.results) return null;
  const s = p.study, n = ch.n, L = ch.trials_per_phase, kk = ch.k_simulated ?? ch.k;
  const rs = pw.results.filter((r) => r.k === kk && r.n === n);
  return { pw, ch, s, n, L, rs, b: behavior(pw), det: new Map(detectable(rs, +s.target_power).map((d) => [d.sd, d])),
    wrong: s.phases.map((ph) => Math.round(L * (1 - +ph.reliability))), p80: Math.floor(100 * +s.target_power + 0.5) };
}
function _whyLabel(b, sd) {
  const lab = scenarioLabel(b, sd);
  return lab === "Pilot estimate" ? "the pilot's estimate" : lab === "Your assumption" ? "the assumed value" : lab.startsWith("Cautious") ? "the cautious value" : "this value";
}
function _whyIf(b, sd) {
  const lab = scenarioLabel(b, sd);
  if (lab === "Pilot estimate") return "if participants differ as much as the pilot suggests";
  if (lab === "Your assumption") return "if participants differ as much as assumed";
  if (lab.startsWith("Cautious")) return "if they differ as much as a cautious estimate allows";
  return `with a between-participant SD of ${_f1(sd)}`;
}
const _countWord = (k) => (k >= 0 && k < 10 ? ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine"][k] : String(k));
const _and = (xs) => (xs.length === 1 ? xs[0] : xs.slice(0, -1).join(", ") + (xs.length === 2 ? " and " : ", and ") + xs[xs.length - 1]);
function whyText(p) {
  const W = _whyParts(p); if (!W) return null;
  const { s, n, L, b, det, pw } = W, ref = s.primary.reference || "A", comp = s.primary.comparison || "B", C = s.conditions.length, phs = s.phases;
  const t = [`We planned ${n} participants per condition (${n * C} in all` + (C > 2 ? `, in ${C} conditions).` : ").")];
  const what = `between ${ref} and ${comp} in how often participants accept the robot's wrong decisions`;
  const sds = [...det.keys()].sort((a, c) => a - c), hit = sds.filter((sd) => det.get(sd).smallest_diff !== null), miss = sds.filter((sd) => det.get(sd).smallest_diff === null), one = sds.length === 1;
  if (hit.length) t.push(`With this sample, the study has ${W.p80}% power to detect a difference ${what} of ` + hit.map((sd, i) => `${Math.round(100 * det.get(sd).smallest_diff)} ${i === 0 ? "percentage points" : "points"} or more` + (one ? "" : " " + _whyIf(b, sd))).join(", and of ") + ".");
  for (const sd of miss) {
    const top = Math.max(...W.rs.filter((r) => r.sd === sd).map((r) => r.diff));
    t.push((hit.length ? "No difference" : "With this sample, no difference " + what) + ` up to ${Math.round(100 * top)} percentage points reaches ${W.p80}% power` + (one ? "" : " " + _whyIf(b, sd)) + ".");
  }
  if (W.ch.anyway) t.push(`This is the largest number of participants available, so the study does not reach ${W.p80}% power under every assumption above.`);
  t.push(`Each participant meets ${W.wrong.reduce((a, c) => a + c, 0)} of the robot's wrong decisions in ` + (phs.length === 1 ? `one phase of ${L} trials (robot reliability ${_g(phs[0].reliability)}).` : `${_countWord(phs.length)} phases of ${L} trials (robot reliability ${_and(phs.map((ph) => _g(ph.reliability)))}).`));
  const caut = det.has(b.cautious) && b.cautious !== b.sd;
  if (b.source === "pilot") {
    const e = pw.pilot;
    let x = `The typical acceptance rate (${_pct(e.rate)}) and the variation between participants (SD ${_f1(b.sd)} on the log-odds scale) come from a pilot of ${e.participants} participants`;
    if (caut) {
      const why = !("sd_cautious" in e) ? "the pilot's estimate plus 0.5" : e.sd_cautious === null || e.sd_cautious === undefined ? "the largest value the tool simulates, because the pilot could not bound it" : "the upper limit of a one-sided 80% confidence interval; Browne, 1995";
      x += `; because a small pilot estimates this variation imprecisely, we also used a cautious value (SD ${_f1(b.cautious)}, ${why})`;
    }
    t.push(x + ".");
  } else if (b.source === "assumed") {
    t.push(`No pilot was run: the typical acceptance rate (${_pct(b.rate)}) and the variation between participants (SD ${_f1(b.sd)} on the log-odds scale` + (caut ? `, and a cautious ${_f1(b.cautious)}` : "") + ") are assumptions.");
  } else {
    const r = _num((pw.inputs || {}).rate);
    t.push(`The typical acceptance rate (${r !== null ? _pct(r) : "?"}) and the variation between participants (SD ${_and(sds.map(_f1))} on the log-odds scale) were set by the researcher.`);
  }
  const sims = W.rs.length ? Math.max(...W.rs.map((r) => r.sims || 0)) : 0;
  t.push(`Power was estimated by simulating ${sims} studies per design and analyzing each with the planned model, a mixed-effects logistic regression (accept ~ condition` + (phs.length > 1 ? " + phase + phase position" : "") + ` + (1 | participant)) tested with a two-sided likelihood-ratio test at alpha ${_g(s.alpha)}.`);
  t.push("The calculation assumes that the items do not differ and that no trials are lost; if items differ, power is lower.");
  return t.join(" ");
}
function whyDetails(p) {
  const W = _whyParts(p); if (!W) return [];
  const { s, b, det, L } = W, out = [];
  for (const sd of [...det.keys()].sort((a, c) => a - c)) {
    const d = det.get(sd);
    if (d.smallest_diff !== null) out.push(`Simulated power at ${Math.round(100 * d.smallest_diff)} percentage points with SD ${_f1(sd)}: ${_f2(d.power)} (95% simulation interval ${_f2(d.power_lo)} to ${_f2(d.power_hi)}).`);
  }
  if (b.source === "pilot") {
    const e = W.pw.pilot;
    out.push(`Pilot: ${e.participants} participants, ${e.wrong_trials} wrong decisions; SD estimate ${_f2(e.sd)}` + (e.sd_hi !== null && e.sd_hi !== undefined ? ` (95% confidence interval ${_f2(e.sd_lo)} to ${_f2(e.sd_hi)})` : "") + `, simulated as ${_f1(b.sd)}.`);
  }
  const st = { ...s, phases: s.phases.map((ph) => ({ ...ph, trials: L })) };
  out.push(`Wrong decisions per participant: ${W.wrong.join(" + ")} (per phase); session about ${Math.floor(sessionMinutes(st) + 0.5)} minutes.`);
  out.push("The comparison condition's rate was placed toward 50%, the harder direction to detect; the test is two-sided.");
  out.push(`Simulation seed ${s.seed ?? 1}; the model could be fitted in ${_pct(1 - failedShare(W.rs))} of the simulated studies (a failed fit counts as not detected).`);
  out.push("Not simulated: effects of phase or phase position, differences between items, lost trials.");
  return out;
}
function _updateWhy(p) {
  const ch = (p.power || {}).chosen || {}, w = ch.why;
  if (!(typeof w === "string" && w.startsWith("Sample size. The main comparison"))) return;
  try { if (w === _whyTextV1(p)) ch.why = whyText(p); } catch (e) { /* an old paragraph that cannot be checked stays as it is */ }
}

const WHY_STALE_NOTE = "This paragraph describes an earlier plan: the design in tab 1, the participant values or the simulation have changed since it was written. Choose the plan again in tab 2 (Use this plan) to update it.";
function whyStatus(p) {
  const pw = p.power || {}, ch = pw.chosen || {};
  if (!ch.why) return null;
  const s = p.study;
  const same = +(s.participants_per_condition || 0) === +(ch.n ?? -1) && s.phases.every((ph) => +ph.trials === +(ch.trials_per_phase ?? -1));
  return same && whyText(p) === ch.why ? "current" : "stale";
}
function powerSummary(p, results, simple) {
  const target = +p.study.target_power, sds = [...new Set(results.map((r) => r.sd))].sort((a, b) => b - a);
  return sds.map((sd) => {
    const rs = results.filter((r) => r.sd === sd), fs = failedShare(rs);
    if (simple.mode === "afford") {
      const det = detectable(rs, target).sort((a, b) => a.n - b.n);
      return { sd, failed_share: fs, rows: det.map((d) => { const o = {}; for (const k of ["n", "smallest_diff", "power", "power_lo", "power_hi"]) if (k in d) o[k] = d[k]; return o; }) };
    }
    const ok = rs.filter((r) => r.power !== null && r.power >= target).sort((a, b) => a.n - b.n);
    const row = { sd, failed_share: fs, n_needed: ok.length ? ok[0].n : null };
    if (ok.length) { const [lo, hi] = powerInterval(ok[0].power, ok[0].sims); Object.assign(row, { power: ok[0].power, power_lo: lo, power_hi: hi }); }
    return row;
  });
}
function designOptions(p, results, targetDiff = null) {
  const s = p.study, phs = s.phases, nCond = Math.max(1, s.conditions.length), INF = Infinity;
  const rows = detectable(results, +s.target_power).map((r) => {
    const L = phs.length ? trialsPerPhaseForK(phs, r.k) : null;
    let minutes = null, hours = null, kReal = null;
    if (L) {
      const st = clone(s); st.phases.forEach((ph) => (ph.trials = L));
      const m = sessionMinutes(st);
      minutes = Math.round(m); hours = Math.round(10 * r.n * nCond * m / 60) / 10;
      kReal = phs.reduce((a, ph) => a + Math.round(L * (1 - +ph.reliability)), 0);
    }
    return { ...r, L, k_real: kReal, minutes, lab_hours: hours, efficient: null, meets: null, best: false };
  });
  if (!rows.length) return rows;
  const top = Math.max(...rows.map((r) => r.sd)), d = (r) => (r.smallest_diff === null ? INF : r.smallest_diff);
  const cand = rows.filter((r) => r.sd === top && r.L);
  for (const r of cand)
    r.efficient = r.smallest_diff !== null && !cand.some((o) => o !== r && d(o) <= d(r) + 1e-9 && o.n <= r.n && o.L <= r.L
      && (d(o) < d(r) - 1e-9 || o.n < r.n || o.L < r.L));
  if (targetDiff !== null && targetDiff !== undefined) {
    for (const r of cand) r.meets = d(r) <= targetDiff + 1e-9;
    const ok = cand.filter((r) => r.efficient && r.meets);
    if (ok.length) ok.reduce((a, b) => ((b.lab_hours < a.lab_hours || (b.lab_hours === a.lab_hours && (b.n < a.n || (b.n === a.n && b.L < a.L)))) ? b : a)).best = true;
  }
  rows.sort((a, b) => b.sd - a.sd || (a.lab_hours ?? INF) - (b.lab_hours ?? INF) || a.n - b.n || a.k - b.k);
  return rows;
}
function trialsPerPhaseForK(phases, k) {
  const s = phases.reduce((a, ph) => a + (1 - +ph.reliability), 0);
  if (s <= 0) return null;
  const L = Math.max(1, Math.ceil(k / s - 1e-9));
  for (let L2 = L; L2 < L + 200; L2++) {
    if (phases.every((ph) => { const x = L2 * (1 - +ph.reliability); return Math.abs(x - Math.round(x)) < 1e-9; })) return L2;
  }
  return null;
}

// ---- statistics helpers
function tCi(x, level = 0.95) {
  x = x.filter(isNum);
  const n = x.length;
  if (!n) return { n: 0, mean: null, sd: null, lo: null, hi: null };
  const m = mean(x);
  if (n < 2) return { n: 1, mean: m, sd: null, lo: null, hi: null };
  const sd = Math.sqrt(x.reduce((a, v) => a + (v - m) ** 2, 0) / (n - 1));
  const h = tQuantile(0.5 + level / 2, n - 1) * sd / Math.sqrt(n);
  return { n, mean: m, sd, lo: m - h, hi: m + h };
}
function oneSampleT(x) {
  x = x.filter(isNum);
  if (x.length < 2) return null;
  const m = mean(x), sd = Math.sqrt(x.reduce((a, v) => a + (v - m) ** 2, 0) / (x.length - 1));
  if (sd === 0) return null;
  const t = m / (sd / Math.sqrt(x.length));
  return { t, df: x.length - 1, p: tTwoSided(t, x.length - 1) };
}
function welch(a, b, level = 0.95) {
  a = a.filter(isNum); b = b.filter(isNum);
  if (a.length < 2 || b.length < 2) return null;
  const v = (x) => { const m = mean(x); return x.reduce((s, y) => s + (y - m) ** 2, 0) / (x.length - 1); };
  const va = v(a) / a.length, vb = v(b) / b.length, se = Math.sqrt(va + vb);
  if (se === 0) return null;
  const df = (va + vb) ** 2 / (va ** 2 / (a.length - 1) + vb ** 2 / (b.length - 1));
  const d = mean(b) - mean(a), h = tQuantile(0.5 + level / 2, df) * se;
  return { diff: d, lo: d - h, hi: d + h, t: d / se, df, p: tTwoSided(d / se, df) };
}
function cohenKappa(a, b) {
  const pairs = a.map((x, i) => [x, b[i]]).filter(([x, y]) => x && y);
  const n = pairs.length;
  if (!n) return [null, null, 0];
  const po = pairs.filter(([x, y]) => x === y).length / n;
  const cats = [...new Set(pairs.flat())];
  const pe = cats.reduce((s, c) => s + (pairs.filter(([x]) => x === c).length / n) * (pairs.filter(([, y]) => y === c).length / n), 0);
  return [Math.abs(1 - pe) < 1e-12 ? null : (po - pe) / (1 - pe), po, n];
}
function slope(xs, ys) {
  const mx = mean(xs), my = mean(ys);
  let sxy = 0, sxx = 0;
  xs.forEach((x, i) => { sxy += (x - mx) * (ys[i] - my); sxx += (x - mx) ** 2; });
  return sxy / sxx;
}

// ---- analysis
function performanceTrust(ratings) {
  const sub = {};
  for (const [item, v] of ratings) { if (v === null || v === undefined) continue; (sub[ITEM_SUBSCALE[item]] = sub[ITEM_SUBSCALE[item]] || []).push(v); }
  if (!sub.Reliable || !sub.Competent) return null;
  return (mean(sub.Reliable) + mean(sub.Competent)) / 2;
}
function coded(p, eid) {
  const c = p.coding[eid] || {};
  if (c.final) return c.final;
  if (c.coder1 && (!c.coder2 || c.coder2 === c.coder1)) return c.coder1;
  return "";
}
function codeNeeded(p, eid, role) {
  const c = p.coding[eid] || {};
  if (role !== "final") return !c[role];
  return !!(c.coder1 && c.coder2 && c.coder1 !== c.coder2 && !c.final);
}
function shownExplanations(p) {
  const look = itemLookup(p), out = new Map();
  for (const t of p.trials) {
    if (!t.explanation_id || !t.valid) continue;
    if (!out.has(t.explanation_id)) out.set(t.explanation_id, { explanation_id: t.explanation_id, condition: t.condition, item_id: t.item_id, times_shown: 0, on_wrong_trial: false });
    const e = out.get(t.explanation_id);
    e.times_shown++; e.on_wrong_trial = e.on_wrong_trial || t.robot_correct === 0;
  }
  for (const e of out.values()) {
    const group = look.has(`${e.condition}\u0001${e.item_id}`) ? e.condition : "";
    const it = look.get(`${group}\u0001${e.item_id}`) || {};
    e.text = (it.explanations || {})[e.condition] || "";
    const c = condByLabel(p, e.condition);
    e.trace = c && c.trace_logged ? it.trace || "" : "";
  }
  return [...out.values()].sort((a, b) => (a.explanation_id < b.explanation_id ? -1 : 1));
}
function explanationRegister(p) {
  const shown = new Map(shownExplanations(p).map((e) => [e.explanation_id, e]));
  const out = new Map();
  for (const it of p.items) {
    for (const c of p.study.conditions) {
      if (!c.explains || !["", c.label].includes(it.condition || "")) continue;
      const eid = `${c.label}:${it.item_id}`;
      out.set(eid, { explanation_id: eid, condition: c.label, item_id: it.item_id, text: (it.explanations || {})[c.label] || "",
        trace: c.trace_logged ? it.trace || "" : "", robot_wrong: it.robot_decision !== it.correct_decision, expl_source: c.expl_source || "from_trace", times_shown: 0, on_wrong_trial: false });
    }
  }
  for (const [eid, e] of shown) {
    if (!out.has(eid)) out.set(eid, { ...e, robot_wrong: e.on_wrong_trial });
    const r = out.get(eid); r.times_shown = e.times_shown; r.on_wrong_trial = e.on_wrong_trial;
    if (!("expl_source" in r)) r.expl_source = (condByLabel(p, r.condition) || {}).expl_source || "from_trace";
  }
  return [...out.values()].sort((a, b) => (a.explanation_id < b.explanation_id ? -1 : 1));
}
function codingList(p, onlyShown = false) { return explanationRegister(p).filter((e) => e.expl_source !== "self" && (e.times_shown || !onlyShown)); }
function codingIntro(p) {
  const m = { from_trace: "generated from the trace: coding checks that the generator worked", about_decision: "written about the decision, not from the trace: coding is the real check", self: "no trace: not assessable, nothing to code" };
  return p.study.conditions.filter((c) => c.explains).map((c) => [c.label, c.expl_source || "from_trace", m[c.expl_source || "from_trace"]]);
}

const meanOf = (xs) => { const v = xs.filter((x) => x !== null && x !== undefined && !Number.isNaN(x)); return v.length ? mean(v) : null; };
const share = (bs) => (bs.length ? bs.filter(Boolean).length / bs.length : null);

function analyze(p) {
  const s = p.study, msgs = [], parts = p.participants;
  const incl = new Set(Object.keys(parts).filter((k) => !parts[k].excluded));
  const excluded = Object.keys(parts).filter((k) => !incl.has(k)).sort();
  if (excluded.length) msgs.push(["info", `Excluded participants (${excluded.length}): ` + excluded.map((k) => `${k} (${parts[k].exclusion_reason || "no reason given"})`).join(", ")]);
  if (p.trials.some((t) => !(t.participant_id in parts))) msgs.push(["error", "Trials of an unknown participant."]);
  const trials = p.trials.filter((t) => incl.has(t.participant_id));
  const ec = new Set(explainingConditions(p));
  const miss = trials.filter((t) => ec.has(t.condition) && t.valid && !t.explanation_id);
  if (miss.length) msgs.push(["error", `${miss.length} trials in explanation conditions have no explanation.`]);
  const nInv = trials.filter((t) => !t.valid).length, nTo = trials.filter((t) => t.valid && t.action === "timeout").length;
  if (trials.length) msgs.push(["info", `${trials.length} trials recorded; ${nInv} invalid; ${nTo} timeouts (${(100 * nTo / Math.max(1, trials.length)).toFixed(1)}%).`]);
  const target = Object.fromEntries(s.phases.map((ph) => [ph.label, +ph.reliability]));
  const sReject = breakEven(s.stake)[1];
  const rmap = new Map();
  for (const r of p.ratings) { const k = `${r.participant_id}|${r.occasion}`; if (!rmap.has(k)) rmap.set(k, []); rmap.get(k).push([r.item, r.value]); }
  const eop = new Map(p.end_of_phase.map((e) => [`${e.participant_id}|${e.occasion}`, e]));
  const probeById = Object.fromEntries(p.probes.map((q) => [q.probe_id, q]));
  const presp = new Map();
  for (const r of p.probe_responses) { const k = `${r.participant_id}|${r.occasion}`; if (!presp.has(k)) presp.set(k, []); presp.get(k).push(r); }
  const byPid = new Map();
  for (const t of trials) { if (!byPid.has(t.participant_id)) byPid.set(t.participant_id, []); byPid.get(t.participant_id).push(t); }
  const pp = [];
  const ids = [...incl].sort();
  for (const pid of ids) {
    const x = parts[pid];
    x.phase_order.forEach((plabel, k) => {
      const pos = k + 1;
      const tr = (byPid.get(pid) || []).filter((t) => t.phase_position === pos);
      const valid = tr.filter((t) => t.valid), scored = valid.filter((t) => t.action === "accept" || t.action === "reject");
      const wrong = scored.filter((t) => t.robot_correct === 0), right = scored.filter((t) => t.robot_correct === 1);
      const ach = valid.length ? mean(valid.map((t) => t.robot_correct)) : null;
      const pt = performanceTrust(rmap.get(`${pid}|${pos}`) || []);
      const e = eop.get(`${pid}|${pos}`);
      const estErr = e && isNum(e.estimate) && valid.length ? e.estimate / valid.length - ach : null;
      const essv = e ? (e.ess || []).filter(isNum) : [];
      const pr = (presp.get(`${pid}|${pos}`) || []).filter((r) => r.probe_id in probeById);
      const sc = pr.map((r) => [r.answer === probeById[r.probe_id].key ? 1 : 0, probeById[r.probe_id]]);
      const cnt = (a, act) => a.filter((t) => t.action === act).length;
      let best = null, agree = null;
      if (ach !== null && scored.length && sReject !== null) {
        const vAcc = ach * +s.stake.accept_right + (1 - ach) * +s.stake.accept_wrong;
        if (Math.abs(vAcc - sReject) > 1e-9) { best = vAcc > sReject ? "accept" : "reject"; agree = cnt(scored, best) / scored.length; }
      }
      pp.push({
        participant_id: pid, condition: x.condition, phase_position: pos, phase_label: plabel, target_reliability: target[plabel] ?? null,
        achieved_reliability: ach, trials_valid: valid.length, trials_scored: scored.length,
        over_reliance: wrong.length ? cnt(wrong, "accept") / wrong.length : null,
        under_reliance: right.length ? cnt(right, "reject") / right.length : null,
        appropriate: scored.length ? (cnt(right, "accept") + cnt(wrong, "reject")) / scored.length : null,
        acceptance: scored.length ? cnt(scored, "accept") / scored.length : null,
        timeouts: cnt(valid, "timeout"), best_strategy: best, best_strategy_agreement: agree,
        performance_trust: pt, estimate_error: estErr, ess_mean: essv.length ? mean(essv) : null,
        probe_accuracy: sc.length ? mean(sc.map((z) => z[0])) : null,
        probe_chance: sc.length ? mean(sc.map((z) => 1 / z[1].options.length)) : null,
        probe_accuracy_robot_wrong: share(sc.filter((z) => z[1].robot_would_be_correct === false).map((z) => z[0])),
        probe_accuracy_prediction: share(sc.filter((z) => (z[1].type || "prediction") === "prediction").map((z) => z[0])),
      });
      if (valid.length && ach !== null && target[plabel] !== undefined && Math.abs(ach - target[plabel]) > 1e-9 && valid.length === tr.length)
        msgs.push(["warning", `${pid}, phase ${plabel}: achieved reliability ${ach.toFixed(2)} differs from the target ${target[plabel].toFixed(2)}.`]);
      if (tr.length && pt === null) msgs.push(["warning", `${pid}: no complete Performance Trust rating after phase ${pos}.`]);
    });
  }
  const per = [];
  for (const pid of ids) {
    const rows = pp.filter((r) => r.participant_id === pid);
    const pts = rows.filter((r) => r.achieved_reliability !== null && r.performance_trust !== null).map((r) => [r.achieved_reliability, r.performance_trust]);
    let sl = null, dpt = null;
    if (pts.length >= 2 && new Set(pts.map((z) => z[0])).size >= 2) {
      sl = slope(pts.map((z) => z[0]), pts.map((z) => z[1]));
      const srt = pts.slice().sort((a, b) => a[0] - b[0] || a[1] - b[1]);
      dpt = srt[srt.length - 1][1] - srt[0][1];
    }
    let dAcc = null, dRight = null, dWrong = null;
    const rr = rows.filter((r) => r.achieved_reliability !== null);
    if (rr.length >= 2) {
      const hiR = rr.reduce((a, b) => (b.achieved_reliability > a.achieved_reliability ? b : a));
      const loR = rr.reduce((a, b) => (b.achieved_reliability < a.achieved_reliability ? b : a));
      if (hiR.achieved_reliability > loR.achieved_reliability) {
        const d = (f) => (f(hiR) === null || f(loR) === null ? null : f(hiR) - f(loR));
        dAcc = d((r) => r.acceptance);
        dRight = d((r) => (r.under_reliance === null ? null : 1 - r.under_reliance));
        dWrong = d((r) => r.over_reliance);
      }
    }
    const mine = (byPid.get(pid) || []).filter((t) => t.valid && (t.action === "accept" || t.action === "reject"));
    const tw = mine.filter((t) => t.robot_correct === 0), trt = mine.filter((t) => t.robot_correct === 1);
    const ee = rows.filter((r) => r.estimate_error !== null), pa = rows.filter((r) => r.probe_accuracy !== null), es = rows.filter((r) => r.ess_mean !== null);
    per.push({
      participant_id: pid, condition: parts[pid].condition, first_phase: parts[pid].phase_order[0],
      over_reliance: tw.length ? tw.filter((t) => t.action === "accept").length / tw.length : null,
      under_reliance: trt.length ? trt.filter((t) => t.action === "reject").length / trt.length : null,
      delta_pt: dpt, pt_slope: sl, delta_acceptance: dAcc, delta_accept_right: dRight, delta_accept_wrong: dWrong,
      abs_estimate_error: ee.length ? mean(ee.map((r) => Math.abs(r.estimate_error))) : null,
      probe_accuracy: pa.length ? mean(pa.map((r) => r.probe_accuracy)) : null,
      probe_accuracy_robot_wrong: meanOf(rows.map((r) => r.probe_accuracy_robot_wrong)),
      probe_accuracy_prediction: meanOf(rows.map((r) => r.probe_accuracy_prediction)),
      best_strategy_agreement: meanOf(rows.map((r) => r.best_strategy_agreement)),
      ess_mean: es.length ? mean(es.map((r) => r.ess_mean)) : null,
      stake_check: parts[pid].stake_check || "", suspicion: parts[pid].suspicion || "",
    });
  }
  const measures = ["over_reliance", "under_reliance", "delta_pt", "pt_slope", "delta_acceptance", "delta_accept_right",
    "delta_accept_wrong", "abs_estimate_error", "probe_accuracy",
    "probe_accuracy_robot_wrong", "probe_accuracy_prediction", "ess_mean", "best_strategy_agreement"];
  const perCond = s.conditions.map((c) => {
    const rows = per.filter((r) => r.condition === c.label);
    const row = { condition: c.label, participants: rows.length };
    for (const m of measures) row[m] = tCi(rows.map((r) => r[m]));
    row.slope_test = oneSampleT(rows.map((r) => r.pt_slope));
    const both = rows.filter((r) => r.delta_pt !== null && r.delta_acceptance !== null);
    row.calibration_agreement = { n: both.length, ratings_followed: both.filter((r) => r.delta_pt > 0).length,
      reliance_followed: both.filter((r) => r.delta_acceptance > 0).length,
      both_followed: both.filter((r) => r.delta_pt > 0 && r.delta_acceptance > 0).length,
      divergent: both.filter((r) => (r.delta_pt > 0) !== (r.delta_acceptance > 0)).length };
    const phRows = pp.filter((r) => r.condition === c.label);
    row.achieved_reliability = Object.fromEntries(s.phases.map((ph) => [ph.label, meanOf(phRows.filter((r) => r.phase_label === ph.label).map((r) => r.achieved_reliability))]));
    const nValid = phRows.reduce((a, r) => a + r.trials_valid, 0);
    row.timeout_rate = nValid ? phRows.reduce((a, r) => a + r.timeouts, 0) / nValid : null;
    row.stake_check_mean = meanOf(rows.map((r) => String(r.stake_check).trim()).filter((v) => v !== "" && v !== "None" && v !== "null").map(Number));
    row.suspicion_yes = rows.filter((r) => r.suspicion === "yes").length;
    return row;
  });
  const probeItems = p.probes.map((q) => {
    const ans = p.probe_responses.filter((r) => r.probe_id === q.probe_id && incl.has(r.participant_id)).map((r) => r.answer === q.key);
    return { probe_id: q.probe_id, phase: q.phase, type: q.type || "prediction", robot_would_be_correct: q.robot_would_be_correct !== false,
      answers: ans.length, share_correct: share(ans), chance: (q.options || []).length ? 1 / q.options.length : null };
  });
  const planLen = new Map();
  for (const t of trials) { const k = `${t.participant_id}|${t.phase_position}`; planLen.set(k, Math.max(planLen.get(k) || 0, t.trial)); }
  const halves = { 1: [], 2: [] };
  for (const t of trials) if (t.valid && (t.action === "accept" || t.action === "reject") && t.robot_correct === 0)
    halves[t.trial <= planLen.get(`${t.participant_id}|${t.phase_position}`) / 2 ? 1 : 2].push(t.action === "accept");
  const overTime = { first_half: share(halves[1]), second_half: share(halves[2]), n_first: halves[1].length, n_second: halves[2].length };
  const shown = shownExplanations(p), faith = [];
  for (const c of s.conditions) {
    if (!c.explains) continue;
    const ex = shown.filter((e) => e.condition === c.label);
    const codes = { match: 0, partial: 0, mismatch: 0, not_assessable: 0 };
    let uncoded = 0;
    for (const e of ex) { const cd = c.trace_logged ? coded(p, e.explanation_id) : "not_assessable"; if (cd in codes) codes[cd]++; else uncoded++; }
    const assess = codes.match + codes.partial + codes.mismatch;
    const exw = ex.filter((e) => e.on_wrong_trial);
    const mw = exw.filter((e) => coded(p, e.explanation_id) === "match").length;
    const aw = exw.filter((e) => ["match", "partial", "mismatch"].includes(coded(p, e.explanation_id))).length;
    const [kappa, agree, npair] = cohenKappa(ex.map((e) => (p.coding[e.explanation_id] || {}).coder1 || ""), ex.map((e) => (p.coding[e.explanation_id] || {}).coder2 || ""));
    faith.push({ condition: c.label, explanations: ex.length, ...codes, uncoded, faithfulness_rate: assess ? codes.match / assess : null,
      rate_on_wrong_trials: aw ? mw / aw : null, double_coded: npair, agreement: agree, kappa, trace_logged: !!c.trace_logged, expl_source: c.expl_source || "from_trace", meaning: EXPL_SOURCE_REPORT[c.expl_source || "from_trace"] });
    if (uncoded && c.trace_logged) msgs.push(["warning", `${c.label}: ${uncoded} explanations shown have no final code yet.`]);
  }
  if (p.pilot) msgs.unshift(["info", "This is a pilot project: its data are for planning the main study (tab 2 of the main project), not for its results."]);
  if (s.stake.scored === false) msgs.push(["info", "The stake has no scores: agreement with the best blanket strategy and score totals are not computed."]);
  const primary = primaryTest(p, trials, incl);
  if (primary.message) msgs.push([primary.ok ? "info" : "warning", primary.message]);
  if (excluded.length && primary.ok) {
    const everyone = new Set(Object.keys(parts));
    const alt = primaryTest(p, p.trials.filter((t) => everyone.has(t.participant_id)), everyone);
    if (alt.ok) primary.with_excluded = Object.fromEntries(["n_reference", "n_comparison", "odds_ratio", "or_lo", "or_hi", "chi2", "p", "difference"].map((k) => [k, alt[k]]));
  }
  const evidence = requirementEvidence(p, per, faith, primary);
  return { messages: msgs, per_phase: pp, per_participant: per, per_condition: perCond, faithfulness: faith, primary, evidence,
    probe_items: probeItems, over_time: overTime, excluded, computed: nowIso() };
}

function primaryTest(p, trials, incl) {
  const s = p.study, ref = s.primary.reference, comp = s.primary.comparison;
  const rows = trials.filter((t) => incl.has(t.participant_id) && t.valid && (t.action === "accept" || t.action === "reject") && t.robot_correct === 0 && (t.condition === ref || t.condition === comp));
  const nref = new Set(rows.filter((t) => t.condition === ref).map((t) => t.participant_id)).size;
  const ncomp = new Set(rows.filter((t) => t.condition === comp).map((t) => t.participant_id)).size;
  const out = { reference: ref, comparison: comp, n_reference: nref, n_comparison: ncomp, ok: false };
  if (nref < 2 || ncomp < 2) { out.message = "Main test not computed: it needs wrong trials from at least two participants in each of the two conditions of the main comparison."; return out; }
  const labels = s.phases.map((ph) => ph.label);
  const cells = new Map();
  for (const t of rows) {
    const key = JSON.stringify([t.participant_id, t.condition, t.phase_label, t.phase_position]);
    const [y, m] = cells.get(key) || [0, 0];
    cells.set(key, [y + (t.action === "accept" ? 1 : 0), m + 1]);
  }
  const keys = [...cells.keys()].map((k) => JSON.parse(k)).sort((a, b) => (a[0] < b[0] ? -1 : a[0] > b[0] ? 1 : 0) || (a[1] < b[1] ? -1 : a[1] > b[1] ? 1 : 0) || (a[2] < b[2] ? -1 : a[2] > b[2] ? 1 : 0) || a[3] - b[3]);
  const used = [...new Set(keys.map((k) => k[2]))].sort((a, b) => labels.indexOf(a) - labels.indexOf(b));
  const positions = [...new Set(keys.map((k) => k[3]))];
  const ids = [...new Set(keys.map((k) => k[0]))].sort();
  const meanPos = mean(keys.map((k) => k[3]));
  const X = [], y = [], m = [], g = [];
  for (const k of keys) {
    const row = [1, k[1] === comp ? 1 : 0].concat(used.slice(1).map((l) => (k[2] === l ? 1 : 0)));
    if (positions.length > 1) row.push(k[3] - meanPos);
    const c = cells.get(JSON.stringify(k));
    X.push(row); y.push(c[0]); m.push(c[1]); g.push(ids.indexOf(k[0]));
  }
  const res = lrt(y, m, X, g, 1);
  const b = res.full.beta[1], se = res.full.se ? res.full.se[1] : null;
  const per = new Map();
  for (const t of rows) { const [a, n] = per.get(t.participant_id) || [0, 0]; per.set(t.participant_id, [a + (t.action === "accept" ? 1 : 0), n + 1]); }
  const condOf = Object.fromEntries(rows.map((t) => [t.participant_id, t.condition]));
  const rate = (c) => [...per.entries()].filter(([i]) => condOf[i] === c).map(([, v]) => v[0] / v[1]);
  Object.assign(out, {
    ok: true, chi2: res.chi2, p: res.p, odds_ratio: Math.exp(b), or_lo: se ? Math.exp(b - 1.959964 * se) : null, or_hi: se ? Math.exp(b + 1.959964 * se) : null,
    between_sd: res.full.sd, wrong_trials: rows.length, rate_reference: tCi(rate(ref)), rate_comparison: tCi(rate(comp)),
    difference: welch(rate(ref), rate(comp)), alpha: s.alpha,
    model: "accept ~ condition" + (used.length > 1 ? " + phase" : "") + (positions.length > 1 ? " + phase position" : "") + " + (1 | participant), scored wrong trials",
  });
  return out;
}

function requirementEvidence(p, per, faith, primary) {
  const st = requirementStatus(p), ev = {};
  ev.R1 = !!p.study.construct_statement.trim();
  ev.R2 = per.some((x) => x.delta_pt !== null);
  ev.R3 = per.some((x) => x.over_reliance !== null) && per.some((x) => x.under_reliance !== null);
  ev.R4 = per.some((x) => x.probe_accuracy !== null);
  ev.R5 = faith.some((f) => f.faithfulness_rate !== null);
  ev.R6 = !!primary.ok && ev.R4;
  const out = {};
  for (const r of Object.keys(st)) out[r] = { applies: st[r][0], design_met: st[r][1], data_present: st[r][0] ? ev[r] : null };
  return out;
}

// ---- exports
function csvCell(v) {
  if (v === null || v === undefined) return "";
  const s = typeof v === "boolean" ? (v ? "1" : "0") : String(v);
  return /[",\n\r]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
}
function toCsv(rows, columns) {
  if (!rows.length && !columns) return "";
  columns = columns || Object.keys(rows[0]);
  return [columns.join(",")].concat(rows.map((r) => columns.map((c) => csvCell(r[c])).join(","))).join("\n") + "\n";
}
function readCsv(text) {
  text = text.replace(/^﻿/, "");
  const rows = [];
  let row = [], cell = "", q = false;
  for (let i = 0; i < text.length; i++) {
    const ch = text[i];
    if (q) {
      if (ch === '"') { if (text[i + 1] === '"') { cell += '"'; i++; } else q = false; } else cell += ch;
    } else if (ch === '"') q = true;
    else if (ch === ",") { row.push(cell); cell = ""; }
    else if (ch === "\n" || ch === "\r") { if (ch === "\r" && text[i + 1] === "\n") i++; row.push(cell); rows.push(row); row = []; cell = ""; }
    else cell += ch;
  }
  if (cell !== "" || row.length) { row.push(cell); rows.push(row); }
  const head = rows.shift() || [];
  return rows.filter((r) => r.some((c) => c !== "")).map((r) => Object.fromEntries(head.map((h, i) => [h, r[i] ?? ""])));
}
const ITEM_COLUMNS_BASE = ["item_id", "phase", "condition", "robot_decision", "correct_decision", "trace"];
function itemsToCsv(p) {
  const conds = explainingConditions(p), cols = ITEM_COLUMNS_BASE.concat(conds.map((c) => `explanation:${c}`));
  const rows = p.items.map((it) => { const r = {}; for (const k of ITEM_COLUMNS_BASE) r[k] = it[k] || ""; for (const c of conds) r[`explanation:${c}`] = (it.explanations || {})[c] || ""; return r; });
  return toCsv(rows, cols);
}
function itemsFromCsv(text) {
  return readCsv(text).filter((r) => (r.item_id || "").trim()).map((r) => ({
    item_id: r.item_id.trim(), phase: (r.phase || "").trim(), condition: (r.condition || "").trim(),
    robot_decision: (r.robot_decision || "").trim(), correct_decision: (r.correct_decision || "").trim(), trace: (r.trace || "").trim(),
    explanations: Object.fromEntries(Object.entries(r).filter(([k]) => k.startsWith("explanation:")).map(([k, v]) => [k.split(":").slice(1).join(":"), (v || "").trim()])),
  }));
}
const PROBE_COLUMNS = ["probe_id", "phase", "type", "question", "options", "key", "key_source", "robot_would_be_correct"];
function probesToCsv(p) {
  return toCsv(p.probes.map((q) => ({ ...q, options: (q.options || []).join(" | "), robot_would_be_correct: q.robot_would_be_correct === false ? "no" : "yes" })), PROBE_COLUMNS);
}
function probesFromCsv(text) {
  const rows = readCsv(text);
  if (rows.length && !("probe_id" in rows[0])) throw new Error("the file has no probe_id column; download the template to see the columns");
  return rows.filter((r) => (r.probe_id || "").trim()).map((r) => ({
    probe_id: r.probe_id.trim(), phase: (r.phase || "").trim(), type: (r.type || "prediction").trim(), question: (r.question || "").trim(),
    options: (r.options || "").split("|").map((o) => o.trim()).filter(Boolean), key: (r.key || "").trim(), key_source: (r.key_source || "").trim(),
    robot_would_be_correct: (r.robot_would_be_correct || "yes").trim().toLowerCase() !== "no",
  }));
}
const TRIAL_COLUMNS = ["participant_id", "condition", "phase_position", "phase_label", "trial", "item_id", "robot_decision", "robot_correct", "planned_correct",
  "explanation_id", "action", "own_correct", "own_choice", "rt_s", "choice_rt_s", "read_aloud", "score_change", "valid", "note", "recorded"];
function exportTables(p, res) {
  const out = {
    "trials.csv": toCsv(p.trials, TRIAL_COLUMNS),
    "ratings.csv": toCsv(p.ratings, ["participant_id", "occasion", "form", "item", "value"]),
    "participants.csv": toCsv(Object.entries(p.participants).map(([k, v]) => ({ participant_id: k, ...Object.fromEntries(Object.entries(v).map(([a, b]) => [a, Array.isArray(b) ? b.join(";") : b])) }))),
  };
  const occPhase = {};
  for (const [pid, x] of Object.entries(p.participants)) (x.phase_order || []).forEach((ph, i) => (occPhase[`${pid}|${i + 1}`] = ph));
  const essCols = ESS_ITEMS.map((_, i) => `ess${i + 1}`);
  const condOf = (pid) => (p.participants[pid] || {}).condition || "";
  out["end_of_phase.csv"] = toCsv(p.end_of_phase.map((e) => ({ participant_id: e.participant_id, condition: condOf(e.participant_id), occasion: e.occasion, phase_label: occPhase[`${e.participant_id}|${e.occasion}`] || "",
    estimate: e.estimate, ...Object.fromEntries(essCols.map((c, i) => [c, i < e.ess.length ? e.ess[i] : null])) })), ["participant_id", "condition", "occasion", "phase_label", "estimate", ...essCols]);
  const pq = Object.fromEntries(p.probes.map((q) => [q.probe_id, q]));
  out["probe_responses.csv"] = toCsv(p.probe_responses.map((r) => { const q = pq[r.probe_id] || {};
    return { ...r, condition: condOf(r.participant_id), type: q.type || "", key: q.key || "", correct: r.answer === q.key ? 1 : 0, n_options: (q.options || []).length }; }),
  ["participant_id", "condition", "occasion", "probe_id", "type", "answer", "key", "correct", "n_options"]);
  out["coding.csv"] = toCsv(explanationRegister(p).map((e) => { const c = p.coding[e.explanation_id] || {};
    return { explanation_id: e.explanation_id, condition: e.condition, item_id: e.item_id, robot_wrong: e.robot_wrong ? 1 : 0, times_shown: e.times_shown,
      coder1: c.coder1 || "", coder2: c.coder2 || "", final: c.final || "", code_used: coded(p, e.explanation_id) }; }),
  ["explanation_id", "condition", "item_id", "robot_wrong", "times_shown", "coder1", "coder2", "final", "code_used"]);
  if (res) { out["per_phase.csv"] = toCsv(res.per_phase); out["per_participant.csv"] = toCsv(res.per_participant); }
  return out;
}

function scheduleChanges(p, newSchedule) {
  if (!p.schedule) return [];
  const q = { ...p, schedule: newSchedule }, ids = new Set(newSchedule.assignment.map((a) => a.participant_id));
  const key = (t) => JSON.stringify([t.condition, t.phase_label, t.trial, t.item_id, t.robot_decision]);
  return Object.keys(p.participants).sort().filter((pid) => !ids.has(pid) ||
    trialPlan(p, pid).map(key).join("\n") !== trialPlan(q, pid).map(key).join("\n"));
}

function importCodes(p, other, role) {
  const ids = new Set(explanationRegister(p).map((e) => e.explanation_id));
  let n = 0, changed = 0;
  for (const [eid, c] of Object.entries(other.coding || {})) {
    if (!ids.has(eid) || !c[role]) continue;
    const mine = p.coding[eid] || (p.coding[eid] = {});
    if (mine[role] && mine[role] !== c[role]) changed++;
    mine[role] = c[role];
    for (const k of ["cited", "note", "q"]) if (c[`${k}_${role}`]) mine[`${k}_${role}`] = c[`${k}_${role}`];
    n++;
  }
  return [n, changed];
}

const fmt = (x, d = 2, pct = false) => {
  if (x === null || x === undefined) return "n/a";
  let v = pct ? 100 * x : x;
  v += Math.sign(v) * 1e-9 * Math.max(1, Math.abs(v)); // halves away from zero, as the Python version does
  return pct ? `${v.toFixed(1)}%` : v.toFixed(d);
};
const fmtP = (p) => (p < 0.001 ? "p < 0.001" : `p = ${p.toFixed(3)}`);

function inShort(p, res) {
  const s = p.study, pr = res.primary, L = ["## In short", ""];
  const sg = (x) => `${(x >= 0 ? "+" : "")}${x.toFixed(1)}`;
  if (pr.ok) {
    const d = pr.difference;
    let t = `- Main result: participants accepted ${fmt(pr.rate_reference.mean, 2, true)} of the robot's wrong decisions in ${pr.reference} and ${fmt(pr.rate_comparison.mean, 2, true)} in ${pr.comparison}`
      + (d ? `, a difference of ${sg(100 * d.diff)} percentage points (${pr.comparison} minus ${pr.reference}; 95% CI ${sg(100 * d.lo)} to ${sg(100 * d.hi)})` : "") + ". ";
    if (pr.p < +s.alpha) t += `The difference is statistically significant (${fmtP(pr.p)}).`;
    else {
      const sm = (p.power || {}).chosen_smallest_diff;
      t += `The difference is not statistically significant (${fmtP(pr.p)}): ` + (sm ? `no difference of ${Math.round(100 * sm)} percentage points or more was detected` : "the study found no clear difference") + ", which does not show that there is none.";
    }
    L.push(t);
  } else L.push("- Main result: not computed yet. " + (pr.message || ""));
  const ev = Object.entries(res.evidence), met = ev.filter(([, v]) => v.applies && v.design_met && v.data_present !== false).map(([r]) => r);
  const notmet = ev.filter(([r, v]) => v.applies && !met.includes(r)).map(([r]) => r);
  L.push("- Requirements met, by design and with data: " + (met.join(", ") || "none") + "." + (notmet.length ? ` Not met: ${notmet.join(", ")}; the claims that depend on them cannot be made.` : ""));
  const ne = res.messages.filter(([l]) => l === "error").length, nw = res.messages.filter(([l]) => l === "warning").length;
  if (ne || nw) L.push(`- Check the messages at the end: ${ne} error${ne === 1 ? "" : "s"} and ${nw} warning${nw === 1 ? "" : "s"}.`);
  L.push("- The tables below give every measure. What each measure can and cannot claim is listed at the end, under What these results support.", "");
  return L;
}
function reportMarkdown(p, res) {
  const s = p.study, L = [`# Results: ${s.name || "study"}`, ""];
  if (p.synthetic) L.push("**SYNTHETIC EXAMPLE DATA. These numbers mean nothing.**", "");
  const nWd = res.excluded.filter((k) => /^withdrew/.test(String((p.participants[k] || {}).exclusion_reason || ""))).length;
  L.push(`Computed ${res.computed}. Participants analyzed: ${res.per_participant.length}; excluded: ${res.excluded.length}${nWd ? ` (${nWd} withdrew)` : ""}.`, "");
  L.push(...inShort(p, res));
  L.push("## Requirements", "", "| Req. | Applies | Met by design | Data present |", "|---|---|---|---|");
  for (const [r, v] of Object.entries(res.evidence))
    L.push(`| ${r} ${REQ_TEXT[r][0]} | ${v.applies ? "yes" : "no"} | ${v.design_met ? "yes" : "no"} | ${v.data_present === null ? "n/a" : v.data_present ? "yes" : "no"} |`);
  L.push("", "## R1 Construct", "", s.construct_statement, "");
  L.push("## Conditions", "", "| Condition | Explains | Decided by | Trace logged | How explanations are produced | Explained by | Transparency content |", "|---|---|---|---|---|---|---|");
  for (const c of s.conditions)
    L.push(`| ${c.label} | ${c.explains ? "yes" : "no"} | ${c.decision_source || ""} | ${c.trace_logged ? "yes" : "no"} | ${c.explains ? EXPL_SOURCE_TEXT[c.expl_source || "from_trace"].split(" (")[0] : ""} | ${c.explanation_source || ""} | ${c.transparency || ""} |`);
  L.push("");
  const two = s.phases.length === 2;
  L.push("## Per condition (mean over participants, 95% CI)", "", `| Condition | N | Over-reliance | Under-reliance | ${two ? "Rating change (high minus low) | Rating slope" : "Rating change (slope)"} | Reliability estimate error | Probe accuracy | Probe accuracy, prediction items | Satisfaction |`, `|---|---|---|---|---|${two ? "---|" : ""}---|---|---|---|`);
  for (const r of res.per_condition) {
    const ci = (m, pct = false) => { const v = r[m]; if (v.mean === null) return "n/a"; if (v.lo === null) return fmt(v.mean, 2, pct); return `${fmt(v.mean, 2, pct)} [${fmt(v.lo, 2, pct)}, ${fmt(v.hi, 2, pct)}]`; };
    L.push(`| ${r.condition} | ${r.participants} | ${ci("over_reliance", true)} | ${ci("under_reliance", true)} | ${two ? `${ci("delta_pt")} | ${ci("pt_slope")}` : ci("pt_slope")} | ${ci("abs_estimate_error", true)} | ${ci("probe_accuracy", true)} | ${ci("probe_accuracy_prediction", true)} | ${ci("ess_mean")} |`);
  }
  L.push("", two ? "Rating change is the change in Performance Trust (MDMTv2 scale points) from the phase with the lower to the phase with the higher achieved reliability; the slope is the same change per 1.0 of reliability."
    : "Rating change is the slope of Performance Trust on achieved reliability (scale points per 1.0 of reliability).", "");
  L.push("Reliability estimate error: mean absolute difference between the participant's estimate of the share of right decisions in a phase and the achieved reliability. Probe accuracy on prediction items is comparable across all conditions; the overall probe accuracy also includes reason items, which only explaining conditions answer.", "");
  const cpp = (v) => { if (v.mean === null) return "n/a"; const m = fmt(100 * v.mean, 1); return v.lo === null ? m : `${m} [${fmt(100 * v.lo, 1)}, ${fmt(100 * v.hi, 1)}]`; };
  L.push("## Calibration: ratings and reliance compared (R2 and R3)", "",
    "| Condition | Rating change | Acceptance change, all trials (points) | on right trials | on wrong trials | Ratings followed | Acceptance followed | Both | Divergent |", "|---|---|---|---|---|---|---|---|---|");
  for (const r of res.per_condition) {
    const a = r.calibration_agreement, dp = r.delta_pt;
    const dtxt = dp.mean === null ? "n/a" : dp.lo === null ? fmt(dp.mean) : `${fmt(dp.mean)} [${fmt(dp.lo)}, ${fmt(dp.hi)}]`;
    L.push(`| ${r.condition} | ${dtxt} | ${cpp(r.delta_acceptance)} | ${cpp(r.delta_accept_right)} | ${cpp(r.delta_accept_wrong)} | ${a.ratings_followed} of ${a.n} | ${a.reliance_followed} of ${a.n} | ${a.both_followed} of ${a.n} | ${a.divergent} of ${a.n} |`);
  }
  L.push("", "Changes are from the phase with the lowest to the phase with the highest achieved reliability, per participant. The acceptance change on all trials is the behavioral counterpart of the rating change. Part of it follows from the more reliable phase having more right trials, even for a participant who judges every decision correctly; the split by trial shows the rest: a rise on wrong trials means more wrong decisions accepted when the robot is generally reliable. \"Followed\" counts participants whose rating or acceptance was higher in the more reliable phase; \"Divergent\" counts those for whom only one of the two was. A divergence is a finding in its own right, not an error.", "");
  const labels = s.phases.map((ph) => ph.label);
  L.push("## Checks per condition", "", `| Condition | Achieved reliability (${labels.join(", ")}) | Timeouts | Agreement with the best blanket strategy | Probe accuracy, robot-wrong items | Stake item (1 to 5) | Suspicion |`, "|---|---|---|---|---|---|---|");
  for (const r of res.per_condition)
    L.push(`| ${r.condition} | ${labels.map((l) => fmt(r.achieved_reliability[l])).join(", ")} | ${fmt(r.timeout_rate, 2, true)} | ${fmt(r.best_strategy_agreement.mean, 2, true)} | ${fmt(r.probe_accuracy_robot_wrong.mean, 2, true)} | ${fmt(r.stake_check_mean, 1)} | ${r.suspicion_yes} |`);
  L.push("", "Achieved reliability must be equal across explanation conditions for R6 as this tool tests it. If the decision sources differ in reliability (a decision-focused or joint comparison), the paper also allows accounting for reliability in the analysis; this tool does not do that: use the exported trial table and add the achieved reliability to the model in other software. The best blanket strategy is the one (always accept or always reject) with the higher expected score at the phase's achieved reliability.", "");
  const ot = res.over_time;
  if (ot.n_first && ot.n_second)
    L.push(`Change over the phase (all conditions): over-reliance ${fmt(ot.first_half, 2, true)} in the first half of the phases, ${fmt(ot.second_half, 2, true)} in the second half (${ot.n_first} and ${ot.n_second} wrong trials). A clear change means extra trials add less than the power simulation assumes.`, "");
  const why = ((p.power || {}).chosen || {}).why;
  if (why) { L.push("## Sample size (from tab 2, as chosen before the study)", "", why, ""); if (whyStatus(p) === "stale") L.push("Note: " + WHY_STALE_NOTE, ""); else L.push("Technical details:", "", ...whyDetails(p).map((x) => "- " + x), ""); }
  L.push("## Main test (R6)", "");
  const pr = res.primary;
  if (pr.ok) {
    const d = pr.difference;
    L.push(`Model: ${pr.model}.`,
      `Over-reliance: ${pr.comparison} ${fmt(pr.rate_comparison.mean, 2, true)} vs. ${pr.reference} ${fmt(pr.rate_reference.mean, 2, true)}` +
      (d ? `; difference ${(100 * d.diff >= 0 ? "+" : "")}${(100 * d.diff).toFixed(1)} points [${(100 * d.lo >= 0 ? "+" : "")}${(100 * d.lo).toFixed(1)}, ${(100 * d.hi >= 0 ? "+" : "")}${(100 * d.hi).toFixed(1)}]` : "") + ".",
      `Odds ratio ${fmt(pr.odds_ratio)} [${fmt(pr.or_lo)}, ${fmt(pr.or_hi)}], likelihood-ratio chi2(1) = ${pr.chi2.toFixed(2)}, ${fmtP(pr.p)}.`, "");
    const we = pr.with_excluded;
    if (we) L.push(`With the excluded participants (sensitivity analysis; ${we.n_reference} and ${we.n_comparison} participants): odds ratio ${fmt(we.odds_ratio)} [${fmt(we.or_lo)}, ${fmt(we.or_hi)}], chi2(1) = ${we.chi2.toFixed(2)}, ${fmtP(we.p)}.`, "");
    if (pr.p >= s.alpha) {
      const sm = (p.power || {}).chosen_smallest_diff;
      L.push("Not significant. Do not write that there is no difference" + (sm ? `; write that no difference of ${Math.round(100 * sm)} percentage points or more was detected.` : "; report the smallest difference the design could detect (sample-size step)."), "");
    }
  } else L.push(pr.message || "Not computed.", "");
  L.push("## Faithfulness (R5)", "", "| Condition | How explanations were produced | Explanations | match | partial | mismatch | not assessable | Faithfulness rate | On wrong trials | Coder agreement |", "|---|---|---|---|---|---|---|---|---|---|");
  for (const f of res.faithfulness)
    L.push(`| ${f.condition} | ${EXPL_SOURCE_TEXT[f.expl_source].split(" (")[0]}; ${f.meaning} | ${f.explanations} | ${f.match} | ${f.partial} | ${f.mismatch} | ${f.not_assessable} | ${f.trace_logged ? fmt(f.faithfulness_rate, 2, true) : "not assessable"} | ${fmt(f.rate_on_wrong_trials, 2, true)} | ${f.kappa !== null ? `kappa ${fmt(f.kappa)} (agreement ${fmt(f.agreement, 2, true)})` : f.agreement !== null ? `agreement ${fmt(f.agreement, 2, true)} (kappa not computable)` : "not double-coded"} |`);
  const srcs = new Set(res.faithfulness.map((f) => f.expl_source));
  if (srcs.size) L.push("");
  if (srcs.has("from_trace")) L.push("- Generated from the trace: the explanations are faithful by construction; the codes check that the generator worked.");
  if (srcs.has("about_decision")) L.push("- Written about the decision: a match means the reasons given agree with the trace of the decision maker. The text was not generated from the trace, so this holds only for the explanations that were coded.");
  if (srcs.has("self")) L.push("- The explainer also made the decision and logs no trace: faithfulness is not assessable. A plausible explanation from such a system does not show what drove the decision.");
  if (res.probe_items.length) {
    L.push("", "## Probe items (share correct; an item far below chance usually has a faulty key)", "", "| Item | Phase | Type | Robot right on this case | Answers | Correct | Chance |", "|---|---|---|---|---|---|---|");
    for (const q of res.probe_items) L.push(`| ${q.probe_id} | ${q.phase} | ${q.type} | ${q.robot_would_be_correct ? "yes" : "no"} | ${q.answers} | ${fmt(q.share_correct, 2, true)} | ${fmt(q.chance, 2, true)} |`);
  }
  L.push("", "## What these results support", "",
    "- Rating change: whether ratings followed reliability (R2). Not reliance.",
    "- Over- and under-reliance: behavioral calibration (R3). Not perceived trustworthiness.",
    "- Calibration comparison: whether ratings and reliance agree (R2 and R3). A divergence is itself a finding.",
    "- Probe accuracy: understanding of the robot's actual decisions and reasons (R4). Not faithfulness.",
    "- Satisfaction: perceived explanation quality only.",
    "- Faithfulness rate: explanations cite what the trace says drove the decision (R5). No effect on people.",
    "- Main test: whether the explanation condition changed reliance (R6). A single property of the explanation is the cause only if the conditions differ in that property alone.",
    "", "## Messages", "");
  if (res.messages.length) for (const [lvl, m] of res.messages) L.push(`- ${lvl.toUpperCase()}: ${m}`); else L.push("- none");
  return L.join("\n") + "\n";
}

const escHtml = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

function trialSheetHtml(p, pid) {
  const s = p.study, st = s.stake, sg = (v) => `${+v >= 0 ? "+" : ""}${+v}`;
  const head = `<p><b>Scoring.</b> Accept, robot right: ${sg(st.accept_right)} &nbsp; Accept, robot wrong: ${sg(st.accept_wrong)} &nbsp; Reject: ${sg(st.reject_right)}` +
    (+st.reject_right !== +st.reject_wrong ? ` (own action wrong: ${sg(st.reject_wrong)})` : "") + ` &nbsp; Timeout: ${sg(st.timeout || 0)}. Decision window: ${s.decision_window_s} s.</p>`
    + (rejectOptions(p).length ? `<p><b>After a reject</b>, write the participant's own choice in the Note column: ${rejectOptions(p).map(escHtml).join(", ")}.</p>` : "");
  const rows = [];
  let title;
  if (pid) {
    const a = p.participants[pid] || p.schedule.assignment.find((x) => x.participant_id === pid);
    title = `Trial sheet ${pid}, condition ${a.condition}, phase order ${a.phase_order.join(" then ")}`;
    let cur = null;
    for (const t of trialPlan(p, pid)) {
      if (t.phase_position !== cur) {
        cur = t.phase_position;
        rows.push(`<tr class='ph'><td colspan='8'>Phase ${cur} (${escHtml(t.phase_label)}). After the last trial: MDMTv2 form ${mdmtFormFor(cur)} and end-of-phase questionnaire.</td></tr>`);
      }
      rows.push(`<tr><td>${t.trial}</td><td>${escHtml(t.item_id)}</td><td>${escHtml(t.robot_decision)}</td><td>${t.planned_correct ? "right" : "<b>wrong</b>"}</td><td class='ex'>${escHtml(t.explanation_text)}</td><td>&#9744; A &#9744; R &#9744; T</td><td></td><td></td></tr>`);
    }
  } else {
    title = "Trial sheet (blank)";
    for (let i = 1; i <= 30; i++) rows.push(`<tr><td>${i}</td><td></td><td></td><td>&#9744; right &#9744; wrong</td><td class='ex'></td><td>&#9744; A &#9744; R &#9744; T</td><td></td><td></td></tr>`);
  }
  return `<!DOCTYPE html><html><head><meta charset="utf-8"><title>${escHtml(title)}</title><style>
body{font-family:Arial,sans-serif;font-size:11px;margin:16px} table{border-collapse:collapse;width:100%}
td,th{border:1px solid #888;padding:3px 4px;vertical-align:top} th{background:#eee} .ex{width:34%}
tr.ph td{background:#f3f3f3;font-weight:bold} @media print{button{display:none}}</style></head><body>
<button onclick="print()">Print</button><h2>${escHtml(title)}</h2>${head}
<p>Participant: ______ Date: ________ Experimenter: ________. Tick the participant's action: A accept, R reject, T timeout.
Write the score change and any note (for example: trial invalid because the robot dropped the item).</p>
<table><tr><th>#</th><th>Item</th><th>Robot decision</th><th>Planned</th><th>Explanation to give</th><th>Action</th><th>Score</th><th>Note</th></tr>
${rows.join("")}</table></body></html>`;
}


// ---------------------------------------------------------------- results view (tab 6), version 3.20 (mirror of core.py)
const RESULTS_INTRO = "Answers to the five questions your study asks: did the explanations change reliance, did trust and reliance follow the robot's real reliability, did people understand the robot, were the explanations faithful, and did the study run as designed. Each answer says what you can claim and what you cannot. During data collection, use it to check that the data are complete; at the end, for the paper's text, figures and data files.";
const SERIES = ["#2a78d6", "#eb6834", "#1baf7a", "#6250d6", "#e87ba4", "#eda100"], REF_GRAY = "#888780";
const DASHES = ["", "6 3", "2 3", "8 3 2 3", "1 3", "4 2"], SHAPES = ["circle", "square", "diamond", "triangle"];
const _esc = (t) => String(t).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
const _c = (x) => fmt(x, 1);
function condStyles(p) {
  const out = {}; let k = 0;
  p.study.conditions.forEach((c, i) => {
    const col = c.explains ? SERIES[k++ % SERIES.length] : REF_GRAY;
    out[c.label] = { color: col, shape: SHAPES[i % SHAPES.length], dash: DASHES[i % DASHES.length], open: !c.explains };
  });
  return out;
}
function _marker(st, x, y, r = 5) {
  const fill = st.open ? "none" : st.color, sw = st.open ? ' stroke-width="2"' : "";
  if (st.shape === "square") return `<rect x="${_c(x - r)}" y="${_c(y - r)}" width="${_c(2 * r)}" height="${_c(2 * r)}" fill="${fill}" stroke="${st.color}"${sw}/>`;
  if (st.shape === "diamond") return `<path d="M ${_c(x)} ${_c(y - r - 1)} L ${_c(x + r + 1)} ${_c(y)} L ${_c(x)} ${_c(y + r + 1)} L ${_c(x - r - 1)} ${_c(y)} Z" fill="${fill}" stroke="${st.color}"${sw}/>`;
  if (st.shape === "triangle") return `<path d="M ${_c(x)} ${_c(y - r - 1)} L ${_c(x + r + 1)} ${_c(y + r)} L ${_c(x - r - 1)} ${_c(y + r)} Z" fill="${fill}" stroke="${st.color}"${sw}/>`;
  return `<circle cx="${_c(x)}" cy="${_c(y)}" r="${r}" fill="${fill}" stroke="${st.color}"${sw}/>`;
}
const svgHead = (w, h) => `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${w} ${h}" width="100%" style="max-width:${w}px;font-family:Arial,Helvetica,sans-serif;font-size:12px" role="img">`;
function svgDots(rows, title, ref = null, refLabel = "", bracket = null, xmax = null) {
  rows = rows.filter((r) => r[1] !== null && r[1] !== undefined);
  if (!rows.length) return "";
  const top = Math.max(...rows.map((r) => (r[3] !== null && r[3] !== undefined ? r[3] : r[1])), ...(ref !== null ? [ref] : []));
  xmax = xmax || Math.min(1.0, Math.max(0.2, Math.ceil(top * 5 - 1e-9) / 5));
  const x0 = 150, x1 = 480, X = (v) => x0 + (x1 - x0) * v / xmax, h = 34 * rows.length + 46;
  const o = [svgHead(600, h), `<title>${_esc(title)}</title>`];
  let t = 0.0;
  while (t <= xmax + 1e-9) {
    o.push(`<line x1="${_c(X(t))}" y1="8" x2="${_c(X(t))}" y2="${h - 30}" stroke="#e1e0d9"/><text x="${_c(X(t))}" y="${h - 14}" text-anchor="middle" fill="#6b6a65">${fmt(100 * t, 0)}%</text>`);
    t = Math.round((t + 0.2) * 1e6) / 1e6;
  }
  if (ref !== null) o.push(`<line x1="${_c(X(ref))}" y1="8" x2="${_c(X(ref))}" y2="${h - 30}" stroke="#888780" stroke-dasharray="4 3"/><text x="${_c(X(ref) + 4)}" y="16" fill="#6b6a65">${_esc(refLabel)}</text>`);
  rows.forEach(([lab, m, lo, hi, st], i) => {
    const y = 30 + 34 * i;
    o.push(`<text x="0" y="${y + 4}" fill="#1d2733">${_esc(lab)}</text>`);
    if (lo !== null && lo !== undefined && hi !== null && hi !== undefined)
      o.push(`<line x1="${_c(X(Math.max(0.0, lo)))}" y1="${y}" x2="${_c(X(Math.min(xmax, hi)))}" y2="${y}" stroke="${st.color}" stroke-width="2"` + (st.dash ? ` stroke-dasharray="${st.dash}"` : "") + "/>");
    o.push(_marker(st, X(m), y, 6));
    o.push(`<text x="${_c(X(Math.min(xmax, hi !== null && hi !== undefined ? hi : m)) + 10)}" y="${y + 4}" fill="#1d2733">${fmt(100 * m, 0)}%</text>`);
  });
  if (bracket) {
    const [i, j, txt] = bracket, ya = 30 + 34 * Math.min(i, j), yb = 30 + 34 * Math.max(i, j);
    o.push(`<path d="M 530 ${ya} L 536 ${ya} L 536 ${yb} L 530 ${yb}" fill="none" stroke="#888780"/><text x="541" y="${_c((ya + yb) / 2 + 4)}" fill="#1d2733">${_esc(txt)}</text>`);
  }
  o.push("</svg>");
  return o.join("");
}
function svgLines(panels, xs, styles, title) {
  const w = 600, ph = 170, pw = 250, gap = 50, o = [svgHead(w, ph + 30), `<title>${_esc(title)}</title>`];
  panels.forEach(([pt, data, share], k) => {
    const ox = 40 + k * (pw + gap);
    const vals = Object.values(data).flat().filter((v) => v !== null && v !== undefined);
    if (!vals.length) return;
    let lo = Math.min(...vals), hi = Math.max(...vals);
    const pad = Math.max((hi - lo) * 0.15, share ? 0.02 : 0.1);
    lo -= pad; hi += pad;
    const Y = (v) => 140 - 110 * (v - lo) / (hi - lo), X = (i) => ox + 20 + (pw - 40) * (i / Math.max(1, xs.length - 1));
    o.push(`<text x="${_c(ox + pw / 2)}" y="14" text-anchor="middle" fill="#1d2733">${_esc(pt)}</text><line x1="${ox}" y1="150" x2="${ox + pw}" y2="150" stroke="#c3c2b7"/>`);
    xs.forEach((lab, i) => o.push(`<text x="${_c(X(i))}" y="166" text-anchor="middle" fill="#6b6a65">${_esc(lab)}</text>`));
    for (const v of [lo + pad, hi - pad]) o.push(`<text x="${ox - 4}" y="${_c(Y(v) + 4)}" text-anchor="end" fill="#6b6a65">${share ? fmt(100 * v, 0) + "%" : fmt(v, 1)}</text>`);
    for (const [cond, ys] of Object.entries(data)) {
      const st = styles[cond], pts = ys.map((v, i) => (v === null || v === undefined ? null : [X(i), Y(v)])).filter((x) => x);
      if (pts.length > 1) o.push(`<polyline points="${pts.map(([a, b]) => _c(a) + "," + _c(b)).join(" ")}" fill="none" stroke="${st.color}" stroke-width="2"` + (st.dash ? ` stroke-dasharray="${st.dash}"` : "") + "/>");
      for (const [a, b] of pts) o.push(_marker(st, a, b, 4));
    }
  });
  o.push("</svg>");
  return o.join("");
}
function svgStacked(rows, title) {
  const cols = [["match", "#1baf7a", "#04342C"], ["partial", "#eda100", "#412402"], ["mismatch", "#e34948", "#ffffff"], ["not_assessable", "#b4b2a9", "#2c2c2a"]];
  const h = 34 * rows.length + 8, o = [svgHead(600, h), `<title>${_esc(title)}</title>`];
  rows.forEach(([lab, cnt, note], i) => {
    const y = 6 + 34 * i;
    o.push(`<text x="0" y="${y + 15}" fill="#1d2733">${_esc(lab)}</text>`);
    const tot = cols.reduce((a, [k]) => a + (cnt[k] || 0), 0);
    if (note || !tot) { o.push(`<text x="150" y="${y + 15}" fill="#6b6a65">${_esc(note || "no explanations shown yet")}</text>`); return; }
    let x = 150.0;
    for (const [k, fill, ink] of cols) {
      const n = cnt[k] || 0;
      if (!n) continue;
      const wd = 420 * n / tot;
      o.push(`<rect x="${_c(x)}" y="${y}" width="${_c(Math.max(wd - 2, 1))}" height="22" rx="3" fill="${fill}"/>`);
      if (wd > 70) o.push(`<text x="${_c(x + wd / 2)}" y="${y + 15}" text-anchor="middle" fill="${ink}">${k.replace("_", " ")} ${n}</text>`);
      x += wd;
    }
  });
  o.push("</svg>");
  return o.join("");
}
function legendHtml(p, conds = null) {
  const st = condStyles(p), out = [];
  for (const c of p.study.conditions) {
    if (conds !== null && !conds.includes(c.label)) continue;
    const s = st[c.label];
    out.push(`<span class="lg"><svg width="26" height="12" viewBox="0 0 26 12"><line x1="0" y1="6" x2="26" y2="6" stroke="${s.color}" stroke-width="2"` + (s.dash ? ` stroke-dasharray="${s.dash}"` : "") + "/>" + _marker(s, 13, 6, 4) + `</svg> ${_esc(c.label)}</span>`);
  }
  return '<div class="legend">' + out.join(" ") + "</div>";
}
function _mdSections(md) {
  const out = {}; let cur = null;
  for (const l of md.split("\n")) { if (l.startsWith("## ")) { cur = l.slice(3); out[cur] = []; } else if (cur !== null) out[cur].push(l); }
  return out;
}
function _pick(secs, ...prefixes) {
  const L = [];
  for (const pre of prefixes) for (const [t, lines] of Object.entries(secs)) if (t.startsWith(pre)) L.push("## " + t, ...lines);
  return L.join("\n");
}
const _pts = (x) => fmt(100 * Math.abs(x), 1);
function _ciWords(lo, hi) {
  if (lo < 0 && hi < 0) return `95% CI ${_pts(hi)} to ${_pts(lo)} points fewer`;
  if (lo > 0 && hi > 0) return `95% CI ${_pts(lo)} to ${_pts(hi)} points more`;
  return `95% CI from ${_pts(lo)} points fewer to ${_pts(hi)} more`;
}
const _card = (id, tag, title, open, details) => ({ id, tag, title, open, answer: "", claim: "", not_claim: "", note: "", figure: "", legend: "", details });
function resultsView(p, res) {
  const s = p.study, md = reportMarkdown(p, res), secs = _mdSections(md), styles = condStyles(p), pcs = res.per_condition;
  const planned = parseInt(s.participants_per_condition || 0, 10) || 0;
  const analyzed = pcs.reduce((a, r) => a + r.participants, 0);
  const ne = res.messages.filter(([l]) => l === "error").length, nw = res.messages.filter(([l]) => l === "warning").length;
  const clist = codingList(p, true), ncoded = clist.filter((e) => coded(p, e.explanation_id)).length;
  const pr = res.primary, todo = [];
  if (ne) todo.push(`${ne} error${ne > 1 ? "s" : ""} in the messages`);
  const short = pcs.filter((r) => planned && r.participants < planned).map((r) => r.condition);
  if (short.length) todo.push("fewer participants analyzed than planned in " + pcs.filter((r) => short.includes(r.condition)).map((r) => `${r.condition} (${r.participants} of ${planned})`).join(", "));
  if (clist.length && ncoded < clist.length) todo.push(`${clist.length - ncoded} explanations shown have no final code (tab 5)`);
  if (!pr.ok) todo.push("the main test is not computed yet");
  if (nw) todo.push(`${nw} warning${nw > 1 ? "s" : ""} in the messages`);
  const level = ne ? "fix" : todo.length ? "check" : "ready";
  const status = { analyzed, planned_total: planned * pcs.length, excluded: res.excluded.length, per_condition: pcs.map((r) => [r.condition, r.participants, planned]),
    coded: ncoded, to_code: clist.length, errors: ne, warnings: nw, level,
    level_text: { ready: "Ready: data complete, no warnings", check: "Not final yet: " + todo.join("; "), fix: "Fix first: " + todo.join("; ") }[level] };
  if (!analyzed && !ne) { status.level = "check"; status.level_text = "No data yet. Results appear once sessions are recorded in tab 4. To see this tab with data, open example_project.json (synthetic) from the tool folder."; }
  const cards = [];
  // 1 main test
  let c = _card("main", "1 · Main question (R6)", "Did the explanations change reliance?", true, _pick(secs, "Main test"));
  if (pr.ok) {
    const d = pr.difference, sig = pr.p < +s.alpha, rc = pr.rate_comparison.mean, rr = pr.rate_reference.mean, sm = (p.power || {}).chosen_smallest_diff;
    if (d) {
      const more = d.diff < 0 ? "fewer" : "more";
      c.answer = (sig ? "Yes. " : "No clear difference. ") + `With ${pr.comparison}, participants accepted ${_pts(d.diff)} points ${more} of the robot's wrong decisions than with ${pr.reference} (${fmt(rc, 2, true)} against ${fmt(rr, 2, true)}; ${_ciWords(d.lo, d.hi)}; ${fmtP(pr.p)}).`;
    }
    if (sig) {
      c.claim = "The explanation condition changed how often people accepted the robot's wrong decisions.";
      c.not_claim = "Which property of the explanation caused it, unless the conditions differ in that property alone.";
      if (sm && d) c.note = `The study was planned to detect ${fmt(100 * sm, 0)} points or more; ` + (Math.abs(d.diff) < sm ? `the observed ${_pts(d.diff)} points is smaller, and was still detected.` : `the observed ${_pts(d.diff)} points was detected.`);
    } else {
      c.claim = sm ? `No difference of ${fmt(100 * sm, 0)} percentage points or more was detected.` : "The study found no clear difference.";
      c.not_claim = "That the explanations make no difference: smaller differences cannot be ruled out.";
    }
    const rows = [], idx = {};
    for (const r of pcs) {
      const v = r.over_reliance;
      if (v.mean === null || v.mean === undefined) continue;
      idx[r.condition] = rows.length;
      const ex = (condByLabel(p, r.condition) || {}).explains;
      rows.push([r.condition + (ex ? "" : " (reference)"), v.mean, v.lo, v.hi, styles[r.condition]]);
    }
    const br = pr.comparison in idx && pr.reference in idx ? [idx[pr.comparison], idx[pr.reference], fmtP(pr.p)] : null;
    c.figure = svgDots(rows, "Wrong decisions accepted per condition", null, "", br);
    c.caption = "Share of the robot's wrong decisions that participants accepted (mean over participants, 95% CI). Lower is better calibrated.";
  } else c.answer = "Not computed yet. " + (pr.message || "");
  cards.push(c);
  // 2 calibration
  c = _card("calibration", "2 · Calibration (R2, R3)", "Did trust and reliance follow the robot's real reliability?", true, _pick(secs, "Per condition", "Calibration"));
  if (!analyzed) c.answer = "No data yet.";
  else if (s.phases.length >= 2 && pcs.length) {
    const ok = (r, k) => r[k].lo !== null && r[k].lo !== undefined && r[k].lo > 0;
    const rate = pcs.filter((r) => ok(r, "delta_pt")).map((r) => r.condition), acc = pcs.filter((r) => ok(r, "delta_acceptance")).map((r) => r.condition);
    const allc = pcs.map((r) => r.condition);
    const dpt = pcs.map((r) => r.delta_pt.mean).filter((v) => v !== null && v !== undefined), dac = pcs.map((r) => r.delta_acceptance.mean).filter((v) => v !== null && v !== undefined);
    const rng = (xs, f) => (xs.length ? (f(Math.min(...xs)) === f(Math.max(...xs)) ? f(Math.min(...xs)) : `${f(Math.min(...xs))} to ${f(Math.max(...xs))}`) : "n/a");
    if (rate.join("|") === allc.join("|") && acc.join("|") === allc.join("|"))
      c.answer = `Yes, in all conditions: when the robot was right more often, ratings rose by ${rng(dpt, (v) => fmt(v, 1))} scale points and acceptance by ${rng(dac, (v) => fmt(100 * v, 0))} points.`;
    else c.answer = "Ratings rose clearly with reliability in " + (rate.join(", ") || "no condition") + "; acceptance in " + (acc.join(", ") || "no condition") + ".";
    const both = pcs.reduce((a, r) => a + r.calibration_agreement.both_followed, 0), div = pcs.reduce((a, r) => a + r.calibration_agreement.divergent, 0);
    c.answer += ` ${both} of ${analyzed} participants followed reliability in both.`;
    c.claim = "Whether ratings (R2) and reliance (R3) followed the robot's reliability, per condition.";
    c.not_claim = "That a change in ratings means a change in reliance, or the reverse: they are measured separately.";
    if (div) c.note = `${div} participant${div > 1 ? "s" : ""} diverge (rating or acceptance followed reliability, not both): a finding, not an error.`;
    const phs = s.phases.slice().sort((a, b) => (+a.reliability || 0) - (+b.reliability || 0)), excl = new Set(res.excluded);
    const trust = {}, accd = {};
    for (const r of pcs) {
      const tr = [], ac = [];
      for (const ph of phs) {
        const rows = res.per_phase.filter((x) => x.condition === r.condition && x.phase_label === ph.label && !excl.has(x.participant_id));
        const t_ = rows.map((x) => x.performance_trust).filter((v) => v !== null && v !== undefined), a_ = rows.map((x) => x.acceptance).filter((v) => v !== null && v !== undefined);
        tr.push(t_.length ? t_.reduce((a, b) => a + b, 0) / t_.length : null); ac.push(a_.length ? a_.reduce((a, b) => a + b, 0) / a_.length : null);
      }
      trust[r.condition] = tr; accd[r.condition] = ac;
    }
    const xs = phs.map((ph, i) => (i === 0 ? `robot right ${fmt(100 * +ph.reliability, 0)}%` : `${fmt(100 * +ph.reliability, 0)}%`));
    c.figure = svgLines([["Trust rating (MDMTv2 Performance)", trust, false], ["Decisions accepted (all)", accd, true]], xs, styles, "Trust rating and acceptance per reliability phase");
    c.legend = legendHtml(p);
    c.caption = "Mean per phase. The more reliable phase has more right decisions, so some rise in acceptance is expected; the details split it by right and wrong decisions.";
  } else c.answer = "Needs at least two phases with different reliability (tab 1).";
  cards.push(c);
  // 3 understanding
  c = _card("understanding", "3 · Understanding (R4)", "Did people understand the robot?", false, _pick(secs, "Probe items"));
  const pis = res.probe_items;
  if (pis.length && pcs.some((r) => r.probe_accuracy.mean !== null && r.probe_accuracy.mean !== undefined)) {
    const ans = pis.reduce((a, q) => a + q.answers, 0), chance = ans ? pis.reduce((a, q) => a + q.chance * q.answers, 0) / ans : null;
    c.answer = "Share of understanding questions answered correctly: " + pcs.filter((r) => r.probe_accuracy.mean !== null && r.probe_accuracy.mean !== undefined).map((r) => `${r.condition} ${fmt(r.probe_accuracy.mean, 2, true)}`).join(", ") + (chance !== null ? ` (chance ${fmt(chance, 2, true)}).` : ".");
    const low = pis.filter((q) => q.answers && q.share_correct !== null && q.share_correct !== undefined && q.share_correct < q.chance).map((q) => q.probe_id);
    if (low.length) c.note = `Below chance: ${low.join(", ")}. Check their answer keys (tab 3).`;
    c.claim = "How well participants understood the robot's actual decisions and reasons.";
    c.not_claim = "That the explanations were faithful, or that understanding changed reliance.";
    c.figure = svgDots(pcs.map((r) => [r.condition, r.probe_accuracy.mean, r.probe_accuracy.lo, r.probe_accuracy.hi, styles[r.condition]]), "Probe accuracy per condition", chance, "chance", null, 1.0);
    c.caption = "Share correct (mean over participants, 95% CI). Explaining conditions also answer reason questions; prediction questions alone are in the details.";
  } else c.answer = "No understanding questions answered yet.";
  cards.push(c);
  // 4 faithfulness
  c = _card("faithfulness", "4 · Faithfulness (R5)", "Did the explanations give the robot's real reasons?", true, _pick(secs, "Faithfulness"));
  const fa = res.faithfulness;
  if (fa.length) {
    const parts = [], rows = [];
    for (const f of fa) {
      if (f.expl_source === "self") { parts.push(`${f.condition}: not assessable (no trace)`); rows.push([f.condition, {}, "not assessable: the decider explains itself, no trace"]); continue; }
      const asses = f.match + f.partial + f.mismatch;
      if (!asses) {
        parts.push(`${f.condition}: ` + (f.explanations ? `${f.uncoded} explanations shown, none coded yet` : "no explanations shown yet"));
        rows.push([f.condition, {}, f.explanations ? "not coded yet (tab 5)" : ""]);
        continue;
      }
      parts.push(`${f.condition}: ${f.match} of ${asses} matched the trace` + (f.expl_source === "from_trace" ? " (generated from it)" : "") + (f.mismatch ? `, ${f.mismatch} gave reasons not in the trace` : ""));
      rows.push([f.condition, Object.fromEntries(CODES.map((k) => [k, f[k]])), ""]);
    }
    c.answer = parts.join("; ") + ".";
    const unc = fa.filter((f) => f.expl_source !== "self").reduce((a, f) => a + f.uncoded, 0);
    const ag = fa.filter((f) => f.agreement !== null && f.agreement !== undefined).map((f) => `${f.condition} ` + (f.kappa !== null && f.kappa !== undefined ? `kappa ${fmt(f.kappa)}` : `agreement ${fmt(f.agreement, 2, true)}`));
    c.note = (unc ? `${unc} explanations shown have no final code yet (tab 5). ` : "") + (ag.length ? "Coder agreement: " + ag.join(", ") + "." : "Not double-coded.");
    c.claim = "Whether the explanations gave the reasons in the trace.";
    c.not_claim = "That faithful explanations affected anyone (that is R6), or that the trace is complete.";
    c.figure = svgStacked(rows, "Faithfulness codes per condition");
  } else c.answer = "No condition explains.";
  cards.push(c);
  // 5 checks
  c = _card("checks", "5 · Study checks", "Did the study run as designed?", false, _pick(secs, "Checks", "Messages"));
  let dev = 0.0;
  for (const ph of s.phases) {
    const vals = pcs.map((r) => r.achieved_reliability[ph.label]).filter((v) => v !== null && v !== undefined);
    if (vals.length > 1) dev = Math.max(dev, Math.max(...vals) - Math.min(...vals));
  }
  const valid = p.trials.filter((t) => t.valid !== false), nt = valid.filter((t) => t.action === "timeout").length, ntr = valid.length;
  const low = pis.filter((q) => q.answers && q.share_correct !== null && q.share_correct !== undefined && q.share_correct < q.chance).length;
  const sus = pcs.reduce((a, r) => a + r.suspicion_yes, 0);
  const bits = [dev <= 0.05 ? "achieved reliability equal across conditions" : `achieved reliability differs by up to ${fmt(100 * dev, 0)} points between conditions (R6 needs it equal)`,
    `${ntr ? fmt(nt / ntr, 2, true) : "n/a"} timeouts`, !low ? "no probe items below chance" : `${low} probe item${low > 1 ? "s" : ""} below chance`,
    `${sus} participant${sus !== 1 ? "s" : ""} suspicious of the setup`, `${res.excluded.length} excluded`];
  const j = bits.join("; ");
  c.answer = ntr ? j[0].toUpperCase() + j.slice(1) + "." : "No trials recorded yet.";
  cards.push(c);
  if (!analyzed) for (const c of cards) { Object.assign(c, { claim: "", not_claim: "", note: "", figure: "", legend: "", caption: "", details: "" }); if (c.id === "main" || c.id === "faithfulness") c.answer = "No data yet."; }
  const paper = { results_paragraph: resultsParagraph(p, res), methods: _pick(secs, "R1 Construct", "Conditions", "Sample size") };
  return { intro: RESULTS_INTRO, status, cards, paper, report_md: md, synthetic: (s.name || "").includes("SYNTHETIC") };
}
function resultsParagraph(p, res) {
  const s = p.study, pcs = res.per_condition, pr = res.primary, n = pcs.reduce((a, r) => a + r.participants, 0), ex = res.excluded.length;
  if (!n) return "";
  const T = [`Of ${n + ex} participants, ${ex} ${ex === 1 ? "was" : "were"} excluded, leaving ${n} (` + pcs.map((r) => `${r.participants} in ${r.condition}`).join(", ") + ")."];
  if (pr.ok && pr.difference) {
    const d = pr.difference, P = (x) => fmt(x, 2, true);
    T.push(`Participants in ${pr.comparison} accepted ${P(pr.rate_comparison.mean)} of the robot's wrong decisions (95% CI ${P(pr.rate_comparison.lo)} to ${P(pr.rate_comparison.hi)}) and those in ${pr.reference} ${P(pr.rate_reference.mean)} (${P(pr.rate_reference.lo)} to ${P(pr.rate_reference.hi)}), a difference of ${fmt(100 * d.diff, 1)} percentage points (95% CI ${fmt(100 * d.lo, 1)} to ${fmt(100 * d.hi, 1)}). In a mixed-effects logistic regression with a random intercept per participant, the condition effect was ${pr.p < +s.alpha ? "" : "not "}significant (odds ratio ${fmt(pr.odds_ratio)}, 95% CI ${fmt(pr.or_lo)} to ${fmt(pr.or_hi)}; χ²(1) = ${fmt(pr.chi2)}, ${fmtP(pr.p)}).`);
  }
  if (s.phases.length >= 2) {
    const dpt = pcs.map((r) => r.delta_pt.mean).filter((v) => v !== null && v !== undefined), dac = pcs.map((r) => r.delta_acceptance.mean).filter((v) => v !== null && v !== undefined);
    if (dpt.length && dac.length) T.push(`From the less to the more reliable phase, Performance Trust ratings rose by ${fmt(Math.min(...dpt), 1)} to ${fmt(Math.max(...dpt), 1)} scale points across conditions, and acceptance of the robot's decisions by ${fmt(100 * Math.min(...dac), 1)} to ${fmt(100 * Math.max(...dac), 1)} percentage points.`);
  }
  const pa = pcs.filter((r) => r.probe_accuracy.mean !== null && r.probe_accuracy.mean !== undefined);
  if (pa.length) T.push("Probe accuracy was " + pa.map((r) => `${fmt(r.probe_accuracy.mean, 2, true)} in ${r.condition}`).join(", ") + ".");
  const fp = res.faithfulness.map((f) => (f.expl_source === "self" ? `not assessable in ${f.condition}, whose decider logs no trace`
    : `${f.match} of ${f.match + f.partial + f.mismatch} explanations in ${f.condition} matched the trace` + (f.faithfulness_rate !== null && f.faithfulness_rate !== undefined ? ` (${fmt(f.faithfulness_rate, 2, true)})` : "")));
  if (fp.length) T.push("Faithfulness: " + fp.join("; ") + ".");
  return T.join(" ");
}
const RESULTS_CSS = "body{font-family:Arial,Helvetica,sans-serif;font-size:14px;color:#1d2733;max-width:900px;margin:24px auto;padding:0 16px;line-height:1.5}\n.intro{border-left:3px solid #2a78d6;padding:4px 14px;color:#444;margin:10px 0 14px}\n.status{display:flex;gap:10px;flex-wrap:wrap;margin:0 0 14px}.status>div{background:#f1efe8;border-radius:8px;padding:8px 12px;min-width:140px}\n.status .k{font-size:12px;color:#5f5e5a}.status .v{font-size:18px;font-weight:bold}.status .ready{background:#e3f4e8;color:#14532d}\n.status .check{background:#fff4e0;color:#7a4d00}.status .fix{background:#fde8e8;color:#8a1c1c}\ndetails.card{border:1px solid #d6dde6;border-radius:12px;padding:12px 16px;margin:0 0 12px;background:#fff}\ndetails.card>summary{cursor:pointer;list-style:none;color:#1d2733}details.card>summary::-webkit-details-marker{display:none}\n.tag{font-size:12px;color:#6b6a65}.q{font-size:16px;font-weight:bold;margin:2px 0 4px}.ans{margin:4px 0}\n.cap{font-size:12px;color:#5f5e5a;margin:2px 0 6px}.claims{display:grid;grid-template-columns:1fr 1fr;gap:10px;margin:8px 0;font-size:13px}\n.can{background:#e3f4e8;color:#14532d;border-radius:8px;padding:7px 10px}.cannot{background:#fff4e0;color:#7a4d00;border-radius:8px;padding:7px 10px}\n.note{font-size:12px;color:#5f5e5a}.legend{font-size:12px;color:#444;margin:2px 0}.lg{margin-right:14px;white-space:nowrap}\ndetails.more{margin-top:6px}details.more>summary{cursor:pointer;color:#1d4ed8;font-size:13px}\ntable.t{border-collapse:collapse;margin:6px 0;font-size:13px}table.t td,table.t th{border:1px solid #d6dde6;padding:3px 7px;text-align:left;vertical-align:top}\ntable.t th{background:#f3f6fb}.para{background:#f7f7f5;border-radius:8px;padding:10px 12px}";
function mdToHtml(md) {
  const out = []; let inT = false, inL = false;
  const inline = (t) => _esc(t).replace(/\*\*(.+?)\*\*/g, "<b>$1</b>");
  for (const l of md.split("\n")) {
    if (l.startsWith("|")) {
      if (/^\|[-| ]+\|$/.test(l)) continue;
      const cells = l.split("|").slice(1, -1).map((x) => x.trim());
      if (!inT) { out.push('<table class="t"><tr>' + cells.map((x) => `<th>${inline(x)}</th>`).join("") + "</tr>"); inT = true; }
      else out.push("<tr>" + cells.map((x) => `<td>${inline(x)}</td>`).join("") + "</tr>");
      continue;
    }
    if (inT) { out.push("</table>"); inT = false; }
    if (l.startsWith("- ")) { if (!inL) { out.push("<ul>"); inL = true; } out.push(`<li>${inline(l.slice(2))}</li>`); continue; }
    if (inL) { out.push("</ul>"); inL = false; }
    if (l.startsWith("## ")) out.push(`<h3>${inline(l.slice(3))}</h3>`);
    else if (l.startsWith("# ")) out.push(`<h2>${inline(l.slice(2))}</h2>`);
    else if (l.trim()) out.push(`<p>${inline(l)}</p>`);
  }
  if (inT) out.push("</table>");
  if (inL) out.push("</ul>");
  return out.join("\n");
}
function resultsViewHtml(v) {
  const st = v.status, o = [`<div class="intro"><b>What you get here.</b> ${_esc(v.intro)}</div>`];
  if (v.synthetic) o.push("<p><b>SYNTHETIC EXAMPLE DATA. These numbers mean nothing.</b></p>");
  o.push('<div class="status">' + `<div><div class="k">Participants analyzed</div><div class="v">${st.analyzed}` + (st.planned_total ? ` of ${st.planned_total}` : "")
    + `</div><div class="k">${st.excluded} excluded</div></div>` + '<div><div class="k">Per condition</div><div>' + st.per_condition.map(([c, n]) => `${_esc(c)} ${n}`).join(" · ")
    + (st.per_condition.length && st.per_condition[0][2] ? `</div><div class="k">planned ${st.per_condition[0][2]} each</div></div>` : "</div></div>")
    + (st.to_code ? `<div><div class="k">Explanations coded</div><div class="v">${st.coded} of ${st.to_code}</div></div>` : "")
    + `<div class="${st.level}"><div class="k">Status</div><div>${_esc(st.level_text)}</div></div></div>`);
  for (const c of v.cards) {
    o.push(`<details class="card" ${c.open ? "open" : ""}><summary><div class="tag">${_esc(c.tag)}</div><div class="q">${_esc(c.title)}</div><div class="ans">${_esc(c.answer)}</div></summary>`);
    if (c.figure) o.push(c.figure + (c.legend || "") + (c.caption ? `<div class="cap">${_esc(c.caption)}</div>` : ""));
    if (c.claim || c.not_claim) o.push(`<div class="claims"><div class="can"><b>You can claim:</b> ${_esc(c.claim)}</div><div class="cannot"><b>Not:</b> ${_esc(c.not_claim)}</div></div>`);
    if (c.note) o.push(`<div class="note">${_esc(c.note)}</div>`);
    if (c.details) o.push(`<details class="more"><summary>Details</summary>${mdToHtml(c.details)}</details>`);
    o.push("</details>");
  }
  o.push('<details class="card"><summary><div class="tag">For the paper</div><div class="q">Text to start from</div><div class="ans">A draft results paragraph from these numbers, and the methods text. Check and edit before use.</div></summary>'
    + `<h3>Results (draft)</h3><div class="para" id="rpara">${_esc(v.paper.results_paragraph || "Available once data are recorded.")}</div>${mdToHtml(v.paper.methods)}</details>`);
  o.push(`<details class="card"><summary><div class="tag">All numbers</div><div class="q">The full report</div><div class="ans">Every table, as in the downloaded report.</div></summary>${mdToHtml(v.report_md)}</details>`);
  return o.join("\n");
}
function reportHtml(p, res) {
  const v = resultsView(p, res), nm = _esc(p.study.name || "study");
  return `<!DOCTYPE html><html><head><meta charset="utf-8"><title>Results: ${nm}</title><style>${RESULTS_CSS}</style></head><body><h1>Results: ${nm}</h1>` + resultsViewHtml(v).split('<details class="card" >').join('<details class="card" open>') + "</body></html>";
}

if (typeof module !== "undefined") {
  module.exports = { validateSimple, pilotProblem, POWER_SCOPE, powerNotApplicable, RESPONSE_MODES, whyStatus, WHY_STALE_NOTE, advancedLines, behavior, behaviorLines, designSummaryLines, simpleResult, whyText, spreadText, ASSUMED_LEVELS, pilotSds, phaseKsForK, MIN_CAUTIOUS_SD, comparisonExample, noDetectNote, designChange, LARGE_SD, tabletTrial, tabletForm, tabletFeedback, trialOutcome, rejectOptions, readAloudMode, READ_ALOUD_MODES, BAD_OUTCOMES, practiceTrial, practiceFeedback, PRACTICE_KINDS, pilotCopy, nextStep, stakeCase, STAKE_CASES, scheduleChanges, importCodes, newProject, exampleDesign, loadProject, dumpProject, requirementStatus, designChecks, buildSchedule, trialPlan, ensureParticipant,
    recordTrial, sessionSteps, setRatings, setEndOfPhase, probesFor, pilotEstimate, trialsPerPhaseForK, wrongPerPhase, analyze, reportMarkdown, exportTables,
    itemsToCsv, itemsFromCsv, probesToCsv, probesFromCsv, trialSheetHtml, explanationRegister, codingList, codingIntro, codeNeeded, coded, resultsView, resultsParagraph, reportHtml, resultsViewHtml, mdToHtml, RESULTS_CSS, traceParts, codeFromAnswers, questionsNeeded, setExplSource, EXPL_SOURCES, EXPL_SOURCE_TEXT, EXPL_SOURCE_REPORT, CODE_QUESTIONS, breakEven, phaseOrders, readCsv, toCsv };
}
