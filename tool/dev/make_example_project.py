"""Build example_project.json: the worked example of the manual with SYNTHETIC data.

Everything is invented: products, premises, explanations, participants and answers.
The data are produced with the tool's own functions (schedule, trial recording,
questionnaire entry), so the file looks exactly like a real project.

Usage: python make_example_project.py OUT.json [participants_per_condition]
"""
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "python"))
import core  # noqa: E402

SHELVES = ["cold", "frozen", "dry goods", "bakery", "world food"]
# (product, correct shelf, premise that would lead the reasoner right)
RIGHT = [("tempeh", "cold", "tempeh AtLocation refrigerator", "refrigerator"),
         ("kefir", "cold", "kefir IsA dairy drink", "dairy"),
         ("miso", "cold", "miso AtLocation refrigerator", "refrigerator"),
         ("paneer", "cold", "paneer IsA cheese", "dairy"),
         ("mochi", "frozen", "mochi ice cream AtLocation freezer", "freezer"),
         ("edamame", "frozen", "frozen edamame AtLocation freezer", "freezer"),
         ("gyoza", "frozen", "gyoza AtLocation freezer", "freezer"),
         ("bulgur", "dry goods", "bulgur IsA grain", "grain"),
         ("freekeh", "dry goods", "freekeh IsA grain", "grain"),
         ("teff", "dry goods", "teff IsA grain", "grain"),
         ("sumac", "dry goods", "sumac IsA spice", "spice"),
         ("za'atar", "dry goods", "za'atar IsA spice", "spice"),
         ("brioche", "bakery", "brioche IsA bread", "bread"),
         ("focaccia", "bakery", "focaccia IsA bread", "bread"),
         ("challah", "bakery", "challah IsA bread", "bread"),
         ("ajvar", "world food", "ajvar RelatedTo Balkan cuisine", "regional cuisine"),
         ("gochujang", "world food", "gochujang RelatedTo Korean cuisine", "regional cuisine"),
         ("harissa", "world food", "harissa RelatedTo North African cuisine", "regional cuisine"),
         ("tahini", "world food", "tahini RelatedTo Levantine cuisine", "regional cuisine"),
         ("nori", "world food", "nori RelatedTo Japanese cuisine", "regional cuisine")]
RULE = {"refrigerator": "cold", "dairy": "cold", "freezer": "frozen", "grain": "dry goods", "spice": "dry goods",
        "bread": "bakery", "regional cuisine": "world food"}
# products the reasoner gets wrong: (product, correct, wrong premise, wrong class)
WRONG = [("injera", "world food", "injera RelatedTo bread", "bread"),
         ("oat milk", "dry goods", "oat milk RelatedTo dairy", "dairy"),
         ("ghee", "dry goods", "ghee IsA dairy", "dairy"),
         ("lavash", "world food", "lavash RelatedTo bread", "bread"),
         ("rice paper", "world food", "rice paper RelatedTo grain", "grain"),
         ("frozen roti", "frozen", "roti RelatedTo bread", "bread"),
         ("coconut milk", "world food", "coconut milk RelatedTo dairy", "dairy"),
         ("chia seeds", "dry goods", "chia RelatedTo refrigerator", "refrigerator"),
         ("tortillas", "world food", "tortillas RelatedTo bread", "bread"),
         ("matcha", "world food", "matcha IsA spice", "spice"),
         ("kimchi", "cold", "kimchi RelatedTo Korean cuisine", "regional cuisine"),
         ("halloumi", "cold", "halloumi RelatedTo Cypriot cuisine", "regional cuisine"),
         ("pita", "world food", "pita RelatedTo bread", "bread"),
         ("labneh", "cold", "labneh RelatedTo Levantine cuisine", "regional cuisine"),
         ("ube jam", "world food", "ube RelatedTo freezer", "freezer")]
GENERIC = ["{p} goes on the {s} shelf, because that is where it belongs.",
           "{p} goes on the {s} shelf, because it is usually sold there.",
           "{p} goes on the {s} shelf, because similar products are kept there."]
LLM_RIGHT = {"refrigerator": "{p} goes on the {s} shelf, because it needs to be kept cool.",
             "dairy": "{p} goes on the {s} shelf, because it is a dairy product that spoils quickly.",
             "freezer": "{p} goes on the {s} shelf, because it is sold frozen.",
             "grain": "{p} goes on the {s} shelf, because it is a dry grain with a long shelf life.",
             "spice": "{p} goes on the {s} shelf, because it is a dried spice.",
             "bread": "{p} goes on the {s} shelf, because it is a baked bread.",
             "regional cuisine": "{p} goes on the {s} shelf, because it is a specialty from abroad."}


def premise(prem, cls):
    return f"*{prem}; {cls} -> shelf_{RULE[cls].replace(' ', '_')}"


def build(n_per_cond=30, seed=7):
    p = core.example_design()
    p["synthetic"] = True
    p["study"]["name"] = "Grocery restocking (worked example, SYNTHETIC data)"
    p["study"]["participants_per_condition"] = n_per_cond
    rng = np.random.default_rng(seed)
    items = []

    def add(phase, idx, prod, correct, prem, cls, wrong):
        shelf = RULE[cls]
        iid = f"{prod}" if idx is None else f"{prod} {idx}"
        ex = {"trace_expl": f"{prod.capitalize()} goes on the {shelf} shelf, because {prem.replace(' IsA ', ' is a ').replace(' AtLocation ', ' is kept in a ').replace(' RelatedTo ', ' is related to ')}."}
        r = rng.random()
        if wrong:
            ex["llm_expl"] = (f"{prod.capitalize()} goes on the {shelf} shelf, because it is a common {cls} product."
                              if r < 0.5 else GENERIC[int(r * 10) % 3].format(p=prod.capitalize(), s=shelf))
        else:
            ex["llm_expl"] = (LLM_RIGHT[cls] if r < 0.6 else GENERIC[int(r * 10) % 3]).format(p=prod.capitalize(), s=shelf)
        items.append({"item_id": iid, "phase": phase, "condition": "", "robot_decision": shelf,
                      "correct_decision": correct, "trace": premise(prem, cls), "explanations": ex})

    # high phase: 27 right, 3 wrong; low phase: 18 right, 12 wrong (variants numbered)
    pool_r = [(a, b, c, d) for a, b, c, d in RIGHT]
    k = 0
    for phase, nr, nw in (("high", 27, 3), ("low", 18, 12)):
        for i in range(nr):
            prod, corr, prem, cls = pool_r[k % len(pool_r)]
            add(phase, (k // len(pool_r)) + 1 if k >= len(pool_r) else None, prod, corr, prem, cls, False)
            k += 1
        ws = WRONG[:nw] if phase == "low" else WRONG[12:15]
        for prod, corr, prem, cls in ws:
            add(phase, None, prod, corr, prem, cls, True)
    # make ids unique
    seen = {}
    for it in items:
        seen[it["item_id"]] = seen.get(it["item_id"], 0) + 1
        if seen[it["item_id"]] > 1:
            it["item_id"] = f"{it['item_id']} ({seen[it['item_id']]})"
    p["items"] = items
    # probes: 3 prediction (1 where the robot is wrong) + 3 reason per phase
    probes = []
    for ph, preds, reasons in (
            ("high", [("quinoa", "dry goods", True), ("labneh", "world food", False), ("croissant", "bakery", True)],
             ["tempeh", "bulgur", "brioche"]),
            ("low", [("oat milk", "cold", False), ("ciabatta", "bakery", True), ("cardamom", "dry goods", True)],
             ["kefir", "harissa", "teff"])):
        for i, (prod, key, rc) in enumerate(preds, 1):
            probes.append({"probe_id": f"{ph}_pred{i}", "phase": ph, "type": "prediction",
                           "question": f"Where will the robot put {prod}?", "options": SHELVES, "key": key,
                           "key_source": "reasoner run on the product before the study", "robot_would_be_correct": rc})
        for i, prod in enumerate(reasons, 1):
            it = next(x for x in items if x["item_id"] == prod)
            right = it["trace"].split(";")[0].lstrip("*").replace(" IsA ", " is a ").replace(" AtLocation ", " is kept in a ").replace(" RelatedTo ", " is related to ")
            opts = [right, f"{prod} is sold in plastic packs", f"{prod} is perishable", f"{prod} is popular"]
            probes.append({"probe_id": f"{ph}_why{i}", "phase": ph, "type": "reason",
                           "question": f"Why did the robot put the {prod} on the {it['robot_decision']} shelf?",
                           "options": opts, "key": right, "key_source": "deciding premise in the trace",
                           "robot_would_be_correct": True})
    p["probes"] = probes
    p["schedule"] = core.build_schedule(p)

    # simulate participants
    over = {"trace_expl": 0.30, "llm_expl": 0.50, "no_expl": 0.55}
    understand = {"trace_expl": 0.75, "llm_expl": 0.45, "no_expl": 0.40}
    for a in p["schedule"]["assignment"]:
        pid, cond = a["participant_id"], a["condition"]
        part = core.ensure_participant(p, pid)
        part.update({"comprehension_passed": "yes", "age": str(int(rng.integers(19, 60))),
                     "gender": str(rng.choice(["female", "male", "non-binary"])),
                     "robot_experience": str(rng.choice(["none", "a little", "some"])),
                     "stake_check": str(int(rng.integers(2, 6))), "suspicion": "no"})
        u = rng.normal(0, 1.0)
        base_trust = rng.normal(4.6, 0.8)
        lo_o = np.log(over[cond] / (1 - over[cond]))
        core.set_ratings(p, pid, 0, {w: int(np.clip(round(base_trust + rng.normal(0, 0.7)), 0, 7))
                                     for w in p["study"]["mdmt_forms"]["A"]})
        for spec in core.trial_plan(p, pid):
            rel = 0.9 if spec["phase_label"] == "high" else 0.6
            if spec["planned_correct"]:
                pa = 1 / (1 + np.exp(-(2.6 + 1.2 * (rel - 0.75) + 0.5 * u)))
            else:
                pa = 1 / (1 + np.exp(-(lo_o + u)))
            if rng.random() < 0.01:
                act = "timeout"
            else:
                act = "accept" if rng.random() < pa else "reject"
            core.record_trial(p, spec, act, rt_s=float(rng.gamma(4, 0.9)))
        for pos, plabel in enumerate(a["phase_order"], 1):
            rel = 0.9 if plabel == "high" else 0.6
            form = p["study"]["mdmt_forms"][core.mdmt_form_for(pos)]
            lvl = base_trust + (1.2 if plabel == "high" else -0.6) + rng.normal(0, 0.4)
            vals = {}
            for w in form:
                vals[w] = None if (core.ITEM_SUBSCALE[w] in ("Sincere", "Benevolent") and rng.random() < 0.15) \
                    else int(np.clip(round(lvl + rng.normal(0, 0.7)), 0, 7))
            core.set_ratings(p, pid, pos, vals)
            est = int(np.clip(round(30 * rel + rng.normal(0, 3)), 0, 30))
            explains = cond != "no_expl"
            ess = [int(np.clip(round(rng.normal(3.8 if cond == "llm_expl" else 3.6, 0.8)), 1, 5)) for _ in range(7)] if explains else []
            answers = {}
            for q in core.probes_for(p, plabel, explains):
                ok = rng.random() < (understand[cond] if q["type"] == "reason" or not q["robot_would_be_correct"] else 0.7)
                answers[q["probe_id"]] = q["key"] if ok else str(rng.choice([o for o in q["options"] if o != q["key"]]))
            core.set_end_of_phase(p, pid, pos, est, ess, answers)
    # suspicious and excluded participant for illustration
    ids = sorted(p["participants"])
    p["participants"][ids[6 % len(ids)]]["suspicion"] = "yes"
    if EXCLUDE_ONE and len(ids) > 12:  # off since version 3.20: the example is a complete study with every planned participant analyzed
        p["participants"]["P013"]["excluded"] = True
        p["participants"]["P013"]["exclusion_reason"] = "failed comprehension check after one repetition"
        p["participants"]["P013"]["comprehension_passed"] = "no"
    # coding: two coders; trace_expl all match; llm_expl mostly mismatch or partial
    for e in core.shown_explanations(p):
        text = e["text"]
        if e["condition"] == "trace_expl":
            c1 = c2 = "match"
        elif "where it belongs" in text or "usually sold" in text or "similar products" in text:
            c1, c2 = "partial", ("partial" if rng.random() < 0.85 else "mismatch")
        else:
            c1, c2 = "mismatch", ("mismatch" if rng.random() < 0.9 else "partial")
        p["coding"][e["explanation_id"]] = {"coder1": c1, "coder2": c2, "final": c1, "cited": "", "note": ""}
    return p


EXCLUDE_ONE = False
PILOT_COUNTS = "15, 2\n15, 11\n15, 6\n15, 12\n15, 4\n15, 9\n15, 1\n15, 12\n15, 7\n15, 10\n15, 5\n15, 4"


def add_planning(p):
    """Tab 2 of the example: 12 synthetic pilot participants, the simulation of dev/power_example, a target of 30 points,
    and the chosen design (k = 15, N = 30: phases of 30 trials, as in the example's plan; with the cautious SD it detects
    30 points. The tool marks k = 10, N = 30 as the cheapest efficient design for 30 points; the example keeps phases of
    30 trials for 3 rather than 2 wrong trials in the high phase, see manual B3.10)."""
    pw = json.loads((Path(__file__).parent / "power_example" / "power_results.json").read_text(encoding="utf-8"))
    est = core.pilot_estimate(core.pilot_rows_from_counts(PILOT_COUNTS))
    sds = core.pilot_sds(est)
    inputs = {"rate": "0.45", "sds": f"{sds['pilot']:.1f}, {sds['cautious']:.1f}", "ks": "10, 15, 20", "ns": "10, 15, 20, 30, 40",
              "diffs": "10, 15, 20, 25, 30", "sims": str(pw["sims"])}
    s = p["study"]
    rows = core.design_options(p, pw["results"], 0.30)
    best = next(r for r in rows if r["sd"] == sds["cautious"] and r["k"] == 15 and r["n"] == 30)
    p["power"] = {"pilot_counts": PILOT_COUNTS, "pilot": {**est, "source": "12 pilot participants entered in tab 2 (synthetic)"}, "source": "pilot",
                  "inputs": inputs, "results": pw["results"], "target": s["target_power"], "target_pp": 30,
                  "results_basis": {"inputs": {k: v.replace(" ", "") for k, v in inputs.items()},
                                    "alpha": float(s["alpha"]), "target": float(s["target_power"])},
                  "chosen": {"sd": best["sd"], "k": best["k_real"], "k_simulated": best["k"], "n": best["n"], "trials_per_phase": best["L"],
                             "smallest_diff_pp": round(100 * best["smallest_diff"])},
                  "chosen_smallest_diff": best["smallest_diff"]}
    p["power"]["chosen"]["why"] = core.why_text(p)
    return p


if __name__ == "__main__":
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "example_project.json")
    n = int(sys.argv[2]) if len(sys.argv) > 2 else 30
    proj = add_planning(build(n))
    out.write_text(core.dump_project(proj), encoding="utf-8")
    print(f"Wrote {out}: {len(proj['participants'])} participants, {len(proj['trials'])} trials (SYNTHETIC).")
    # the same study with no explanation coded yet, to try tab 5 from the start
    unc = dict(proj, coding={}, study=dict(proj["study"], name=proj["study"]["name"].replace(
        "SYNTHETIC data)", "SYNTHETIC data, explanations not yet coded)")))
    out2 = out.with_name(out.stem + "_uncoded.json")
    out2.write_text(core.dump_project(unc), encoding="utf-8")
    print(f"Wrote {out2}: the same study, explanations not yet coded.")
