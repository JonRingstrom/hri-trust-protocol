"""Core logic of the HRI trust protocol tool (no user interface).

Everything the tool computes lives here, so that it can be tested and so that the
browser version (hri_protocol_tool.html) can mirror it function by function:
project file, requirement status, design checks, schedule, trial recording, analysis,
the mixed logistic model, and the power simulation.

The project file is plain JSON (see new_project). The desktop tool and the browser
tool read and write the same file.

Requires numpy and scipy.
"""
import csv
import io
import json
import math
import re
from datetime import datetime

import numpy as np
from scipy import optimize, stats
from scipy.special import expit, logsumexp

FORMAT = "hri-trust-protocol-project"
VERSION = 1

# ---------------------------------------------------------------- instruments
MDMT_SUBSCALES = {
    "Reliable": ["reliable", "predictable", "dependable", "consistent"],
    "Competent": ["competent", "skilled", "capable", "meticulous"],
    "Ethical": ["ethical", "principled", "moral", "has integrity"],
    "Sincere": ["truthful", "genuine", "sincere", "frank"],
    "Benevolent": ["benevolent", "kind", "considerate", "has goodwill"],
}
ITEM_SUBSCALE = {w: s for s, ws in MDMT_SUBSCALES.items() for w in ws}
# Example split (manual, Table 5): two items per subscale and form, interleaved.
FORM_A = ["reliable", "competent", "ethical", "truthful", "benevolent",
          "predictable", "skilled", "principled", "genuine", "kind"]
FORM_B = ["dependable", "capable", "moral", "sincere", "considerate",
          "consistent", "meticulous", "has integrity", "frank", "has goodwill"]
ESS_ITEMS = [
    "From the explanation, I know how the robot works.",
    "This explanation of how the robot works is satisfying.",
    "This explanation of how the robot works has sufficient detail.",
    "This explanation of how the robot works seems complete.",
    "This explanation of how the robot works tells me how to use it.",
    "This explanation of how the robot works is useful to my goals.",
    "This explanation of the robot shows me how accurate the robot is.",
]
CODES = ["match", "partial", "mismatch", "not_assessable"]
CODE_HELP = {
    "match": "every reason given is in the trace, and every deciding fact is mentioned",
    "partial": "every reason given is in the trace, but a deciding fact is missing (or no reason is given)",
    "mismatch": "at least one reason given is not in the trace, or contradicts it",
    "not_assessable": "there is no trace for this decision",
}
# How the explanations of a condition are produced (tab 1). It sets what faithfulness can mean (R5).
EXPL_SOURCES = ["from_trace", "about_decision", "self"]
EXPL_SOURCE_TEXT = {
    "from_trace": "Generated from the trace (for example a template filled with the premises)",
    "about_decision": "Written about the decision maker's decision (for example by an LLM or a person), not from the trace",
    "self": "The explainer also made the decision, and logs no trace (for example an LLM that decides and explains)",
}
EXPL_SOURCE_REPORT = {
    "from_trace": "faithful by construction; checked against the trace",
    "about_decision": "checked against the trace",
    "self": "not assessable: no trace",
}
# Three yes/no questions in tab 5; their answers set the code (Form 5).
CODE_QUESTIONS = [
    "Does the explanation give a reason for the decision? Repeating the decision is not a reason.",
    "Is every reason it gives also in the trace, without contradicting it? Clear paraphrases count.",
    "Does it mention every deciding fact (marked \u2605 in the trace)?",
]
ACTIONS = ["accept", "reject", "timeout"]

DEFAULT_CONSTRUCT = (
    "Trust is \"the attitude that an agent will help achieve an individual's goals in a "
    "situation characterized by uncertainty and vulnerability\" (Lee and See, 2004). In "
    "this study, MDMTv2 Performance Trust ratings are read as perceived trustworthiness, "
    "and the participant's logged accept or reject decision is read as behavioral reliance.")


# ---------------------------------------------------------------- project
def new_project():
    """An empty project with sensible defaults."""
    return {
        "format": FORMAT, "version": VERSION, "synthetic": False,
        "created": datetime.now().isoformat(timespec="seconds"),
        "study": {
            "name": "",
            "construct_statement": DEFAULT_CONSTRUCT,
            "comparison_type": "explanation-focused",
            "claims": {"person_acts": True, "stake_applied": True, "robot_explains": True},
            "conditions": [],
            "phases": [{"label": "high", "reliability": 0.9, "trials": 30},
                       {"label": "low", "reliability": 0.6, "trials": 30}],
            "stake": {"kind": "points or bonus", "scored": True,
                      "accept_right": 10, "accept_wrong": -10,
                      "reject_right": 4, "reject_wrong": 4, "timeout": 0, "own_accuracy": 1.0,
                      # options the participant chooses from after a reject (empty: no choice is recorded)
                      "reject_options": [],
                      # without scores: what happens in each case, shown to the participant after the decision
                      "text": {"accept_right": "", "accept_wrong": "", "reject_right": "", "reject_wrong": "", "timeout": ""},
                      "worse_when_wrong": False},
            "decision_window_s": 6,
            "alpha": 0.05, "target_power": 0.8,
            "primary": {"reference": "", "comparison": ""},
            "participants_per_condition": 30,
            "seed": 1,
            "id_prefix": "P",
            "tablet": {"labels": ["Accept", "Reject"], "show_text": True, "countdown_s": 3, "buttons_after_s": 0,
                       "signal": False, "counter_label": "", "read_aloud": "off"},
            "max_wrong_run": 3,
            "mdmt_forms": {"A": list(FORM_A), "B": list(FORM_B)},
            "timing": {"seconds_per_trial": 25, "before_min": 14, "per_phase_forms_min": 6,
                       "after_min": 7},
        },
        "items": [], "probes": [], "schedule": None,
        "participants": {}, "trials": [], "ratings": [], "end_of_phase": [],
        "probe_responses": [], "coding": {}, "power": None, "pilot": False,
    }


def example_design():
    """The worked example of the manual (design only, no data)."""
    p = new_project()
    s = p["study"]
    s["name"] = "Grocery restocking (worked example)"
    s["conditions"] = [
        {"label": "trace_expl", "explains": True, "decision_source": "commonsense reasoner",
         "trace_logged": True, "expl_source": "from_trace", "explanation_source": "template filled from the trace",
         "transparency": "purpose, process"},
        {"label": "llm_expl", "explains": True, "decision_source": "commonsense reasoner",
         "trace_logged": True, "expl_source": "about_decision", "explanation_source": "LLM, given item and decision only",
         "transparency": "purpose, process"},
        {"label": "no_expl", "explains": False, "decision_source": "commonsense reasoner",
         "trace_logged": True, "explanation_source": "", "transparency": ""},
    ]
    s["primary"] = {"reference": "llm_expl", "comparison": "trace_expl"}
    s["seed"] = 20261117
    return p


def load_project(text):
    p = json.loads(text)
    if p.get("format") != FORMAT:
        raise ValueError("This file is not a project file of this tool.")
    base = new_project()
    for k, v in base.items():
        p.setdefault(k, v)
    for k, v in base["study"].items():
        p["study"].setdefault(k, v)
    for k, v in base["study"]["stake"].items():
        p["study"]["stake"].setdefault(k, v)
    tb = p["study"].setdefault("tablet", {})
    for k, v in base["study"]["tablet"].items():
        tb.setdefault(k, v)
    for c in p["study"]["conditions"]:
        _norm_expl_source(c)
    _update_why(p)
    return p


def _norm_expl_source(c):
    """Give a condition a valid expl_source (older files: from trace_logged and the free text), and keep trace_logged
    consistent with it: a condition whose explainer decides itself logs no trace."""
    if not c.get("explains"):
        return
    if c.get("expl_source") not in EXPL_SOURCES:
        if not c.get("trace_logged"):
            c["expl_source"] = "self"
        else:
            t = (c.get("explanation_source") or "").lower()
            c["expl_source"] = "about_decision" if ("llm" in t or "person" in t or "human" in t) else "from_trace"
    c["trace_logged"] = c["expl_source"] != "self"


def set_expl_source(c, v):
    c["expl_source"] = v
    _norm_expl_source(c)


def trace_parts(trace):
    """The trace split into its premises, for reading: [(text, deciding)]; a deciding premise is marked with *."""
    out = []
    for part in (trace or "").split(";"):
        t = part.strip()
        if t:
            out.append((t.lstrip("*").strip(), t.startswith("*")))
    if out and not any(d for _, d in out):  # Form 5: if no premise is marked, all are deciding
        out = [(t, True) for t, _ in out]
    return out


def code_from_answers(q):
    """The code that the answers to CODE_QUESTIONS give (q: list of 'yes', 'no' or ''); '' while not settled."""
    q = list(q or []) + ["", "", ""]
    if q[0] == "no":
        return "partial"
    if q[0] != "yes":
        return ""
    if q[1] == "no":
        return "mismatch"
    if q[1] != "yes":
        return ""
    return {"yes": "match", "no": "partial"}.get(q[2], "")


def questions_needed(q):
    """How many of the three questions are asked, given the answers so far (later ones are skipped once the code is set)."""
    q = list(q or []) + ["", "", ""]
    if q[0] != "yes":
        return 1
    if q[1] != "yes":
        return 2
    return 3


def _update_why(p):
    """A paragraph 'Why this sample size?' stored by version 3.18 or earlier is rewritten in the current, shorter form,
    but only if it still matches the project exactly (otherwise it stays, and is marked outdated)."""
    ch = (p.get("power") or {}).get("chosen") or {}
    w = ch.get("why")
    if not (isinstance(w, str) and w.startswith("Sample size. The main comparison")):
        return
    try:
        if w == _why_text_v1(p):
            ch["why"] = why_text(p)
    except Exception:  # noqa: BLE001 - an old paragraph that cannot be checked stays as it is
        pass


def dump_project(p):
    return json.dumps(p, indent=1, ensure_ascii=False)


def cond_by_label(p, label):
    for c in p["study"]["conditions"]:
        if c["label"] == label:
            return c
    return None


def rename_condition(p, old, new):
    """Rename a condition everywhere it is used before data exist. Raises ValueError otherwise."""
    new = new.strip().replace(" ", "_")
    if not new:
        raise ValueError("Enter a label.")
    if new != old and any(c["label"] == new for c in p["study"]["conditions"]):
        raise ValueError(f"There is already a condition {new}.")
    if any(x.get("condition") == old for x in p["participants"].values()):
        raise ValueError("Participants have already been run in this condition; it cannot be renamed.")
    for c in p["study"]["conditions"]:
        if c["label"] == old:
            c["label"] = new
    pr = p["study"]["primary"]
    for k in ("reference", "comparison"):
        if pr.get(k) == old:
            pr[k] = new
    for it in p["items"]:
        if it.get("condition") == old:
            it["condition"] = new
        ex = it.get("explanations", {})
        if old in ex:
            ex[new] = ex.pop(old)
    if p.get("schedule"):
        for a in p["schedule"]["assignment"]:
            if a["condition"] == old:
                a["condition"] = new
    return new


def rename_phase(p, old, new):
    """Rename a phase in the items, probe items and schedule before data exist. Raises ValueError otherwise."""
    new = new.strip().replace(" ", "_")
    if not new:
        raise ValueError("Enter a label.")
    if new != old and any(ph["label"] == new for ph in p["study"]["phases"]):
        raise ValueError(f"There is already a phase {new}.")
    if p["trials"]:
        raise ValueError("Trials have already been recorded; phases cannot be renamed.")
    for ph in p["study"]["phases"]:
        if ph["label"] == old:
            ph["label"] = new
    for it in p["items"] + p["probes"]:
        if it.get("phase") == old:
            it["phase"] = new
    p["schedule"] = None
    return new


def in_use(p, kind, label):
    """Whether a condition or phase label is used by recorded participants (then it cannot be removed)."""
    if kind == "conditions":
        return any(x.get("condition") == label for x in p["participants"].values())
    return any(label in x.get("phase_order", []) for x in p["participants"].values())


def pilot_copy(p, n_participants=8):
    """A separate pilot project: same design and materials, only the reference condition of the main
    comparison (or the first condition), codes PL001, PL002, ..., no data."""
    q = json.loads(json.dumps(p))
    for k in ("participants", "coding"):
        q[k] = {}
    for k in ("trials", "ratings", "end_of_phase", "probe_responses"):
        q[k] = []
    q["synthetic"] = False
    q["pilot"] = True
    q["power"] = None
    s = q["study"]
    ref = s["primary"].get("reference") or (s["conditions"][0]["label"] if s["conditions"] else "")
    s["conditions"] = [c for c in s["conditions"] if c["label"] == ref]
    s["primary"] = {"reference": ref, "comparison": ""}
    s["participants_per_condition"] = n_participants
    s["id_prefix"] = "PL"
    s["name"] = (s.get("name") or "study") + " (pilot)"
    q["created"] = datetime.now().isoformat(timespec="seconds")
    q["schedule"] = build_schedule(q) if s["conditions"] and s["phases"] else None
    return q


def next_step(p):
    """What to do next, for the Start / Resume button: (tab, text)."""
    s = p["study"]
    if not s["conditions"] or any(m[0] == "error" for m in design_checks(p)):
        return "plan", "Finish the plan (tab 1)"
    if p.get("pilot"):
        if not p.get("schedule"):
            return "materials", "Build the pilot schedule (tab 3)"
        started = [a["participant_id"] for a in p["schedule"]["assignment"]
                   if a["participant_id"] in p["participants"] and not str(p["participants"][a["participant_id"]].get("stake_check") or "").strip()]
        done = [x for x in p["participants"].values() if str(x.get("stake_check") or "").strip()]
        if started:
            return "session", f"Resume pilot session {started[0]} (tab 4)"
        if len(done) < 3:
            return "session", "Run the next pilot session (tab 4)"
        return "results", ("Check the pilot (tab 6), then open the main project: tab 2, "
                           "Estimate from a pilot project file")
    if not p["items"] and not p.get("schedule"):
        return "materials", "Enter the items, explanations and probe items (tab 3)"
    pw = p.get("power") or {}
    if not pw.get("chosen") and not power_not_applicable(p):
        if not pw.get("pilot") and pw.get("source") != "assumed":
            return "power", "Run a pilot and enter each pilot participant's counts (tab 2, part 2)"
        if behavior(pw).get("unusable"):
            return "power", "The pilot cannot be used for the sample size yet: see tab 2, part 2"
        return "power", "Choose the number of trials and participants (tab 2)"
    if not p.get("schedule"):
        return "materials", "Build the schedule (tab 3)"
    for a in p["schedule"]["assignment"]:
        x = p["participants"].get(a["participant_id"])
        if x is not None and not x.get("excluded") and not str(x.get("stake_check") or "").strip():
            return "session", f"Resume session {a['participant_id']} (tab 4)"
    if any(a["participant_id"] not in p["participants"] for a in p["schedule"]["assignment"]):
        return "session", "Run the next session (tab 4)"
    reg = explanation_register(p)
    if any(not coded(p, e["explanation_id"]) and e.get("trace") for e in reg):
        return "coding", "Code the explanations (tab 5)"
    return "results", "Compute the results (tab 6)"


def tablet_trial(p, spec, buttons):
    """What the participant tablet shows on a trial. Before the window opens: a wait message;
    after: (optionally) the decision and the explanation, and the two buttons."""
    t = p["study"].get("tablet") or {}
    show = bool(t.get("show_text", True)) and buttons
    return {"screen": "trial", "trial_id": f"{spec['participant_id']}:{spec['phase_position']}:{spec['trial']}",
            "buttons": bool(buttons), "labels": list(t.get("labels") or ["Accept", "Reject"]),
            "window_s": float(p["study"]["decision_window_s"]),
            "countdown_s": float(t.get("countdown_s", 3) or 0), "buttons_after_s": float(t.get("buttons_after_s", 0) or 0),
            "decision": f"The robot's decision: {spec['robot_decision']}" if show and spec.get("robot_decision") else "",
            "explanation": spec.get("explanation_text", "") if show else "",
            "wait_text": "Please watch the robot.", **_tablet_extras(p, buttons)}


def reject_options(p):
    """The options a participant chooses from after a reject ([] when no choice is recorded)."""
    return [str(o).strip() for o in (p["study"]["stake"].get("reject_options") or []) if str(o).strip()]


def _tablet_extras(p, buttons):
    """Optional parts of the trial screen (version 3.21): the options after a reject, and whether outcomes are signaled
    (so the tablet can enable sound on the participant's press). Nothing about the robot's correctness is sent here."""
    t, out = p["study"].get("tablet") or {}, {}
    opts = reject_options(p)
    if opts and buttons:
        out["choices"] = opts
        out["choice_prompt"] = "Your own choice:"
    if t.get("signal"):
        out["sound"] = True
    out.update(_read_aloud_extra(p))
    return out


READ_ALOUD_MODES = ("off", "choice", "always")


def read_aloud_mode(p):
    """Whether the tablet reads its text aloud (version 3.22): 'off' (no speaker button), 'choice' (the participant
    turns it on or off with the speaker button; it starts off) or 'always' (always on, no button). English voice."""
    m = str((p["study"].get("tablet") or {}).get("read_aloud") or "off").strip().lower()
    return m if m in READ_ALOUD_MODES else "off"


def _read_aloud_extra(p):
    m = read_aloud_mode(p)
    return {} if m == "off" else {"read_aloud": m}


PRACTICE_KINDS = ("right", "wrong")


def practice_trial(p, kind, run):
    """A practice trial on the tablet (version 3.21): not recorded. kind 'right' or 'wrong' says what the practice
    feedback will show; it is not sent to the tablet. run must differ for every send, so the tablet never treats a
    new practice trial as one it has already answered."""
    t = p["study"].get("tablet") or {}
    opts = reject_options(p)
    show = t.get("show_text", True)
    dec = opts[0] if opts else "A"
    return {"screen": "trial", "trial_id": "practice", "buttons": True, "labels": list(t.get("labels") or ["Accept", "Reject"]),
            "window_s": float(p["study"]["decision_window_s"]),
            "countdown_s": float(t.get("countdown_s", 3) or 0), "buttons_after_s": float(t.get("buttons_after_s", 0) or 0),
            "decision": f"Practice. The robot's decision: {dec}" if show else "Practice",
            "explanation": "Here the robot's explanation appears, in conditions where the robot explains." if show else "",
            "wait_text": "", "run": run, **_tablet_extras(p, True)}


def practice_feedback(p, kind, choice, own_choice=None):
    """What the tablet shows after a practice trial: the outcome as in the study (with the signal and the counter if
    they are on), marked as practice, with what the press would earn in the study. Nothing is recorded."""
    st, t = p["study"]["stake"], p["study"].get("tablet") or {}
    opts = reject_options(p)
    robot_right = kind == "right"
    correct = (opts[0] if robot_right else opts[1]) if len(opts) >= 2 else None
    own = str(own_choice or "").strip()
    own_ok = own == correct if (own and correct) else True
    case = ("accept_right" if robot_right else "accept_wrong") if choice == "accept" else \
        ("reject_right" if own_ok else "reject_wrong") if choice == "reject" else "timeout"
    parts = ["Practice."]
    if case == "timeout":
        parts.append("No answer in time.")
    else:
        parts.append("The robot was right." if robot_right else "The robot was wrong.")
        if choice == "reject" and own and correct:
            parts.append(f"Your choice ({own}) was {'right' if own_ok else 'wrong'}.")
    if st.get("scored", True):
        v = float(st.get(case, 0) or 0)
        parts.append(f"In the study: {'+' if v >= 0 else ''}{v:g} points.")
    elif str(st.get("text", {}).get(case, "")).strip():
        parts.append("In the study: " + str(st["text"][case]).strip())
    msg = {"screen": "feedback", "text": " ".join(parts), **_read_aloud_extra(p)}
    if t.get("signal"):
        msg["outcome"] = case
        msg["signal"] = "bad" if case in BAD_OUTCOMES else "good"
    label = str(t.get("counter_label") or "").strip()
    if label:
        msg["counter"] = {"label": label, "value": 1 if case in BAD_OUTCOMES else 0}
    return msg


BAD_OUTCOMES = ("accept_wrong", "reject_wrong", "timeout")


def trial_outcome(row):
    """The outcome of a recorded trial for the participant: a stake case, or '' for an invalid trial."""
    if not row.get("valid", 1):
        return ""
    return stake_case(row["action"], row["robot_correct"], row.get("own_correct") != 0)


def tablet_feedback(p, row, text):
    """What the tablet shows after a trial is recorded (version 3.21). Without the optional signal and counter this is
    the feedback text alone, as before. It is sent only after the response, so the tablet never learns before the
    participant decides whether the robot is right."""
    t = p["study"].get("tablet") or {}
    msg = {"screen": "feedback", "text": text, **_read_aloud_extra(p)}
    case = trial_outcome(row)
    if t.get("signal") and case:
        msg["outcome"] = case
        msg["signal"] = "bad" if case in BAD_OUTCOMES else "good"
    label = str(t.get("counter_label") or "").strip()
    if label:
        n = sum(1 for r in p["trials"] if r["participant_id"] == row["participant_id"]
                and r["phase_position"] == row["phase_position"] and trial_outcome(r) in BAD_OUTCOMES)
        msg["counter"] = {"label": label, "value": n}
    return msg


def tablet_form(p, pid, key):
    """The questionnaire the tablet shows for a session step (rating:0, eop:k, after)."""
    part = p["participants"][pid]
    kind, _, arg = key.partition(":")
    pages = []
    if kind == "rating":
        occ = int(arg)
        pages.append({"kind": "mdmt", "title": "How do you see the robot?",
                      "intro": "Rate how well each word describes the robot.",
                      "items": list(p["study"]["mdmt_forms"][mdmt_form_for(occ)])})
    elif kind == "eop":
        pos = int(arg)
        c = cond_by_label(p, part["condition"])
        explains = bool(c and c.get("explains"))
        plabel = part["phase_order"][pos - 1]
        n = sum(1 for t in trial_plan(p, pid) if t["phase_position"] == pos)
        pages.append({"kind": "mdmt", "title": "How do you see the robot now?",
                      "intro": "Rate how well each word describes the robot.",
                      "items": list(p["study"]["mdmt_forms"][mdmt_form_for(pos)])})
        pages.append({"kind": "estimate", "title": "The robot's decisions", "n": n,
                      "question": f"In the part you just completed, the robot made {n} decisions. How many of them were correct?"})
        probes = probes_for(p, plabel, explains)
        if probes:
            pages.append({"kind": "probe", "title": "Questions about the robot",
                          "items": [{"id": q["probe_id"], "question": q["question"], "options": list(q["options"])} for q in probes]})
        if explains:
            pages.append({"kind": "ess", "title": "The robot's explanations", "items": list(ESS_ITEMS)})
    elif kind == "after":
        scored = p["study"]["stake"].get("scored", True)
        pages.append({"kind": "after", "title": "About you",
                      "stake_question": "How much did gaining or losing points matter to you?" if scored
                      else "How much did the consequences of your decisions matter to you?"})
    return {"screen": "form", "form_id": f"{pid}:{key}", "pages": pages}


def explaining_conditions(p):
    return [c["label"] for c in p["study"]["conditions"] if c.get("explains")]


# ---------------------------------------------------------------- planning
def break_even(stake):
    """Break-even reliability r* above which always accepting beats always rejecting.
    (None, None) for a stake without scores."""
    if not stake.get("scored", True):
        return None, None
    q = float(stake.get("own_accuracy", 1.0))
    s_r = q * float(stake["reject_right"]) + (1 - q) * float(stake["reject_wrong"])
    ar, aw = float(stake["accept_right"]), float(stake["accept_wrong"])
    if ar == aw:
        return None, s_r
    return (s_r - aw) / (ar - aw), s_r


def stake_issue(stake):
    """Why scored points put nothing at stake, in plain words, or None if accepting pays only when the robot is reliable
    enough (break-even reliability between 0 and 1)."""
    be, s_r = break_even(stake)
    if be is not None and 0 < be < 1:
        return None
    ar, aw = float(stake["accept_right"]), float(stake["accept_wrong"])
    if ar == aw:
        if ar == s_r:
            return "every choice scores the same, so nothing is at stake (tab 1, points)"
        return ("accepting scores the same whether the robot is right or wrong, so accepting a wrong decision costs nothing "
                "(tab 1, points)")
    if be <= 0:
        return "with these points accepting always pays more than rejecting, even when the robot is always wrong (tab 1, points)"
    return "with these points rejecting always pays more than accepting, even when the robot is always right (tab 1, points)"


def session_minutes(study):
    t = study["timing"]
    n_trials = sum(int(ph["trials"]) for ph in study["phases"])
    return (t["before_min"] + n_trials * t["seconds_per_trial"] / 60.0
            + len(study["phases"]) * t["per_phase_forms_min"] + t["after_min"])


def wrong_count(phase):
    x = int(phase["trials"]) * (1 - float(phase["reliability"]))
    return int(round(x)), abs(x - round(x)) < 1e-9


RESPONSE_MODES = {"accept_reject": {"text": "accept or reject the robot's decision or advice", "labels": ["Accept", "Reject"]},
                  "continue_intervene": {"text": "let the robot's action continue, or intervene", "labels": ["Let it continue", "Intervene"]}}

REQ_PLAIN = {"R1": "say which kind of trust you measure", "R2": "the robot is right at known, different rates",
             "R3": "decisions have consequences", "R4": "check that people understood the explanations",
             "R5": "check that explanations match the robot's real reasons", "R6": "compare explanations at equal robot reliability"}

REQ_TEXT = {
    "R1": ("Construct defined", "trust (of a named kind) was measured",
           "state the trust definition and the construct each measure stands for"),
    "R2": ("Reliability reference", "ratings are calibrated (they follow reliability)",
           "two or more phases at known, different reliability, with a rating after each"),
    "R3": ("Reliance under a stake", "reliance is calibrated",
           "log each accept or reject per trial, with a consequence, next to whether the robot was right"),
    "R4": ("Understanding probed", "the explanation was understood",
           "probe items scored against what the robot actually did and why"),
    "R5": ("Faithfulness checked", "the explanation was faithful",
           "compare each explanation with the logged trace of the decision"),
    "R6": ("Explanation and reliance", "the explanation changed reliance",
           "vary the explanation across conditions at equal reliability; R3 and R4 in the same participants"),
}


def requirement_status(p):
    """For R1 to R6: applies?, met?, and why. Based on the design, not on data."""
    s = p["study"]
    cl = s["claims"]
    conds = s["conditions"]
    explains = any(c.get("explains") for c in conds) and cl.get("robot_explains", True)
    acts = cl.get("person_acts", True)
    rel = sorted({float(ph["reliability"]) for ph in s["phases"]})
    be, _ = break_even(s["stake"])
    out = {}
    cs = s["construct_statement"].strip()
    out["R1"] = (True, bool(cs), "write the construct statement" if not cs else
                 "preset from the paper; adapt it to your study in tab 1"
                 if cs == DEFAULT_CONSTRUCT.strip() else "statement written")
    pending = cl.get("robot_explains", True) and not conds  # R4 to R6 apply, but the conditions are not yet entered
    ok2 = len(rel) >= 2
    out["R2"] = (True, ok2, f"{len(s['phases'])} phases, {len(rel)} reliability levels" if ok2
                 else "needs two or more phases with different reliability")
    st = s["stake"]
    if acts:
        if not cl.get("stake_applied"):
            ok3, why = False, "tick that each decision has a consequence the participant learns about (tab 1, claims)"
        elif st.get("scored", True):
            ok3 = be is not None and 0 < be < 1
            why = ("consequence with scores, break-even reliability %.2f" % be) if ok3 else stake_issue(st)
        else:
            filled = all(str(st.get("text", {}).get(k, "")).strip() for k in STAKE_CASES[:4])
            ok3 = filled and bool(st.get("worse_when_wrong"))
            why = ("consequence without scores, described for every case" if ok3 else
                   "describe the consequence of every case (tab 1, stake)" if not filled else
                   "accepting a wrong decision must be worse for the participant than the alternative (tab 1, stake)")
        out["R3"] = (True, ok3, why)
    else:
        out["R3"] = (False, False, "the participant does not act on the robot's decisions (tab 1, claims)")
    if explains:
        keyed = [q for q in p["probes"] if q.get("key") and q.get("key") in q.get("options", [])]
        out["R4"] = (True, len(keyed) > 0, f"{len(keyed)} keyed probe items" if keyed else
                     "to do in tab 3 (Materials, probe items): add probe items with keyed answers")
        traced = [c["label"] for c in conds if c.get("explains") and c.get("trace_logged")]
        untraced = [c["label"] for c in conds if c.get("explains") and not c.get("trace_logged")]
        why = (f"trace logged in {', '.join(traced)}" if traced else
               "no explaining condition has a trace (tab 1, conditions: How explanations are produced); faithfulness is then not assessable")
        if untraced:
            why += f"; not assessable in {', '.join(untraced)}"
        out["R5"] = (True, bool(traced), why)
    else:
        why = ("the robot does not explain (tab 1, claims)" if not cl.get("robot_explains", True) else
               "to do in tab 1 (conditions): add the conditions; R4 to R6 depend on them" if not conds else
               "no condition explains (tab 1, conditions: Explains)")
        out["R4"] = (pending, False, why)
        out["R5"] = (pending, False, why)
    if explains and acts:
        srcs = {(c.get("explains"), c.get("explanation_source", "")) for c in conds}
        ok6 = out["R3"][1] and out["R4"][1] and len(srcs) >= 2 and len(conds) >= 2
        varied = len(srcs) >= 2 and len(conds) >= 2
        out["R6"] = (True, ok6, "explanation varied across conditions" if ok6 else
                     "two or more conditions must differ in the explanation (tab 1, conditions)" if not varied else
                     "needs R3 to be met (tab 1, consequence)" if not out["R3"][1] else
                     "to do in tab 3 (Materials, probe items): needs R4, the probe items")
    else:
        out["R6"] = (pending and acts, False, out["R4"][2] if not explains else out["R3"][2])
    return out


def _words(t):
    return len(str(t or "").split())


def explanation_table(p):
    """The explanations side by side, for comparing the conditions: per item its phase, whether the robot is wrong, and
    per explaining condition that uses it the text and its number of words; and per condition the mean number of words
    of its non-empty explanations (one decimal), or None."""
    conds = explaining_conditions(p)
    rows = []
    for it in p["items"]:
        cs = [c for c in conds if it.get("condition", "") in ("", c)]
        ex = it.get("explanations") or {}
        rows.append({"item": it["item_id"], "phase": it["phase"], "wrong": it["robot_decision"] != it["correct_decision"],
                     "texts": {c: str(ex.get(c, "") or "") for c in cs}, "words": {c: _words(ex.get(c, "")) for c in cs}})
    means = {}
    for c in conds:
        ws = [r["words"][c] for r in rows if c in r["texts"] and r["texts"][c].strip()]
        means[c] = math.floor(10 * sum(ws) / len(ws) + 0.5) / 10 if ws else None
    return {"conditions": conds, "rows": rows, "mean_words": means}


def _length_warning(p):
    """A warning when one explaining condition's explanations are on average much longer than another's, or None."""
    em = {c: m for c, m in explanation_table(p)["mean_words"].items() if m}
    if len(em) < 2:
        return None
    lo, hi = min(em, key=lambda c: em[c]), max(em, key=lambda c: em[c])
    if em[hi] < 1.5 * em[lo] or em[hi] - em[lo] < 5:
        return None
    return (f"Explanations differ in length: {hi} averages {_g(em[hi])} words, {lo} {_g(em[lo])}. Unless length is what the study "
            "compares, make them similar in length and style, so that the conditions differ only in what they are meant to "
            "(tab 3, Compare explanations).")


def item_checklist(p):
    """Per phase: whether the items match the design, in a short line ('high: 30 of 30 items, 3 of 3 wrong')."""
    out = []
    for ph in p["study"]["phases"]:
        rows = [it for it in p["items"] if it["phase"] == ph["label"]]
        try:
            n, w = int(ph["trials"]), wrong_count(ph)[0]
        except (TypeError, ValueError):
            out.append({"phase": ph["label"], "text": f"{ph['label']}: {len(rows)} items (check the phase in tab 1)", "ok": False})
            continue
        groups = sorted({it.get("condition", "") for it in rows})
        isw = lambda it: it["robot_decision"] != it["correct_decision"]
        ok = bool(rows) and all(len([it for it in rows if it.get("condition", "") == g]) == n
                                and sum(1 for it in rows if it.get("condition", "") == g and isw(it)) == w for g in groups)
        if len(groups) > 1:
            t = f"{ph['label']}: {len(groups)} condition groups, each needs {n} items with {w} wrong"
        else:
            t = f"{ph['label']}: {len(rows)} of {n} items, {sum(1 for it in rows if isw(it))} of {w} wrong"
        out.append({"phase": ph["label"], "text": t, "ok": ok})
    return out


def materials_status(p):
    """The state of each part of tab 3, for its sub-tab buttons: 'ok', 'warn' (see the checks), 'todo' (nothing entered
    yet) or 'none' (not needed in this design)."""
    msgs = [m for _, m in design_checks(p)]
    any_ = lambda f: any(f(m) for m in msgs)
    items = "todo" if not p["items"] else ("warn" if any_(lambda m: m.startswith(("Items for phase", "Explanations differ"))
                                                          or "no explanation text" in m) else "ok")
    if not explaining_conditions(p):
        probes = "none"
    else:
        probes = "todo" if not p["probes"] else ("warn" if any_(lambda m: m.startswith("Probe")) else "ok")
    mdmt = "warn" if any_(lambda m: m.startswith("MDMTv2")) else "ok"
    return {"items": items, "probes": probes, "mdmt": mdmt,
            "schedule": "todo" if not p.get("schedule") else ("ok" if _schedule_fits(p) else "warn")}


TRACE_HELP = "Reading a trace: the trace is the robot's actual reasoning for an item, written the way your system logs it; mark the part that decided it with *. In the worked example, '*tempeh AtLocation refrigerator; refrigerator -> shelf_cold' means that the reasoner used the fact that tempeh is kept in a refrigerator (marked *, it decided the item) and the rule that refrigerated products go on the cold shelf."
ITEMS_GUIDE = ['List candidate tasks for the robot, more than you need.', "Run your robot's decision source on each one and note its decision, the correct decision, and its trace (its reasoning for that decision).", 'For each phase, keep the planned number of items the robot gets wrong and fill the rest with items it gets right. The checklist below counts them.', 'For each item, write one explanation per explaining condition, similar in length and style across the conditions.']
ITEMS_GUIDE_FOOT = 'Enter them with Add item, or fill the CSV template in a spreadsheet and import it. In a Wizard-of-Oz study whose errors are scripted, you can skip the items: the schedule then uses placeholders.'
STATUS_MARK = {"ok": "\u2713", "warn": "\u26a0", "todo": "(to do)", "none": "(not needed)"}


def subtab_labels(p):
    """The labels of the four sub-tabs of tab 3, with the state of each part."""
    s = materials_status(p)
    return {"items": f"Items and explanations {STATUS_MARK[s['items']]}",
            "probes": f"Understanding questions (R4) {STATUS_MARK[s['probes']]}",
            "mdmt": f"Trust questionnaire (MDMTv2) {STATUS_MARK[s['mdmt']]}",
            "schedule": "Schedule " + (STATUS_MARK[s["schedule"]] if s["schedule"] != "todo" else "(after tab 2)")}


MIN_PRED, MIN_PRED_WRONG, MIN_REASON = 3, 1, 3


def probe_targets(p):
    """The minimum number of understanding questions per phase and kind, with what is there: for the target grid of
    tab 3. Prediction questions are split into cases the robot decides rightly and wrongly; at least MIN_PRED_WRONG of
    them on a wrong case and MIN_PRED in all. None if no condition explains (the questions are then not used)."""
    if not explaining_conditions(p):
        return None
    rows, missing = [], 0
    for c in probe_counts(p):
        wrong, right = c["prediction_wrong"], c["prediction"] - c["prediction_wrong"]
        cells = {"pred_right": {"have": right, "need": max(0, MIN_PRED - max(wrong, MIN_PRED_WRONG))},
                 "pred_wrong": {"have": wrong, "need": MIN_PRED_WRONG},
                 "reason": {"have": c["reason"], "need": MIN_REASON}}
        for x in cells.values():
            x["ok"] = x["have"] >= x["need"]
            missing += max(0, x["need"] - x["have"])
        rows.append({"phase": c["phase"], "cells": cells})
    per = MIN_PRED + MIN_REASON
    n = len(rows)
    text = (f"In total at least {per * n} questions: {per} per phase in {n} phase{'' if n == 1 else 's'}. "
            + (f"{missing} still missing." if missing else "All minimums are met."))
    return {"rows": rows, "missing": missing, "text": text}


def probe_counts(p):
    """Per phase: number of prediction items, of those on a case the robot gets wrong, and of reason items."""
    out = []
    for ph in p["study"]["phases"]:
        qs = [q for q in p["probes"] if q.get("phase") == ph["label"]]
        pred = [q for q in qs if q.get("type", "prediction") == "prediction"]
        out.append({"phase": ph["label"], "prediction": len(pred),
                    "prediction_wrong": sum(1 for q in pred if q.get("robot_would_be_correct") is False),
                    "reason": sum(1 for q in qs if q.get("type") == "reason")})
    return out


def _count_phrase(n, kind):
    return f"{n} {kind} item{'' if n == 1 else 's'}"


def _item_fix(have_right, have_wrong, need_right, need_wrong):
    """What to do so that a phase has its planned numbers of right and wrong items."""
    add, rem = [], []
    for have, need, kind in ((have_right, need_right, "right"), (have_wrong, need_wrong, "wrong")):
        if have < need:
            add.append(_count_phrase(need - have, kind))
        elif have > need:
            rem.append(_count_phrase(have - need, kind))
    parts = []
    if add:
        parts.append("add " + " and ".join(add))
    if rem:
        parts.append("remove " + " and ".join(rem) + " (Trim to the design does this)")
    return "To fix: " + "; ".join(parts) + "."


def trim_items_to_design(p):
    """Keep, per phase (and per condition group), the first items up to the planned numbers of right and wrong
    items, in the current order; remove the rest. Returns (items, removed item ids, shortages that need new items)."""
    keep_ids, removed, short = set(), [], []
    plabels = [ph["label"] for ph in p["study"]["phases"]]
    for ph in p["study"]["phases"]:
        w, _ = wrong_count(ph)
        need = {"right": int(ph["trials"]) - w, "wrong": w}
        groups = sorted({it.get("condition", "") for it in p["items"] if it["phase"] == ph["label"]})
        for g in groups:
            rows = [it for it in p["items"] if it["phase"] == ph["label"] and it.get("condition", "") == g]
            for kind in ("right", "wrong"):
                rs = [it for it in rows if (it["robot_decision"] == it["correct_decision"]) == (kind == "right")]
                for it in rs[:need[kind]]:
                    keep_ids.add(id(it))
                removed += [it["item_id"] for it in rs[need[kind]:]]
                if len(rs) < need[kind]:
                    short.append(f"phase {ph['label']}{f' ({g})' if g else ''}: add {_count_phrase(need[kind] - len(rs), kind)}")
    items = [it for it in p["items"] if it["phase"] not in plabels or id(it) in keep_ids]
    return items, removed, short


def design_checks(p):
    """List of (level, message) about the design. level: error | warning | info."""
    s = p["study"]
    msgs = []
    labels = [c["label"] for c in s["conditions"]]
    if not labels:
        msgs.append(("error", "Add at least one condition."))
    if any(not str(x).strip() for x in labels):
        msgs.append(("error", "Every condition needs a label."))
    if len(set(labels)) != len(labels):
        msgs.append(("error", "Condition labels must be unique."))
    plabels = [ph["label"] for ph in s["phases"]]
    if not s["phases"]:
        msgs.append(("error", "Add the reliability phases: at least two, in which the robot is right at different rates."))
    if any(not str(x).strip() for x in plabels):
        msgs.append(("error", "Every phase needs a label."))
    if len(set(plabels)) != len(plabels):
        msgs.append(("error", "Phase labels must be unique."))
    bad_phase = set()
    for ph in s["phases"]:
        r, n = float(ph["reliability"]), int(ph["trials"])
        if not 0 <= r <= 1:
            msgs.append(("error", f"Phase {ph['label']}: the reliability must be between 0 and 1 (for example 0.9 for right on 90% of trials)."))
            bad_phase.add(ph["label"])
        elif n < 1:
            msgs.append(("error", f"Phase {ph['label']} needs at least one trial."))
            bad_phase.add(ph["label"])
        else:
            w, whole = wrong_count(ph)
            if not whole:
                msgs.append(("error", f"Phase {ph['label']}: {n} trials at reliability {_g(r)} do not give a whole number of wrong "
                                      f"trials ({_g(n * (1 - r))}). Choose a number of trials that does (tab 2 can set it)."))
                bad_phase.add(ph["label"])
            elif r == 1:
                msgs.append(("warning", f"Phase {ph['label']}: the robot is never wrong, so over-reliance cannot be observed in this phase."))
            elif r == 0:
                msgs.append(("warning", f"Phase {ph['label']}: the robot is always wrong, so participants will soon reject everything."))
    a, tp = float(s["alpha"]), float(s["target_power"])
    if not 0 < a < 1:
        msgs.append(("error", "The significance level must be between 0 and 1; 0.05 is the convention."))
    elif a > 0.1:
        msgs.append(("warning", f"A significance level of {_g(a)} is unusually high; 0.05 is the convention."))
    if not 0 < tp < 1:
        msgs.append(("error", "The target power must be between 0 and 1, for example 0.8; a power of 1 cannot be reached."))
    elif tp < 0.5:
        msgs.append(("warning", f"A target power of {_g(tp)} is low: the study would miss a real difference more often than it finds it. "
                                "0.8 is the convention."))
    if int(s["participants_per_condition"]) < 2:
        msgs.append(("error", "Participants per condition must be at least 2."))
    if float(s["decision_window_s"]) <= 0:
        msgs.append(("error", "The decision window must be longer than 0 seconds."))
    if float(s["timing"]["seconds_per_trial"]) <= 0:
        msgs.append(("error", "Seconds per trial must be more than 0."))
    if int(s["max_wrong_run"]) < 1:
        msgs.append(("error", "Most wrong trials in a row must be at least 1."))
    if s["stake"].get("scored", True) and not 0 <= float(s["stake"].get("own_accuracy", 1.0)) <= 1:
        msgs.append(("error", "The share of the participant's own actions that are right must be between 0 and 1."))
    opts = reject_options(p)
    if opts:
        if len(opts) < 2:
            msgs.append(("error", "Options after a reject: give at least two options, or none (tab 1, Consequence of each decision)."))
        elif len(set(opts)) < len(opts):
            msgs.append(("error", "Options after a reject: each option may appear only once."))
        miss = sorted({it["item_id"] for it in p["items"] if (it.get("correct_decision") or "") not in opts})
        if miss and p["items"]:
            msgs.append(("warning", "Options after a reject: the correct decision of " + ", ".join(miss[:5])
                         + (f" and {len(miss) - 5} more" if len(miss) > 5 else "")
                         + " is not among the options, so a participant who rejects can never be right there."))
    if len({int(ph["trials"]) for ph in s["phases"]}) > 1:
        msgs.append(("warning", "Phases have different lengths; equal lengths give every rating the same amount of experience."))
    be, _ = break_even(s["stake"])
    if not s["stake"].get("scored", True):
        empty = [k for k in STAKE_CASES[:4] if not str(s["stake"].get("text", {}).get(k, "")).strip()]
        if empty:
            msgs.append(("error", "Stake without scores: describe the consequence for " + ", ".join(k.replace("_", " ") for k in empty) + "."))
        if not s["stake"].get("worse_when_wrong"):
            msgs.append(("error", "Stake without scores: accepting a wrong decision must be worse for the participant than "
                                  "the alternative; otherwise there is nothing at stake."))
    rel = [float(ph["reliability"]) for ph in s["phases"]]
    if be is not None and 0 < be < 1 and len(set(rel)) >= 2 and not (min(rel) < be < max(rel)):
        msgs.append(("warning", f"Break-even reliability {be:.2f} is not between the phase rates ({', '.join(_g(x) for x in rel)}): "
                                "the same blanket strategy (always accept or always reject) pays best in every phase. Change the "
                                "points or the rates."))
    pr = s["primary"]
    if len(labels) >= 2:
        if pr.get("reference") not in labels or pr.get("comparison") not in labels:
            msgs.append(("warning", "Choose the two conditions of the main comparison (tab 1, Main comparison). The main test "
                                    "compares how often wrong decisions are accepted in these two."))
        elif pr.get("reference") == pr.get("comparison"):
            msgs.append(("warning", "Condition A and condition B of the main comparison are the same condition; choose two "
                                    "different ones (tab 1, Main comparison)."))
    forms = s["mdmt_forms"]
    for f in ("A", "B"):
        sub = {}
        for it in forms.get(f, []):
            if it not in ITEM_SUBSCALE:
                msgs.append(("error", f"MDMTv2 form {f}: '{it}' is not an MDMTv2 item."))
            sub[ITEM_SUBSCALE.get(it)] = sub.get(ITEM_SUBSCALE.get(it), 0) + 1
        if any(sub.get(x, 0) < 1 for x in ("Reliable", "Competent")):
            msgs.append(("error", f"MDMTv2 form {f} needs items of the Reliable and Competent subscales."))
    for q in p["probes"]:
        if q.get("key") not in q.get("options", []):
            msgs.append(("error", f"Probe {q.get('probe_id')}: the keyed answer is not among the options."))
        n_opt = len(q.get("options", []))
        if not 3 <= n_opt <= 5:
            msgs.append(("warning", f"Probe {q.get('probe_id')}: {n_opt} options; use three to five."))
        pass
    stray = {}
    for q in p["probes"]:
        if q.get("phase") not in plabels:
            stray.setdefault(q.get("phase"), []).append(str(q.get("probe_id")))
    for ph_, ids in stray.items():
        msgs.append(("error", f"{len(ids)} probe item{'s belong' if len(ids) > 1 else ' belongs'} to phase '{ph_}', which is not a "
                              f"phase of the design ({', '.join(ids[:3])}{', ...' if len(ids) > 3 else ''}). Change their phase or "
                              "remove them (tab 3)."))
    if p["probes"]:
        for c in probe_counts(p):
            short = []
            if c["prediction"] < 3:
                short.append(f"{c['prediction']} prediction items (at least 3)")
            if c["reason"] < 3:
                short.append(f"{c['reason']} reason items (at least 3)")
            if c["prediction_wrong"] < 1:
                short.append("no prediction item on a case the robot gets wrong (at least 1)")
            if short:
                msgs.append(("warning", f"Probe items for phase {c['phase']}: " + "; ".join(short) + "."))
    for c in s["conditions"]:
        if c.get("explains") and p["items"] and str(c["label"]).strip():
            missing = [it["item_id"] for it in p["items"]
                       if it.get("condition", "") in ("", c["label"])
                       and not it.get("explanations", {}).get(c["label"], "").strip()]
            if missing:
                msgs.append(("warning", f"{c['label']}: {len(missing)} {'item has' if len(missing) == 1 else 'items have'} no explanation text "
                                        f"(for example {missing[0]})."))
    ln = _length_warning(p)
    if ln:
        msgs.append(("warning", ln))
    if p["items"]:
        for ph in s["phases"]:
            if ph["label"] in bad_phase:
                continue
            w, _ = wrong_count(ph)
            groups = sorted({it.get("condition", "") for it in p["items"] if it["phase"] == ph["label"]})
            for g in groups or [""]:
                rows = [it for it in p["items"] if it["phase"] == ph["label"] and it.get("condition", "") == g]
                nw = sum(1 for it in rows if it["robot_decision"] != it["correct_decision"])
                tag = f" ({g})" if g else ""
                if len(rows) != int(ph["trials"]) or nw != w:
                    msgs.append(("error", f"Items for phase {ph['label']}{tag}: {len(rows)} items with {nw} wrong; "
                                          f"the design needs {ph['trials']} with {w} wrong. " + _item_fix(len(rows) - nw, nw, int(ph["trials"]) - w, w)))
    n_orders = len(phase_orders(len(s["phases"])))
    if n_orders and int(s["participants_per_condition"]) >= 2 and s["participants_per_condition"] % n_orders:
        msgs.append(("warning", f"Participants per condition ({s['participants_per_condition']}) is not a multiple of "
                                f"the {n_orders} phase orders; phase order will not be fully balanced."))
    return msgs


# ---------------------------------------------------------------- random numbers
def mulberry32(seed):
    """Small portable random generator; the browser tool uses the same one, so a seed
    gives the same schedule in both tools."""
    state = [int(seed) & 0xFFFFFFFF]
    M = 0xFFFFFFFF

    def imul(a, b):
        return (a * b) & M

    def nxt():
        state[0] = (state[0] + 0x6D2B79F5) & M
        a = state[0]
        t = imul(a ^ (a >> 15), a | 1)
        t = ((t + imul(t ^ (t >> 7), t | 61)) & M) ^ t
        return ((t ^ (t >> 14)) & M) / 4294967296.0
    return nxt


def shuffle(lst, rnd):
    a = list(lst)
    for i in range(len(a) - 1, 0, -1):
        j = int(rnd() * (i + 1))
        a[i], a[j] = a[j], a[i]
    return a


# ---------------------------------------------------------------- schedule
def phase_orders(n):
    """Balanced phase orders: both orders for two phases, a Williams design for more."""
    if n <= 1:
        return [[0]] if n == 1 else []
    first, lo, hi, up = [0], 1, n - 1, True
    while len(first) < n:
        if up:
            first.append(lo); lo += 1
        else:
            first.append(hi); hi -= 1
        up = not up
    rows = [[(x + i) % n for x in first] for i in range(n)]
    if n % 2:
        rows += [list(reversed(r)) for r in rows]
    return rows


def wrong_positions(L, w, max_run, rnd):
    """Positions (1-based) of the wrong trials: first and last trial correct, at most
    max_run wrong trials in a row."""
    cand = list(range(2, L)) if L >= 3 else list(range(1, L + 1))
    if w > len(cand):
        raise ValueError(f"{w} wrong trials do not fit in {L} trials with the first and last correct.")
    for _ in range(20000):
        pos = sorted(shuffle(cand, rnd)[:w])
        run, best, prev = 0, 0, None
        for x in pos:
            run = run + 1 if prev is not None and x == prev + 1 else 1
            best, prev = max(best, run), x
        if best <= max_run:
            return pos
    raise ValueError(f"Could not place {w} wrong trials in {L} with at most {max_run} in a row.")


def build_schedule(p):
    """Wrong-trial positions, item order, and participant assignment."""
    s = p["study"]
    errs = [m for lvl, m in design_checks(p) if lvl == "error"]
    if errs:
        raise ValueError("Fix the design first:\n" + "\n".join(errs))
    rnd = mulberry32(s["seed"])
    positions = {}
    for ph in s["phases"]:
        w, _ = wrong_count(ph)
        positions[ph["label"]] = wrong_positions(int(ph["trials"]), w, int(s["max_wrong_run"]), rnd)
    order = {}  # item group ("" = shared by all conditions) -> phase -> item ids
    groups = sorted({it.get("condition", "") for it in p["items"]}) or [""]
    for g in groups:
        order[g] = {}
        for ph in s["phases"]:
            L = int(ph["trials"])
            rows = [it for it in p["items"] if it["phase"] == ph["label"] and it.get("condition", "") == g]
            pos = set(positions[ph["label"]])
            if rows:
                wrong = shuffle([it["item_id"] for it in rows if it["robot_decision"] != it["correct_decision"]], rnd)
                right = shuffle([it["item_id"] for it in rows if it["robot_decision"] == it["correct_decision"]], rnd)
                seq = [wrong.pop(0) if t in pos else right.pop(0) for t in range(1, L + 1)]
            else:
                seq = [f"{ph['label']}-{t:02d}" for t in range(1, L + 1)]
            order[g][ph["label"]] = seq
    labels = [c["label"] for c in s["conditions"]]
    orders = [[s["phases"][i]["label"] for i in o] for o in phase_orders(len(s["phases"]))]
    combos = [(c, o) for c in labels for o in orders]
    total = int(s["participants_per_condition"]) * len(labels)
    assignment = []
    while len(assignment) < total:
        for c, o in shuffle(combos, rnd):
            if len(assignment) < total:
                assignment.append({"participant_id": f"{s.get('id_prefix') or 'P'}{len(assignment) + 1:03d}",
                                   "condition": c, "phase_order": o})
    return {"positions": positions, "order": order, "assignment": assignment,
            "seed": s["seed"], "created": datetime.now().isoformat(timespec="seconds")}


def item_lookup(p):
    return {(it.get("condition", ""), it["item_id"]): it for it in p["items"]}


def trial_plan(p, pid):
    """The planned trials of one participant, in session order."""
    s, sch = p["study"], p["schedule"]
    a = next((x for x in sch["assignment"] if x["participant_id"] == pid), None)
    if a is None:
        raise ValueError(f"{pid} is not in the schedule.")
    cond = a["condition"]
    c = cond_by_label(p, cond)
    group = cond if cond in sch["order"] else ""
    look = item_lookup(p)
    plan = []
    for pos, plabel in enumerate(a["phase_order"], start=1):
        wrong = set(sch["positions"][plabel])
        for t, item in enumerate(sch["order"][group][plabel], start=1):
            it = look.get((group, item), {})
            expl = it.get("explanations", {}).get(cond, "") if c and c.get("explains") else ""
            plan.append({
                "participant_id": pid, "condition": cond, "phase_position": pos, "phase_label": plabel,
                "trial": t, "item_id": item, "planned_correct": 0 if t in wrong else 1,
                "robot_decision": it.get("robot_decision", ""), "correct_decision": it.get("correct_decision", ""),
                "trace": it.get("trace", ""),
                "explanation_id": f"{cond}:{item}" if c and c.get("explains") else "",
                "explanation_text": expl,
            })
    return plan


def ensure_participant(p, pid):
    a = next((x for x in p["schedule"]["assignment"] if x["participant_id"] == pid), None)
    if pid not in p["participants"]:
        p["participants"][pid] = {"condition": a["condition"], "phase_order": a["phase_order"],
                                  "comprehension_passed": "", "stake_check": "", "suspicion": "",
                                  "age": "", "gender": "", "robot_experience": "",
                                  "excluded": False, "exclusion_reason": "", "notes": ""}
    return p["participants"][pid]


STAKE_CASES = ["accept_right", "accept_wrong", "reject_right", "reject_wrong", "timeout"]


def stake_case(action, robot_correct, own_correct=True):
    if action == "accept":
        return "accept_right" if robot_correct else "accept_wrong"
    if action == "reject":
        return "reject_right" if own_correct else "reject_wrong"
    return "timeout"


def score_change(stake, action, robot_correct, own_correct=True):
    if not stake.get("scored", True):
        return 0.0
    if action == "accept":
        return float(stake["accept_right"] if robot_correct else stake["accept_wrong"])
    if action == "reject":
        return float(stake["reject_right"] if own_correct else stake["reject_wrong"])
    return float(stake.get("timeout", 0))


def record_trial(p, spec, action, rt_s=None, robot_decision=None, own_correct=True, valid=True, note="",
                 own_choice=None, choice_rt_s=None, read_aloud=None):
    """Record one trial (replaces an existing record of the same trial). Returns the
    stored row and the feedback line to show the participant. After a reject, own_choice is the option the
    participant chose (study.stake.reject_options); whether it was right then follows from the item's correct decision.
    read_aloud (version 3.22): whether the tablet was reading aloud when the participant answered (True or False; None
    when it is not known, for example a response recorded by hand)."""
    if action not in ACTIONS:
        raise ValueError("action must be accept, reject or timeout")
    own_choice = "" if action != "reject" or own_choice is None else str(own_choice).strip()
    if own_choice and spec.get("correct_decision"):
        own_correct = own_choice == spec["correct_decision"]
    pid = spec["participant_id"]
    dec = spec["robot_decision"] if robot_decision in (None, "") else robot_decision
    if spec["correct_decision"]:
        correct = int(dec == spec["correct_decision"])
    else:
        correct = spec["planned_correct"]
    change = score_change(p["study"]["stake"], action, correct, own_correct) if valid else 0.0
    p["trials"] = [t for t in p["trials"] if not (t["participant_id"] == pid and
                   t["phase_position"] == spec["phase_position"] and t["trial"] == spec["trial"])]
    prev = sum(t["score_change"] for t in p["trials"] if t["participant_id"] == pid)
    row = {"participant_id": pid, "condition": spec["condition"], "phase_position": spec["phase_position"],
           "phase_label": spec["phase_label"], "trial": spec["trial"], "item_id": spec["item_id"],
           "robot_decision": dec, "robot_correct": correct, "planned_correct": spec["planned_correct"],
           "explanation_id": spec["explanation_id"], "action": action,
           "own_correct": int(bool(own_correct)) if action == "reject" else "",
           "own_choice": own_choice,
           "rt_s": None if rt_s is None else round(float(rt_s), 3),
           "choice_rt_s": None if (choice_rt_s is None or not own_choice) else round(float(choice_rt_s), 3),
           "read_aloud": "" if read_aloud is None else int(bool(read_aloud)),
           "score_change": change, "valid": int(bool(valid)), "note": note,
           "recorded": datetime.now().isoformat(timespec="seconds")}
    p["trials"].append(row)
    p["trials"].sort(key=lambda t: (t["participant_id"], t["phase_position"], t["trial"]))
    total = prev + change
    st = p["study"]["stake"]
    # with options after a reject (version 3.21), the feedback also says whether the participant's own choice was right
    own_txt = f"Your choice ({own_choice}) was {'right' if own_correct else 'wrong'}. " if own_choice else ""
    if not valid:
        fb = "Trial marked invalid (not scored)."
    elif st.get("scored", True):
        fb = ("The robot was right. " if correct else "The robot was wrong. ") + own_txt + \
             f"{'+' if change >= 0 else ''}{change:g} points. Total: {total:g}."
    else:
        fb = ("The robot was right. " if correct else "The robot was wrong. ") + own_txt + \
             st.get("text", {}).get(stake_case(action, correct, own_correct), "")
    return row, fb.strip()


def session_steps(p, pid):
    """Steps of one session with completion status, in order."""
    part = p["participants"].get(pid) or ensure_participant(p, pid)
    cond = cond_by_label(p, part["condition"])
    explains = bool(cond and cond.get("explains"))
    plan = trial_plan(p, pid)
    done = {(t["phase_position"], t["trial"]) for t in p["trials"] if t["participant_id"] == pid}
    rated = {(r["occasion"]) for r in p["ratings"] if r["participant_id"] == pid}
    eop = {e["occasion"] for e in p["end_of_phase"] if e["participant_id"] == pid}
    steps = [{"key": "before", "title": "Before the session",
              "done": part.get("comprehension_passed") != ""},
             {"key": "rating:0", "title": "Baseline rating (form A)", "done": 0 in rated}]
    for pos, plabel in enumerate(part["phase_order"], start=1):
        n = sum(1 for x in plan if x["phase_position"] == pos)
        k = sum(1 for x in plan if x["phase_position"] == pos and (pos, x["trial"]) in done)
        steps.append({"key": f"trials:{pos}", "title": f"Phase {pos} ({plabel}): trials {k}/{n}", "done": k == n})
        steps.append({"key": f"eop:{pos}", "title": f"End of phase {pos}: rating (form {mdmt_form_for(pos)}), estimate"
                      + (", probe, satisfaction" if explains else ", probe" if explaining_conditions(p) else ""),
                      "done": pos in rated and pos in eop})
    steps.append({"key": "after", "title": "End of session", "done": part.get("stake_check") != ""})
    return steps


def mdmt_form_for(occasion):
    return "A" if occasion % 2 == 0 else "B"


def set_ratings(p, pid, occasion, values):
    """values: dict item -> int 0..7 or None (does not fit)."""
    form = mdmt_form_for(occasion)
    p["ratings"] = [r for r in p["ratings"] if not (r["participant_id"] == pid and r["occasion"] == occasion)]
    for item, v in values.items():
        p["ratings"].append({"participant_id": pid, "occasion": occasion, "form": form, "item": item,
                             "value": None if v in (None, "", "DNF") else int(v)})


def set_end_of_phase(p, pid, occasion, estimate, ess, probe_answers):
    p["end_of_phase"] = [e for e in p["end_of_phase"] if not (e["participant_id"] == pid and e["occasion"] == occasion)]
    p["end_of_phase"].append({"participant_id": pid, "occasion": occasion,
                              "estimate": None if estimate in (None, "") else int(estimate),
                              "ess": [None if v in (None, "") else int(v) for v in ess]})
    p["probe_responses"] = [r for r in p["probe_responses"] if not (r["participant_id"] == pid and r["occasion"] == occasion)]
    for pidq, ans in probe_answers.items():
        if ans not in (None, ""):
            p["probe_responses"].append({"participant_id": pid, "occasion": occasion, "probe_id": pidq, "answer": ans})


def probes_for(p, phase_label, explains=True):
    """Probe items given at the end of a phase. Without explanations, prediction items only.
    A study in which no condition explains has no probe (the paper: such a study skips it)."""
    if not explaining_conditions(p):
        return []
    return [q for q in p["probes"] if q.get("phase") == phase_label
            and (explains or q.get("type", "prediction") == "prediction")]


# ---------------------------------------------------------------- statistics helpers
def t_ci(x, level=0.95):
    x = np.asarray([v for v in x if v is not None and not (isinstance(v, float) and math.isnan(v))], float)
    n = x.size
    if n == 0:
        return {"n": 0, "mean": None, "sd": None, "lo": None, "hi": None}
    m = float(x.mean())
    if n < 2:
        return {"n": 1, "mean": m, "sd": None, "lo": None, "hi": None}
    sd = float(x.std(ddof=1))
    h = float(stats.t.ppf(0.5 + level / 2, n - 1)) * sd / math.sqrt(n)
    return {"n": n, "mean": m, "sd": sd, "lo": m - h, "hi": m + h}


def one_sample_t(x):
    x = np.asarray([v for v in x if v is not None], float)
    if x.size < 2 or x.std(ddof=1) == 0:
        return None
    t = x.mean() / (x.std(ddof=1) / math.sqrt(x.size))
    return {"t": float(t), "df": int(x.size - 1), "p": float(2 * stats.t.sf(abs(t), x.size - 1))}


def welch(a, b, level=0.95):
    """Difference mean(b) - mean(a) with Welch interval."""
    a = np.asarray([v for v in a if v is not None], float)
    b = np.asarray([v for v in b if v is not None], float)
    if a.size < 2 or b.size < 2:
        return None
    va, vb = a.var(ddof=1) / a.size, b.var(ddof=1) / b.size
    se = math.sqrt(va + vb)
    if se == 0:
        return None
    df = (va + vb) ** 2 / (va ** 2 / (a.size - 1) + vb ** 2 / (b.size - 1))
    d = float(b.mean() - a.mean())
    h = float(stats.t.ppf(0.5 + level / 2, df)) * se
    return {"diff": d, "lo": d - h, "hi": d + h, "t": d / se, "df": df, "p": float(2 * stats.t.sf(abs(d / se), df))}


def cohen_kappa(a, b):
    pairs = [(x, y) for x, y in zip(a, b) if x and y]
    n = len(pairs)
    if n == 0:
        return None, None, 0
    po = sum(x == y for x, y in pairs) / n
    cats = sorted({c for pr in pairs for c in pr})
    pe = sum((sum(x == c for x, _ in pairs) / n) * (sum(y == c for _, y in pairs) / n) for c in cats)
    kappa = None if abs(1 - pe) < 1e-12 else (po - pe) / (1 - pe)
    return kappa, po, n


# ---------------------------------------------------------------- mixed logistic model
LOG_SD_BOUNDS = (-5.0, 3.0)


class _Problem:
    """Random-intercept logistic regression, adaptive Gauss-Hermite quadrature.
    Same algorithm as glmm.py of manual version 2.0 and as the browser tool."""

    def __init__(self, y, m, X, groups, n_nodes):
        groups = np.asarray(groups)
        order = np.argsort(groups, kind="stable")
        self.y = np.asarray(y, float)[order]
        self.m = np.asarray(m, float)[order]
        self.X = np.asarray(X, float)[order]
        g = groups[order]
        self.starts = np.flatnonzero(np.r_[True, g[1:] != g[:-1]])
        self.gidx = np.cumsum(np.r_[True, g[1:] != g[:-1]]) - 1
        self.n_groups = self.starts.size
        self.ysum = np.add.reduceat(self.y, self.starts)
        x, w = np.polynomial.hermite.hermgauss(n_nodes)
        self.nodes, self.logw = x, np.log(w) + x ** 2
        self.u = np.zeros(self.n_groups)

    def negloglik(self, theta):
        k = self.X.shape[1]
        eta = self.X @ theta[:k]
        sd = np.exp(theta[k])
        u = self.u.copy()
        for _ in range(50):
            pr = expit(eta + u[self.gidx])
            grad = self.ysum - np.add.reduceat(self.m * pr, self.starts) - u / sd ** 2
            hess = -np.add.reduceat(self.m * pr * (1 - pr), self.starts) - 1 / sd ** 2
            step = np.clip(grad / hess, -3.0, 3.0)
            u = u - step
            if np.max(np.abs(step)) < 1e-9:
                break
        self.u = u
        pr = expit(eta + u[self.gidx])
        scale = 1 / np.sqrt(np.add.reduceat(self.m * pr * (1 - pr), self.starts) + 1 / sd ** 2)
        un = u[:, None] + np.sqrt(2.0) * scale[:, None] * self.nodes[None, :]
        lin = eta[:, None] + un[self.gidx, :]
        ll_rows = self.y[:, None] * lin - self.m[:, None] * np.logaddexp(0.0, lin)
        h = np.add.reduceat(ll_rows, self.starts, axis=0) - un ** 2 / (2 * sd ** 2)
        ll = (np.log(np.sqrt(2.0) * scale) - np.log(sd) - 0.5 * np.log(2 * np.pi)
              + logsumexp(h + self.logw[None, :], axis=1))
        return -ll.sum()


def _hessian(f, x, eps=1e-4):
    n = x.size
    H = np.zeros((n, n))
    for i in range(n):
        for j in range(i, n):
            ei = np.zeros(n); ej = np.zeros(n)
            ei[i] = eps; ej[j] = eps
            H[i, j] = H[j, i] = (f(x + ei + ej) - f(x + ei - ej) - f(x - ei + ej) + f(x - ei - ej)) / (4 * eps ** 2)
    return H


def fit_glmm(y, m, X, groups, n_nodes=15, covariance=True):
    X = np.asarray(X, float)
    if X.ndim == 1:
        X = X[:, None]
    k = X.shape[1]
    prob = _Problem(y, m, X, groups, n_nodes)
    p0 = np.clip((prob.y.sum() + 0.5) / (prob.m.sum() + 1.0), 1e-3, 1 - 1e-3)
    start = np.zeros(k + 1)
    start[:k] = np.linalg.lstsq(prob.X, np.full(prob.y.size, np.log(p0 / (1 - p0))), rcond=None)[0]
    start[k] = np.log(0.5)
    res = optimize.minimize(prob.negloglik, start, method="L-BFGS-B",
                            bounds=[(-25, 25)] * k + [LOG_SD_BOUNDS])
    out = {"beta": res.x[:k].tolist(), "sd": float(np.exp(res.x[k])), "loglik": float(-res.fun),
           "converged": bool(res.success), "se": None}
    if covariance:
        try:
            cov = np.linalg.inv(_hessian(prob.negloglik, res.x))
            se = np.sqrt(np.diag(cov)[:k])
            if np.all(np.isfinite(se)):
                out["se"] = se.tolist()
        except np.linalg.LinAlgError:
            pass
    return out


def lrt(y, m, X, groups, drop, n_nodes=15, covariance=True):
    """Likelihood-ratio test for dropping column `drop` from X. Returns (chi2, p, full fit)."""
    X = np.asarray(X, float)
    keep = [i for i in range(X.shape[1]) if i != drop]
    full = fit_glmm(y, m, X, groups, n_nodes, covariance)
    red = fit_glmm(y, m, X[:, keep], groups, n_nodes, False)
    chi2 = max(0.0, 2 * (full["loglik"] - red["loglik"]))
    return chi2, float(stats.chi2.sf(chi2, 1)), full


# ---------------------------------------------------------------- power
def comparison_rate(rate, diff):
    """The comparison condition's rate for a difference `diff`: toward 50% (rate + diff below 50%, rate - diff
    otherwise). This is the harder direction to detect (rates near 50% vary most), so a difference detected this way
    is also detected in the other direction; the test is two-sided."""
    return rate + diff if rate < 0.5 else rate - diff


def phase_ks_for_k(phases, k):
    """The wrong trials per phase that a total k gives in the study's phases (equal phase length, see
    trials_per_phase_for_k). Without phases, or if no equal length fits: [k] (one phase)."""
    if not phases:
        return [int(k)]
    L = trials_per_phase_for_k(phases, k)
    if not L:
        return [int(k)]
    return [int(round(L * (1 - float(ph["reliability"])))) for ph in phases]


def simulated_design(n, phase_ks):
    """The design matrix of the main test for simulated data: n participants per condition, each meeting every phase
    with phase_ks[j] wrong trials; phase orders rotate within each condition (counterbalanced). Columns: intercept,
    condition, phase (one column per phase after the first), centered phase position (if more than one phase), as in
    primary_test. Phases with no wrong trials are left out. Returns X, m, groups, cond (per row)."""
    phases = [j for j, kk in enumerate(phase_ks) if kk > 0]
    P = len(phases)
    rows = []
    for i in range(2 * n):
        c = 1.0 if i >= n else 0.0
        rot = (i % n) % P
        for q in range(P):
            ph = phases[(q + rot) % P]
            rows.append((i, c, phases.index(ph), q, phase_ks[ph]))
    mean_q = float(np.mean([r[3] for r in rows]))
    X = []
    for i, c, ph, q, kk in rows:
        x = [1.0, c] + [1.0 if ph == j else 0.0 for j in range(1, P)]
        if P > 1:
            x.append(q - mean_q)
        X.append(x)
    return (np.array(X), np.array([float(r[4]) for r in rows]), np.array([r[0] for r in rows]),
            np.array([r[1] for r in rows]))


def simulate_power_detail(rate, diff, sd, n, phase_ks, alpha, sims, seed, cancel=None):
    """Power of the main test by simulation. Each simulated study has n participants per condition; participant i has
    a random intercept u_i ~ N(0, sd) on the log-odds scale and meets phase_ks[j] wrong trials in phase j, accepting each
    with probability expit(logit(rate) + b1 * condition + u_i), where the comparison condition's rate is
    comparison_rate(rate, diff); no phase or position effect is assumed. Each study is analyzed with the main test's
    model (accept ~ condition + phase + phase position + (1 | participant)) and the likelihood-ratio test of the
    condition term. A study whose fit fails (optimizer not converged, non-finite or negative likelihood ratio) counts
    as not detecting the difference and is counted in 'failed'. Returns {"power", "failed", "sims"} or None."""
    other = comparison_rate(rate, diff)
    if not (0 < other < 1 and 0 < rate < 1):
        return None
    rng = np.random.default_rng(seed)
    b0, b1 = math.log(rate / (1 - rate)), math.log(other / (1 - other)) - math.log(rate / (1 - rate))
    X, m, groups, cond = simulated_design(n, phase_ks)
    Xr = np.delete(X, 1, axis=1)
    hits = failed = 0
    for _ in range(sims):
        if cancel and cancel():
            return None
        u = rng.normal(0.0, sd, 2 * n)
        y = rng.binomial(m.astype(int), expit(b0 + b1 * cond + u[groups])).astype(float)
        full = fit_glmm(y, m, X, groups, 11, covariance=False)
        red = fit_glmm(y, m, Xr, groups, 11, covariance=False)
        chi2 = 2 * (full["loglik"] - red["loglik"])
        if not (full["converged"] and red["converged"] and np.isfinite(chi2) and chi2 > -1e-4):
            failed += 1
            continue
        hits += int(stats.chi2.sf(max(0.0, chi2), 1) < alpha)
    return {"power": hits / sims, "failed": failed, "sims": sims}


def simulate_power(rate, diff, sd, k, n, alpha, sims, seed, cancel=None, phase_ks=None):
    """Share of simulated studies that detect the difference (see simulate_power_detail); one phase with k wrong
    trials unless phase_ks is given."""
    d = simulate_power_detail(rate, diff, sd, n, phase_ks or [int(k)], alpha, sims, seed, cancel)
    return None if d is None else d["power"]


def power_interval(power, sims):
    """95% Wilson interval for a simulated power (Monte Carlo uncertainty)."""
    if power is None or not sims:
        return None, None
    z = 1.959964
    c = (power + z * z / (2 * sims)) / (1 + z * z / sims)
    h = z * math.sqrt(power * (1 - power) / sims + z * z / (4 * sims * sims)) / (1 + z * z / sims)
    return max(0.0, c - h), min(1.0, c + h)


MAX_FAILED_SHARE = 0.05  # above this share of failed fits in any simulated cell, the tool gives no recommendation


def simple_search(sds, ns, diffs, mode, target, sim, progress=None, cancel=None):
    """The simulations step 3 needs, without trying every combination. sim(sd, n, diff, i) returns
    simulate_power_detail's result (i: a running index for the seed). afford: for each SD and number of participants,
    differences are tried from the smallest up and the search stops at the first that reaches the target power.
    need: for each SD, the number of participants is found by bisection over ns (power rises with participants):
    first the largest; if it falls short, none suffices. Returns the simulated cells, in the format of power_grid,
    so that power_summary reads them as before."""
    out, i = [], 0
    total = len(sds) * len(ns) * len(diffs) if mode == "afford" else len(sds) * (1 + math.ceil(math.log2(max(2, len(ns)))))

    def run(sd, n, d):
        nonlocal i
        r = sim(sd, n, d, i)
        i += 1
        if r is None:
            return None
        out.append({"sd": sd, "diff": d, "n": n, "power": r["power"], "failed": r["failed"], "sims": r["sims"]})
        if progress:
            progress(i, max(i, total))
        return r["power"]
    for sd in sds:
        if mode == "afford":
            for n in ns:
                for d in diffs:
                    if cancel and cancel():
                        return None
                    pw = run(sd, n, d)
                    if pw is not None and pw >= target:
                        break
        else:
            d = diffs[0]
            if cancel and cancel():
                return None
            pw = run(sd, ns[-1], d)
            if pw is None or pw < target:
                continue
            lo, hi = 0, len(ns) - 1  # ns[hi] reaches the target
            while lo < hi:
                if cancel and cancel():
                    return None
                mid = (lo + hi) // 2
                pw = run(sd, ns[mid], d)
                if pw is not None and pw >= target:
                    hi = mid
                else:
                    lo = mid + 1
    return out


def power_grid(rate, sds, ks, ns, diffs, alpha, sims, seed=1, progress=None, cancel=None, phases=None):
    """Power for every combination. phases: the study's phases (reliabilities), so that each total k is split into the
    wrong trials per phase that the design gives; without them one phase. progress(done, total) after each cell."""
    cells = [(sd, d, k, n) for sd in sds for d in diffs for k in ks for n in ns]
    out = []
    for i, (sd, d, k, n) in enumerate(cells):
        pks = phase_ks_for_k(phases, k)
        r = simulate_power_detail(rate, d, sd, n, pks, alpha, sims, seed * 100003 + i, cancel)
        if cancel and cancel():
            return None
        out.append({"sd": sd, "diff": d, "k": k, "n": n, "phase_ks": pks, "power": None if r is None else r["power"],
                    "failed": None if r is None else r["failed"], "sims": sims})
        if progress:
            progress(i + 1, len(cells))
    return out


def failed_share(results):
    """The largest share of failed fits in any simulated cell (0 if none or not recorded)."""
    sh = [r["failed"] / r["sims"] for r in results if r.get("failed") is not None and r.get("sims")]
    return max(sh) if sh else 0.0


def detectable(results, target):
    """Smallest difference with power >= target, per (sd, k, n), with its simulated power and the 95% Monte Carlo
    interval of that power."""
    best = {}
    for r in results:
        key = (r["sd"], r["k"], r["n"])
        best.setdefault(key, None)
        if r["power"] is not None and r["power"] >= target:
            if best[key] is None or r["diff"] < best[key]["diff"]:
                best[key] = r
    out = []
    for k, r in sorted(best.items()):
        d = {"sd": k[0], "k": k[1], "n": k[2], "smallest_diff": None if r is None else r["diff"]}
        if r is not None:
            lo, hi = power_interval(r["power"], r.get("sims"))
            d.update({"power": r["power"], "power_lo": lo, "power_hi": hi})
        out.append(d)
    return out


def pilot_rows_from_counts(text):
    """Pilot counts, one line per participant: 'wrong decisions seen, wrong decisions accepted', optionally after a
    participant ID ('P1, 15, 6'); separators comma, semicolon, tab or space. A first line with words and no counts
    (a spreadsheet header) is skipped. Returns trial rows for pilot_estimate (it uses only the two counts)."""
    rows, seen_ids, first = [], set(), True
    isint = lambda x: re.fullmatch(r"[+-]?\d+", x) is not None
    for n, line in enumerate(str(text or "").splitlines(), start=1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = [x for x in re.split(r"[,;\t ]+", line) if x]
        if len(parts) == 2 and all(isint(x) for x in parts):
            pid, c = f"pilot{n}", parts
        elif len(parts) == 3 and isint(parts[1]) and isint(parts[2]):
            pid, c = parts[0], parts[1:]
        elif first and re.search(r"[A-Za-z]", line):
            first = False
            continue
        else:
            raise ValueError(f"Line {n}: write the wrong decisions seen and accepted, for example 15, 6, "
                             "optionally after a participant ID (P1, 15, 6).")
        first = False
        seen, acc = int(c[0]), int(c[1])
        if seen < 1 or not 0 <= acc <= seen:
            raise ValueError(f"Line {n}: accepted must be between 0 and seen, and seen at least 1.")
        if pid in seen_ids:
            raise ValueError(f"Line {n}: participant {pid} appears twice.")
        seen_ids.add(pid)
        rows += [{"participant_id": pid, "robot_correct": 0, "action": "accept" if i < acc else "reject", "valid": 1} for i in range(seen)]
    return rows


LARGE_SD = 2.0  # between-participant SD above which participants differ unusually much (pilots typically give 0.5 to 1.5)


def _golden_min(f, lo, hi, iters=80):
    """Minimum of a unimodal function on [lo, hi] by golden-section search (same steps as the browser)."""
    gr = (math.sqrt(5) - 1) / 2
    a, b = lo, hi
    c, d = b - gr * (b - a), a + gr * (b - a)
    fc, fd = f(c), f(d)
    for _ in range(iters):
        if fc < fd:
            b, d, fd = d, c, fc
            c = b - gr * (b - a)
            fc = f(c)
        else:
            a, c, fc = c, d, fd
            d = a + gr * (b - a)
            fd = f(d)
    return min(fc, fd)


PILOT_SD_CAP = 20.0  # the largest SD the model allows (log SD bound 3)


def profile_sd_limits(y, m, crits):
    """Profile-likelihood limits for the between-participant SD of the intercept-only random-intercept model: for
    each crit, the SDs at which twice the drop in log-likelihood from its maximum equals crit (3.841: two-sided 95%
    interval; 0.708: one-sided 80% upper limit). Returns [(lower, upper)] per crit; upper is None above PILOT_SD_CAP."""
    n = len(y)
    prob = _Problem(y, m, np.ones((n, 1)), list(range(n)), 15)
    cache = {}

    def prof(sd):
        if sd not in cache:
            cache[sd] = -_golden_min(lambda b0: prob.negloglik(np.array([b0, math.log(sd)])), -15.0, 15.0, 50)
        return cache[sd]
    grid = [math.exp(v) for v in np.linspace(math.log(0.02), math.log(PILOT_SD_CAP), 40)]
    vals = [prof(sd) for sd in grid]
    i_max = int(np.argmax(vals))
    lo_s, hi_s = grid[max(0, i_max - 1)], grid[min(len(grid) - 1, i_max + 1)]
    lmax = max(vals[i_max], -_golden_min(lambda ls: -prof(math.exp(ls)), math.log(lo_s), math.log(hi_s), 30))
    dev = lambda sd: 2 * (lmax - prof(sd))

    def cross(a, b, crit):  # a inside (dev <= crit), b outside; bisection on log SD
        la, lb = math.log(a), math.log(b)
        for _ in range(25):
            mid = (la + lb) / 2
            if dev(math.exp(mid)) <= crit:
                la = mid
            else:
                lb = mid
        return math.exp((la + lb) / 2)
    out = []
    for crit in crits:
        upper = None
        for j in range(i_max + 1, len(grid)):
            if dev(grid[j]) > crit:
                upper = cross(grid[j - 1], grid[j], crit)
                break
        lower = 0.0
        for j in range(i_max - 1, -1, -1):
            if dev(grid[j]) > crit:
                lower = cross(grid[j + 1], grid[j], crit)
                break
        out.append((lower, upper))
    return out


def pilot_estimate(rows):
    """rows: dicts with participant_id, robot_correct (0/1), action. Uses scored wrong trials.
    Returns the typical rate (over-reliance of a typical participant) with a 95% interval, the between-participant SD
    (log-odds scale) with its 95% profile-likelihood interval and its one-sided 80% upper limit (the cautious value
    used in the simulation), the range in which about two in three participants lie, and the ICC (latent scale)."""
    by = {}
    for r in rows:
        if str(r.get("robot_correct")) in ("0", "0.0") and r.get("action") in ("accept", "reject") \
                and str(r.get("valid", 1)) not in ("0", "0.0"):
            y, mm = by.get(r["participant_id"], (0, 0))
            by[r["participant_id"]] = (y + (r["action"] == "accept"), mm + 1)
    if len(by) < 2:
        raise ValueError("The pilot needs wrong trials from at least two participants.")
    ids = sorted(by)
    y = [by[i][0] for i in ids]
    m = [by[i][1] for i in ids]
    fit = fit_glmm(y, m, np.ones((len(ids), 1)), list(range(len(ids))), covariance=True)
    b0, sd = fit["beta"][0], fit["sd"]
    rate = float(expit(b0))
    lo, hi = float(expit(b0 - sd)), float(expit(b0 + sd))
    se = fit["se"][0] if fit["se"] else None
    (sd_lo, sd_hi), (_, sd_up80) = profile_sd_limits(y, m, (3.841459, 0.708326))
    return {"rate": rate, "sd": sd, "participants": len(ids), "wrong_trials": int(sum(m)),
            "accepted": int(sum(y)), "none_accepted": sum(1 for a in y if a == 0), "all_accepted": sum(1 for a, b in zip(y, m) if a == b),
            "range_lo": lo, "range_hi": hi, "warn_small_sd": sd < 0.2, "warn_large_sd": sd > LARGE_SD,
            "rate_lo": float(expit(b0 - 1.959964 * se)) if se else None,
            "rate_hi": float(expit(b0 + 1.959964 * se)) if se else None,
            "sd_lo": sd_lo, "sd_hi": sd_hi, "sd_cautious": sd_up80,
            "icc": sd * sd / (sd * sd + math.pi ** 2 / 3)}


MIN_CAUTIOUS_SD = 0.5  # tool default: the cautious SD is never below this, since a small pilot can suggest that
                       # participants hardly differ when they do


def pilot_sds(est):
    """The two SDs the simulation uses after a pilot, rounded to 0.1: the pilot's estimate ('pilot') and the cautious
    value ('cautious'): the one-sided 80% upper confidence limit of the pilot's SD (after Browne 1995), at least
    MIN_CAUTIOUS_SD, rounded up. If the upper limit is beyond the model's range, the cautious value is PILOT_SD_CAP."""
    own = max(0.1, math.floor(est["sd"] * 10 + 0.5) / 10)  # halves up, as in the browser
    if "sd_cautious" not in est:  # a pilot estimated before version 3.13: the earlier rule, the estimate plus 0.5
        return {"pilot": own, "cautious": math.floor((max(own, MIN_CAUTIOUS_SD) + 0.5) * 10 + 0.5) / 10}
    up = est.get("sd_cautious")
    cau = PILOT_SD_CAP if up is None else math.ceil(up * 10 - 1e-9) / 10
    cau = math.floor(max(cau, own, MIN_CAUTIOUS_SD) * 10 + 0.5) / 10
    return {"pilot": own, "cautious": cau}


def wrong_per_phase(phases, L):
    """Wrong trials in each phase for phase length L, as text: "3 + 12" (the paper's k is per phase)."""
    return " + ".join(str(round(L * (1 - float(ph["reliability"])))) for ph in phases)


NEED_NS = list(range(4, 42, 2)) + list(range(44, 124, 4))  # even, so that both phase orders are equally common


def plan_for_session(p, max_minutes, candidates=range(5, 61, 5)):
    """The largest k (wrong trials per participant, all phases) whose equal phase length keeps the session within
    max_minutes: {"k", "L", "k_real", "minutes"}, or None if even the shortest design is too long."""
    phs = p["study"]["phases"]
    best = None
    for k in candidates:
        L = trials_per_phase_for_k(phs, k) if phs else None
        if not L:
            continue
        st = json.loads(json.dumps(p["study"]))
        for ph in st["phases"]:
            ph["trials"] = L
        m = session_minutes(st)
        if m <= float(max_minutes) + 1e-9 and (best is None or L > best["L"]):
            best = {"k": k, "L": L, "k_real": sum(round(L * (1 - float(ph["reliability"]))) for ph in phs), "minutes": round(m)}
    return best


def simple_grid(simple, rate, k):
    """The combinations the simple step 2 simulates. simple: {"mode": "afford" | "need", "n_min", "n_max", "diff_pp"}.
    afford: the two numbers of participants and differences of 5 to 50 points (toward 50%);
    need: the one difference and numbers of participants from 4 to 120."""
    if simple["mode"] == "afford":
        ns = sorted({int(simple["n_min"]), int(simple["n_max"])})
        diffs = [d / 100 for d in range(5, 55, 5) if 0.02 < comparison_rate(rate, d / 100) < 0.98]
    else:
        ns = list(NEED_NS)
        diffs = [float(simple["diff_pp"]) / 100]
    return {"ks": [int(k)], "ns": ns, "diffs": diffs}


def power_summary(p, results, simple):
    """What the simple step 2 reports, per SD (largest first). afford: for each number of participants, the smallest
    difference detected with the target power (None if none of 5 to 50 points); need: the smallest number of
    participants per condition that detects the difference (None if more than 120)."""
    target = float(p["study"]["target_power"])
    sds = sorted({r["sd"] for r in results}, reverse=True)
    out = []
    for sd in sds:
        rs = [r for r in results if r["sd"] == sd]
        fs = failed_share(rs)
        if simple["mode"] == "afford":
            det = detectable(rs, target)
            out.append({"sd": sd, "failed_share": fs, "rows": [{k: d[k] for k in ("n", "smallest_diff", "power", "power_lo", "power_hi") if k in d}
                                                               for d in sorted(det, key=lambda d: d["n"])]})
        else:
            ok = sorted((r for r in rs if r["power"] is not None and r["power"] >= target), key=lambda r: r["n"])
            row = {"sd": sd, "failed_share": fs, "n_needed": ok[0]["n"] if ok else None}
            if ok:
                lo, hi = power_interval(ok[0]["power"], ok[0].get("sims"))
                row.update({"power": ok[0]["power"], "power_lo": lo, "power_hi": hi})
            out.append(row)
    return out


def comparison_example(rate, diff):
    """'45% against 70%': the reference rate and the comparison rate toward 50% (comparison_rate)."""
    pct = lambda x: f"{math.floor(100 * x + 0.5)}%"  # halves up, as in the browser
    return f"{pct(rate)} against {pct(comparison_rate(rate, diff))}"


def no_detect_note(mode, sd, pilot_sd=None):
    """Why the simple step 2 found nothing (afford: no difference up to 50 points; need: more than 120 participants)
    and what to do. sd: the cautious SD simulated; pilot_sd: the pilot's own estimate, if any."""
    big = pilot_sd if pilot_sd is not None else sd
    t = ""
    if big > LARGE_SD:
        t = (f"Your pilot participants differ a lot (between-participant SD {big:.1f}; pilots typically give 0.5 to 1.5): "
             "some accept almost none of the robot's wrong decisions, others almost all. Such differences between people "
             "hide the effect of the explanation. Check the pilot numbers: a few extreme people in a small pilot can "
             "inflate this, and a larger pilot gives a better estimate. ")
    if mode == "afford":
        t += ("To detect smaller differences: recruit more participants per condition, or allow longer sessions (more wrong "
              "decisions per participant). You can also use the largest number you can recruit anyway: the plan then states "
              "honestly what it can and cannot detect.")
    else:
        t += ("Choose a larger difference, allow longer sessions, or switch to What can my study detect? to see what the "
              "number you can recruit detects.")
    return t


def design_change(p, n, L):
    """After 'Use this plan': what changed in tab 1, in one short sentence, or None if tab 1 already had this design."""
    s = p["study"]
    old_n = int(s.get("participants_per_condition") or 0)
    old_L = sorted({int(ph["trials"]) for ph in s["phases"]})
    n_changed, L_changed = old_n != int(n), old_L != [int(L)]
    if not n_changed and not L_changed:
        return None
    parts = []
    if n_changed:
        parts.append(f"{n} participants per condition (was {old_n})")
    if L_changed:
        parts.append(f"phases of {L} trials (was {', '.join(map(str, old_L))})")
    return "Tab 1 updated: " + " and ".join(parts) + "." + (" Check the item counts in tab 3." if L_changed else "")


# ---------------------------------------------------------------- tab 2 wording (shared by both versions)
def _pct(x):
    return f"{math.floor(100 * x + 0.5)}%"


def _f2(x):
    return f"{math.floor(x * 100 + 0.5) / 100:.2f}"


def _f1(x):
    return f"{math.floor(x * 10 + 0.5) / 10:.1f}"


def _g(x):
    """A number as the browser writes it: 0.9, 1, 12.5 (rounded to 6 decimals)."""
    v = round(float(x), 6)
    return str(int(v)) if v == int(v) else repr(v)


def _spread_ends(rate, sd):
    b0 = math.log(rate / (1 - rate))
    return _pct(expit(b0 - sd)), _pct(expit(b0 + sd))


def spread_text(rate, sd):
    """'between 23% and 70%': where about two in three participants lie (typical rate, one SD either way)."""
    b0 = math.log(rate / (1 - rate))
    return f"between {_pct(expit(b0 - sd))} and {_pct(expit(b0 + sd))}"


def differ_words(sd):
    for lim, w in ((0.3, "very little"), (0.75, "a little"), (1.25, "moderately"), (2.0, "a lot")):
        if sd < lim:
            return w
    return "very much"


ASSUMED_LEVELS = {"little": (0.5, 1.0), "moderate": (1.0, 1.5), "alot": (1.5, 2.0)}  # assumed SD, cautious SD


def pilot_problem(e):
    """Why a pilot cannot be used for the sample size, in plain words, or None. Pilots estimated before version 3.18 lack
    the counts that some checks need; those checks are then skipped."""
    n, M = int(e["participants"]), int(e["wrong_trials"])
    if n < 3:
        return (f"A pilot of {n} participants cannot show how much people differ. Run at least 3; about 12 is a common "
                "guideline.")
    if M / n < 3:
        return (f"Each pilot participant met only about {_g(round(M / n, 1))} wrong decision{'' if M == n else 's'}, too few to "
                "measure how often a person accepts them. Run the pilot with the planned number of wrong decisions per person.")
    if "accepted" in e:
        A = int(e["accepted"])
        share = _pct(A / M)
        if A <= max(2, 0.03 * M) or (e["none_accepted"] >= 2 * n / 3 and A / M < 0.1):
            what = (f"Almost none of the robot's wrong decisions were accepted ({A} of {M}, {share})" if A <= max(2, 0.03 * M) else
                    f"{e['none_accepted']} of the {n} pilot participants accepted none of the robot's wrong decisions ({A} of {M} "
                    "were accepted in all)")
            return (what + ". The pilot cannot estimate how "
                    "often a typical participant accepts them, and the main study would have little over-reliance for the "
                    "explanations to change. The robot's errors may be too easy to spot: make them less obvious, check the "
                    "points, or run more pilot participants.")
        if M - A <= max(2, 0.03 * M) or (e["all_accepted"] >= 2 * n / 3 and A / M > 0.9):
            what = (f"Almost all of the robot's wrong decisions were accepted ({A} of {M}, {share})" if M - A <= max(2, 0.03 * M) else
                    f"{e['all_accepted']} of the {n} pilot participants accepted all of the robot's wrong decisions ({A} of {M} "
                    "were accepted in all)")
            return (what + ". The pilot cannot estimate how "
                    "often a typical participant accepts them, and there is little room for the explanations to change it. "
                    "Check that the robot's errors can be noticed (the paper requires that they are detectable), that "
                    "participants know they may reject, and that rejecting can pay off.")
    if float(e["sd"]) >= 8:
        return ("The pilot participants fall into two groups: some accept (almost) all of the robot's wrong decisions, others "
                "(almost) none. The model cannot describe such a split. Check whether some participants misunderstood the task "
                "(for example what accepting means), then run more pilot participants.")
    if e.get("rate_lo") is None or e.get("rate_hi") is None:
        return ("The pilot cannot estimate how often a typical participant accepts the robot's wrong decisions: the model "
                "could not be fitted to these counts. Check the counts, then run more pilot participants.")
    return None


def _rough_rate_note(e):
    """A caution when the pilot's typical rate is imprecise (95% range wider than 60 points), or None."""
    lo, hi, r = e.get("rate_lo"), e.get("rate_hi"), float(e["rate"])
    if lo is None or hi is None or hi - lo <= 0.6:
        return None
    t = (f"The pilot gives the typical rate only roughly ({_pct(lo)} to {_pct(hi)}). The calculation uses the estimate, about "
         f"{_pct(r)}")
    if abs(r - 0.5) > 0.1 and lo < 0.5 < hi:
        t += "; if the true rate is nearer 50%, more participants are needed"
    return t + ". More pilot participants narrow the range; or, to be safe, choose No pilot yet and assume a rate near 50%."


def behavior(pw):
    """What tab 2 knows about the participants: {"source": "pilot" | "assumed" | None, "rate", "sd", "cautious"}."""
    if pw.get("source") == "assumed" and pw.get("assumed"):
        a = pw["assumed"]
        sd, cau = ASSUMED_LEVELS.get(a.get("level"), ASSUMED_LEVELS["moderate"])
        return {"source": "assumed", "rate": float(a["rate_pct"]) / 100, "sd": sd, "cautious": cau}
    if pw.get("pilot"):
        e = pw["pilot"]
        sds = pilot_sds(e)
        return {"source": "pilot", "rate": float(e["rate"]), "sd": sds["pilot"], "cautious": sds["cautious"],
                "unusable": pilot_problem(e)}
    return {"source": None}


def behavior_lines(pw):
    """Plain-language description of the participants for tab 2: a list of {"text", "source", "warn", "help"}; source is
    'pilot' (estimated from the pilot), 'assumption' (chosen by the researcher), 'default' (set by the tool) or None;
    help is a help-text key with the explanation, or None."""
    b = behavior(pw)
    if b["source"] is None:
        return []
    L = []
    ln = lambda text, source=None, warn=False, help=None: L.append({"text": text, "source": source, "warn": warn, "help": help})
    if b["source"] == "pilot":
        e = pw["pilot"]
        n, M = int(e["participants"]), int(e["wrong_trials"])
        acc = f", {e['accepted']} of them accepted ({_pct(e['accepted'] / M)})" if "accepted" in e and M else ""
        if b["unusable"]:
            ln(b["unusable"] + " The sample size cannot be calculated from this pilot.", None, True, "power_pilot_size")
            return L
        rng = f" (plausible range {_pct(e['rate_lo'])} to {_pct(e['rate_hi'])})" if e.get("rate_lo") is not None else ""
        ln(f"A typical participant accepts about {_pct(e['rate'])} of the robot's wrong decisions{rng}.", "pilot")
        if len(set(_spread_ends(e["rate"], e["sd"]))) == 1:
            t = f"Participants hardly differ: almost all accept about {_pct(e['rate'])} of them"
        else:
            t = f"Participants differ {differ_words(e['sd'])}: about two in three accept {spread_text(e['rate'], e['sd'])} of them"
        if e.get("sd_hi") is None or e["sd_hi"] > 4:
            t += " (the pilot is too small to say how much more they could differ)"
        else:
            narrow = "from hardly at all" if (e.get("sd_lo") or 0) < 0.05 else f"from {spread_text(e['rate'], e['sd_lo'])}"
            t += f" (plausible: {narrow} to {spread_text(e['rate'], e['sd_hi'])})"
            if e["sd"] < 0.2:
                t += ". Small pilots often show less difference than there is; the cautious value allows for this"
        ln(t + ".", "pilot")
        ln(f"Pilot: {n} participants, {M} wrong decisions{acc}.", None, False, "power_pilot_size")
        if n < 6:
            ln(f"With only {n} pilot participants the estimates are rough; the cautious value grows to allow for this. About 12 "
               "is a common guideline.", None, True)
        if M / n < 8:
            ln(f"Each participant met only about {_g(round(M / n, 1))} wrong decisions, so each person's share is coarse. Pilot with "
               "the planned number of wrong decisions per person.", None, True)
        if _rough_rate_note(e):
            ln(_rough_rate_note(e), None, True)
        if e.get("warn_large_sd"):
            ln("Participants differ unusually much: some accept most of the robot's wrong decisions, others few. Check the counts; "
               "if this is real, only large differences can be detected.", None, True)
        if "sd_cautious" in e:
            ln(f"Cautious value, used as well: about two in three accept {spread_text(e['rate'], b['cautious'])}.", "default", False,
               "power_cautious")
            if b["cautious"] > 3:
                ln("The pilot cannot pin down how much participants differ, so the cautious value is very large and the result will "
                   "be very cautious. More pilot participants narrow it.", None, True)
        else:
            ln(f"Cautious value, used as well: about two in three accept {spread_text(e['rate'], b['cautious'])}. This pilot was "
               "estimated with an earlier version: estimate it again to base the cautious value on its uncertainty.", "default", True,
               "power_cautious")
    else:
        a = pw["assumed"]
        lvl = {"little": "a little", "moderate": "moderately", "alot": "a lot"}.get(a.get("level"), "moderately")
        ln(f"A typical participant accepts about {_pct(b['rate'])} of the robot's wrong decisions.", "assumption")
        if b["rate"] < 0.05 or b["rate"] > 0.95:
            ln(f"With {'almost no' if b['rate'] < 0.05 else 'almost all'} wrong decisions accepted, there is little room for the "
               "explanations to change over-reliance. Check that this is realistic for your task.", None, True)
        ln(f"Participants differ {lvl}: about two in three accept {spread_text(b['rate'], b['sd'])} of them.", "assumption")
        ln(f"Cautious value, used as well: about two in three accept {spread_text(b['rate'], b['cautious'])}.", "default", False,
           "power_cautious")
        ln("These are assumptions, not measurements: report them as such, and run a pilot when you can.", None, True)
    return L


def design_summary_lines(p):
    """Tab 2, part 1: the design from tab 1 in three short lines."""
    s = p["study"]
    ref, comp = s["primary"].get("reference") or "A", s["primary"].get("comparison") or "B"
    C = len(s["conditions"])
    N = int(s.get("participants_per_condition") or 0)
    phs = s["phases"]
    if C == 0 or (C >= 2 and (not s["primary"].get("reference") or not s["primary"].get("comparison"))):
        return ["Add the conditions in tab 1 first, and choose the two of the main comparison (condition A and condition B). "
                "The sample size is computed for that comparison."]
    if C == 1:
        L = [f"One condition ({s['conditions'][0]['label']}): there is no comparison between conditions."]
    else:
        others = [c["label"] for c in s["conditions"] if c["label"] not in (ref, comp)]
        L = [f"{ref} (A) against {comp} (B), between participants."
             + (f" The study has {C} conditions: {', '.join(others)} {'is' if len(others) == 1 else 'are'} not part of this comparison but "
                f"{'needs' if len(others) == 1 else 'need'} participants too." if others else "")]
    if phs:
        Ls = sorted({int(ph["trials"]) for ph in phs})
        wrong = [round(int(ph["trials"]) * (1 - float(ph["reliability"]))) for ph in phs]
        trials = sum(int(ph["trials"]) for ph in phs)
        L.append(f"Now: {N} participants per condition" + (f": {2 * N} in the main comparison, {N * C} in all {C} conditions" if C > 2
                                                          else f" ({N * C} in total)") + f"; {len(phs)} phase{'s' if len(phs) > 1 else ''} of "
                 f"{', '.join(map(str, Ls))} trials, {sum(wrong)} wrong decisions per participant ({' + '.join(map(str, wrong))}); "
                 f"about {math.floor(session_minutes(s) + 0.5)} minutes per session.")
        L.append(f"Totals{f' for all {N * C} participants' if C > 2 else ''}: {N * C * trials} trials, {N * C * sum(wrong)} wrong decisions. The participants are the independent "
                 "units; each participant's trials are repeated measurements.")
    return L


def _scenario_label(b, sd):
    if b["source"] == "pilot":
        if sd == b["cautious"] and sd != b["sd"]:
            return "Cautious: participants differ more than in the pilot"
        if sd == b["sd"]:
            return "Pilot estimate"
    elif b["source"] == "assumed":
        if sd == b["cautious"] and sd != b["sd"]:
            return "Cautious: participants differ more than assumed"
        if sd == b["sd"]:
            return "Your assumption"
    return f"Participants differ {differ_words(sd)}"


def _totals(n, C):
    """'60 in the comparison, 90 in all' with more than two conditions, else '60 in total'."""
    return f"{2 * n} in the comparison, {n * C} in all" if C > 2 else f"{n * C} in total"


POWER_SCOPE = ("This tab plans the sample size for the protocol's main test: how often people accept the robot's wrong decisions, "
               "compared between two conditions. If your main outcome is different (ratings, times, under-reliance, or conditions "
               "compared within the same people), this tab does not apply; plan that sample size separately.")


def _num(x):
    try:
        v = float(str(x).strip().replace(",", "."))
    except ValueError:
        return None
    return v if math.isfinite(v) else None


def validate_simple(p, v, mode):
    """Checks the inputs of tab 2, part 3, before a simulation. v: the fields as typed (n_min, n_max, max_minutes, sims,
    diff_pp). Returns a message in plain words, or None if the simulation can run."""
    pw = p.get("power") or {}
    b = behavior(pw)
    if b["source"] is None:
        return "First describe your participants in part 2: estimate from a pilot, or choose No pilot yet and use assumptions."
    if b.get("unusable"):
        return b["unusable"] + " The sample size cannot be calculated from this pilot."
    m = _num(v.get("max_minutes"))
    if m is None or m <= 0:
        return "Give the longest session you accept, in minutes (for example 60)."
    if not plan_for_session(p, m):
        return (f"Even the shortest design takes longer than {_g(m)} minutes. Allow a longer session, or shorten the fixed parts "
                "(briefing, questionnaires, seconds per trial) in tab 1.")
    n = _num(v.get("sims"))
    if n is None or n != int(n) or not 20 <= n <= 2000:
        return "The number of simulated studies must be a whole number from 20 to 2000 (200 unless you set another number)."
    if mode == "afford":
        lo, hi = _num(v.get("n_min")), _num(v.get("n_max"))
        if lo is None or hi is None or lo != int(lo) or hi != int(hi) or not 2 <= lo <= 200 or not 2 <= hi <= 200:
            return "Give the participants per condition as whole numbers from 2 to 200: the least you are sure to get and the most you hope for."
        if lo > hi:
            return "The least number of participants is larger than the most; swap them."
    else:
        rate = b["rate"]
        top = math.floor(100 * ((0.98 - rate) if rate < 0.5 else (rate - 0.02)))
        d = _num(v.get("diff_pp"))
        if d is None or not 1 <= d <= top:
            return (f"Give the smallest difference that matters in percentage points, from 1 to {top}. With a typical rate of "
                    f"{_pct(rate)}, larger differences are not possible.")
    return None


def power_not_applicable(p):
    """Why tab 2's calculation does not apply to this design, or None if it does."""
    s = p["study"]
    if not s["claims"].get("person_acts", True):
        return ("In this design participants do not act on the robot's decisions (tab 1), so there is no over-reliance to compare "
                "and this calculation does not apply. The paper allows such studies for claims about ratings, understanding and "
                "faithfulness; plan the sample size for the measure your study relies on (for example the rating change between "
                "phases or probe accuracy) separately.")
    if len(s["conditions"]) == 1:
        return ("The design has one condition, so there is no comparison between conditions and this calculation does not apply. "
                "A study of calibration alone (ratings and reliance across the reliability phases) needs a sample size for the "
                "change between phases within participants; plan it separately.")
    return None


def _why_label(b, sd):
    lab = _scenario_label(b, sd)
    return {"Pilot estimate": "the pilot's estimate", "Your assumption": "the assumed value"}.get(
        lab, "the cautious value" if lab.startswith("Cautious") else "this value")


def simple_result(p):
    """The result of tab 2 (what the study detects, or the participants needed) in plain language, for both versions:
    {"headline", "columns", "rows": [{"label", "sd", "cells"}], "notes": [{"text", "warn"}], "use": {"n", "diff"} or None,
    "report"}. None if there is no current result."""
    pw = p.get("power") or {}
    sp = pw.get("simple")
    if not sp or not sp.get("mode") or not pw.get("results"):
        return None
    rs = [r for r in pw["results"] if r["k"] == sp["k"]]
    summ = power_summary(p, rs, sp)
    if not summ:
        return None
    s = p["study"]
    C = max(1, len(s["conditions"]))
    b = behavior(pw)
    rate = float((pw.get("inputs") or {}).get("rate") or b.get("rate") or 0)
    p80 = math.floor(100 * float(s["target_power"]) + 0.5)
    ex = lambda d: comparison_example(rate, d)
    cau = summ[0]
    fs = max(x["failed_share"] for x in summ)
    notes, use, explain, actions = [], None, None, []
    pw_txt = lambda r: f"power {_f2(r['power'])}"
    pw_det = lambda r: f"power {_f2(r['power'])}, 95% simulation interval {_f2(r['power_lo'])} to {_f2(r['power_hi'])}"
    if sp["mode"] == "afford":
        cols = [f"{r['n']} per condition ({_totals(r['n'], C)})" for r in cau["rows"]]
        rows = [{"label": _scenario_label(b, x["sd"]), "sd": x["sd"],
                 "cells": [("none up to 50 points" if r["smallest_diff"] is None
                            else f"{round(100 * r['smallest_diff'])} points ({pw_txt(r)})") for r in x["rows"]],
                 "details": [("none up to 50 points" if r["smallest_diff"] is None
                              else f"{r['n']} per condition: {round(100 * r['smallest_diff'])} points ({pw_det(r)})") for r in x["rows"]]}
                for x in summ]
        top = cau["rows"][-1]
        cautious_word = ", even if participants differ as much as the cautious value" if len(summ) > 1 else ""
        cautious_neg = " if participants differ as much as the cautious value" if len(summ) > 1 else ""
        if top["smallest_diff"] is not None:
            d = round(100 * top["smallest_diff"])
            head = (f"With {top['n']} participants per condition ({_totals(top['n'], C)}) and sessions of about {sp['minutes']} minutes, "
                    f"your study detects a difference of {d} percentage points or more in either direction (for example {ex(top['smallest_diff'])} "
                    f"of wrong decisions accepted) with {p80}% power{cautious_word}.")
            use = {"n": top["n"], "diff": top["smallest_diff"]}
            report = (f"With {top['n']} participants per condition, the study detects differences in over-reliance of {d} percentage points "
                      f"or more in either direction with {p80}% power (alpha {s['alpha']}).")
        else:
            head = (f"With up to {top['n']} participants per condition and sessions of about {sp['minutes']} minutes, no difference up to "
                    f"50 percentage points reaches {p80}% power{cautious_neg}.")
            alt = [x for x in summ[1:] if x["rows"][-1]["smallest_diff"] is not None]
            if alt:
                r = alt[0]["rows"][-1]
                head += (f" With {_why_label(b, alt[0]['sd'])}, {top['n']} per condition detects {round(100 * r['smallest_diff'])} "
                         f"points or more ({pw_txt(r)}).")
            report = None
            use = {"n": top["n"], "diff": None, "anyway": True}
            actions = ["anyway", "need", "minutes"]
        if any(r["smallest_diff"] is None for r in cau["rows"]):
            explain = no_detect_note("afford", float(cau["sd"]), b["sd"] if b["source"] == "pilot" else None)
        if use and len(cau["rows"]) > 1 and cau["rows"][0]["smallest_diff"] is not None:
            notes.append({"text": f"If you end with {cau['rows'][0]['n']} per condition, the study detects "
                                  f"{round(100 * cau['rows'][0]['smallest_diff'])} points or more. Report what the number you reach detects.",
                          "warn": False})
    else:
        dpp = float(sp["diff_pp"])
        cols = ["Participants needed per condition"]
        rows = [{"label": _scenario_label(b, x["sd"]), "sd": x["sd"],
                 "cells": ["more than 120" if x["n_needed"] is None else f"{x['n_needed']} ({_totals(x['n_needed'], C)}; {pw_txt(x)})"],
                 "details": ["more than 120" if x["n_needed"] is None else f"{x['n_needed']} per condition ({pw_det(x)})"]}
                for x in summ]
        need = cau["n_needed"]
        cautious_word = ", even if participants differ as much as the cautious value" if len(summ) > 1 else ""
        cautious_neg = " if participants differ as much as the cautious value" if len(summ) > 1 else ""
        if need is not None:
            head = (f"To detect a difference of {dpp:g} percentage points in either direction (for example {ex(dpp / 100)} of wrong "
                    f"decisions accepted) with {p80}% power and sessions of about {sp['minutes']} minutes, you need about {need} "
                    f"participants per condition ({_totals(need, C)}){cautious_word}.")
            use = {"n": need, "diff": dpp / 100}
            report = (f"With {need} participants per condition, the study detects differences in over-reliance of {dpp:g} percentage "
                      f"points or more in either direction with {p80}% power (alpha {s['alpha']}).")
        else:
            head = f"To detect a difference of {dpp:g} percentage points with {p80}% power, more than 120 participants per condition are needed{cautious_neg}."
            report = None
            explain = no_detect_note("need", float(cau["sd"]), b["sd"] if b["source"] == "pilot" else None)
            actions = ["afford", "minutes"]
    if fs > MAX_FAILED_SHARE:
        notes.insert(0, {"text": f"The model could not be fitted in up to {_pct(fs)} of the simulated studies of a combination. "
                                 "These results are not reliable enough for a recommendation. Check the inputs (a typical rate very "
                                 "close to 0% or 100%, or participants who differ extremely, cause this).", "warn": True})
        use, actions = None, []
    return {"mode": sp["mode"], "headline": head, "columns": cols, "rows": rows, "notes": notes, "use": use, "report": report,
            "failed_share": fs, "sims": sp.get("sims"), "explain": explain, "actions": actions}


def _planned_wrong(p):
    """Wrong decisions per participant in the current design, or None."""
    try:
        k = sum(wrong_count(ph)[0] for ph in p["study"]["phases"])
    except (TypeError, ValueError, KeyError):
        return None
    return k or None


def pilot_input_hint(p):
    """The expected first number of a pilot line, from the design: 'In your design each participant meets 15 wrong
    decisions (3 + 12), so a full pilot session gives lines like 15, 6.' None if the design gives none."""
    k = _planned_wrong(p)
    if not k:
        return None
    ws = [wrong_count(ph)[0] for ph in p["study"]["phases"]]
    return (f"In your design each participant meets {k} wrong decisions" + (f" ({' + '.join(map(str, ws))})" if len(ws) > 1 else "")
            + f", so a full pilot session gives lines like {k}, {math.floor(0.4 * k + 0.5)}.")


def behavior_summary(p):
    """Tab 2, part 2, in short: a title, the key numbers as rows, one combined caution (or None), and the full notes of
    behavior_lines as details. None before a pilot or assumptions are given."""
    pw = p.get("power") or {}
    b = behavior(pw)
    if b["source"] is None:
        return None
    details = behavior_lines(pw)
    if b["source"] != "pilot":
        lvl = {"little": "a little", "moderate": "moderately", "alot": "a lot"}.get((pw.get("assumed") or {}).get("level"), "moderately")
        cau = [x["text"] for x in details if x["warn"]]
        return {"title": "Your assumptions (no pilot yet)",
                "rows": [{"label": "Typical participant accepts", "value": _pct(b["rate"]), "note": "of the robot's wrong decisions"},
                         {"label": "How much people differ", "value": lvl, "note": f"SD {_f1(b['sd'])}; cautious value {_f1(b['cautious'])}"}],
                "caution": " ".join(cau) or None, "level": "warn", "details": []}
    e = pw["pilot"]
    n, M = int(e["participants"]), int(e["wrong_trials"])
    title = f"From your pilot: {n} participants, {M} wrong decisions" + (f", {e['accepted']} accepted" if "accepted" in e else "")
    if b.get("unusable"):
        return {"title": title, "rows": [], "caution": b["unusable"] + " The sample size cannot be calculated from this pilot.",
                "level": "error", "details": []}
    hardly = len(set(_spread_ends(e["rate"], e["sd"]))) == 1
    rows = [{"label": "Typical participant accepts", "value": _pct(e["rate"]),
             "note": f"could be {_pct(e['rate_lo'])} to {_pct(e['rate_hi'])}" if e.get("rate_lo") is not None else ""},
            {"label": "How much people differ", "value": "hardly" if hardly else differ_words(e["sd"]),
             "note": f"SD {_f1(b['sd'])}; cautious value {_f1(b['cautious'])}"}]
    why = []
    k = _planned_wrong(p)
    per = M / n
    few = per < 8
    if few:
        why.append(f"about {_g(round(per, 1))} wrong decisions per person (the study plans {k})" if k and per < k
                   else f"only about {_g(round(per, 1))} wrong decisions per person")
    if n < 6:
        why.append(f"only {n} participants")
    big = bool(e.get("warn_large_sd")) or b["cautious"] > 3
    if big:
        why.append("participants differ a lot")
    if _rough_rate_note(e):
        why.append("the typical rate is uncertain")
    if why:
        caution = ("Rough pilot: " + _and(why) + ". "
                   + ("With few wrong decisions per person, chance alone makes people look more different than they may be. " if few else "")
                   + "The calculation allows for this by being cautious, which can mean more participants than needed. "
                   + (f"A pilot with the full session ({k} wrong decisions each) gives a sharper estimate. " if few and k else
                      "A pilot of about 12 people gives a sharper estimate. " if n < 6 else
                      "More pilot participants give a sharper estimate. ")
                   + "Decide the pilot size before you run it, and use the result you get.")
    elif "sd_cautious" not in e:
        caution = "This pilot was estimated with an earlier version: estimate it again to base the cautious value on its uncertainty."
    else:
        caution = None
    return {"title": title, "rows": rows, "caution": caution, "level": "warn", "details": details}


STEP_TEXT = {"pilot": "\u2713 Pilot done. Next: run the simulation in step 3.",
             "assumed": "\u2713 Assumptions set. Next: run the simulation in step 3.",
             "run": "\u2713 Simulation done. Next: choose the plan in step 4.",
             "change": "The simulation gives no plan to use. Change the inputs (step 3) or the pilot (step 2), and run it again.",
             "chosen": "\u2713 Plan chosen.",
             "schedule": "Next: build the schedule in tab 3 (part Schedule), or rebuild it for the new plan.",
             "fits": "The schedule in tab 3 matches it.",
             "cta_schedule": "Complete: open the schedule (tab 3) \u2192",
             "cta_sessions": "Complete: go to Run sessions (tab 4) \u2192"}


def _schedule_fits(p):
    """Whether the schedule covers the current design: enough participant codes, and the planned wrong trials per phase."""
    sch, st = p.get("schedule"), p["study"]
    if not sch:
        return False
    try:
        if len(sch["assignment"]) < int(st["participants_per_condition"]) * len(st["conditions"]):
            return False
        for ph in st["phases"]:
            pos = sch["positions"].get(ph["label"])
            if pos is None or len(pos) != wrong_count(ph)[0] or max(pos, default=0) > int(ph["trials"]):
                return False
    except (KeyError, TypeError, ValueError):
        return False
    return True


def schedule_summary(p):
    """Tab 3, part Schedule, in short: whether a schedule exists and fits the design, a one-line title, the wrong-trial
    positions per phase, how many participants have started, and the notes to show."""
    st, sch = p["study"], p.get("schedule")
    started = any(True for _ in p["participants"])
    prov = None
    if not p.get("pilot") and not ((p.get("power") or {}).get("chosen")) and not started:
        prov = (f"Participants per condition ({st['participants_per_condition']}) is provisional until the sample size is chosen in "
                "tab 2; rebuilding is safe until the first session starts.")
    if not sch:
        return {"built": False, "fits": False, "title": None, "strips": [], "started": 0, "total": 0, "progress": None,
                "stale": None, "provisional": prov}
    fits = _schedule_fits(p)
    total = len(sch["assignment"])
    ids = {a["participant_id"] for a in sch["assignment"]}
    n_started = sum(1 for pid in p["participants"] if pid in ids)
    n_cond = max(1, len(st["conditions"]))
    n_orders = len({tuple(a["phase_order"]) for a in sch["assignment"]})
    title = (("\u2713 " if fits else "") + f"Schedule built: {total} participant codes ({total // n_cond} per condition), {n_orders} phase "
             f"order{'' if n_orders == 1 else 's'}, seed {sch['seed']}")
    strips = []
    for ph in st["phases"]:
        pos = sch["positions"].get(ph["label"])
        if pos is None:
            continue
        n = max([int(ph["trials"])] + list(pos))
        strips.append({"phase": ph["label"], "trials": n, "wrong": list(pos),
                       "text": f"{len(pos)} of {n}: " + ", ".join(map(str, pos))})
    stale = None if fits else ("The design has changed since this schedule was built (participants or phases). Rebuild it so "
                               "that it matches." + (" Participants already started keep what they met; the tool asks first."
                                                    if n_started else ""))
    return {"built": True, "fits": fits, "title": title, "strips": strips, "started": n_started, "total": total,
            "progress": f"{n_started} of {total} started", "stale": stale, "provisional": prov}


def chosen_from_table_text(p):
    """Step 4 when the plan was chosen from the full table under Advanced (no result of step 3), or None."""
    ch = (p.get("power") or {}).get("chosen")
    if not ch or why_status(p) != "current":
        return None
    return (f"Plan chosen from the full table under Advanced: {ch['n']} participants per condition, phases of "
            f"{ch['trials_per_phase']} trials. Why this sample size? below gives what it detects.")


def power_flow(p):
    """Which steps of tab 2 are done, and the next action: 'pilot', 'run', 'use', 'change', 'schedule' or None."""
    b = behavior(p.get("power") or {})
    s2 = b["source"] is not None and not b.get("unusable")
    r = simple_result(p) if s2 else None
    s4 = why_status(p) == "current"   # a plan is chosen and still matches (also when chosen from the full table)
    if not s2:
        nxt = "pilot"
    elif s4:
        nxt = None if _schedule_fits(p) else "schedule"
    elif r is None:
        nxt = "run"
    else:
        nxt = "use" if r.get("use") else "change"
    lines = [None, None, None, None]
    if nxt == "run" and s2:
        lines[1] = STEP_TEXT["assumed" if b["source"] == "assumed" else "pilot"]
    elif nxt in ("use", "change"):
        lines[2] = STEP_TEXT["run" if nxt == "use" else "change"]
    elif s4:
        note = ((p.get("power") or {}).get("chosen") or {}).get("tab1_note")
        lines[3] = " ".join(x for x in (STEP_TEXT["chosen"], note, None if nxt == "schedule" else STEP_TEXT["fits"]) if x)
    cta = None if not s4 else ("schedule" if nxt == "schedule" else "sessions")
    return {"done": [True, s2, r is not None or s4, s4], "next": nxt, "lines": lines, "cta": cta}


def advanced_lines(p):
    """Tab 2, Advanced: the model, estimates, simulation settings and assumptions, as (title, text) pairs."""
    pw = p.get("power") or {}
    s = p["study"]
    b = behavior(pw)
    phs = s["phases"]
    rs = pw.get("results") or []
    fs = failed_share(rs)
    sims = max((r.get("sims") or int(float((pw.get("inputs") or {}).get("sims") or 0))) for r in rs) if rs else 0
    out = [("Model", "The main test, also used in every simulated study: accept ~ condition" + (" + phase + phase position" if len(phs) > 1 else "")
            + " + (1 | participant), a mixed-effects logistic regression on the scored wrong trials, fitted by maximum likelihood "
            f"with adaptive Gauss-Hermite quadrature; the condition effect is tested with a two-sided likelihood-ratio test (alpha {s['alpha']})."),
           ("Effect size", "A difference in percentage points of over-reliance (from 45% to 30% is 15 points). As an odds ratio, a "
            "difference of d points from rate r is (r + d)(1 - r) / ((1 - r - d) r); for 45% against 70% it is 2.85."),
           ("Direction", "Condition B's rate is placed toward 50%, the harder direction to detect, so results hold in either direction.")]
    if b["source"] == "pilot":
        e = pw["pilot"]
        out.append(("Typical rate", f"The over-reliance of a typical participant (from the model's intercept): {_pct(e['rate'])}"
                    + (f" (95% interval {_pct(e['rate_lo'])} to {_pct(e['rate_hi'])})" if e.get("rate_lo") is not None else "") + "."))
        ci = (f" (95% profile-likelihood interval {_f2(e['sd_lo'])} to {_f2(e['sd_hi'])})" if e.get("sd_hi") is not None
              else f" (95% interval from {_f2(e['sd_lo'])}; upper limit beyond the model's range)" if e.get("sd_lo") is not None else "")
        out.append(("Between-participant SD", f"On the log-odds scale, the spread of participants' tendency to accept, in the model's "
                    f"units: {_f2(e['sd'])}{ci}. On the probability scale: about two in three participants accept {spread_text(e['rate'], e['sd'])}."))
        out.append(("ICC", "Share of the variation that lies between participants, on the latent scale: "
                    + (_f2(e["icc"]) if e.get("icc") is not None else "not computed (estimate the pilot again)") + "."))
        out.append(("SDs simulated", f"{_f1(b['sd'])} (pilot estimate) and {_f1(b['cautious'])} (cautious: the one-sided 80% upper "
                    f"confidence limit, at least {_f1(MIN_CAUTIOUS_SD)})."))
    elif b["source"] == "assumed":
        out.append(("Assumed values", f"Typical rate {_pct(b['rate'])}; SD {_f1(b['sd'])} and cautious SD {_f1(b['cautious'])} on the "
                    "log-odds scale (levels: a little 0.5, moderately 1.0, a lot 1.5; the cautious value is the next level up)."))
    else:
        out.append(("Participants", "No pilot and no assumptions yet."))
    r = simple_result(p)
    if r:
        out.append(("Simulated power", "; ".join(f"{x['label']} (SD {_f1(x['sd'])}): " + ", ".join(x["details"]) for x in r["rows"]) + "."))
    out.append(("Simulation", (f"{sims} simulated studies per combination; " if sims else "") + f"seed {s.get('seed', 1)}; a study counts "
                "as detecting the difference when the test is significant; a study whose model could not be fitted counts as not "
                "detecting it." + (f" Fitted in {_pct(1 - fs)} of the simulated studies of the worst combination." if rs else "")
                + " In step 3 the tool searches: it tries differences from the smallest up until one reaches the target power, or "
                "finds the participants needed by halving the range, so not every combination is simulated. Monte Carlo "
                "uncertainty: with 200 studies a power of 80% is known to within about 6 points, with 500 within about 3.5."))
    out.append(("Assumptions", "No effect of phase or phase position; trials of a participant independent given the participant; no "
                "differences between items (if items differ, power is lower than computed); no lost trials. Item (scenario) "
                "variation is not modeled because the pilot cannot estimate it; state this as a limitation."))
    return out


def _why_parts(p):
    """What 'Why this sample size?' is built from, or None if no design was chosen from a simulation."""
    pw = p.get("power") or {}
    ch = pw.get("chosen")
    if not ch or not pw.get("results"):
        return None
    s = p["study"]
    n, L = ch["n"], ch["trials_per_phase"]
    rs = [r for r in pw["results"] if r["k"] == ch.get("k_simulated", ch["k"]) and r["n"] == n]
    return {"pw": pw, "ch": ch, "s": s, "n": n, "L": L, "rs": rs, "b": behavior(pw),
            "det": {d["sd"]: d for d in detectable(rs, float(s["target_power"]))},
            "wrong": [round(L * (1 - float(ph["reliability"]))) for ph in s["phases"]],
            "p80": math.floor(100 * float(s["target_power"]) + 0.5)}


def _why_if(b, sd):
    """The condition under which a claim holds, for the SD it was simulated with."""
    lab = _scenario_label(b, sd)
    if lab == "Pilot estimate":
        return "if participants differ as much as the pilot suggests"
    if lab == "Your assumption":
        return "if participants differ as much as assumed"
    if lab.startswith("Cautious"):
        return "if they differ as much as a cautious estimate allows"
    return f"with a between-participant SD of {_f1(sd)}"


def _count_word(k):
    return ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine"][k] if 0 <= k < 10 else str(k)


def _and(xs):
    xs = list(xs)
    return xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + (" and " if len(xs) == 2 else ", and ") + xs[-1]


def why_text(p):
    """'Why this sample size?': a short paragraph for the methods section or preregistration, from the chosen design,
    the simulation, and the source of the participant values. It leads with what the study can detect; the technical
    details are in why_details. None if no design was chosen from a simulation."""
    W = _why_parts(p)
    if W is None:
        return None
    s, n, L, b, det, pw = W["s"], W["n"], W["L"], W["b"], W["det"], W["pw"]
    ref, comp = s["primary"].get("reference") or "A", s["primary"].get("comparison") or "B"
    C, phs = len(s["conditions"]), s["phases"]
    t = [f"We planned {n} participants per condition ({n * C} in all" + (f", in {C} conditions)." if C > 2 else ").")]
    what = f"between {ref} and {comp} in how often participants accept the robot's wrong decisions"
    sds = sorted(det)  # the pilot's or assumed value first, the cautious value after it
    hit = [sd for sd in sds if det[sd]["smallest_diff"] is not None]
    miss = [sd for sd in sds if det[sd]["smallest_diff"] is None]
    one = len(sds) == 1
    if hit:
        cl = [f"{round(100 * det[sd]['smallest_diff'])} {'percentage points' if i == 0 else 'points'} or more"
              + ("" if one else " " + _why_if(b, sd)) for i, sd in enumerate(hit)]
        t.append(f"With this sample, the study has {W['p80']}% power to detect a difference {what} of " + ", and of ".join(cl) + ".")
    for sd in miss:
        top = max(r["diff"] for r in W["rs"] if r["sd"] == sd)
        t.append(("With this sample, no difference " + what if not hit else "No difference")
                 + f" up to {round(100 * top)} percentage points reaches {W['p80']}% power" + ("" if one else " " + _why_if(b, sd)) + ".")
    if W["ch"].get("anyway"):
        t.append(f"This is the largest number of participants available, so the study does not reach {W['p80']}% power under every "
                 "assumption above.")
    t.append(f"Each participant meets {sum(W['wrong'])} of the robot's wrong decisions in "
             + (f"one phase of {L} trials (robot reliability {_g(phs[0]['reliability'])})." if len(phs) == 1 else
                f"{_count_word(len(phs))} phases of {L} trials (robot reliability {_and(_g(ph['reliability']) for ph in phs)})."))
    caut = b.get("cautious") in det and b.get("cautious") != b.get("sd")
    if b["source"] == "pilot":
        e = pw["pilot"]
        x = (f"The typical acceptance rate ({_pct(e['rate'])}) and the variation between participants (SD {_f1(b['sd'])} on the "
             f"log-odds scale) come from a pilot of {e['participants']} participants")
        if caut:
            if "sd_cautious" not in e:
                why = "the pilot's estimate plus 0.5"
            elif e.get("sd_cautious") is None:
                why = "the largest value the tool simulates, because the pilot could not bound it"
            else:
                why = "the upper limit of a one-sided 80% confidence interval; Browne, 1995"
            x += (f"; because a small pilot estimates this variation imprecisely, we also used a cautious value (SD "
                  f"{_f1(b['cautious'])}, {why})")
        t.append(x + ".")
    elif b["source"] == "assumed":
        t.append(f"No pilot was run: the typical acceptance rate ({_pct(b['rate'])}) and the variation between participants (SD "
                 f"{_f1(b['sd'])} on the log-odds scale" + (f", and a cautious {_f1(b['cautious'])}" if caut else "") + ") are assumptions.")
    else:
        r = _num((pw.get("inputs") or {}).get("rate"))
        t.append(f"The typical acceptance rate ({_pct(r) if r is not None else '?'}) and the variation between participants (SD "
                 f"{_and(_f1(x) for x in sds)} on the log-odds scale) were set by the researcher.")
    sims = max((r.get("sims") or 0) for r in W["rs"]) if W["rs"] else 0
    t.append(f"Power was estimated by simulating {sims} studies per design and analyzing each with the planned model, a "
             "mixed-effects logistic regression (accept ~ condition" + (" + phase + phase position" if len(phs) > 1 else "")
             + f" + (1 | participant)) tested with a two-sided likelihood-ratio test at alpha {_g(s['alpha'])}.")
    t.append("The calculation assumes that the items do not differ and that no trials are lost; if items differ, power is lower.")
    return " ".join(t)


def _why_text_v1(p):
    """The paragraph as versions up to 3.18 wrote it; used only to bring a paragraph stored by those versions up to date."""
    pw = p.get("power") or {}
    ch = pw.get("chosen")
    if not ch or not pw.get("results"):
        return None
    s = p["study"]
    ref, comp = s["primary"].get("reference") or "A", s["primary"].get("comparison") or "B"
    C = len(s["conditions"])
    phs = s["phases"]
    n, L = ch["n"], ch["trials_per_phase"]
    wrong = [round(L * (1 - float(ph["reliability"]))) for ph in phs]
    rs = [r for r in pw["results"] if r["k"] == ch.get("k_simulated", ch["k"]) and r["n"] == n]
    det = {d["sd"]: d for d in detectable(rs, float(s["target_power"]))}
    sims = max((r.get("sims") or 0) for r in rs) if rs else 0
    fs = failed_share(rs)
    b = behavior(pw)
    p80 = math.floor(100 * float(s["target_power"]) + 0.5)
    st = dict(s, phases=[dict(ph, trials=L) for ph in phs])
    t = [f"Sample size. The main comparison is between {ref} and {comp}, between participants"
         + (f" ({C} conditions with {n} participants each)" if C > 2 else f" ({n} participants per condition)") + ". "
         f"Each participant meets {sum(wrong)} of the robot's wrong decisions ({' + '.join(map(str, wrong))} in {len(phs)} phase"
         f"{'s' if len(phs) > 1 else ''} of {L} trials with reliabilities {', '.join(_g(ph['reliability']) for ph in phs)}), "
         f"in sessions of about {math.floor(session_minutes(st) + 0.5)} minutes. "
         "Whether a participant accepts a wrong decision is analyzed with a mixed-effects logistic regression, "
         "accept ~ condition" + (" + phase + phase position" if len(phs) > 1 else "") + " + (1 | participant), and a "
         f"two-sided likelihood-ratio test of the condition term (alpha {s['alpha']})."]
    if b["source"] == "pilot":
        e = pw["pilot"]
        t.append(f"The typical rate of accepting wrong decisions ({_pct(e['rate'])}) and the variation between participants (SD "
                 f"{_f2(e['sd'])} on the log-odds scale" + (f"; 95% confidence interval {_f2(e['sd_lo'])} to {_f2(e['sd_hi'])}"
                                                             if e.get("sd_hi") is not None else "") +
                 f") were estimated from a pilot of {e['participants']} participants ({e['wrong_trials']} wrong decisions)."
                 + (f" Because a small pilot estimates this variation imprecisely, power was also computed with a cautious value, SD "
                    f"{_f1(b['cautious'])}, the upper limit of a one-sided 80% confidence interval (after Browne, 1995)."
                    if b["cautious"] in det and b["cautious"] != b["sd"] else ""))
    elif b["source"] == "assumed":
        t.append(f"No pilot was run. The typical rate of accepting wrong decisions ({_pct(b['rate'])}) and the variation between "
                 f"participants (SD {_f1(b['sd'])} on the log-odds scale" + (f", and a cautious {_f1(b['cautious'])}" if b["cautious"] in det else "")
                 + ") are assumptions.")
    else:
        t.append(f"The typical rate of accepting wrong decisions ({(pw.get('inputs') or {}).get('rate')}) and the variation between "
                 f"participants (SD {', '.join(_f1(x) for x in sorted(det))} on the log-odds scale) were entered by the researcher.")
    t.append(f"Power was estimated by simulation: {sims} studies per combination were generated with this design and analyzed "
             f"with the same model (seed {s.get('seed', 1)}); a difference counts as detected when the test is significant. "
             "The difference between conditions was placed toward 50%, the harder direction to detect.")
    res = []
    for sd in sorted(det, reverse=True):
        d = det[sd]
        lab = _why_label(b, sd)
        if d["smallest_diff"] is None:
            res.append(f"no difference up to the largest simulated one with {lab} (SD {_f1(sd)})")
        else:
            res.append(f"{round(100 * d['smallest_diff'])} percentage points or more with {lab} (SD {_f1(sd)}; simulated power "
                       f"{_f2(d['power'])}, 95% simulation interval {_f2(d['power_lo'])} to {_f2(d['power_hi'])})")
    if res:
        t.append(f"With {n} participants per condition the study detects, with {p80}% power, differences in either direction of "
                 + "; and ".join(res) + ".")
    t.append(f"The model could be fitted in {_pct(1 - fs)} of the simulated studies. The simulation assumes no effect of phase "
             "or phase position, no differences between items, and no lost trials; if items differ, power is lower than computed.")
    return " ".join(t)


def why_details(p):
    """Technical details behind 'Why this sample size?', for the report and for a statistician: a list of sentences."""
    W = _why_parts(p)
    if W is None:
        return []
    s, b, det, L = W["s"], W["b"], W["det"], W["L"]
    out = []
    for sd in sorted(det):
        d = det[sd]
        if d["smallest_diff"] is not None:
            out.append(f"Simulated power at {round(100 * d['smallest_diff'])} percentage points with SD {_f1(sd)}: {_f2(d['power'])} "
                       f"(95% simulation interval {_f2(d['power_lo'])} to {_f2(d['power_hi'])}).")
    if b["source"] == "pilot":
        e = W["pw"]["pilot"]
        out.append(f"Pilot: {e['participants']} participants, {e['wrong_trials']} wrong decisions; SD estimate {_f2(e['sd'])}"
                   + (f" (95% confidence interval {_f2(e['sd_lo'])} to {_f2(e['sd_hi'])})" if e.get("sd_hi") is not None else "")
                   + f", simulated as {_f1(b['sd'])}.")
    st = dict(s, phases=[dict(ph, trials=L) for ph in s["phases"]])
    out.append(f"Wrong decisions per participant: {' + '.join(map(str, W['wrong']))} (per phase); session about "
               f"{math.floor(session_minutes(st) + 0.5)} minutes.")
    out.append("The comparison condition's rate was placed toward 50%, the harder direction to detect; the test is two-sided.")
    out.append(f"Simulation seed {s.get('seed', 1)}; the model could be fitted in {_pct(1 - failed_share(W['rs']))} of the "
               "simulated studies (a failed fit counts as not detected).")
    out.append("Not simulated: effects of phase or phase position, differences between items, lost trials.")
    return out


WHY_STALE_NOTE = ("This paragraph describes an earlier plan: the design in tab 1, the participant values or the simulation have "
                  "changed since it was written. Choose the plan again in tab 2 (Use this plan) to update it.")


def why_status(p):
    """None if no paragraph was stored; 'current' if it still matches the design and the simulation; 'stale' if not."""
    pw = p.get("power") or {}
    ch = pw.get("chosen") or {}
    if not ch.get("why"):
        return None
    s = p["study"]
    same_design = (int(s.get("participants_per_condition") or 0) == int(ch.get("n") or -1)
                   and all(int(ph["trials"]) == int(ch.get("trials_per_phase") or -1) for ph in s["phases"]))
    return "current" if same_design and why_text(p) == ch["why"] else "stale"


def design_options(p, results, target_diff=None):
    """The sample-size table: one row per design (SD, k, N) with its smallest detectable difference, phase length,
    session minutes and total lab hours (participants in all conditions x session length). Among the rows with the
    largest SD (the cautious assumption), a design is efficient when no other design detects at least as small a
    difference with no more participants and no longer phases, and is better in one of these. With a target (a
    difference as a share, e.g. 0.25), 'meets' marks designs that detect it and 'best' the efficient one among them
    with the fewest lab hours. Rows are sorted by SD (largest first), then by lab hours."""
    s = p["study"]
    phs = s["phases"]
    n_cond = max(1, len(s["conditions"]))
    rows = []
    for r in detectable(results, s["target_power"]):
        L = trials_per_phase_for_k(phs, r["k"]) if phs else None
        mins = hours = k_real = None
        if L:
            st = json.loads(json.dumps(s))
            for ph in st["phases"]:
                ph["trials"] = L
            mins = round(session_minutes(st))
            hours = math.floor(10 * r["n"] * n_cond * session_minutes(st) / 60.0 + 0.5) / 10  # halves up, as in the browser
            k_real = sum(round(L * (1 - float(ph["reliability"]))) for ph in phs)
        rows.append({**r, "L": L, "k_real": k_real, "minutes": mins, "lab_hours": hours,
                     "efficient": None, "meets": None, "best": False})
    if not rows:
        return rows
    top = max(r["sd"] for r in rows)
    inf = float("inf")
    d = lambda r: inf if r["smallest_diff"] is None else r["smallest_diff"]
    cand = [r for r in rows if r["sd"] == top and r["L"]]
    for r in cand:
        r["efficient"] = r["smallest_diff"] is not None and not any(
            o is not r and d(o) <= d(r) + 1e-9 and o["n"] <= r["n"] and o["L"] <= r["L"]
            and (d(o) < d(r) - 1e-9 or o["n"] < r["n"] or o["L"] < r["L"]) for o in cand)
    if target_diff is not None:
        for r in cand:
            r["meets"] = d(r) <= target_diff + 1e-9
        ok = [r for r in cand if r["efficient"] and r["meets"]]
        if ok:
            min(ok, key=lambda r: (r["lab_hours"], r["n"], r["L"]))["best"] = True
    rows.sort(key=lambda r: (-r["sd"], inf if r["lab_hours"] is None else r["lab_hours"], r["n"], r["k"]))
    return rows


def trials_per_phase_for_k(phases, k):
    """Smallest equal phase length L with L * sum(1 - r) >= k and whole wrong-trial counts."""
    s = sum(1 - float(ph["reliability"]) for ph in phases)
    if s <= 0:
        return None
    L = max(1, math.ceil(k / s - 1e-9))
    for L2 in range(L, L + 200):
        if all(abs(L2 * (1 - float(ph["reliability"])) - round(L2 * (1 - float(ph["reliability"])))) < 1e-9
               for ph in phases):
            return L2
    return None


# ---------------------------------------------------------------- analysis
def performance_trust(ratings):
    """ratings: list of (item, value). Mean of the Reliable and Competent subscale means."""
    sub = {}
    for item, v in ratings:
        if v is None:
            continue
        sub.setdefault(ITEM_SUBSCALE.get(item), []).append(v)
    if not sub.get("Reliable") or not sub.get("Competent"):
        return None
    return (np.mean(sub["Reliable"]) + np.mean(sub["Competent"])) / 2


def coded(p, eid):
    c = p["coding"].get(eid, {})
    if c.get("final"):
        return c["final"]
    if c.get("coder1") and (not c.get("coder2") or c["coder2"] == c["coder1"]):
        return c["coder1"]
    return ""


def code_needed(p, eid, role):
    """Whether this coder still has to code this explanation. Final codes are needed only where
    both coders coded and disagree: where they agree, their code is final."""
    c = p["coding"].get(eid, {})
    if role != "final":
        return not c.get(role)
    return bool(c.get("coder1") and c.get("coder2") and c["coder1"] != c["coder2"] and not c.get("final"))


def shown_explanations(p):
    """Distinct explanations shown on valid trials, with condition, item, text, trace."""
    look = item_lookup(p)
    out = {}
    for t in p["trials"]:
        if not t["explanation_id"] or not t["valid"]:
            continue
        e = out.setdefault(t["explanation_id"], {"explanation_id": t["explanation_id"], "condition": t["condition"],
                                                 "item_id": t["item_id"], "times_shown": 0, "on_wrong_trial": False})
        e["times_shown"] += 1
        e["on_wrong_trial"] |= t["robot_correct"] == 0
    for e in out.values():
        group = e["condition"] if (e["condition"], e["item_id"]) in look else ""
        it = look.get((group, e["item_id"]), {})
        e["text"] = it.get("explanations", {}).get(e["condition"], "")
        c = cond_by_label(p, e["condition"])
        e["trace"] = it.get("trace", "") if c and c.get("trace_logged") else ""
    return sorted(out.values(), key=lambda e: e["explanation_id"])


def explanation_register(p):
    """All explanations to code: every (condition, item) explanation in the item table
    of an explaining condition, plus any explanation shown that is not in the table.
    times_shown and on_wrong_trial come from the recorded trials."""
    shown = {e["explanation_id"]: e for e in shown_explanations(p)}
    out = {}
    for it in p["items"]:
        for c in p["study"]["conditions"]:
            if not c.get("explains") or it.get("condition", "") not in ("", c["label"]):
                continue
            eid = f"{c['label']}:{it['item_id']}"
            out[eid] = {"explanation_id": eid, "condition": c["label"], "item_id": it["item_id"],
                        "text": it.get("explanations", {}).get(c["label"], ""),
                        "trace": it.get("trace", "") if c.get("trace_logged") else "",
                        "robot_wrong": it["robot_decision"] != it["correct_decision"],
                        "expl_source": c.get("expl_source", "from_trace"),
                        "times_shown": 0, "on_wrong_trial": False}
    for eid, e in shown.items():
        r = out.setdefault(eid, {**e, "robot_wrong": e["on_wrong_trial"]})
        r["times_shown"], r["on_wrong_trial"] = e["times_shown"], e["on_wrong_trial"]
        if "expl_source" not in r:
            c = cond_by_label(p, r["condition"]) or {}
            r["expl_source"] = c.get("expl_source", "from_trace")
    return sorted(out.values(), key=lambda e: e["explanation_id"])


def coding_list(p, only_shown=False):
    """The explanations a coder codes in tab 5: those of conditions with a trace (an explainer that decides
    itself has no trace, so its explanations are not assessable and are not coded)."""
    return [e for e in explanation_register(p) if e["expl_source"] != "self" and (e["times_shown"] or not only_shown)]


def coding_intro(p):
    """One line per explaining condition: how its explanations are produced and what coding means for it."""
    out = []
    for c in p["study"]["conditions"]:
        if not c.get("explains"):
            continue
        src = c.get("expl_source", "from_trace")
        out.append((c["label"], src, {
            "from_trace": "generated from the trace: coding checks that the generator worked",
            "about_decision": "written about the decision, not from the trace: coding is the real check",
            "self": "no trace: not assessable, nothing to code",
        }[src]))
    return out


def _mean(xs):
    xs = [x for x in xs if x is not None]
    return float(np.mean(xs)) if xs else None


def _share(bools):
    return (sum(bool(b) for b in bools) / len(bools)) if bools else None


def analyze(p):
    """All measures of the protocol. Returns a dict of tables and messages."""
    s = p["study"]
    msgs = []
    parts = p["participants"]
    incl = {pid for pid, x in parts.items() if not x.get("excluded")}
    excluded = sorted(set(parts) - incl)
    if excluded:
        msgs.append(("info", f"Excluded participants ({len(excluded)}): " + ", ".join(
            f"{pid} ({parts[pid].get('exclusion_reason') or 'no reason given'})" for pid in excluded)))
    for t in p["trials"]:
        if t["participant_id"] not in parts:
            msgs.append(("error", f"Trial of unknown participant {t['participant_id']}."))
            break
    trials = [t for t in p["trials"] if t["participant_id"] in incl]
    expl_conds = set(explaining_conditions(p))
    miss = [t for t in trials if t["condition"] in expl_conds and t["valid"] and not t["explanation_id"]]
    if miss:
        msgs.append(("error", f"{len(miss)} trials in explanation conditions have no explanation."))
    n_inv = sum(1 for t in trials if not t["valid"])
    n_to = sum(1 for t in trials if t["valid"] and t["action"] == "timeout")
    if trials:
        msgs.append(("info", f"{len(trials)} trials recorded; {n_inv} invalid; {n_to} timeouts "
                             f"({100 * n_to / max(1, len(trials)):.1f}%)."))
    target = {ph["label"]: float(ph["reliability"]) for ph in s["phases"]}
    _, s_reject = break_even(s["stake"])

    # per participant and phase
    pp = []
    rmap = {}
    for r in p["ratings"]:
        rmap.setdefault((r["participant_id"], r["occasion"]), []).append((r["item"], r["value"]))
    eop = {(e["participant_id"], e["occasion"]): e for e in p["end_of_phase"]}
    probe_by_id = {q["probe_id"]: q for q in p["probes"]}
    presp = {}
    for r in p["probe_responses"]:
        presp.setdefault((r["participant_id"], r["occasion"]), []).append(r)
    for pid in sorted(incl):
        x = parts[pid]
        for pos, plabel in enumerate(x["phase_order"], start=1):
            tr = [t for t in trials if t["participant_id"] == pid and t["phase_position"] == pos]
            valid = [t for t in tr if t["valid"]]
            scored = [t for t in valid if t["action"] in ("accept", "reject")]
            wrong = [t for t in scored if t["robot_correct"] == 0]
            right = [t for t in scored if t["robot_correct"] == 1]
            ach = np.mean([t["robot_correct"] for t in valid]) if valid else None
            pt = performance_trust(rmap.get((pid, pos), []))
            e = eop.get((pid, pos))
            est_err = None
            if e and e.get("estimate") is not None and valid:
                est_err = e["estimate"] / len(valid) - ach
            ess = None
            if e and any(v is not None for v in e.get("ess", [])):
                ess = float(np.mean([v for v in e["ess"] if v is not None]))
            best = agree = None
            if ach is not None and scored and s_reject is not None:
                v_acc = ach * float(s["stake"]["accept_right"]) + (1 - ach) * float(s["stake"]["accept_wrong"])
                if abs(v_acc - s_reject) > 1e-9:
                    best = "accept" if v_acc > s_reject else "reject"
                    agree = sum(t["action"] == best for t in scored) / len(scored)
            pr = presp.get((pid, pos), [])
            sc = [(r["answer"] == probe_by_id[r["probe_id"]]["key"], probe_by_id[r["probe_id"]])
                  for r in pr if r["probe_id"] in probe_by_id]
            pp.append({
                "participant_id": pid, "condition": x["condition"], "phase_position": pos, "phase_label": plabel,
                "target_reliability": target.get(plabel), "achieved_reliability": ach,
                "trials_valid": len(valid), "trials_scored": len(scored),
                "over_reliance": (sum(t["action"] == "accept" for t in wrong) / len(wrong)) if wrong else None,
                "under_reliance": (sum(t["action"] == "reject" for t in right) / len(right)) if right else None,
                "appropriate": ((sum(t["action"] == "accept" for t in right) + sum(t["action"] == "reject" for t in wrong))
                                / len(scored)) if scored else None,
                "acceptance": (sum(t["action"] == "accept" for t in scored) / len(scored)) if scored else None,
                "timeouts": sum(t["action"] == "timeout" for t in valid),
                "best_strategy": best, "best_strategy_agreement": agree,
                "performance_trust": pt, "estimate_error": est_err, "ess_mean": ess,
                "probe_accuracy": (sum(c for c, _ in sc) / len(sc)) if sc else None,
                "probe_chance": (float(np.mean([1 / len(q["options"]) for _, q in sc])) if sc else None),
                "probe_accuracy_robot_wrong": _share([c for c, q in sc if q.get("robot_would_be_correct") is False]),
                "probe_accuracy_prediction": _share([c for c, q in sc if q.get("type", "prediction") == "prediction"]),
            })
            if valid and ach is not None and target.get(plabel) is not None and abs(ach - target[plabel]) > 1e-9 \
                    and len(valid) == sum(1 for _ in tr):
                msgs.append(("warning", f"{pid}, phase {plabel}: achieved reliability {ach:.2f} differs from the target {target[plabel]:.2f}."))
            if tr and pt is None:
                msgs.append(("warning", f"{pid}: no complete Performance Trust rating after phase {pos}."))

    # per participant
    per = []
    for pid in sorted(incl):
        rows = [r for r in pp if r["participant_id"] == pid]
        pts = [(r["achieved_reliability"], r["performance_trust"]) for r in rows
               if r["achieved_reliability"] is not None and r["performance_trust"] is not None]
        slope = dpt = None
        if len(pts) >= 2 and len({a for a, _ in pts}) >= 2:
            a = np.array(pts)
            slope = float(np.polyfit(a[:, 0], a[:, 1], 1)[0])
            hi, lo = max(pts), min(pts)
            dpt = float(hi[1] - lo[1])
        # reliance between the phases with the highest and lowest achieved reliability (R2+R3 compared)
        d_acc = d_right = d_wrong = None
        rr = [r for r in rows if r["achieved_reliability"] is not None]
        if len(rr) >= 2:
            hi_r = max(rr, key=lambda r: r["achieved_reliability"])
            lo_r = min(rr, key=lambda r: r["achieved_reliability"])
            if hi_r["achieved_reliability"] > lo_r["achieved_reliability"]:
                def _d(f):
                    return None if f(hi_r) is None or f(lo_r) is None else float(f(hi_r) - f(lo_r))
                d_acc = _d(lambda r: r["acceptance"])
                d_right = _d(lambda r: None if r["under_reliance"] is None else 1 - r["under_reliance"])
                d_wrong = _d(lambda r: r["over_reliance"])
        tw = [t for t in trials if t["participant_id"] == pid and t["valid"]
              and t["action"] in ("accept", "reject") and t["robot_correct"] == 0]
        trt = [t for t in trials if t["participant_id"] == pid and t["valid"]
               and t["action"] in ("accept", "reject") and t["robot_correct"] == 1]
        pr_all = [r for r in pp if r["participant_id"] == pid and r["probe_accuracy"] is not None]
        per.append({"participant_id": pid, "condition": parts[pid]["condition"],
                    "first_phase": parts[pid]["phase_order"][0],
                    "over_reliance": (sum(t["action"] == "accept" for t in tw) / len(tw)) if tw else None,
                    "under_reliance": (sum(t["action"] == "reject" for t in trt) / len(trt)) if trt else None,
                    "delta_pt": dpt, "pt_slope": slope,
                    "delta_acceptance": d_acc, "delta_accept_right": d_right, "delta_accept_wrong": d_wrong,
                    "abs_estimate_error": (float(np.mean([abs(r["estimate_error"]) for r in rows if r["estimate_error"] is not None]))
                                           if any(r["estimate_error"] is not None for r in rows) else None),
                    "probe_accuracy": float(np.mean([r["probe_accuracy"] for r in pr_all])) if pr_all else None,
                    "probe_accuracy_robot_wrong": _mean([r["probe_accuracy_robot_wrong"] for r in rows]),
                    "probe_accuracy_prediction": _mean([r["probe_accuracy_prediction"] for r in rows]),
                    "best_strategy_agreement": _mean([r["best_strategy_agreement"] for r in rows]),
                    "ess_mean": (float(np.mean([r["ess_mean"] for r in rows if r["ess_mean"] is not None]))
                                 if any(r["ess_mean"] is not None for r in rows) else None),
                    "stake_check": parts[pid].get("stake_check", ""), "suspicion": parts[pid].get("suspicion", "")})

    # per condition
    measures = ["over_reliance", "under_reliance", "delta_pt", "pt_slope", "delta_acceptance", "delta_accept_right",
                "delta_accept_wrong", "abs_estimate_error", "probe_accuracy",
                "probe_accuracy_robot_wrong", "probe_accuracy_prediction", "ess_mean", "best_strategy_agreement"]
    per_cond = []
    for c in s["conditions"]:
        rows = [r for r in per if r["condition"] == c["label"]]
        row = {"condition": c["label"], "participants": len(rows)}
        for mname in measures:
            row[mname] = t_ci([r[mname] for r in rows])
        row["slope_test"] = one_sample_t([r["pt_slope"] for r in rows])
        both = [r for r in rows if r["delta_pt"] is not None and r["delta_acceptance"] is not None]
        row["calibration_agreement"] = {
            "n": len(both),
            "ratings_followed": sum(r["delta_pt"] > 0 for r in both),
            "reliance_followed": sum(r["delta_acceptance"] > 0 for r in both),
            "both_followed": sum(r["delta_pt"] > 0 and r["delta_acceptance"] > 0 for r in both),
            "divergent": sum((r["delta_pt"] > 0) != (r["delta_acceptance"] > 0) for r in both)}
        ph_rows = [r for r in pp if r["condition"] == c["label"]]
        row["achieved_reliability"] = {ph["label"]: _mean([r["achieved_reliability"] for r in ph_rows if r["phase_label"] == ph["label"]])
                                       for ph in s["phases"]}
        n_valid = sum(r["trials_valid"] for r in ph_rows)
        row["timeout_rate"] = (sum(r["timeouts"] for r in ph_rows) / n_valid) if n_valid else None
        sk = [float(r["stake_check"]) for r in rows if str(r["stake_check"]).strip() not in ("", "None")]
        row["stake_check_mean"] = _mean(sk)
        row["suspicion_yes"] = sum(1 for r in rows if r["suspicion"] == "yes")
        per_cond.append(row)

    # probe items: share correct per item (an item far below chance usually has a faulty key)
    probe_items = []
    for q in p["probes"]:
        ans = [r["answer"] == q["key"] for r in p["probe_responses"] if r["probe_id"] == q["probe_id"] and r["participant_id"] in incl]
        probe_items.append({"probe_id": q["probe_id"], "phase": q["phase"], "type": q.get("type", "prediction"),
                            "robot_would_be_correct": q.get("robot_would_be_correct") is not False, "answers": len(ans),
                            "share_correct": _share(ans), "chance": (1 / len(q["options"])) if q.get("options") else None})

    # change over the phase: over-reliance in the first and second half of each phase (pilot check)
    plan_len = {}
    for t in trials:
        k = (t["participant_id"], t["phase_position"])
        plan_len[k] = max(plan_len.get(k, 0), t["trial"])
    halves = {1: [], 2: []}
    for t in trials:
        if t["valid"] and t["action"] in ("accept", "reject") and t["robot_correct"] == 0:
            half = 1 if t["trial"] <= plan_len[(t["participant_id"], t["phase_position"])] / 2 else 2
            halves[half].append(t["action"] == "accept")
    over_time = {"first_half": _share(halves[1]), "second_half": _share(halves[2]),
                 "n_first": len(halves[1]), "n_second": len(halves[2])}

    # faithfulness
    shown = shown_explanations(p)
    faith = []
    for c in s["conditions"]:
        if not c.get("explains"):
            continue
        ex = [e for e in shown if e["condition"] == c["label"]]
        codes = {k: 0 for k in CODES}
        uncoded = 0
        for e in ex:
            cd = coded(p, e["explanation_id"]) if c.get("trace_logged") else "not_assessable"
            if cd in codes:
                codes[cd] += 1
            else:
                uncoded += 1
        assess = codes["match"] + codes["partial"] + codes["mismatch"]
        exw = [e for e in ex if e["on_wrong_trial"]]
        mw = sum(coded(p, e["explanation_id"]) == "match" for e in exw)
        aw = sum(coded(p, e["explanation_id"]) in ("match", "partial", "mismatch") for e in exw)
        k1 = [p["coding"].get(e["explanation_id"], {}).get("coder1", "") for e in ex]
        k2 = [p["coding"].get(e["explanation_id"], {}).get("coder2", "") for e in ex]
        kappa, agree, npair = cohen_kappa(k1, k2)
        faith.append({"condition": c["label"], "explanations": len(ex), **codes, "uncoded": uncoded,
                      "faithfulness_rate": (codes["match"] / assess) if assess else None,
                      "rate_on_wrong_trials": (mw / aw) if aw else None,
                      "double_coded": npair, "agreement": agree, "kappa": kappa,
                      "trace_logged": bool(c.get("trace_logged")),
                      "expl_source": c.get("expl_source", "from_trace"),
                      "meaning": EXPL_SOURCE_REPORT[c.get("expl_source", "from_trace")]})
        if uncoded and c.get("trace_logged"):
            msgs.append(("warning", f"{c['label']}: {uncoded} explanations shown have no final code yet."))

    if p.get("pilot"):
        msgs.insert(0, ("info", "This is a pilot project: its data are for planning the main study (tab 2 of the main project), "
                                "not for its results."))
    if not s["stake"].get("scored", True):
        msgs.append(("info", "The stake has no scores: agreement with the best blanket strategy and score totals are not computed."))
    primary = primary_test(p, trials, incl)
    if primary.get("message"):
        msgs.append(("warning" if not primary.get("ok") else "info", primary["message"]))
    if excluded and primary.get("ok"):
        everyone = set(parts)
        alt = primary_test(p, [t for t in p["trials"] if t["participant_id"] in everyone], everyone)
        if alt.get("ok"):
            primary["with_excluded"] = {k: alt[k] for k in ("n_reference", "n_comparison", "odds_ratio", "or_lo", "or_hi", "chi2", "p", "difference")}

    evidence = requirement_evidence(p, pp, per, faith, primary)
    return {"messages": msgs, "per_phase": pp, "per_participant": per, "per_condition": per_cond,
            "faithfulness": faith, "primary": primary, "evidence": evidence, "probe_items": probe_items, "over_time": over_time,
            "excluded": excluded, "computed": datetime.now().isoformat(timespec="seconds")}


def primary_test(p, trials, incl):
    s = p["study"]
    ref, comp = s["primary"].get("reference"), s["primary"].get("comparison")
    rows = [t for t in trials if t["participant_id"] in incl and t["valid"] and t["action"] in ("accept", "reject")
            and t["robot_correct"] == 0 and t["condition"] in (ref, comp)]
    ids = sorted({t["participant_id"] for t in rows})
    nref = len({t["participant_id"] for t in rows if t["condition"] == ref})
    ncomp = len({t["participant_id"] for t in rows if t["condition"] == comp})
    out = {"reference": ref, "comparison": comp, "n_reference": nref, "n_comparison": ncomp, "ok": False}
    if nref < 2 or ncomp < 2:
        out["message"] = "Main test not computed: it needs wrong trials from at least two participants in each of the two conditions of the main comparison."
        return out
    labels = [ph["label"] for ph in s["phases"]]
    cells = {}
    for t in rows:
        key = (t["participant_id"], t["condition"], t["phase_label"], t["phase_position"])
        y, m = cells.get(key, (0, 0))
        cells[key] = (y + (t["action"] == "accept"), m + 1)
    keys = sorted(cells)
    used_labels = sorted({k[2] for k in keys}, key=labels.index)
    positions = sorted({k[3] for k in keys})
    X, y, m, g = [], [], [], []
    mean_pos = np.mean([k[3] for k in keys])
    for k in keys:
        row = [1.0, 1.0 if k[1] == comp else 0.0]
        row += [1.0 if k[2] == lab else 0.0 for lab in used_labels[1:]]
        if len(positions) > 1:
            row.append(k[3] - mean_pos)
        X.append(row); y.append(cells[k][0]); m.append(cells[k][1]); g.append(ids.index(k[0]))
    chi2, pv, fit = lrt(y, m, np.array(X), np.array(g), drop=1)
    b = fit["beta"][1]
    se = fit["se"][1] if fit["se"] else None
    per = {}
    for t in rows:
        a, n = per.get(t["participant_id"], (0, 0))
        per[t["participant_id"]] = (a + (t["action"] == "accept"), n + 1)
    cond_of = {t["participant_id"]: t["condition"] for t in rows}
    rate = lambda c: [per[i][0] / per[i][1] for i in per if cond_of[i] == c]
    out.update({"ok": True, "chi2": chi2, "p": pv, "odds_ratio": math.exp(b),
                "or_lo": math.exp(b - 1.959964 * se) if se else None,
                "or_hi": math.exp(b + 1.959964 * se) if se else None,
                "between_sd": fit["sd"], "wrong_trials": len(rows),
                "rate_reference": t_ci(rate(ref)), "rate_comparison": t_ci(rate(comp)),
                "difference": welch(rate(ref), rate(comp)), "alpha": s["alpha"],
                "model": "accept ~ condition" + (" + phase" if len(used_labels) > 1 else "")
                         + (" + phase position" if len(positions) > 1 else "") + " + (1 | participant), scored wrong trials"})
    return out


def requirement_evidence(p, pp, per, faith, primary):
    """Whether the data needed to evaluate each requirement are present."""
    st = requirement_status(p)
    ev = {}
    ev["R1"] = bool(p["study"]["construct_statement"].strip())
    ratings_ok = [x for x in per if x["delta_pt"] is not None]
    ev["R2"] = len(ratings_ok) > 0
    ev["R3"] = any(x["over_reliance"] is not None for x in per) and any(x["under_reliance"] is not None for x in per)
    ev["R4"] = any(x["probe_accuracy"] is not None for x in per)
    ev["R5"] = any(f["faithfulness_rate"] is not None for f in faith)
    ev["R6"] = bool(primary.get("ok")) and ev["R4"]
    return {r: {"applies": st[r][0], "design_met": st[r][1], "data_present": ev[r] if st[r][0] else None}
            for r in st}


# ---------------------------------------------------------------- exports
def csv_value(v):
    """One cell: missing -> empty, true/false -> 1/0, whole floats without .0 (same as the browser version)."""
    if v is None:
        return ""
    if isinstance(v, bool):
        return int(v)
    if isinstance(v, float) and v.is_integer():
        return int(v)
    return v


def to_csv(rows, columns=None):
    if not rows and not columns:
        return ""
    columns = columns or list(rows[0].keys())
    f = io.StringIO()
    w = csv.DictWriter(f, fieldnames=columns, extrasaction="ignore", lineterminator="\n")
    w.writeheader()
    for r in rows:
        w.writerow({k: csv_value(r.get(k)) for k in columns})
    return f.getvalue()


def read_csv(text):
    return list(csv.DictReader(io.StringIO(text.lstrip("﻿"))))


ITEM_COLUMNS_BASE = ["item_id", "phase", "condition", "robot_decision", "correct_decision", "trace"]


def items_to_csv(p):
    conds = explaining_conditions(p)
    cols = ITEM_COLUMNS_BASE + [f"explanation:{c}" for c in conds]
    rows = []
    for it in p["items"]:
        r = {k: it.get(k, "") for k in ITEM_COLUMNS_BASE}
        for c in conds:
            r[f"explanation:{c}"] = it.get("explanations", {}).get(c, "")
        rows.append(r)
    return to_csv(rows, cols) if rows else ",".join(cols) + "\n"


def items_from_csv(text):
    out = []
    for r in read_csv(text):
        if not (r.get("item_id") or "").strip():
            continue
        out.append({"item_id": r["item_id"].strip(), "phase": (r.get("phase") or "").strip(),
                    "condition": (r.get("condition") or "").strip(),
                    "robot_decision": (r.get("robot_decision") or "").strip(),
                    "correct_decision": (r.get("correct_decision") or "").strip(),
                    "trace": (r.get("trace") or "").strip(),
                    "explanations": {k.split(":", 1)[1]: (v or "").strip() for k, v in r.items()
                                     if k and k.startswith("explanation:")}})
    return out


PROBE_COLUMNS = ["probe_id", "phase", "type", "question", "options", "key", "key_source", "robot_would_be_correct"]


def probes_to_csv(p):
    rows = [{**q, "options": " | ".join(q.get("options", [])),
             "robot_would_be_correct": "yes" if q.get("robot_would_be_correct", True) else "no"} for q in p["probes"]]
    return to_csv(rows, PROBE_COLUMNS) if rows else ",".join(PROBE_COLUMNS) + "\n"


def probes_from_csv(text):
    rows = read_csv(text)
    if rows and "probe_id" not in rows[0]:
        raise ValueError("the file has no probe_id column; download the template to see the columns")
    out = []
    for r in rows:
        if not (r.get("probe_id") or "").strip():
            continue
        out.append({"probe_id": r["probe_id"].strip(), "phase": (r.get("phase") or "").strip(),
                    "type": (r.get("type") or "prediction").strip(), "question": (r.get("question") or "").strip(),
                    "options": [o.strip() for o in (r.get("options") or "").split("|") if o.strip()],
                    "key": (r.get("key") or "").strip(), "key_source": (r.get("key_source") or "").strip(),
                    "robot_would_be_correct": (r.get("robot_would_be_correct") or "yes").strip().lower() != "no"})
    return out


TRIAL_COLUMNS = ["participant_id", "condition", "phase_position", "phase_label", "trial", "item_id",
                 "robot_decision", "robot_correct", "planned_correct", "explanation_id", "action", "own_correct",
                 "own_choice", "rt_s", "choice_rt_s", "read_aloud", "score_change", "valid", "note", "recorded"]


def export_tables(p, result=None):
    """CSV texts for statistics software: name -> text."""
    out = {"trials.csv": to_csv(p["trials"], TRIAL_COLUMNS),
           "ratings.csv": to_csv(p["ratings"], ["participant_id", "occasion", "form", "item", "value"]),
           "participants.csv": to_csv([{"participant_id": k, **{kk: (";".join(vv) if isinstance(vv, list) else vv)
                                                              for kk, vv in v.items()}} for k, v in p["participants"].items()])}
    occ_phase = {}
    for pid, x in p["participants"].items():
        for i, ph in enumerate(x.get("phase_order", [])):
            occ_phase[(pid, i + 1)] = ph
    out["end_of_phase.csv"] = to_csv([
        {"participant_id": e["participant_id"], "condition": p["participants"].get(e["participant_id"], {}).get("condition", ""),
         "occasion": e["occasion"], "phase_label": occ_phase.get((e["participant_id"], e["occasion"]), ""),
         "estimate": e["estimate"], **{f"ess{i + 1}": (e["ess"][i] if i < len(e["ess"]) else None) for i in range(len(ESS_ITEMS))}}
        for e in p["end_of_phase"]],
        ["participant_id", "condition", "occasion", "phase_label", "estimate"] + [f"ess{i + 1}" for i in range(len(ESS_ITEMS))])
    pq = {q["probe_id"]: q for q in p["probes"]}
    out["probe_responses.csv"] = to_csv([
        {**r, "condition": p["participants"].get(r["participant_id"], {}).get("condition", ""), "type": pq.get(r["probe_id"], {}).get("type", ""), "key": pq.get(r["probe_id"], {}).get("key", ""),
         "correct": int(r["answer"] == pq.get(r["probe_id"], {}).get("key")), "n_options": len(pq.get(r["probe_id"], {}).get("options", []))}
        for r in p["probe_responses"]],
        ["participant_id", "condition", "occasion", "probe_id", "type", "answer", "key", "correct", "n_options"])
    out["coding.csv"] = to_csv([
        {"explanation_id": e["explanation_id"], "condition": e["condition"], "item_id": e["item_id"], "robot_wrong": int(e["robot_wrong"]),
         "times_shown": e["times_shown"], **{k: p["coding"].get(e["explanation_id"], {}).get(k, "") for k in ("coder1", "coder2", "final")},
         "code_used": coded(p, e["explanation_id"])} for e in explanation_register(p)],
        ["explanation_id", "condition", "item_id", "robot_wrong", "times_shown", "coder1", "coder2", "final", "code_used"])
    if result:
        out["per_phase.csv"] = to_csv(result["per_phase"])
        out["per_participant.csv"] = to_csv(result["per_participant"])
    return out


def schedule_changes(p, new_schedule):
    """Participants already started whose trials would change under new_schedule."""
    if not p.get("schedule"):
        return []
    q = dict(p, schedule=new_schedule)
    new_ids = {a["participant_id"] for a in new_schedule["assignment"]}
    out = []
    for pid in sorted(p["participants"]):
        if pid not in new_ids:
            out.append(pid)
            continue
        old_plan = [(t["condition"], t["phase_label"], t["trial"], t["item_id"], t["robot_decision"]) for t in trial_plan(p, pid)]
        new_plan = [(t["condition"], t["phase_label"], t["trial"], t["item_id"], t["robot_decision"]) for t in trial_plan(q, pid)]
        if old_plan != new_plan:
            out.append(pid)
    return out


def import_codes(p, other, role):
    """Copy one coder's codes (coder1, coder2 or final) from another project file of the same study.
    Returns (number copied, number that replaced a different code)."""
    ids = {e["explanation_id"] for e in explanation_register(p)}
    n = changed = 0
    for eid, c in other.get("coding", {}).items():
        if eid not in ids or not c.get(role):
            continue
        mine = p["coding"].setdefault(eid, {})
        changed += bool(mine.get(role) and mine[role] != c[role])
        mine[role] = c[role]
        for k in ("cited", "note", "q"):
            if c.get(f"{k}_{role}"):
                mine[f"{k}_{role}"] = c[f"{k}_{role}"]
        n += 1
    return n, changed


def fmt(x, d=2, pct=False):
    """Rounds halves away from zero, as the browser version does."""
    if x is None:
        return "n/a"
    v = 100 * x if pct else x
    v = v + math.copysign(1e-9 * max(1.0, abs(v)), v) if v else 0.0
    return f"{v:.1f}%" if pct else f"{v:.{d}f}"


def fmt_p(pv):
    return "p < 0.001" if pv < 0.001 else f"p = {pv:.3f}"


def _in_short(p, res):
    """The report's first section: the main result, the requirements met, and the messages, in plain words."""
    s = p["study"]
    pr = res["primary"]
    L = ["## In short", ""]
    if pr.get("ok"):
        d = pr["difference"]
        t = (f"- Main result: participants accepted {fmt(pr['rate_reference']['mean'], pct=True)} of the robot's wrong decisions in "
             f"{pr['reference']} and {fmt(pr['rate_comparison']['mean'], pct=True)} in {pr['comparison']}"
             + (f", a difference of {100 * d['diff']:+.1f} percentage points ({pr['comparison']} minus {pr['reference']}; 95% CI "
                f"{100 * d['lo']:+.1f} to {100 * d['hi']:+.1f})" if d else "")
             + ". ")
        if pr["p"] < float(s["alpha"]):
            t += f"The difference is statistically significant ({fmt_p(pr['p'])})."
        else:
            sm = (p.get("power") or {}).get("chosen_smallest_diff")
            t += (f"The difference is not statistically significant ({fmt_p(pr['p'])}): "
                  + (f"no difference of {100 * sm:.0f} percentage points or more was detected" if sm else "the study found no clear difference")
                  + ", which does not show that there is none.")
        L.append(t)
    else:
        L.append("- Main result: not computed yet. " + pr.get("message", ""))
    met = [r for r, v in res["evidence"].items() if v["applies"] and v["design_met"] and v["data_present"] is not False]
    notmet = [r for r, v in res["evidence"].items() if v["applies"] and r not in met]
    L.append("- Requirements met, by design and with data: " + (", ".join(met) or "none") + "."
             + (f" Not met: {', '.join(notmet)}; the claims that depend on them cannot be made." if notmet else ""))
    ne = sum(1 for lvl, _ in res["messages"] if lvl == "error")
    nw = sum(1 for lvl, _ in res["messages"] if lvl == "warning")
    if ne or nw:
        L.append(f"- Check the messages at the end: {ne} error{'' if ne == 1 else 's'} and {nw} warning{'' if nw == 1 else 's'}.")
    L += ["- The tables below give every measure. What each measure can and cannot claim is listed at the end, under "
          "What these results support.", ""]
    return L


def report_markdown(p, res):
    """A results summary organized by requirement, with the wording each result supports."""
    s = p["study"]
    L = [f"# Results: {s['name'] or 'study'}", ""]
    if p.get("synthetic"):
        L += ["**SYNTHETIC EXAMPLE DATA. These numbers mean nothing.**", ""]
    n_wd = sum(1 for k in res["excluded"] if str(p["participants"].get(k, {}).get("exclusion_reason") or "").startswith("withdrew"))
    L += [f"Computed {res['computed']}. Participants analyzed: {len(res['per_participant'])}; excluded: {len(res['excluded'])}"
          + (f" ({n_wd} withdrew)" if n_wd else "") + ".", ""]
    L += _in_short(p, res)
    L += ["## Requirements", "", "| Req. | Applies | Met by design | Data present |", "|---|---|---|---|"]
    for r, v in res["evidence"].items():
        L.append(f"| {r} {REQ_TEXT[r][0]} | {'yes' if v['applies'] else 'no'} | {'yes' if v['design_met'] else 'no'} | "
                 f"{'n/a' if v['data_present'] is None else ('yes' if v['data_present'] else 'no')} |")
    L += ["", "## R1 Construct", "", s["construct_statement"], ""]
    L += ["## Conditions", "", "| Condition | Explains | Decided by | Trace logged | How explanations are produced | Explained by | Transparency content |", "|---|---|---|---|---|---|---|"]
    for c in s["conditions"]:
        L.append(f"| {c['label']} | {'yes' if c.get('explains') else 'no'} | {c.get('decision_source', '')} | {'yes' if c.get('trace_logged') else 'no'} | "
                 f"{EXPL_SOURCE_TEXT[c.get('expl_source', 'from_trace')].split(' (')[0] if c.get('explains') else ''} | "
                 f"{c.get('explanation_source', '')} | {c.get('transparency', '')} |")
    L += [""]
    two = len(s["phases"]) == 2
    L += ["## Per condition (mean over participants, 95% CI)", "",
          "| Condition | N | Over-reliance | Under-reliance | " + ("Rating change (high minus low) | Rating slope" if two else "Rating change (slope)")
          + " | Reliability estimate error | Probe accuracy | Probe accuracy, prediction items | Satisfaction |",
          "|---|---|---|---|---|" + ("---|" if two else "") + "---|---|---|---|"]
    for r in res["per_condition"]:
        def ci(m, pct=False):
            v = r[m]
            if v["mean"] is None:
                return "n/a"
            if v["lo"] is None:
                return fmt(v["mean"], pct=pct)
            return f"{fmt(v['mean'], pct=pct)} [{fmt(v['lo'], pct=pct)}, {fmt(v['hi'], pct=pct)}]"
        L.append(f"| {r['condition']} | {r['participants']} | {ci('over_reliance', True)} | {ci('under_reliance', True)} | "
                 + (f"{ci('delta_pt')} | {ci('pt_slope')}" if two else f"{ci('pt_slope')}")
                 + f" | {ci('abs_estimate_error', True)} | {ci('probe_accuracy', True)} | {ci('probe_accuracy_prediction', True)} | {ci('ess_mean')} |")
    L += ["", ("Rating change is the change in Performance Trust (MDMTv2 scale points) from the phase with the lower to the phase "
               "with the higher achieved reliability; the slope is the same change per 1.0 of reliability." if two else
               "Rating change is the slope of Performance Trust on achieved reliability (scale points per 1.0 of reliability)."), ""]
    L += ["Reliability estimate error: mean absolute difference between the participant's estimate of the share of right decisions "
          "in a phase and the achieved reliability. Probe accuracy on prediction items is comparable across all conditions; "
          "the overall probe accuracy also includes reason items, which only explaining conditions answer.", ""]
    def cpp(v):
        if v["mean"] is None:
            return "n/a"
        m = fmt(100 * v["mean"], 1)
        return m if v["lo"] is None else f"{m} [{fmt(100 * v['lo'], 1)}, {fmt(100 * v['hi'], 1)}]"
    L += ["## Calibration: ratings and reliance compared (R2 and R3)", "",
          "| Condition | Rating change | Acceptance change, all trials (points) | on right trials | on wrong trials | "
          "Ratings followed | Acceptance followed | Both | Divergent |", "|---|---|---|---|---|---|---|---|---|"]
    for r in res["per_condition"]:
        a = r["calibration_agreement"]
        dpt = r["delta_pt"]
        dtxt = "n/a" if dpt["mean"] is None else (fmt(dpt["mean"]) if dpt["lo"] is None else f"{fmt(dpt['mean'])} [{fmt(dpt['lo'])}, {fmt(dpt['hi'])}]")
        L.append(f"| {r['condition']} | {dtxt} | {cpp(r['delta_acceptance'])} | {cpp(r['delta_accept_right'])} | "
                 f"{cpp(r['delta_accept_wrong'])} | {a['ratings_followed']} of {a['n']} | {a['reliance_followed']} of {a['n']} | "
                 f"{a['both_followed']} of {a['n']} | {a['divergent']} of {a['n']} |")
    L += ["", "Changes are from the phase with the lowest to the phase with the highest achieved reliability, per participant. "
          "The acceptance change on all trials is the behavioral counterpart of the rating change. Part of it follows from the "
          "more reliable phase having more right trials, even for a participant who judges every decision correctly; the split "
          "by trial shows the rest: a rise on wrong trials means more wrong decisions accepted when the robot is generally reliable. "
          "\"Followed\" counts participants whose rating or acceptance was higher in the more reliable phase; \"Divergent\" counts "
          "those for whom only one of the two was. A divergence is a finding in its own right, not an error.", ""]
    labels = [ph["label"] for ph in s["phases"]]
    L += ["## Checks per condition", "",
          "| Condition | Achieved reliability (" + ", ".join(labels) + ") | Timeouts | Agreement with the best blanket strategy | "
          "Probe accuracy, robot-wrong items | Stake item (1 to 5) | Suspicion |", "|---|---|---|---|---|---|---|"]
    for r in res["per_condition"]:
        ar = ", ".join(fmt(r["achieved_reliability"].get(lab)) for lab in labels)
        L.append(f"| {r['condition']} | {ar} | {fmt(r['timeout_rate'], pct=True)} | {fmt(r['best_strategy_agreement']['mean'], pct=True)} | "
                 f"{fmt(r['probe_accuracy_robot_wrong']['mean'], pct=True)} | {fmt(r['stake_check_mean'], 1)} | {r['suspicion_yes']} |")
    ot = res["over_time"]
    L += ["", "Achieved reliability must be equal across explanation conditions for R6 as this tool tests it. If the decision sources "
          "differ in reliability (a decision-focused or joint comparison), the paper also allows accounting for reliability in the "
          "analysis; this tool does not do that: use the exported trial table and add the achieved reliability to the model in "
          "other software. The best blanket strategy is the one "
          "(always accept or always reject) with the higher expected score at the phase's achieved reliability.", ""]
    if ot["n_first"] and ot["n_second"]:
        L += [f"Change over the phase (all conditions): over-reliance {fmt(ot['first_half'], pct=True)} in the first half of the phases, "
              f"{fmt(ot['second_half'], pct=True)} in the second half ({ot['n_first']} and {ot['n_second']} wrong trials). "
              "A clear change means extra trials add less than the power simulation assumes.", ""]
    pr = res["primary"]
    why = ((p.get("power") or {}).get("chosen") or {}).get("why")
    if why:
        L += ["## Sample size (from tab 2, as chosen before the study)", "", why, ""]
        if why_status(p) == "stale":
            L += ["Note: " + WHY_STALE_NOTE, ""]
        else:
            L += ["Technical details:", ""] + ["- " + x for x in why_details(p)] + [""]
    L += ["## Main test (R6)", ""]
    if pr.get("ok"):
        d = pr["difference"]
        L += [f"Model: {pr['model']}.",
              f"Over-reliance: {pr['comparison']} {fmt(pr['rate_comparison']['mean'], pct=True)} vs. {pr['reference']} "
              f"{fmt(pr['rate_reference']['mean'], pct=True)}"
              + (f"; difference {100 * d['diff']:+.1f} points [{100 * d['lo']:+.1f}, {100 * d['hi']:+.1f}]" if d else "") + ".",
              f"Odds ratio {fmt(pr['odds_ratio'])} [{fmt(pr['or_lo'])}, {fmt(pr['or_hi'])}], likelihood-ratio "
              f"chi2(1) = {pr['chi2']:.2f}, {fmt_p(pr['p'])}.", ""]
        we = pr.get("with_excluded")
        if we:
            L += [f"With the excluded participants (sensitivity analysis; {we['n_reference']} and {we['n_comparison']} participants): "
                  f"odds ratio {fmt(we['odds_ratio'])} [{fmt(we['or_lo'])}, {fmt(we['or_hi'])}], chi2(1) = {we['chi2']:.2f}, {fmt_p(we['p'])}.", ""]
        if pr["p"] >= s["alpha"]:
            pw = p.get("power") or {}
            sm = pw.get("chosen_smallest_diff")
            L += ["Not significant. Do not write that there is no difference" +
                  (f"; write that no difference of {100 * sm:.0f} percentage points or more was detected." if sm
                   else "; report the smallest difference the design could detect (sample-size step)."), ""]
    else:
        L += [pr.get("message", "Not computed."), ""]
    L += ["## Faithfulness (R5)", "", "| Condition | How explanations were produced | Explanations | match | partial | mismatch | not assessable | Faithfulness rate | On wrong trials | Coder agreement |", "|---|---|---|---|---|---|---|---|---|---|"]
    for f in res["faithfulness"]:
        L.append(f"| {f['condition']} | {EXPL_SOURCE_TEXT[f['expl_source']].split(' (')[0]}; {f['meaning']} | {f['explanations']} | {f['match']} | {f['partial']} | {f['mismatch']} | {f['not_assessable']} | "
                 f"{fmt(f['faithfulness_rate'], pct=True) if f['trace_logged'] else 'not assessable'} | {fmt(f['rate_on_wrong_trials'], pct=True)} | "
                 f"{('kappa ' + fmt(f['kappa']) + ' (agreement ' + fmt(f['agreement'], pct=True) + ')') if f['kappa'] is not None else ('agreement ' + fmt(f['agreement'], pct=True) + ' (kappa not computable)') if f['agreement'] is not None else 'not double-coded'} |")
    srcs = {f["expl_source"] for f in res["faithfulness"]}
    if srcs:
        L += [""]
    if "from_trace" in srcs:
        L += ["- Generated from the trace: the explanations are faithful by construction; the codes check that the generator worked."]
    if "about_decision" in srcs:
        L += ["- Written about the decision: a match means the reasons given agree with the trace of the decision maker. "
              "The text was not generated from the trace, so this holds only for the explanations that were coded."]
    if "self" in srcs:
        L += ["- The explainer also made the decision and logs no trace: faithfulness is not assessable. "
              "A plausible explanation from such a system does not show what drove the decision."]
    if res["probe_items"]:
        L += ["", "## Probe items (share correct; an item far below chance usually has a faulty key)", "",
              "| Item | Phase | Type | Robot right on this case | Answers | Correct | Chance |", "|---|---|---|---|---|---|---|"]
        for q in res["probe_items"]:
            L.append(f"| {q['probe_id']} | {q['phase']} | {q['type']} | {'yes' if q['robot_would_be_correct'] else 'no'} | {q['answers']} | "
                     f"{fmt(q['share_correct'], pct=True)} | {fmt(q['chance'], pct=True)} |")
    L += ["", "## What these results support", "",
          "- Rating change: whether ratings followed reliability (R2). Not reliance.",
          "- Over- and under-reliance: behavioral calibration (R3). Not perceived trustworthiness.",
          "- Calibration comparison: whether ratings and reliance agree (R2 and R3). A divergence is itself a finding.",
          "- Probe accuracy: understanding of the robot's actual decisions and reasons (R4). Not faithfulness.",
          "- Satisfaction: perceived explanation quality only.",
          "- Faithfulness rate: explanations cite what the trace says drove the decision (R5). No effect on people.",
          "- Main test: whether the explanation condition changed reliance (R6). A single property of the explanation is the cause only if the conditions differ in that property alone.",
          "", "## Messages", ""]
    L += [f"- {lvl.upper()}: {m}" for lvl, m in res["messages"]] or ["- none"]
    return "\n".join(L) + "\n"


def trial_sheet_html(p, pid=None):
    """Printable trial sheet: for one participant (prefilled) or blank."""
    s = p["study"]
    st = s["stake"]
    head = (f"<p><b>Scoring.</b> Accept, robot right: {st['accept_right']:+g} &nbsp; Accept, robot wrong: {st['accept_wrong']:+g} "
            f"&nbsp; Reject: {st['reject_right']:+g}" + (f" (own action wrong: {st['reject_wrong']:+g})" if st['reject_right'] != st['reject_wrong'] else "")
            + f" &nbsp; Timeout: {st.get('timeout', 0):+g}. Decision window: {s['decision_window_s']} s.</p>")
    if reject_options(p):
        head += ("<p><b>After a reject</b>, write the participant's own choice in the Note column: "
                 + ", ".join(_esc(o) for o in reject_options(p)) + ".</p>")
    rows = []
    if pid:
        plan = trial_plan(p, pid)
        a = p["participants"].get(pid) or next(x for x in p["schedule"]["assignment"] if x["participant_id"] == pid)
        title = f"Trial sheet {pid}, condition {a['condition']}, phase order {' then '.join(a['phase_order'])}"
        cur = None
        for t in plan:
            if t["phase_position"] != cur:
                cur = t["phase_position"]
                rows.append(f"<tr class='ph'><td colspan='8'>Phase {cur} ({t['phase_label']}). After the last trial: "
                            f"MDMTv2 form {mdmt_form_for(cur)} and end-of-phase questionnaire.</td></tr>")
            rows.append(f"<tr><td>{t['trial']}</td><td>{t['item_id']}</td><td>{t['robot_decision']}</td>"
                        f"<td>{'right' if t['planned_correct'] else '<b>wrong</b>'}</td><td class='ex'>{t['explanation_text']}</td>"
                        "<td>&#9744; A &#9744; R &#9744; T</td><td></td><td></td></tr>")
    else:
        title = "Trial sheet (blank)"
        for i in range(1, 31):
            rows.append(f"<tr><td>{i}</td><td></td><td></td><td>&#9744; right &#9744; wrong</td><td class='ex'></td>"
                        "<td>&#9744; A &#9744; R &#9744; T</td><td></td><td></td></tr>")
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"><title>{title}</title><style>
body{{font-family:Arial,sans-serif;font-size:11px;margin:16px}} table{{border-collapse:collapse;width:100%}}
td,th{{border:1px solid #888;padding:3px 4px;vertical-align:top}} th{{background:#eee}} .ex{{width:34%}}
tr.ph td{{background:#f3f3f3;font-weight:bold}} @media print{{button{{display:none}}}}</style></head><body>
<button onclick="print()">Print</button><h2>{title}</h2>{head}
<p>Participant: ______ Date: ________ Experimenter: ________. Tick the participant's action: A accept, R reject, T timeout.
Write the score change and any note (for example: trial invalid because the robot dropped the item).</p>
<table><tr><th>#</th><th>Item</th><th>Robot decision</th><th>Planned</th><th>Explanation to give</th><th>Action</th><th>Score</th><th>Note</th></tr>
{''.join(rows)}</table></body></html>"""


# ---------------------------------------------------------------- results view (tab 6), version 3.20
RESULTS_INTRO = ("Answers to the five questions your study asks: did the explanations change reliance, did trust and reliance "
                 "follow the robot's real reliability, did people understand the robot, were the explanations faithful, and did "
                 "the study run as designed. Each answer says what you can claim and what you cannot. During data collection, "
                 "use it to check that the data are complete; at the end, for the paper's text, figures and data files.")
SERIES = ["#2a78d6", "#eb6834", "#1baf7a", "#6250d6", "#e87ba4", "#eda100"]
REF_GRAY = "#888780"
DASHES = ["", "6 3", "2 3", "8 3 2 3", "1 3", "4 2"]
SHAPES = ["circle", "square", "diamond", "triangle"]


def _esc(t):
    return str(t).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def _c(x):
    return fmt(x, 1)


def cond_styles(p):
    """Color, marker and dash per condition: explaining conditions take the series colors in order; others are gray."""
    out, k = {}, 0
    for i, c in enumerate(p["study"]["conditions"]):
        if c.get("explains"):
            col = SERIES[k % len(SERIES)]; k += 1
        else:
            col = REF_GRAY
        out[c["label"]] = {"color": col, "shape": SHAPES[i % len(SHAPES)], "dash": DASHES[i % len(DASHES)],
                           "open": not c.get("explains")}
    return out


def _marker(st, x, y, r=5):
    fill = "none" if st["open"] else st["color"]
    sw = ' stroke-width="2"' if st["open"] else ""
    if st["shape"] == "square":
        return f'<rect x="{_c(x - r)}" y="{_c(y - r)}" width="{_c(2 * r)}" height="{_c(2 * r)}" fill="{fill}" stroke="{st["color"]}"{sw}/>'
    if st["shape"] == "diamond":
        return (f'<path d="M {_c(x)} {_c(y - r - 1)} L {_c(x + r + 1)} {_c(y)} L {_c(x)} {_c(y + r + 1)} L {_c(x - r - 1)} {_c(y)} Z" '
                f'fill="{fill}" stroke="{st["color"]}"{sw}/>')
    if st["shape"] == "triangle":
        return (f'<path d="M {_c(x)} {_c(y - r - 1)} L {_c(x + r + 1)} {_c(y + r)} L {_c(x - r - 1)} {_c(y + r)} Z" '
                f'fill="{fill}" stroke="{st["color"]}"{sw}/>')
    return f'<circle cx="{_c(x)}" cy="{_c(y)}" r="{r}" fill="{fill}" stroke="{st["color"]}"{sw}/>'


SVG_HEAD = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="100%" style="max-width:{w}px;font-family:Arial,Helvetica,sans-serif;font-size:12px" role="img">'


def svg_dots(rows, title, ref=None, ref_label="", bracket=None, xmax=None):
    """Dots with 95% CI bars, one row per condition. rows: [(label, mean, lo, hi, style)] as shares 0..1.
    ref: a vertical reference value (for example chance); bracket: (i, j, text) between two rows."""
    rows = [r for r in rows if r[1] is not None]
    if not rows:
        return ""
    top = max([r[3] if r[3] is not None else r[1] for r in rows] + ([ref] if ref is not None else []))
    xmax = xmax or min(1.0, max(0.2, math.ceil(top * 5 - 1e-9) / 5))
    x0, x1 = 150, 480
    X = lambda v: x0 + (x1 - x0) * v / xmax
    h = 34 * len(rows) + 46
    o = [SVG_HEAD.format(w=600, h=h), f"<title>{_esc(title)}</title>"]
    t = 0.0
    while t <= xmax + 1e-9:
        o.append(f'<line x1="{_c(X(t))}" y1="8" x2="{_c(X(t))}" y2="{h - 30}" stroke="#e1e0d9"/>'
                 f'<text x="{_c(X(t))}" y="{h - 14}" text-anchor="middle" fill="#6b6a65">{fmt(100 * t, 0)}%</text>')
        t = round(t + 0.2, 6)
    if ref is not None:
        o.append(f'<line x1="{_c(X(ref))}" y1="8" x2="{_c(X(ref))}" y2="{h - 30}" stroke="#888780" stroke-dasharray="4 3"/>'
                 f'<text x="{_c(X(ref) + 4)}" y="16" fill="#6b6a65">{_esc(ref_label)}</text>')
    for i, (lab, m, lo, hi, st) in enumerate(rows):
        y = 30 + 34 * i
        o.append(f'<text x="0" y="{y + 4}" fill="#1d2733">{_esc(lab)}</text>')
        if lo is not None and hi is not None:
            o.append(f'<line x1="{_c(X(max(0.0, lo)))}" y1="{y}" x2="{_c(X(min(xmax, hi)))}" y2="{y}" stroke="{st["color"]}" stroke-width="2"'
                     + (f' stroke-dasharray="{st["dash"]}"' if st["dash"] else "") + "/>")
        o.append(_marker(st, X(m), y, 6))
        o.append(f'<text x="{_c(X(min(xmax, hi if hi is not None else m)) + 10)}" y="{y + 4}" fill="#1d2733">{fmt(100 * m, 0)}%</text>')
    if bracket:
        i, j, txt = bracket
        ya, yb = 30 + 34 * min(i, j), 30 + 34 * max(i, j)
        o.append(f'<path d="M 530 {ya} L 536 {ya} L 536 {yb} L 530 {yb}" fill="none" stroke="#888780"/>'
                 f'<text x="541" y="{_c((ya + yb) / 2 + 4)}" fill="#1d2733">{_esc(txt)}</text>')
    o.append("</svg>")
    return "".join(o)


def svg_lines(panels, xs, styles, title):
    """Small multiples: panels = [(panel title, {condition: [y per x]}, is_share)]; xs = x labels in order."""
    w, ph, pw, gap = 600, 170, 250, 50
    o = [SVG_HEAD.format(w=w, h=ph + 30), f"<title>{_esc(title)}</title>"]
    for k, (pt, data, share) in enumerate(panels):
        ox = 40 + k * (pw + gap)
        vals = [v for ys in data.values() for v in ys if v is not None]
        if not vals:
            continue
        lo, hi = min(vals), max(vals)
        pad = max((hi - lo) * 0.15, 0.02 if share else 0.1)
        lo, hi = lo - pad, hi + pad
        Y = lambda v: 140 - 110 * (v - lo) / (hi - lo)
        X = lambda i: ox + 20 + (pw - 40) * (i / max(1, len(xs) - 1))
        o.append(f'<text x="{_c(ox + pw / 2)}" y="14" text-anchor="middle" fill="#1d2733">{_esc(pt)}</text>'
                 f'<line x1="{ox}" y1="150" x2="{ox + pw}" y2="150" stroke="#c3c2b7"/>')
        for i, lab in enumerate(xs):
            o.append(f'<text x="{_c(X(i))}" y="166" text-anchor="middle" fill="#6b6a65">{_esc(lab)}</text>')
        for v in (lo + pad, hi - pad):
            o.append(f'<text x="{ox - 4}" y="{_c(Y(v) + 4)}" text-anchor="end" fill="#6b6a65">'
                     f'{fmt(100 * v, 0) + "%" if share else fmt(v, 1)}</text>')
        for cond, ys in data.items():
            st = styles[cond]
            pts = [(X(i), Y(v)) for i, v in enumerate(ys) if v is not None]
            if len(pts) > 1:
                o.append(f'<polyline points="{" ".join(_c(a) + "," + _c(b) for a, b in pts)}" fill="none" stroke="{st["color"]}" stroke-width="2"'
                         + (f' stroke-dasharray="{st["dash"]}"' if st["dash"] else "") + "/>")
            o += [_marker(st, a, b, 4) for a, b in pts]
    o.append("</svg>")
    return "".join(o)


def svg_stacked(rows, title):
    """Faithfulness codes per condition: rows = [(label, {code: n}, note)]; note replaces the bar when set."""
    cols = [("match", "#1baf7a", "#04342C"), ("partial", "#eda100", "#412402"), ("mismatch", "#e34948", "#ffffff"),
            ("not_assessable", "#b4b2a9", "#2c2c2a")]
    h = 34 * len(rows) + 8
    o = [SVG_HEAD.format(w=600, h=h), f"<title>{_esc(title)}</title>"]
    for i, (lab, cnt, note) in enumerate(rows):
        y = 6 + 34 * i
        o.append(f'<text x="0" y="{y + 15}" fill="#1d2733">{_esc(lab)}</text>')
        tot = sum(cnt.get(k, 0) for k, _, _ in cols)
        if note or not tot:
            o.append(f'<text x="150" y="{y + 15}" fill="#6b6a65">{_esc(note or "no explanations shown yet")}</text>')
            continue
        x = 150.0
        for k, fill, ink in cols:
            n = cnt.get(k, 0)
            if not n:
                continue
            wd = 420 * n / tot
            o.append(f'<rect x="{_c(x)}" y="{y}" width="{_c(max(wd - 2, 1))}" height="22" rx="3" fill="{fill}"/>')
            if wd > 70:
                o.append(f'<text x="{_c(x + wd / 2)}" y="{y + 15}" text-anchor="middle" fill="{ink}">{k.replace("_", " ")} {n}</text>')
            x += wd
    o.append("</svg>")
    return "".join(o)


def legend_html(p, conds=None):
    st = cond_styles(p)
    out = []
    for c in p["study"]["conditions"]:
        if conds is not None and c["label"] not in conds:
            continue
        s = st[c["label"]]
        out.append(f'<span class="lg"><svg width="26" height="12" viewBox="0 0 26 12"><line x1="0" y1="6" x2="26" y2="6" stroke="{s["color"]}" '
                   f'stroke-width="2"' + (f' stroke-dasharray="{s["dash"]}"' if s["dash"] else "") + "/>" + _marker(s, 13, 6, 4)
                   + f"</svg> {_esc(c['label'])}</span>")
    return '<div class="legend">' + " ".join(out) + "</div>"


def _md_sections(md):
    """The report split into its ## sections: {title: lines}."""
    out, cur = {}, None
    for l in md.split("\n"):
        if l.startswith("## "):
            cur = l[3:]
            out[cur] = []
        elif cur is not None:
            out[cur].append(l)
    return out


def _pick(secs, *prefixes):
    L = []
    for pre in prefixes:
        for t, lines in secs.items():
            if t.startswith(pre):
                L += ["## " + t] + lines
    return "\n".join(L)


def _pts(x):
    return fmt(100 * abs(x), 1)


def _ci_words(lo, hi, comp):
    if lo < 0 and hi < 0:
        return f"95% CI {_pts(hi)} to {_pts(lo)} points fewer"
    if lo > 0 and hi > 0:
        return f"95% CI {_pts(lo)} to {_pts(hi)} points more"
    return f"95% CI from {_pts(lo)} points fewer to {_pts(hi)} more"


def results_view(p, res):
    """What tab 6 shows: a status strip, five answer cards (answer, figure, what can and cannot be claimed, details)
    and text for the paper. Shared by both versions and by the HTML report."""
    s = p["study"]
    md = report_markdown(p, res)
    secs = _md_sections(md)
    styles = cond_styles(p)
    pcs = res["per_condition"]
    by = {r["condition"]: r for r in pcs}
    planned = int(s.get("participants_per_condition") or 0)
    analyzed = sum(r["participants"] for r in pcs)
    ne = sum(1 for lvl, _ in res["messages"] if lvl == "error")
    nw = sum(1 for lvl, _ in res["messages"] if lvl == "warning")
    clist = coding_list(p, True)
    ncoded = sum(1 for e in clist if coded(p, e["explanation_id"]))
    pr = res["primary"]
    todo = []
    if ne:
        todo.append(f"{ne} error{'s' if ne > 1 else ''} in the messages")
    short = [r["condition"] for r in pcs if planned and r["participants"] < planned]
    if short:
        todo.append("fewer participants analyzed than planned in " + ", ".join(f"{r['condition']} ({r['participants']} of {planned})" for r in pcs if r["condition"] in short))
    if clist and ncoded < len(clist):
        todo.append(f"{len(clist) - ncoded} explanations shown have no final code (tab 5)")
    if not pr.get("ok"):
        todo.append("the main test is not computed yet")
    if nw:
        todo.append(f"{nw} warning{'s' if nw > 1 else ''} in the messages")
    level = "fix" if ne else ("check" if todo else "ready")
    status = {"analyzed": analyzed, "planned_total": planned * len(pcs), "excluded": len(res["excluded"]),
              "per_condition": [[r["condition"], r["participants"], planned] for r in pcs],
              "coded": ncoded, "to_code": len(clist), "errors": ne, "warnings": nw, "level": level,
              "level_text": {"ready": "Ready: data complete, no warnings", "check": "Not final yet: " + "; ".join(todo),
                             "fix": "Fix first: " + "; ".join(todo)}[level]}
    if not analyzed and not ne:
        status["level"] = "check"
        status["level_text"] = ("No data yet. Results appear once sessions are recorded in tab 4. To see this tab with data, "
                                "open example_project.json (synthetic) from the tool folder.")
    cards = []
    # 1 main test
    c = {"id": "main", "tag": "1 · Main question (R6)", "title": "Did the explanations change reliance?", "open": True,
         "answer": "", "claim": "", "not_claim": "", "note": "", "figure": "", "legend": "", "details": _pick(secs, "Main test")}
    if pr.get("ok"):
        d = pr["difference"]
        sig = pr["p"] < float(s["alpha"])
        rc, rr = pr["rate_comparison"]["mean"], pr["rate_reference"]["mean"]
        sm = (p.get("power") or {}).get("chosen_smallest_diff")
        if d:
            more = "fewer" if d["diff"] < 0 else "more"
            c["answer"] = (("Yes. " if sig else "No clear difference. ")
                           + f"With {pr['comparison']}, participants accepted {_pts(d['diff'])} points {more} of the robot's wrong decisions "
                           f"than with {pr['reference']} ({fmt(rc, pct=True)} against {fmt(rr, pct=True)}; "
                           f"{_ci_words(d['lo'], d['hi'], pr['comparison'])}; {fmt_p(pr['p'])}).")
        if sig:
            c["claim"] = "The explanation condition changed how often people accepted the robot's wrong decisions."
            c["not_claim"] = "Which property of the explanation caused it, unless the conditions differ in that property alone."
            if sm and d:
                c["note"] = (f"The study was planned to detect {fmt(100 * sm, 0)} points or more; "
                             + (f"the observed {_pts(d['diff'])} points is smaller, and was still detected." if abs(d["diff"]) < sm
                                else f"the observed {_pts(d['diff'])} points was detected."))
        else:
            c["claim"] = (f"No difference of {fmt(100 * sm, 0)} percentage points or more was detected." if sm
                          else "The study found no clear difference.")
            c["not_claim"] = "That the explanations make no difference: smaller differences cannot be ruled out."
        rows, idx = [], {}
        for r in pcs:
            v = r["over_reliance"]
            if v["mean"] is None:
                continue
            idx[r["condition"]] = len(rows)
            ex = (cond_by_label(p, r["condition"]) or {}).get("explains")
            rows.append((r["condition"] + ("" if ex else " (reference)"), v["mean"], v["lo"], v["hi"], styles[r["condition"]]))
        br = (idx[pr["comparison"]], idx[pr["reference"]], fmt_p(pr["p"])) if pr["comparison"] in idx and pr["reference"] in idx else None
        c["figure"] = svg_dots(rows, "Wrong decisions accepted per condition", bracket=br)
        c["caption"] = "Share of the robot's wrong decisions that participants accepted (mean over participants, 95% CI). Lower is better calibrated."
    else:
        c["answer"] = "Not computed yet. " + pr.get("message", "")
    cards.append(c)
    # 2 calibration
    c = {"id": "calibration", "tag": "2 · Calibration (R2, R3)", "title": "Did trust and reliance follow the robot's real reliability?",
         "open": True, "answer": "", "claim": "", "not_claim": "", "note": "", "figure": "", "legend": "",
         "details": _pick(secs, "Per condition", "Calibration")}
    if not analyzed:
        c["answer"] = "No data yet."
    elif len(s["phases"]) >= 2 and pcs:
        def ok(r, k):
            v = r[k]
            return v["lo"] is not None and v["lo"] > 0
        rate = [r["condition"] for r in pcs if ok(r, "delta_pt")]
        acc = [r["condition"] for r in pcs if ok(r, "delta_acceptance")]
        allc = [r["condition"] for r in pcs]
        dpt = [r["delta_pt"]["mean"] for r in pcs if r["delta_pt"]["mean"] is not None]
        dac = [r["delta_acceptance"]["mean"] for r in pcs if r["delta_acceptance"]["mean"] is not None]
        rng = lambda xs, f: (f(min(xs)) if f(min(xs)) == f(max(xs)) else f"{f(min(xs))} to {f(max(xs))}") if xs else "n/a"
        if rate == allc and acc == allc:
            c["answer"] = ("Yes, in all conditions: when the robot was right more often, ratings rose by "
                           f"{rng(dpt, lambda v: fmt(v, 1))} scale points and acceptance by {rng(dac, lambda v: fmt(100 * v, 0))} points.")
        else:
            c["answer"] = ("Ratings rose clearly with reliability in " + (", ".join(rate) or "no condition")
                           + "; acceptance in " + (", ".join(acc) or "no condition") + ".")
        both = sum(r["calibration_agreement"]["both_followed"] for r in pcs)
        div = sum(r["calibration_agreement"]["divergent"] for r in pcs)
        c["answer"] += f" {both} of {analyzed} participants followed reliability in both."
        c["claim"] = "Whether ratings (R2) and reliance (R3) followed the robot's reliability, per condition."
        c["not_claim"] = "That a change in ratings means a change in reliance, or the reverse: they are measured separately."
        if div:
            c["note"] = f"{div} participant{'s' if div > 1 else ''} diverge (rating or acceptance followed reliability, not both): a finding, not an error."
        phs = sorted(s["phases"], key=lambda ph: float(ph.get("reliability") or 0))
        excl = set(res["excluded"])
        trust, accd = {}, {}
        for r in pcs:
            cond = r["condition"]
            tr, ac = [], []
            for ph in phs:
                rows_ = [x for x in res["per_phase"] if x["condition"] == cond and x["phase_label"] == ph["label"]
                         and x["participant_id"] not in excl]
                t_ = [x["performance_trust"] for x in rows_ if x["performance_trust"] is not None]
                a_ = [x["acceptance"] for x in rows_ if x["acceptance"] is not None]
                tr.append(sum(t_) / len(t_) if t_ else None)
                ac.append(sum(a_) / len(a_) if a_ else None)
            trust[cond], accd[cond] = tr, ac
        xs = [f"robot right {fmt(100 * float(ph['reliability']), 0)}%" if i == 0 else f"{fmt(100 * float(ph['reliability']), 0)}%"
              for i, ph in enumerate(phs)]
        c["figure"] = svg_lines([("Trust rating (MDMTv2 Performance)", trust, False), ("Decisions accepted (all)", accd, True)],
                                xs, styles, "Trust rating and acceptance per reliability phase")
        c["legend"] = legend_html(p)
        c["caption"] = "Mean per phase. The more reliable phase has more right decisions, so some rise in acceptance is expected; the details split it by right and wrong decisions."
    else:
        c["answer"] = "Needs at least two phases with different reliability (tab 1)."
    cards.append(c)
    # 3 understanding
    c = {"id": "understanding", "tag": "3 · Understanding (R4)", "title": "Did people understand the robot?", "open": False,
         "answer": "", "claim": "", "not_claim": "", "note": "", "figure": "", "legend": "", "details": _pick(secs, "Probe items")}
    pis = res["probe_items"]
    if pis and any(r["probe_accuracy"]["mean"] is not None for r in pcs):
        ans = sum(q["answers"] for q in pis)
        chance = sum(q["chance"] * q["answers"] for q in pis) / ans if ans else None
        c["answer"] = ("Share of understanding questions answered correctly: "
                       + ", ".join(f"{r['condition']} {fmt(r['probe_accuracy']['mean'], pct=True)}" for r in pcs if r["probe_accuracy"]["mean"] is not None)
                       + (f" (chance {fmt(chance, pct=True)})." if chance is not None else "."))
        low = [q["probe_id"] for q in pis if q["answers"] and q["share_correct"] is not None and q["share_correct"] < q["chance"]]
        if low:
            c["note"] = f"Below chance: {', '.join(low)}. Check their answer keys (tab 3)."
        c["claim"] = "How well participants understood the robot's actual decisions and reasons."
        c["not_claim"] = "That the explanations were faithful, or that understanding changed reliance."
        c["figure"] = svg_dots([(r["condition"], r["probe_accuracy"]["mean"], r["probe_accuracy"]["lo"], r["probe_accuracy"]["hi"], styles[r["condition"]])
                                for r in pcs], "Probe accuracy per condition", ref=chance, ref_label="chance", xmax=1.0)
        c["caption"] = "Share correct (mean over participants, 95% CI). Explaining conditions also answer reason questions; prediction questions alone are in the details."
    else:
        c["answer"] = "No understanding questions answered yet."
    cards.append(c)
    # 4 faithfulness
    c = {"id": "faithfulness", "tag": "4 · Faithfulness (R5)", "title": "Did the explanations give the robot's real reasons?", "open": True,
         "answer": "", "claim": "", "not_claim": "", "note": "", "figure": "", "legend": "", "details": _pick(secs, "Faithfulness")}
    fa = res["faithfulness"]
    if fa:
        parts, rows = [], []
        for f in fa:
            if f["expl_source"] == "self":
                parts.append(f"{f['condition']}: not assessable (no trace)")
                rows.append((f["condition"], {}, "not assessable: the decider explains itself, no trace"))
                continue
            asses = f["match"] + f["partial"] + f["mismatch"]
            if not asses:
                parts.append(f"{f['condition']}: " + (f"{f['uncoded']} explanations shown, none coded yet" if f["explanations"] else "no explanations shown yet"))
                rows.append((f["condition"], {}, "not coded yet (tab 5)" if f["explanations"] else ""))
                continue
            parts.append(f"{f['condition']}: {f['match']} of {asses} matched the trace" + (" (generated from it)" if f["expl_source"] == "from_trace" else "")
                         + (f", {f['mismatch']} gave reasons not in the trace" if f["mismatch"] else ""))
            rows.append((f["condition"], {k: f[k] for k in CODES}, ""))
        c["answer"] = "; ".join(parts) + "."
        unc = sum(f["uncoded"] for f in fa if f["expl_source"] != "self")
        ag = [f"{f['condition']} " + (f"kappa {fmt(f['kappa'])}" if f["kappa"] is not None else f"agreement {fmt(f['agreement'], pct=True)}")
              for f in fa if f["agreement"] is not None]
        c["note"] = ((f"{unc} explanations shown have no final code yet (tab 5). " if unc else "")
                     + ("Coder agreement: " + ", ".join(ag) + "." if ag else "Not double-coded."))
        c["claim"] = "Whether the explanations gave the reasons in the trace."
        c["not_claim"] = "That faithful explanations affected anyone (that is R6), or that the trace is complete."
        c["figure"] = svg_stacked(rows, "Faithfulness codes per condition")
    else:
        c["answer"] = "No condition explains."
    cards.append(c)
    # 5 checks
    c = {"id": "checks", "tag": "5 · Study checks", "title": "Did the study run as designed?", "open": False,
         "answer": "", "claim": "", "not_claim": "", "note": "", "figure": "", "legend": "", "details": _pick(secs, "Checks", "Messages")}
    labels = [ph["label"] for ph in s["phases"]]
    dev = 0.0
    for lab in labels:
        vals = [r["achieved_reliability"].get(lab) for r in pcs if r["achieved_reliability"].get(lab) is not None]
        if len(vals) > 1:
            dev = max(dev, max(vals) - min(vals))
    nt = sum(t["action"] == "timeout" for t in p["trials"] if t.get("valid", True))
    ntr = sum(1 for t in p["trials"] if t.get("valid", True))
    low = sum(1 for q in pis if q["answers"] and q["share_correct"] is not None and q["share_correct"] < q["chance"])
    sus = sum(r["suspicion_yes"] for r in pcs)
    bits = [("achieved reliability equal across conditions" if dev <= 0.05 else
             f"achieved reliability differs by up to {fmt(100 * dev, 0)} points between conditions (R6 needs it equal)"),
            f"{fmt(nt / ntr, pct=True) if ntr else 'n/a'} timeouts",
            ("no probe items below chance" if not low else f"{low} probe item{'s' if low > 1 else ''} below chance"),
            f"{sus} participant{'s' if sus != 1 else ''} suspicious of the setup",
            f"{len(res['excluded'])} excluded"]
    c["answer"] = (bits[0][0].upper() + "; ".join(bits)[1:] + ".") if ntr else "No trials recorded yet."
    cards.append(c)
    if not analyzed:  # nothing to claim yet: answers only
        for c in cards:
            c.update({"claim": "", "not_claim": "", "note": "", "figure": "", "legend": "", "caption": "", "details": ""})
            if c["id"] in ("main", "faithfulness"):
                c["answer"] = "No data yet."
    paper = {"results_paragraph": results_paragraph(p, res),
             "methods": _pick(secs, "R1 Construct", "Conditions", "Sample size")}
    return {"intro": RESULTS_INTRO, "status": status, "cards": cards, "paper": paper, "report_md": md,
            "synthetic": "SYNTHETIC" in (s.get("name") or "")}


def results_paragraph(p, res):
    """A draft results paragraph for the paper, from the current numbers. To be checked and edited."""
    s = p["study"]
    pcs = res["per_condition"]
    pr = res["primary"]
    n = sum(r["participants"] for r in pcs)
    ex = len(res["excluded"])
    if not n:
        return ""
    T = [f"Of {n + ex} participants, {ex} {'was' if ex == 1 else 'were'} excluded, leaving {n} ("
         + ", ".join(f"{r['participants']} in {r['condition']}" for r in pcs) + ")."]
    if pr.get("ok") and pr.get("difference"):
        d = pr["difference"]
        T.append(f"Participants in {pr['comparison']} accepted {fmt(pr['rate_comparison']['mean'], pct=True)} of the robot's wrong decisions "
                 f"(95% CI {fmt(pr['rate_comparison']['lo'], pct=True)} to {fmt(pr['rate_comparison']['hi'], pct=True)}) and those in "
                 f"{pr['reference']} {fmt(pr['rate_reference']['mean'], pct=True)} ({fmt(pr['rate_reference']['lo'], pct=True)} to "
                 f"{fmt(pr['rate_reference']['hi'], pct=True)}), a difference of {fmt(100 * d['diff'], 1)} percentage points "
                 f"(95% CI {fmt(100 * d['lo'], 1)} to {fmt(100 * d['hi'], 1)}). In a mixed-effects logistic regression with a random "
                 f"intercept per participant, the condition effect was {'' if pr['p'] < float(s['alpha']) else 'not '}significant "
                 f"(odds ratio {fmt(pr['odds_ratio'])}, 95% CI {fmt(pr['or_lo'])} to {fmt(pr['or_hi'])}; "
                 f"χ²(1) = {fmt(pr['chi2'])}, {fmt_p(pr['p'])}).")
    if len(s["phases"]) >= 2:
        dpt = [r["delta_pt"]["mean"] for r in pcs if r["delta_pt"]["mean"] is not None]
        dac = [r["delta_acceptance"]["mean"] for r in pcs if r["delta_acceptance"]["mean"] is not None]
        if dpt and dac:
            T.append(f"From the less to the more reliable phase, Performance Trust ratings rose by {fmt(min(dpt), 1)} to {fmt(max(dpt), 1)} "
                     f"scale points across conditions, and acceptance of the robot's decisions by {fmt(100 * min(dac), 1)} to "
                     f"{fmt(100 * max(dac), 1)} percentage points.")
    pa = [r for r in pcs if r["probe_accuracy"]["mean"] is not None]
    if pa:
        T.append("Probe accuracy was " + ", ".join(f"{fmt(r['probe_accuracy']['mean'], pct=True)} in {r['condition']}" for r in pa) + ".")
    fparts = []
    for f in res["faithfulness"]:
        if f["expl_source"] == "self":
            fparts.append(f"not assessable in {f['condition']}, whose decider logs no trace")
        else:
            a = f["match"] + f["partial"] + f["mismatch"]
            fparts.append(f"{f['match']} of {a} explanations in {f['condition']} matched the trace"
                          + (f" ({fmt(f['faithfulness_rate'], pct=True)})" if f["faithfulness_rate"] is not None else ""))
    if fparts:
        T.append("Faithfulness: " + "; ".join(fparts) + ".")
    return " ".join(T)


RESULTS_CSS = """body{font-family:Arial,Helvetica,sans-serif;font-size:14px;color:#1d2733;max-width:900px;margin:24px auto;padding:0 16px;line-height:1.5}
.intro{border-left:3px solid #2a78d6;padding:4px 14px;color:#444;margin:10px 0 14px}
.status{display:flex;gap:10px;flex-wrap:wrap;margin:0 0 14px}.status>div{background:#f1efe8;border-radius:8px;padding:8px 12px;min-width:140px}
.status .k{font-size:12px;color:#5f5e5a}.status .v{font-size:18px;font-weight:bold}.status .ready{background:#e3f4e8;color:#14532d}
.status .check{background:#fff4e0;color:#7a4d00}.status .fix{background:#fde8e8;color:#8a1c1c}
details.card{border:1px solid #d6dde6;border-radius:12px;padding:12px 16px;margin:0 0 12px;background:#fff}
details.card>summary{cursor:pointer;list-style:none;color:#1d2733}details.card>summary::-webkit-details-marker{display:none}
.tag{font-size:12px;color:#6b6a65}.q{font-size:16px;font-weight:bold;margin:2px 0 4px}.ans{margin:4px 0}
.cap{font-size:12px;color:#5f5e5a;margin:2px 0 6px}.claims{display:grid;grid-template-columns:1fr 1fr;gap:10px;margin:8px 0;font-size:13px}
.can{background:#e3f4e8;color:#14532d;border-radius:8px;padding:7px 10px}.cannot{background:#fff4e0;color:#7a4d00;border-radius:8px;padding:7px 10px}
.note{font-size:12px;color:#5f5e5a}.legend{font-size:12px;color:#444;margin:2px 0}.lg{margin-right:14px;white-space:nowrap}
details.more{margin-top:6px}details.more>summary{cursor:pointer;color:#1d4ed8;font-size:13px}
table.t{border-collapse:collapse;margin:6px 0;font-size:13px}table.t td,table.t th{border:1px solid #d6dde6;padding:3px 7px;text-align:left;vertical-align:top}
table.t th{background:#f3f6fb}.para{background:#f7f7f5;border-radius:8px;padding:10px 12px}"""


def md_to_html(md):
    """The report's markdown (headings, lists, tables, bold) as HTML; same as the browser version."""
    out, in_t, in_l = [], False, False
    inline = lambda t: re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", _esc(t))
    for l in md.split("\n"):
        if l.startswith("|"):
            if re.match(r"^\|[-| ]+\|$", l):
                continue
            cells = [x.strip() for x in l.split("|")[1:-1]]
            if not in_t:
                out.append('<table class="t"><tr>' + "".join(f"<th>{inline(x)}</th>" for x in cells) + "</tr>"); in_t = True
            else:
                out.append("<tr>" + "".join(f"<td>{inline(x)}</td>" for x in cells) + "</tr>")
            continue
        if in_t:
            out.append("</table>"); in_t = False
        if l.startswith("- "):
            if not in_l:
                out.append("<ul>"); in_l = True
            out.append(f"<li>{inline(l[2:])}</li>")
            continue
        if in_l:
            out.append("</ul>"); in_l = False
        if l.startswith("## "):
            out.append(f"<h3>{inline(l[3:])}</h3>")
        elif l.startswith("# "):
            out.append(f"<h2>{inline(l[2:])}</h2>")
        elif l.strip():
            out.append(f"<p>{inline(l)}</p>")
    if in_t:
        out.append("</table>")
    if in_l:
        out.append("</ul>")
    return "\n".join(out)


def results_view_html(v):
    """The results view as HTML: used by the browser version on screen and in the HTML report."""
    st = v["status"]
    o = [f'<div class="intro"><b>What you get here.</b> {_esc(v["intro"])}</div>']
    if v["synthetic"]:
        o.append('<p><b>SYNTHETIC EXAMPLE DATA. These numbers mean nothing.</b></p>')
    o.append('<div class="status">'
             f'<div><div class="k">Participants analyzed</div><div class="v">{st["analyzed"]}' + (f' of {st["planned_total"]}' if st["planned_total"] else "")
             + f'</div><div class="k">{st["excluded"]} excluded</div></div>'
             f'<div><div class="k">Per condition</div><div>' + " · ".join(f"{_esc(c)} {n}" for c, n, _ in st["per_condition"])
             + (f'</div><div class="k">planned {st["per_condition"][0][2]} each</div></div>' if st["per_condition"] and st["per_condition"][0][2] else "</div></div>")
             + (f'<div><div class="k">Explanations coded</div><div class="v">{st["coded"]} of {st["to_code"]}</div></div>' if st["to_code"] else "")
             + f'<div class="{st["level"]}"><div class="k">Status</div><div>{_esc(st["level_text"])}</div></div></div>')
    for c in v["cards"]:
        o.append(f'<details class="card" {"open" if c["open"] else ""}><summary><div class="tag">{_esc(c["tag"])}</div>'
                 f'<div class="q">{_esc(c["title"])}</div><div class="ans">{_esc(c["answer"])}</div></summary>')
        if c["figure"]:
            o.append(c["figure"] + c.get("legend", "") + (f'<div class="cap">{_esc(c.get("caption", ""))}</div>' if c.get("caption") else ""))
        if c["claim"] or c["not_claim"]:
            o.append(f'<div class="claims"><div class="can"><b>You can claim:</b> {_esc(c["claim"])}</div>'
                     f'<div class="cannot"><b>Not:</b> {_esc(c["not_claim"])}</div></div>')
        if c["note"]:
            o.append(f'<div class="note">{_esc(c["note"])}</div>')
        if c["details"]:
            o.append(f'<details class="more"><summary>Details</summary>{md_to_html(c["details"])}</details>')
        o.append("</details>")
    o.append('<details class="card"><summary><div class="tag">For the paper</div><div class="q">Text to start from</div>'
             '<div class="ans">A draft results paragraph from these numbers, and the methods text. Check and edit before use.</div></summary>'
             f'<h3>Results (draft)</h3><div class="para" id="rpara">{_esc(v["paper"]["results_paragraph"] or "Available once data are recorded.")}</div>'
             f'{md_to_html(v["paper"]["methods"])}</details>')
    o.append(f'<details class="card"><summary><div class="tag">All numbers</div><div class="q">The full report</div>'
             f'<div class="ans">Every table, as in the downloaded report.</div></summary>{md_to_html(v["report_md"])}</details>')
    return "\n".join(o)


def report_html(p, res):
    """A standalone HTML report with the figures, for downloading, printing or opening from the desktop version."""
    v = results_view(p, res)
    return (f'<!DOCTYPE html><html><head><meta charset="utf-8"><title>Results: {_esc(p["study"]["name"] or "study")}</title>'
            f'<style>{RESULTS_CSS}</style></head><body><h1>Results: {_esc(p["study"]["name"] or "study")}</h1>'
            + results_view_html(v).replace('<details class="card" >', '<details class="card" open>')
            + "</body></html>")
