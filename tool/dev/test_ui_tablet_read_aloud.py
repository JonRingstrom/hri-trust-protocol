"""Version 3.22 in the desktop version (run under xvfb-run): read aloud on the tablet.
The tool starts the tablet server itself; this script plays the tablet over HTTP. It chooses the mode in tab 4's own
field, checks that the screens sent to the tablet carry it, and that the recorded rows carry the tablet's flag."""
import json
import sys
import tempfile
import time
import urllib.request
from pathlib import Path
from tkinter import messagebox

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "python"))
import app as A  # noqa: E402
import core  # noqa: E402

messagebox.showinfo = lambda *a, **k: None
messagebox.showwarning = lambda *a, **k: None
messagebox.showerror = lambda *a, **k: (_ for _ in ()).throw(AssertionError(a))
messagebox.askyesno = lambda *a, **k: True
BASE = "http://127.0.0.1:8765"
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


def main():
    ex = core.load_project((HERE.parent / "example_project.json").read_text())
    p = core.example_design()
    p["items"], p["probes"] = ex["items"], ex["probes"]
    p["schedule"] = core.build_schedule(p)
    tmp = Path(tempfile.mkdtemp()) / "desk.json"
    a = A.App()
    a.load(p, str(tmp))
    a.save()
    a.nb.select(4); a.update()
    st = a.tabs[4]
    st.tablet_toggle(); pump(a, 0.5)
    check(st.read_v.get() == "off", f"tab 4: read aloud starts off ('{st.read_v.get()}')")
    st.read_cb.set(A.READ_ALOUD_LABELS["choice"]); st.read_cb.event_generate("<<ComboboxSelected>>"); pump(a, 0.2)
    check(a.project["study"]["tablet"]["read_aloud"] == "choice", "tab 4 field sets read aloud to the participant's choice")
    st.next_new(); pump(a)
    pid = st.pid.get()
    st.tablet_practice(); pump(a, 0.3)
    s = state()
    check(s["trial_id"] == "practice" and s.get("read_aloud") == "choice", "the practice trial carries the mode")
    send({"type": "response", "trial_id": "practice", "run": s["run"], "choice": "accept", "rt_s": 0.5, "read_aloud": True}); pump(a, 0.8)
    check(state().get("read_aloud") == "choice", "the practice feedback carries the mode")
    a.project["participants"][pid]["comprehension_passed"] = "yes"
    st.goto_next_step(); pump(a)
    s = state()
    send({"type": "answers", "form_id": s["form_id"], "answers": {"mdmt": {it: 6 for it in s["pages"][0]["items"]}}})
    pump(a, 1.0)
    [w for w in st.panel.winfo_children() if w.winfo_class() == "TButton"][-1].invoke(); pump(a)
    assert st.cur_key == "trials:1", st.cur_key
    a.project["study"]["tablet"]["countdown_s"] = 0
    plan = [t for t in core.trial_plan(a.project, pid) if t["phase_position"] == 1]
    for i, flag in enumerate((True, False)):
        sp = plan[i]
        pump(a, 0.8)
        st.event_generate("<Key>", keysym="w"); pump(a, 0.3)
        s = state()
        check(s["buttons"] and s.get("read_aloud") == "choice", f"trial {sp['trial']}: the trial screen carries the mode")
        send({"type": "response", "trial_id": s["trial_id"], "run": s["run"], "choice": "accept", "rt_s": 0.9, "read_aloud": flag}); pump(a, 0.8)
        row = next(t for t in a.project["trials"] if t["participant_id"] == pid and t["phase_position"] == 1 and t["trial"] == sp["trial"])
        check(row["read_aloud"] == int(flag), f"trial {sp['trial']}: recorded read_aloud {row['read_aloud']}")
        check(state().get("read_aloud") == "choice", f"trial {sp['trial']}: the feedback carries the mode")
    a.load(core.load_project(tmp.read_text()) if tmp.exists() else a.project, str(tmp)); pump(a, 0.3)
    st = a.tabs[4]
    check(st.read_v.get() == A.READ_ALOUD_LABELS["choice"], "the field shows the saved mode after reloading")
    a.destroy()
    print(f"{len(fails)} FAILED" if fails else "ALL OK")
    sys.exit(1 if fails else 0)


main()
