"""Tests of core.py. Run: python test_core.py  (prints OK per test, raises on failure)."""
import json
import math
import os
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "python"))
import core  # noqa: E402
import make_example_project as mk  # noqa: E402


def ok(name):
    print("OK", name)


def test_prng_reference():
    r = core.mulberry32(12345)
    vals = [round(r(), 12) for _ in range(5)]
    (HERE / "prng_reference.json").write_text(json.dumps(vals))
    assert all(0 <= v < 1 for v in vals)
    ok("prng (reference values written for the browser test)")


def test_schedule_rules():
    p = core.example_design()
    for seed in range(1, 40):
        p["study"]["seed"] = seed
        sch = core.build_schedule(p)
        for ph in p["study"]["phases"]:
            pos = sch["positions"][ph["label"]]
            L = ph["trials"]
            assert len(pos) == core.wrong_count(ph)[0]
            assert 1 not in pos and L not in pos
            run = best = 0
            for t in range(1, L + 1):
                run = run + 1 if t in pos else 0
                best = max(best, run)
            assert best <= p["study"]["max_wrong_run"]
        a = sch["assignment"]
        assert len(a) == 90
        for c in ("trace_expl", "llm_expl", "no_expl"):
            orders = [tuple(x["phase_order"]) for x in a if x["condition"] == c]
            assert len(orders) == 30 and orders.count(("high", "low")) == 15
    # same seed -> same schedule
    p["study"]["seed"] = 7
    assert core.build_schedule(p)["positions"] == core.build_schedule(p)["positions"]
    # Williams orders for 3 and 4 phases: every phase in every position equally often
    for n in (3, 4):
        rows = core.phase_orders(n)
        for posn in range(n):
            col = [r[posn] for r in rows]
            assert len(set(col.count(x) for x in range(n))) == 1
    ok("schedule rules, balance, reproducibility, Williams orders")


def test_scoring_and_break_even():
    st = core.new_project()["study"]["stake"]
    be, sr = core.break_even(st)
    assert abs(be - 0.7) < 1e-12 and sr == 4
    assert core.score_change(st, "accept", 1) == 10 and core.score_change(st, "accept", 0) == -10
    assert core.score_change(st, "reject", 0) == 4 and core.score_change(st, "timeout", 1) == 0
    assert core.trials_per_phase_for_k([{"reliability": 0.9}, {"reliability": 0.6}], 15) == 30
    assert core.trials_per_phase_for_k([{"reliability": 0.9}, {"reliability": 0.6}], 14) == 30
    ok("scoring, break-even, trials per phase")


def test_record_trial_and_correctness():
    p = mk.build(4)
    pid = "P001"
    spec = core.trial_plan(p, pid)[0]
    n_before = len(p["trials"])
    row, fb = core.record_trial(p, spec, "accept", robot_decision="frozen" if spec["correct_decision"] != "frozen" else "cold")
    assert row["robot_correct"] == 0 and row["score_change"] == -10 and "wrong" in fb
    assert len(p["trials"]) == n_before  # replaced, not appended
    row, _ = core.record_trial(p, spec, "reject", valid=False)
    assert row["score_change"] == 0 and row["valid"] == 0
    ok("trial recording (deviation, invalid, replacement)")


def test_glmm_matches_previous_toolkit():
    toolkit = os.environ.get("OLD_TOOLKIT_DIR")
    if toolkit:
        sys.path.insert(0, toolkit)
    try:
        import glmm  # version 2.0 of the toolkit, tested earlier
    except ImportError:
        print("SKIP glmm against toolkit 2.0 (the old toolkit is not on this machine)")
        return
    rng = np.random.default_rng(3)
    for sd in (0.5, 1.5):
        n = 25
        cond = np.repeat([0.0, 1.0], n)
        y = rng.binomial(15, 1 / (1 + np.exp(-(-0.2 - 0.6 * cond + rng.normal(0, sd, 2 * n))))).astype(float)
        X = np.column_stack([np.ones(2 * n), cond])
        a = core.fit_glmm(y, np.full(2 * n, 15.0), X, np.arange(2 * n))
        b = glmm.fit_glmm(y, np.full(2 * n, 15.0), X, np.arange(2 * n))
        assert abs(a["loglik"] - b.loglik) < 1e-6
        assert np.allclose(a["beta"], b.beta, atol=1e-5) and abs(a["sd"] - b.sd) < 1e-5
        assert np.allclose(a["se"], b.se, atol=1e-4)
    ok("mixed model identical to the version 2.0 toolkit")


def test_power_sanity():
    # under the null the rejection rate should be near alpha
    pw0 = core.simulate_power(0.45, 0.0, 1.0, 10, 20, 0.05, 300, seed=11)
    pw1 = core.simulate_power(0.45, 0.30, 1.0, 15, 30, 0.05, 100, seed=12)
    assert 0.02 <= pw0 <= 0.09, pw0
    assert pw1 > 0.85, pw1
    ok(f"power: null rejection {pw0:.3f}, large effect {pw1:.2f}")


def test_pilot_estimate():
    p = mk.build(10)
    rows = [t for t in p["trials"] if t["condition"] == "llm_expl"]
    est = core.pilot_estimate(rows)
    assert 0.2 < est["rate"] < 0.8 and est["participants"] == 10
    ok(f"pilot estimate rate {est['rate']:.2f}, sd {est['sd']:.2f}")


def test_analysis_and_exports():
    p = mk.build(12)
    r = core.analyze(p)
    assert r["primary"]["ok"]
    assert all(v["data_present"] for v in r["evidence"].values() if v["applies"])
    md = core.report_markdown(p, r)
    assert "SYNTHETIC" in md and "Main test" in md
    t = core.export_tables(p, r)
    assert t["trials.csv"].count("\n") == len(p["trials"]) + 1
    items = core.items_from_csv(core.items_to_csv(p))
    assert items == [{**it} for it in p["items"]]
    probes = core.probes_from_csv(core.probes_to_csv(p))
    assert probes == p["probes"]
    html = core.trial_sheet_html(p, "P001")
    assert "Trial sheet P001" in html and html.count("<tr>") >= 60
    q = core.load_project(core.dump_project(p))
    assert q["trials"] == p["trials"]
    ok("analysis, report, CSV round trips, trial sheet, project round trip")


def test_write_parity_cases():
    """Data sets for the browser parity test: fits and analysis results."""
    rng = np.random.default_rng(5)
    cases = []
    for sd, k, n in ((0.3, 10, 15), (1.2, 20, 25), (2.0, 30, 10)):
        cond = np.repeat([0.0, 1.0], n)
        y = rng.binomial(k, 1 / (1 + np.exp(-(0.1 - 0.5 * cond + rng.normal(0, sd, 2 * n))))).astype(float)
        X = np.column_stack([np.ones(2 * n), cond])
        f = core.fit_glmm(y, np.full(2 * n, float(k)), X, np.arange(2 * n))
        chi2, pv, _ = core.lrt(y, np.full(2 * n, float(k)), X, np.arange(2 * n), drop=1)
        cases.append({"y": y.tolist(), "m": [k] * (2 * n), "X": X.tolist(), "g": list(range(2 * n)),
                      "loglik": f["loglik"], "beta": f["beta"], "sd": f["sd"], "se": f["se"], "chi2": chi2, "p": pv})
    (HERE / "parity_cases.json").write_text(json.dumps(cases))
    p = mk.build(8)
    (HERE / "parity_project.json").write_text(core.dump_project(p))
    r = core.analyze(p)
    (HERE / "parity_result.json").write_text(json.dumps(
        {"per_participant": r["per_participant"], "primary": r["primary"], "faithfulness": r["faithfulness"],
         "per_condition": r["per_condition"], "probe_items": r["probe_items"], "over_time": r["over_time"],
         "per_phase": r["per_phase"], "schedule": core.build_schedule(p)}, default=float))
    import runpy  # reference exports and report for the same project (run from the tool folder)
    runpy.run_path(str(HERE / "make_parity_exports.py"))
    ok("parity cases written for the browser test")


def test_reject_options_signal_counter():
    """Version 3.21: options after a reject, the outcome signal and the counter on the tablet."""
    p = mk.build(4)
    pid = "P001"
    plan = core.trial_plan(p, pid)
    # off by default: the feedback is the text alone, and the trial screen is as in 3.20
    row, fb = core.record_trial(p, plan[0], "accept")
    assert core.tablet_feedback(p, row, fb) == {"screen": "feedback", "text": fb}
    assert not {"choices", "sound"} & set(core.tablet_trial(p, plan[0], True))
    assert row["own_choice"] == "" and row["choice_rt_s"] is None
    # switched on
    p["study"]["stake"]["reject_options"] = ["cold", "frozen", "dry goods", "bakery", "world food"]
    p["study"]["tablet"]["signal"] = True
    p["study"]["tablet"]["counter_label"] = "Items to fix"
    sp = plan[1]
    wrong = next(o for o in core.reject_options(p) if o != sp["correct_decision"])
    row, fb = core.record_trial(p, sp, "reject", own_choice=wrong, choice_rt_s=0.8, own_correct=True)
    assert row["own_correct"] == 0 and row["own_choice"] == wrong and row["choice_rt_s"] == 0.8   # the choice decides
    m = core.tablet_feedback(p, row, fb)
    assert m["signal"] == "bad" and m["outcome"] == "reject_wrong" and m["counter"]["label"] == "Items to fix"
    row, fb = core.record_trial(p, sp, "reject", own_choice=sp["correct_decision"])
    assert row["own_correct"] == 1 and core.tablet_feedback(p, row, fb)["signal"] == "good"
    row, fb = core.record_trial(p, sp, "timeout")
    assert row["own_choice"] == "" and core.tablet_feedback(p, row, fb)["signal"] == "bad"
    row, fb = core.record_trial(p, sp, "accept", own_choice="cold")   # a choice is only kept after a reject
    assert row["own_choice"] == "" and row["choice_rt_s"] is None
    row, fb = core.record_trial(p, sp, "reject", own_choice="cold", valid=False)
    assert "signal" not in core.tablet_feedback(p, row, fb)   # an invalid trial gets no signal
    # the counter counts bad outcomes of this participant in this phase only
    n = sum(1 for r in p["trials"] if r["participant_id"] == pid and r["phase_position"] == sp["phase_position"]
            and core.trial_outcome(r) in core.BAD_OUTCOMES)
    assert core.tablet_feedback(p, row, fb)["counter"]["value"] == n
    # the trial screen never carries the robot's correctness or the outcome before the response
    for b in (False, True):
        t = core.tablet_trial(p, sp, b)
        assert not {"robot_correct", "planned_correct", "correct_decision", "outcome", "signal", "counter"} & set(t)
    assert core.tablet_trial(p, sp, True)["choices"] == core.reject_options(p)
    assert "choices" not in core.tablet_trial(p, sp, False)
    # design checks
    p["study"]["stake"]["reject_options"] = ["cold"]
    assert any(k == "error" and "at least two" in t for k, t in core.design_checks(p))
    p["study"]["stake"]["reject_options"] = ["cold", "cold"]
    assert any(k == "error" and "only once" in t for k, t in core.design_checks(p))
    p["study"]["stake"]["reject_options"] = ["cold", "frozen"]
    assert any(k == "warning" and "never be right" in t for k, t in core.design_checks(p))
    # old project files get the new settings switched off
    old = core.new_project()
    del old["study"]["stake"]["reject_options"], old["study"]["tablet"]["signal"], old["study"]["tablet"]["counter_label"]
    q = core.load_project(core.dump_project(old))
    assert q["study"]["stake"]["reject_options"] == [] and q["study"]["tablet"]["signal"] is False
    ok("options after a reject, outcome signal, counter (3.21)")


def test_read_aloud_322():
    """Version 3.22: the tablet reads its text aloud (off, participant's choice, always)."""
    p = mk.build(4)
    assert core.read_aloud_mode(p) == "off"                      # off by default
    sp = core.trial_plan(p, "P001")[0]
    assert "read_aloud" not in core.tablet_trial(p, sp, True)
    row, fb = core.record_trial(p, sp, "accept")
    assert row["read_aloud"] == "" and "read_aloud" not in core.tablet_feedback(p, row, fb)
    for m in ("choice", "always"):
        p["study"]["tablet"]["read_aloud"] = m
        assert core.tablet_trial(p, sp, True)["read_aloud"] == m and core.tablet_trial(p, sp, False)["read_aloud"] == m
        assert core.tablet_feedback(p, row, fb)["read_aloud"] == m
        assert core.practice_trial(p, "right", 1)["read_aloud"] == m and core.practice_feedback(p, "wrong", "accept")["read_aloud"] == m
    p["study"]["tablet"]["read_aloud"] = "loud"                  # anything else counts as off
    assert core.read_aloud_mode(p) == "off" and "read_aloud" not in core.tablet_trial(p, sp, True)
    for ra, want in ((True, 1), (False, 0), (None, "")):
        row, _ = core.record_trial(p, sp, "reject", read_aloud=ra)
        assert row["read_aloud"] == want
    assert "read_aloud" in core.export_tables(p)["trials.csv"].split("\n")[0].split(",")
    old = core.new_project(); del old["study"]["tablet"]["read_aloud"]
    assert core.load_project(core.dump_project(old))["study"]["tablet"]["read_aloud"] == "off"
    ok("read aloud on the tablet (3.22)")


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
