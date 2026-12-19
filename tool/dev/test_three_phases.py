"""A three-phase study end to end, without items (Wizard-of-Oz style): python3.12 dev/test_three_phases.py"""
import random, sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "python"))
import core
p = core.example_design()
p["items"], p["probes"] = [], []
p["study"]["phases"] = [{"label": "high", "reliability": 0.9, "trials": 20}, {"label": "mid", "reliability": 0.75, "trials": 20},
                        {"label": "low", "reliability": 0.6, "trials": 20}]
p["study"]["participants_per_condition"] = 12
print("design checks:", [m for m in core.design_checks(p) if m[0] == "error"])
p["schedule"] = core.build_schedule(p)
orders = {tuple(a["phase_order"]) for a in p["schedule"]["assignment"]}
print("phase orders used:", len(orders), sorted(orders))
rnd = random.Random(3)
for a in p["schedule"]["assignment"]:
    pid = a["participant_id"]; core.ensure_participant(p, pid)
    p["participants"][pid]["comprehension_passed"] = "yes"
    for occ in range(4):
        core.set_ratings(p, pid, occ, {it: rnd.randint(2, 7) for it in p["study"]["mdmt_forms"][core.mdmt_form_for(occ)]})
    bias = {"trace_expl": -0.6, "llm_expl": 0.3, "no_expl": 0.5}[a["condition"]]
    for spec in core.trial_plan(p, pid):
        pa = 1 / (1 + pow(2.718, -(bias + (1.5 if spec["planned_correct"] else -0.5) + rnd.gauss(0, 0.8))))
        core.record_trial(p, spec, "accept" if rnd.random() < pa else "reject", rt_s=rnd.uniform(1, 5))
    for pos in (1, 2, 3):
        core.set_end_of_phase(p, pid, pos, rnd.randint(10, 19), [rnd.randint(2, 5) for _ in core.ESS_ITEMS], {})
    p["participants"][pid]["stake_check"] = "4"
    assert all(s["done"] for s in core.session_steps(p, pid) if not s["key"].startswith("eop")) 
res = core.analyze(p)
print("trials:", len(p["trials"]), "wrong per participant:", sum(1 for t in p["trials"] if t["participant_id"] == "P001" and not t["robot_correct"]))
print("per phase rows:", len(res["per_phase"]), "phases seen:", sorted({r["phase_label"] for r in res["per_phase"]}))
pr = res["primary"]
print("primary:", pr.get("model"), "| OR", pr.get("or"), "p", pr.get("p"))
print("messages:", res["messages"])
print(core.report_markdown(p, res)[:600])
