"""Version 3.21 in the desktop version (run under xvfb-run): options after a reject, the outcome signal and the counter.
The tool starts the tablet server itself; this script plays the tablet over HTTP."""
import json
import sys
import tempfile
import time
import urllib.request
from pathlib import Path
from tkinter import messagebox, ttk

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "python"))
import app as A  # noqa: E402
import core  # noqa: E402

infos = []
messagebox.showinfo = lambda *a, **k: infos.append(a[1] if len(a) > 1 else "")
messagebox.showwarning = lambda *a, **k: None
messagebox.showerror = lambda *a, **k: (_ for _ in ()).throw(AssertionError(a))
messagebox.askyesno = lambda *a, **k: True
BASE = "http://127.0.0.1:8765"
OPTS = ["cold", "frozen", "dry goods", "bakery", "world food"]
SECRET = {"robot_correct", "planned_correct", "correct_decision", "outcome", "signal", "counter"}
fails = []


def check(cond, what):
    print(("OK   " if cond else "FAIL ") + what)
    if not cond:
        fails.append(what)


def state():
    with urllib.request.urlopen(BASE + "/api/state", timeout=1) as r:
        return json.loads(r.read())


def send(ev):
    req = urllib.request.Request(BASE + "/api/event", data=json.dumps(ev).encode(), headers={"Content-Type": "text/plain"})
    urllib.request.urlopen(req, timeout=1).read()


def pump(a, secs=0.6):
    end = time.time() + secs
    while time.time() < end:
        a.update()
        time.sleep(0.02)


def widgets(w):
    for c in w.winfo_children():
        yield c
        yield from widgets(c)


def main():
    ex = core.load_project((HERE.parent / "example_project.json").read_text())
    p = core.example_design()
    p["items"], p["probes"] = ex["items"], ex["probes"]
    p["schedule"] = core.build_schedule(p)
    tmp = Path(tempfile.mkdtemp()) / "desk.json"
    a = A.App()
    a.load(p, str(tmp))
    a.save()
    # tab 1: the options field
    plan_tab = next(t for t in a.tabs if hasattr(t, "opts_v"))
    plan_tab.opts_v.set(" | ".join(OPTS)); pump(a, 0.2)
    check(a.project["study"]["stake"]["reject_options"] == OPTS, "tab 1 field stores the options as a list")
    a.nb.select(4); a.update()
    st = a.tabs[4]
    st.tablet_toggle(); pump(a, 0.5)
    st.signal_v.set(True); st._set_tablet("signal", True)
    st.counter_v.set("Items to fix"); pump(a, 0.2)
    check(a.project["study"]["tablet"]["signal"] is True and a.project["study"]["tablet"]["counter_label"] == "Items to fix",
          "tab 4 fields set signal and counter")
    st.next_new(); pump(a)
    pid = st.pid.get()
    runs = []
    for kind, press, own, want in (("right", "accept", None, "good"), ("wrong", "accept", None, "bad"),
                                   ("right", "reject", "frozen", "bad"), ("wrong", "reject", "frozen", "good")):
        check(st.practice_btn.cget("text").endswith(f"robot {kind}"), f"practice button says robot {kind}")
        st.tablet_practice(); pump(a, 0.3)
        s = state()
        runs.append(s["run"])
        check(s["trial_id"] == "practice" and s["buttons"] and s.get("choices") == OPTS and not (SECRET & set(s)),
              f"practice ({kind}) sent with a new run, options, and no outcome")
        ev = {"type": "response", "trial_id": "practice", "run": s["run"], "choice": press, "rt_s": 0.5}
        if own:
            ev["own_choice"] = own; ev["choice_rt_s"] = 0.3
        send(ev); pump(a, 0.8)
        fb = state()
        check(fb["screen"] == "feedback" and fb["text"].startswith("Practice.") and fb.get("signal") == want,
              f"practice ({kind}, {press}{' ' + own if own else ''}): {want}, '{fb['text']}'")
    check(len(set(runs)) == len(runs), "every practice send has its own run (can be sent again)")
    check(not [t for t in a.project["trials"] if t["participant_id"] == pid], "practice trials are not recorded")
    a.project["participants"][pid]["comprehension_passed"] = "yes"
    st.goto_next_step(); pump(a)
    s = state()
    send({"type": "answers", "form_id": s["form_id"], "answers": {"mdmt": {it: 6 for it in s["pages"][0]["items"]}}})
    pump(a, 1.0)
    [w for w in st.panel.winfo_children() if w.winfo_class() == "TButton"][-1].invoke(); pump(a)
    assert st.cur_key == "trials:1", st.cur_key
    a.project["study"]["tablet"]["countdown_s"] = 0
    plan = [t for t in core.trial_plan(a.project, pid) if t["phase_position"] == 1]
    bad = 0
    for i, (choice, own, expect) in enumerate([("accept", None, None), ("reject", "right", "reject_right"),
                                               ("reject", "wrong", "reject_wrong"), ("timeout", None, "timeout")]):
        sp = plan[i]
        st.event_generate("<Key>", keysym="w"); pump(a, 0.3)
        s = state()
        check(s["buttons"] and not (SECRET & set(s)) and s.get("choices") == OPTS and s.get("sound"),
              f"trial {sp['trial']}: screen before the answer has options, sound flag, and no correctness")
        ev = {"type": "response", "trial_id": s["trial_id"], "run": s["run"], "choice": choice, "rt_s": 0.9 if choice != "timeout" else None}
        if own:
            ev["own_choice"] = sp["correct_decision"] if own == "right" else next(o for o in OPTS if o != sp["correct_decision"])
            ev["choice_rt_s"] = 0.4
        send(ev); pump(a, 0.8)
        row = next(t for t in a.project["trials"] if t["participant_id"] == pid and t["phase_position"] == 1 and t["trial"] == sp["trial"])
        fb = state()
        outcome = expect or ("accept_right" if row["robot_correct"] else "accept_wrong")
        sig = "bad" if outcome in core.BAD_OUTCOMES else "good"
        bad += sig == "bad"
        check(fb["screen"] == "feedback" and fb.get("outcome") == outcome and fb.get("signal") == sig
              and fb.get("counter") == {"label": "Items to fix", "value": bad},
              f"trial {sp['trial']}: feedback {fb.get('outcome')}, {fb.get('signal')}, counter {fb.get('counter')}")
        if own:
            check(row["own_choice"] == ev["own_choice"] and row["own_correct"] == (1 if own == "right" else 0) and row["choice_rt_s"] == 0.4
                  and "Your choice" in fb["text"], f"trial {sp['trial']}: own choice {row['own_choice']} recorded, own_correct {row['own_correct']}")
    # manual recording with the tablet connected: a reject needs the own choice from the collapsed section
    sp = plan[4]
    n0 = len(a.project["trials"])
    pump(a, 0.9)   # past the double-press guard of the previous, automatic recording
    st.event_generate("<Key>", keysym="r"); pump(a, 0.3)
    check(len(a.project["trials"]) == n0 and any("own choice" in x for x in infos), "manual reject without an own choice is refused with a message")
    combo = next(w for w in widgets(st.panel) if isinstance(w, ttk.Combobox) and list(w.cget("values")) == OPTS)
    combo.set(sp["correct_decision"]); combo.event_generate("<<ComboboxSelected>>")
    a.after(800, lambda: None); pump(a, 0.8)
    st.event_generate("<Key>", keysym="r"); pump(a, 0.5)
    row = next(t for t in a.project["trials"] if t["participant_id"] == pid and t["phase_position"] == 1 and t["trial"] == sp["trial"])
    check(row["action"] == "reject" and row["own_choice"] == sp["correct_decision"] and row["own_correct"] == 1 and row["choice_rt_s"] is None,
          "manual reject with the own choice from the section is recorded")
    pump(a, 1.2)
    check(len(json.loads(tmp.read_text())["trials"]) == len(a.project["trials"]), "trials autosaved")
    a.tablet.disconnect()
    a.destroy()
    print("ALL OK" if not fails else f"{len(fails)} FAILED")
    sys.exit(1 if fails else 0)


main()
