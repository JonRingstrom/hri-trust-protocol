"""Reference outputs for the browser parity test (run from the tool folder; test_core.py calls it)."""
import copy, json, math, os, sys
sys.path.insert(0, "python")
import core
p = core.load_project(open("dev/parity_project.json").read())
q = copy.deepcopy(p); q["study"]["participants_per_condition"] += 2
r = copy.deepcopy(p); r["coding"] = {}
out = {"exports": core.export_tables(p), "changes_same": core.schedule_changes(p, core.build_schedule(p)),
       "changes_bigger": core.schedule_changes(q, core.build_schedule(q)),
       "changes_seed": len(core.schedule_changes(dict(p, study=dict(p["study"], seed=p["study"]["seed"] + 1)),
                                                 core.build_schedule(dict(p, study=dict(p["study"], seed=p["study"]["seed"] + 1))))),
       "import": core.import_codes(r, p, "coder1")}
# version 3.2: next step, pilot copy, stake without scores
out["next_step"] = list(core.next_step(p))
pc = core.pilot_copy(p); pc["created"] = ""; pc["schedule"]["created"] = ""
out["pilot_copy"] = pc
out["next_step_pilot"] = list(core.next_step(core.pilot_copy(p)))
ns = copy.deepcopy(p); ns["study"]["stake"]["scored"] = False
ns["study"]["stake"]["text"] = {"accept_right": "Done.", "accept_wrong": "Wrong shelf: fix it.", "reject_right": "You place it.", "reject_wrong": "x", "timeout": "Set aside."}
spec = core.trial_plan(ns, "P001")[1]
out["unscored_feedback"] = [core.record_trial(copy.deepcopy(ns), spec, a)[1] for a in ("accept", "reject", "timeout")]
out["unscored_status"] = {k: list(v) for k, v in core.requirement_status(ns).items()}
out["unscored_checks"] = [list(m) for m in core.design_checks(ns)]
ns["study"]["stake"]["worse_when_wrong"] = True
out["unscored_status2"] = {k: list(v) for k, v in core.requirement_status(ns).items()}
out["unscored_report"] = core.report_markdown(ns, core.analyze(ns))
e = core.new_project(); out["empty_status"] = {k: list(v) for k, v in core.requirement_status(e).items()}
# version 3.12: simple step 2
out["plan_for_session"] = [core.plan_for_session(p, m) for m in (40, 50, 60, 75)]
out["simple_grid"] = [core.simple_grid({"mode": "afford", "n_min": 12, "n_max": 30}, r, 15) for r in (0.45, 0.07, 0.8)] + [core.simple_grid({"mode": "need", "diff_pp": 20}, 0.45, 15)]
out["comparison_example"] = [core.comparison_example(r, d) for r, d in ((0.45, 0.25), (0.07, 0.2), (0.8, 0.3), (0.5, 0.125))]
out["no_detect_note"] = [core.no_detect_note("afford", 3.5, 3.0), core.no_detect_note("afford", 1.5, 1.0), core.no_detect_note("need", 2.5, None)]
_q = core.load_project(core.dump_project(p))
_n0 = _q["study"]["participants_per_condition"]; _L0 = _q["study"]["phases"][0]["trials"]
out["design_change"] = [core.design_change(_q, _n0, _L0), core.design_change(_q, _n0 + 6, _L0), core.design_change(_q, _n0, _L0 + 10)]
_pr = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "power_example", "power_results.json")))["results"]
out["summary_afford"] = core.power_summary(p, [r for r in _pr if r["k"] == 15 and r["n"] in (10, 30)], {"mode": "afford"})
out["summary_need"] = core.power_summary(p, [r for r in _pr if r["k"] == 15 and abs(r["diff"] - 0.25) < 1e-9], {"mode": "need"})
# version 3.11: trim items to the design
_tp = copy.deepcopy(p); _tp["study"]["phases"][0]["trials"] = 20; _tp["study"]["phases"][1]["trials"] = 40
out["trim_checks"] = [list(m) for m in core.design_checks(_tp) if m[1].startswith("Items")]
_ti = core.trim_items_to_design(_tp); out["trim"] = [[it["item_id"] for it in _ti[0]], _ti[1], _ti[2]]
# version 3.10: design options (efficient designs, lab hours, target)
_pw = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "power_example", "power_results.json")))
out["design_options"] = core.design_options(p, _pw["results"], 0.25)
out["design_options_nt"] = core.design_options(p, _pw["results"])
# version 3.8: pilot counts
out["pilot_counts_est"] = core.pilot_estimate(core.pilot_rows_from_counts("15, 6\n15 9\n\n15;3\n15,12"))
# version 3.13: statistics engine
_cases = ["participant,seen,accepted\nP1,15,6\nP2;15;9\nP3\t15\t3", "15,6\nP1,15,3", "P1,15,6\nP1,15,3", "15,6,2,1", "x\ny", "15,16"]
def _try(c):
    try:
        return [[r["participant_id"], r["action"]] for r in core.pilot_rows_from_counts(c)][:3] + [len(core.pilot_rows_from_counts(c))]
    except ValueError as e:
        return str(e)
out["pilot_parse"] = [_try(c) for c in _cases]
_pilots = ["15,0\n15,1\n15,0\n15,12\n15,2\n15,0\n15,14\n15,1\n15,0\n15,3\n15,10\n15,0",
           "15,3\n15,5\n15,2\n15,4\n15,6\n15,1\n15,4\n15,3\n15,5\n15,2\n15,4\n15,3", "15,6\n15,9\n15,3\n15,7"]
out["pilot_uncertainty"] = [dict(e, sds=core.pilot_sds(e)) for e in (core.pilot_estimate(core.pilot_rows_from_counts(c)) for c in _pilots)]
_X, _m, _g, _c = core.simulated_design(3, [3, 12])
out["simulated_design"] = [_X.tolist(), _m.tolist(), _g.tolist(), _c.tolist()]
_X, _m, _g, _c = core.simulated_design(2, [0, 5, 4])
out["simulated_design_zero"] = [_X.tolist(), _m.tolist(), _g.tolist(), _c.tolist()]
out["phase_ks"] = [core.phase_ks_for_k(p["study"]["phases"], k) for k in (5, 10, 13, 15, 20)] + [core.phase_ks_for_k(None, 7)]
out["power_interval"] = [core.power_interval(x, n) for x, n in ((0.8, 200), (0.0, 50), (1.0, 500), (0.43, 37))]
_res = [{"sd": 1.0, "k": 15, "n": n, "diff": d / 100, "power": pw, "failed": f, "sims": 200}
        for n, d, pw, f in ((10, 20, 0.5, 0), (10, 30, 0.82, 1), (30, 10, 0.4, 0), (30, 20, 0.81, 12), (30, 30, 0.99, 0))]
out["detectable_detail"] = core.detectable(_res, 0.8)
_wp = copy.deepcopy(p)
_est = core.pilot_estimate(core.pilot_rows_from_counts(_pilots[1]))
_sds = core.pilot_sds(_est)
_wres = [{"sd": sd, "k": 15, "n": n, "diff": d / 100, "power": min(1.0, 0.2 + d / 100 * (n / 15) * (1.6 - sd / 2)), "failed": (3 if sd == _sds["cautious"] and n == 30 else 0), "sims": 200}
         for sd in (_sds["pilot"], _sds["cautious"]) for n in (10, 30) for d in range(5, 55, 5)]
_wp["power"] = {"pilot": dict(_est, source="test"), "inputs": {"rate": "0.23"}, "results": _wres,
                "simple": {"mode": "afford", "n_min": 10, "n_max": 30, "k": 15, "L": 30, "k_real": 15, "minutes": 58, "sims": 200}}
out["wording_design"] = core.design_summary_lines(_wp)
out["wording_pilot"] = core.behavior_lines(_wp["power"])
out["wording_afford"] = core.simple_result(_wp)
out["wording_advanced"] = [core.advanced_lines(_wp), core.advanced_lines(dict(_wp, power={"source": "assumed", "assumed": {"rate_pct": 40, "level": "little"}})), core.advanced_lines(dict(_wp, power={}))]
_wp["power"]["chosen"] = {"sd": _sds["cautious"], "k": 15, "k_simulated": 15, "n": 30, "trials_per_phase": 30, "smallest_diff_pp": 25}
out["wording_why"] = core.why_text(_wp)
out["why_details"] = core.why_details(_wp)
out["why_v1"] = core._why_text_v1(_wp)
_wq = copy.deepcopy(_wp); _wq["power"]["chosen"]["why"] = out["why_v1"]
out["why_migrated"] = core.load_project(core.dump_project(_wq))["power"]["chosen"]["why"]
_wq["power"]["chosen"]["why"] = out["why_v1"].replace("Sample size.", "Sample size. ", 1)
out["why_not_migrated"] = core.load_project(core.dump_project(_wq))["power"]["chosen"]["why"]
_wq = copy.deepcopy(_wp); _wq["power"]["results"] = [dict(r, power=0.3) if r["sd"] == _sds["cautious"] else r for r in _wq["power"]["results"]]
out["why_miss"] = core.why_text(_wq)
_wq["power"] = dict(_wq["power"], source="assumed", assumed={"rate_pct": 40, "level": "little"}); _wq["power"].pop("pilot")
out["why_assumed"] = core.why_text(_wq)
_wa = copy.deepcopy(_wp); _wa["power"].pop("chosen", None)
_wa["power"]["results"] = [dict(r, power=(0.3 if r["sd"] == _sds["cautious"] else (0.85 if r["n"] == 30 and r["diff"] >= 0.4 else 0.3))) for r in _wa["power"]["results"]]
_wa["power"]["simple"] = dict(_wa["power"]["simple"], mode="afford")
out["afford_anyway"] = [core.simple_result(_wa), core.power_flow(_wa)]
_wa["power"]["chosen"] = {"sd": _sds["cautious"], "k": 15, "k_simulated": 15, "n": 30, "trials_per_phase": 30, "smallest_diff_pp": None, "anyway": True}
out["afford_anyway"] += [core.why_text(_wa)]
_wa["power"]["chosen"]["why"] = out["afford_anyway"][2]; _wa["study"]["participants_per_condition"] = 30
for _ph in _wa["study"]["phases"]: _ph["trials"] = 30
out["afford_anyway"] += [core.power_flow(_wa), core.power_flow(dict(_wa, schedule=None))]
_wp["power"]["chosen"]["why"] = out["wording_why"]
_wp["study"]["participants_per_condition"] = 30; [ph.__setitem__("trials", 30) for ph in _wp["study"]["phases"]]
_st = [core.why_status(_wp)]
_wp["study"]["participants_per_condition"] = 24; _st.append(core.why_status(_wp))
_wp["study"]["participants_per_condition"] = 30; _wp["power"]["pilot"] = dict(_wp["power"]["pilot"], rate=0.3); _st.append(core.why_status(_wp))
_wp["power"]["pilot"] = dict(_wp["power"]["pilot"], rate=_est["rate"])
_st.append(core.report_markdown(dict(_wp, study=dict(_wp["study"], participants_per_condition=24)), core.analyze(dict(_wp, study=dict(_wp["study"], participants_per_condition=24))))[-0:].count(core.WHY_STALE_NOTE))
out["why_status"] = _st
_wp["power"]["simple"] = dict(_wp["power"]["simple"], mode="need", diff_pp="20")
_wp["power"]["results"] = [dict(r, diff=0.2) for r in _wres if abs(r["diff"] - 0.2) < 1e-9]
out["wording_need"] = core.simple_result(_wp)
_ap = {"source": "assumed", "assumed": {"rate_pct": 40, "level": "alot"}}
out["wording_assumed"] = core.behavior_lines(_ap)
out["wording_legacy"] = core.behavior_lines({"pilot": {k: v for k, v in _est.items() if k not in ("sd_lo", "sd_hi", "sd_cautious", "rate_lo", "rate_hi")}})
_fake = lambda sd, n, d, i: {"power": round(1 - math.exp(-n * d * d * 3 / sd), 10), "failed": 0, "sims": 100}
out["search_afford"] = core.simple_search([1.4, 1.0], [12, 30], [x / 100 for x in range(5, 55, 5)], "afford", 0.8, _fake)
out["search_need"] = [core.simple_search([1.4, 1.0], core.NEED_NS, [d], "need", 0.8, _fake) for d in (0.25, 0.1, 0.02)]
_na = []
for mod in ("none", "noact", "one"):
    q = copy.deepcopy(p); q["power"] = {}
    if mod == "noact": q["study"]["claims"]["person_acts"] = False
    if mod == "one": q["study"]["conditions"] = q["study"]["conditions"][:1]
    _na.append([core.power_not_applicable(q), list(core.next_step(q)), core.design_summary_lines(q)])
out["power_scope"] = _na
# version 3.18: message audit
_fz = {"normal12": "15,6\n15,9\n15,3\n15,7\n15,5\n15,8\n15,4\n15,6\n15,10\n15,5\n15,7\n15,6", "floor7": "5,0\n5,0\n5,0\n5,0\n5,0\n5,0\n5,3",
       "allzero": "5,0\n5,0\n5,0\n5,0\n5,0\n5,0\n5,0", "allall": "10,10\n10,10\n10,10\n10,10", "ceiling": "10,10\n10,9\n10,10\n10,10\n10,10",
       "two": "15,6\n15,9", "oneeach": "1,0\n1,1\n1,0\n1,1\n1,0", "same12": "15,5\n" * 12, "polar": "15,0\n15,15\n15,0\n15,15\n15,0\n15,15",
       "uneven": "40,10\n3,3\n20,5\n7,0", "wide": "10,1\n10,8\n10,3\n10,6\n10,0\n10,9", "low": "15,1\n15,2\n15,0\n15,1\n15,3\n15,1\n15,2\n15,0\n15,1\n15,2"}
_fe = {k: core.pilot_estimate(core.pilot_rows_from_counts(c.strip())) for k, c in _fz.items()}
out["msg_pilot_est"] = _fe
out["msg_pilot"] = {k: [core.pilot_problem(e), core.behavior_lines({"pilot": dict(e, source="t"), "source": "pilot"})] for k, e in _fe.items()}
def _bsum(e):
    q = copy.deepcopy(p); q["power"] = {"pilot": dict(e, source="t"), "source": "pilot"}
    return core.behavior_summary(q)
out["msg_summary"] = {k: _bsum(e) for k, e in _fe.items()}
out["msg_summary_assumed"] = [core.behavior_summary(dict(p, power={"source": "assumed", "assumed": {"rate_pct": r, "level": "alot"}})) for r in (2, 45)]
out["msg_assumed"] = [core.behavior_lines({"source": "assumed", "assumed": {"rate_pct": r, "level": "moderate"}}) for r in (2, 45, 97)]
def _mutd(f):
    q = copy.deepcopy(p); q["trials"] = []; q["participants"] = {}; q["schedule"] = None; q["power"] = {}; f(q["study"])
    return [[list(m) for m in core.design_checks(q)], {k: list(v) for k, v in core.requirement_status(q).items()}]
_muts = {"rel15": lambda s: s["phases"][0].update(reliability=1.5), "rel1": lambda s: s["phases"][0].update(reliability=1.0),
         "rel0": lambda s: s["phases"][1].update(reliability=0.0), "eqrel": lambda s: s["phases"][1].update(reliability=s["phases"][0]["reliability"]),
         "onephase": lambda s: s.update(phases=s["phases"][:1]), "nophase": lambda s: s.update(phases=[]),
         "trials0": lambda s: s["phases"][0].update(trials=0), "trials7": lambda s: [x.update(trials=7) for x in s["phases"]],
         "alpha0": lambda s: s.update(alpha=0), "alpha5": lambda s: s.update(alpha=0.5), "pow3": lambda s: s.update(target_power=0.3),
         "pow1": lambda s: s.update(target_power=1.0), "n0": lambda s: s.update(participants_per_condition=0),
         "n3": lambda s: s.update(participants_per_condition=3), "win0": lambda s: s.update(decision_window_s=0),
         "spt0": lambda s: s["timing"].update(seconds_per_trial=0), "run0": lambda s: s.update(max_wrong_run=0),
         "stake0": lambda s: s["stake"].update(accept_right=0, accept_wrong=0, reject_right=0, reject_wrong=0),
         "stakeaw": lambda s: s["stake"].update(accept_wrong=s["stake"]["accept_right"]),
         "stakerej": lambda s: s["stake"].update(reject_right=50, reject_wrong=50), "own15": lambda s: s["stake"].update(own_accuracy=1.5),
         "emptylabel": lambda s: s["conditions"][0].update(label=""), "AeqB": lambda s: s["primary"].update(comparison=s["primary"]["reference"]),
         "noconds": lambda s: s.update(conditions=[])}
out["msg_design"] = {k: _mutd(f) for k, f in _muts.items()}
# tab 3: materials status, item checklist, explanation comparison
def _mat(f):
    q = copy.deepcopy(p); f(q)
    t = core.explanation_table(q)
    return [core.materials_status(q), core.item_checklist(q), t["mean_words"], t["rows"][:3], [m for m in core.design_checks(q) if "Explanations differ" in m[1]], core.probe_targets(q), core.schedule_summary(q)]
def _long(q):
    for it in q["items"]:
        c = core.explaining_conditions(q)[0]; it.setdefault("explanations", {})[c] = (it["explanations"].get(c, "") + " because the robot checked every shelf label twice and the shelf map").strip()
def _grp(q):
    extra = [dict(it, condition=q["study"]["conditions"][0]["label"]) for it in q["items"][:2]]
    q["items"] += extra
_mats = {"base": lambda q: None, "long": _long, "noitems": lambda q: q.update(items=[], probes=[]), "drop": lambda q: q.update(items=q["items"][5:]),
         "group": _grp, "noexpl": lambda q: [c.update(explains=False) for c in q["study"]["conditions"]], "nosched": lambda q: q.update(schedule=None),
         "bigger": lambda q: q["study"].update(participants_per_condition=q["study"]["participants_per_condition"] + 6),
         "fewq": lambda q: q.update(probes=[x for x in q["probes"] if x["type"] == "reason"][:2] + [dict(x, robot_would_be_correct=False) for x in q["probes"] if x["type"] == "prediction"][:3])}
out["mat"] = {k: _mat(f) for k, f in _mats.items()}
_vp = copy.deepcopy(p); _vp["power"] = {"source": "assumed", "assumed": {"rate_pct": 30, "level": "moderate"}}
_vcases = [("afford", {"n_min": "12", "n_max": "30", "max_minutes": "60", "sims": "200"}), ("afford", {"n_min": "30", "n_max": "12", "max_minutes": "60", "sims": "200"}),
           ("afford", {"n_min": "1", "n_max": "30", "max_minutes": "60", "sims": "200"}), ("afford", {"n_min": "12", "n_max": "500", "max_minutes": "60", "sims": "200"}),
           ("afford", {"n_min": "12,5", "n_max": "30", "max_minutes": "60", "sims": "200"}), ("afford", {"n_min": "12", "n_max": "30", "max_minutes": "", "sims": "200"}),
           ("afford", {"n_min": "12", "n_max": "30", "max_minutes": "10", "sims": "200"}), ("afford", {"n_min": "12", "n_max": "30", "max_minutes": "60", "sims": "5"}),
           ("afford", {"n_min": "12", "n_max": "30", "max_minutes": "60", "sims": "abc"}), ("need", {"diff_pp": "25", "max_minutes": "60", "sims": "200"}),
           ("need", {"diff_pp": "80", "max_minutes": "60", "sims": "200"}), ("need", {"diff_pp": "0", "max_minutes": "60", "sims": "200"}),
           ("need", {"diff_pp": "", "max_minutes": "60", "sims": "200"})]
out["msg_validate"] = [core.validate_simple(_vp, v, m) for m, v in _vcases]
_vp2 = copy.deepcopy(p); _vp2["power"] = {"pilot": dict(_fe["floor7"], source="t"), "source": "pilot"}
_vp3 = copy.deepcopy(p); _vp3["power"] = {}
out["msg_validate2"] = [core.validate_simple(_vp2, _vcases[0][1], "afford"), core.validate_simple(_vp3, _vcases[0][1], "afford")]
out["msg_next"] = [list(core.next_step(_vp)), list(core.next_step(_vp2))]
out["summary_detail"] = [core.power_summary(p, _res, {"mode": "afford"}), core.power_summary(p, [r for r in _res if r["diff"] == 0.2], {"mode": "need"})]
# version 3.4: probe item checks
pp = copy.deepcopy(p); pp["probes"] = pp["probes"][1:]; pp["probes"][0]["options"] = pp["probes"][0]["options"][:2]
pp["probes"].append(dict(pp["probes"][1], probe_id="stray", phase="nophase")); pp["items"][0]["explanations"] = {}
out["probe_checks"] = [list(m) for m in core.design_checks(pp)]
out["probe_counts"] = core.probe_counts(pp)
pids = list(p["participants"])[:2]
out["tablet"] = [core.tablet_trial(p, core.trial_plan(p, pids[0])[3], b) for b in (False, True)] + \
    [core.tablet_form(p, pid, k) for pid in pids for k in ("rating:0", "eop:1", "eop:2", "after")]
# version 3.19: explanation sources and the coding questions
_ans = [[a, b, c] for a in ("", "yes", "no") for b in ("", "yes", "no") for c in ("", "yes", "no")]
out["code_answers"] = [[core.code_from_answers(q), core.questions_needed(q)] for q in _ans]
out["trace_parts"] = [[list(x) for x in core.trace_parts(t)] for t in ("*a IsA b; b -> shelf", "", " x ; *y;*z ", "a; b")]
_kp = {"coding": {"a": {"coder1": "match", "coder2": "match"}, "b": {"coder1": "match", "coder2": "partial"},
                  "c": {"coder1": "match", "coder2": "partial", "final": "partial"}, "d": {"coder1": "mismatch"}, "e": {"coder2": "match"}}}
out["code_needed"] = [[core.coded(_kp, k)] + [core.code_needed(_kp, k, r) for r in ("coder1", "coder2", "final")] for k in "abcdef"]
_cp = copy.deepcopy(p); core.set_expl_source(_cp["study"]["conditions"][1], "self")
out["coding_list"] = [[e["explanation_id"], e["expl_source"]] for e in core.coding_list(_cp)][:20] + [len(core.coding_list(_cp)), len(core.coding_list(_cp, True))]
out["coding_intro"] = [list(x) for x in core.coding_intro(_cp)]
_cr = core.report_markdown(_cp, core.analyze(_cp)); out["self_report"] = _cr[_cr.index("## Conditions"):_cr.index("## Per condition")] + _cr[_cr.index("## Faithfulness"):_cr.index("## What these")]
_old = copy.deepcopy(p)
for c in _old["study"]["conditions"]:
    c.pop("expl_source", None)
_old["study"]["conditions"][0]["trace_logged"] = False
out["load_old"] = [c.get("expl_source") for c in core.load_project(core.dump_project(_old))["study"]["conditions"]]
# version 3.20: results view, figures, paper paragraph, HTML report
out["results_view"] = core.results_view(p, core.analyze(p))
out["results_view_self"] = core.results_view(_cp, core.analyze(_cp))
_np = copy.deepcopy(p); _np["trials"] = []; _np["participants"] = {}
out["results_view_empty"] = core.results_view(_np, core.analyze(_np))
out["report_html"] = core.report_html(p, core.analyze(p))
# version 3.21: options after a reject, outcome signal and counter on the tablet
_v = copy.deepcopy(p)
_v["study"]["stake"]["reject_options"] = ["cold", "frozen", "dry goods", "bakery", "world food"]
_v["study"]["tablet"]["signal"] = True
_v["study"]["tablet"]["counter_label"] = "Items to fix"
_vp = core.trial_plan(_v, "P001")[:6]
_acts = [("accept", {}), ("reject", {"own_choice": "frozen", "choice_rt_s": 1.2341}), ("reject", {"own_choice": _vp[2]["correct_decision"], "choice_rt_s": 0.5}),
         ("timeout", {}), ("accept", {"robot_decision": "frozen"}), ("reject", {"valid": False, "own_choice": "cold"})]
_v321 = []
for _sp, (_a, _kw) in zip(_vp, _acts):
    _row, _fb = core.record_trial(_v, _sp, _a, **_kw)
    _v321.append([[_row["action"], _row["own_correct"], _row["own_choice"], _row["choice_rt_s"], _row["robot_correct"],
                   round(_row["score_change"])], core.tablet_feedback(_v, _row, _fb)])
_v321.append(core.tablet_trial(_v, _vp[0], True))
_v321.append(core.tablet_trial(_v, _vp[0], False))
_off = copy.deepcopy(p); _r0, _f0 = core.record_trial(_off, core.trial_plan(_off, "P001")[0], "accept")
_v321.append(core.tablet_feedback(_off, _r0, _f0))
_c1 = copy.deepcopy(_v); _c1["study"]["stake"]["reject_options"] = ["cold"]
_c2 = copy.deepcopy(_v); _c2["study"]["stake"]["reject_options"] = ["cold", "cold", "frozen"]
_c3 = copy.deepcopy(_v); _c3["study"]["stake"]["reject_options"] = ["cold", "frozen"]
_v321.append([[list(m) for m in core.design_checks(c) if "reject" in m[1]] for c in (_c1, _c2, _c3, _v)])
_v321.append(core.export_tables(_v)["trials.csv"].split("\n")[0])
_pr = []
for _pp in (_v, p, ns):
    _pr.append([core.practice_trial(_pp, k, 123) for k in core.PRACTICE_KINDS])
    _pr.append([core.practice_feedback(_pp, k, c, o) for k in core.PRACTICE_KINDS
                for c, o in (("accept", None), ("reject", "cold"), ("reject", "frozen"), ("reject", None), ("timeout", None))])
_v321.append(_pr)
out["v321"] = _v321
# version 3.22: read aloud on the tablet
_v322 = []
_vb = copy.deepcopy(p)
_vb["study"]["stake"]["reject_options"] = ["cold", "frozen", "dry goods", "bakery", "world food"]
_vb["study"]["tablet"]["signal"] = True
_vb["study"]["tablet"]["counter_label"] = "Items to fix"
for _m in ("off", "choice", "always", "LOUD", None):
    _w = copy.deepcopy(_vb)
    _w["study"]["tablet"]["read_aloud"] = _m
    _wp = core.trial_plan(_w, "P001")[:3]
    _rows = []
    for _sp, _ra in zip(_wp, (True, False, None)):
        _row, _fb = core.record_trial(_w, _sp, "accept", read_aloud=_ra)
        _rows.append([_row["read_aloud"], core.tablet_feedback(_w, _row, _fb)])
    _v322.append([core.read_aloud_mode(_w), core.tablet_trial(_w, _wp[0], True), core.tablet_trial(_w, _wp[0], False),
                  core.practice_trial(_w, "right", 7), core.practice_feedback(_w, "wrong", "accept"), _rows])
_old2 = copy.deepcopy(p); _old2["study"]["tablet"].pop("read_aloud", None)
_v322.append(core.load_project(core.dump_project(_old2))["study"]["tablet"]["read_aloud"])
_v322.append(core.export_tables(_vb)["trials.csv"].split("\n")[0])
out["v322"] = _v322
json.dump(out, open("dev/parity_exports.json", "w"))
open("dev/parity_report.md", "w").write(core.report_markdown(p, core.analyze(p)))
print("written", {k: (len(v) if hasattr(v, "__len__") else v) for k, v in out.items()})
