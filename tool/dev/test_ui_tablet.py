"""Desktop version with the participant tablet (run under xvfb-run). The tool starts the tablet
server itself; this script plays the tablet over HTTP. Also checks autosave and the pilot counts in tab 2."""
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


def tablet_state():
    with urllib.request.urlopen(BASE + "/api/state", timeout=1) as r:
        return json.loads(r.read())


def tablet_send(ev):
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
    # autosave: a change reaches the file within a second
    a.project["study"]["name"] = "Desktop tablet test"
    a.changed()
    pump(a, 1.2)
    assert json.loads(tmp.read_text())["study"]["name"] == "Desktop tablet test", "autosave"
    print("autosave OK")
    a.nb.select(4); a.update()
    st = a.tabs[4]
    st.tablet_toggle(); pump(a, 0.5)
    assert a.app if False else a.tablet.on, "tablet connect"
    st.next_new(); pump(a)
    pid = st.pid.get()
    print("tablet before:", tablet_state()["text"])
    # before: comprehension, practice
    st.tablet_practice(); pump(a, 0.3)
    s = tablet_state(); assert s["trial_id"] == "practice" and s["buttons"]
    a.project["participants"][pid]["comprehension_passed"] = "yes"
    st.goto_next_step(); pump(a)
    s = tablet_state(); assert s["screen"] == "form" and s["form_id"] == f"{pid}:rating:0", s
    tablet_send({"type": "answers", "form_id": s["form_id"], "answers": {"mdmt": {it: 6 for it in s["pages"][0]["items"]}}})
    pump(a, 1.0)
    assert all(v.get() == "6" for v in st.form_vars["mdmt"].values()), "prefill rating"
    print("rating prefilled from the tablet")
    # save via the button
    A_button = [w for w in st.panel.winfo_children() if getattr(w, "cget", None) and w.winfo_class() == "TButton"]
    A_button[-1].invoke(); pump(a)
    # one trial: W opens the window on the tablet, the tablet presses, the researcher records
    assert st.cur_key == "trials:1", st.cur_key
    s = tablet_state(); assert s["screen"] == "trial" and not s["buttons"]
    st.event_generate("<Key>", keysym="w"); pump(a, 0.3)
    s = tablet_state(); assert s["buttons"] and s["decision"].startswith("The robot's decision"), s
    time.sleep(0.4)
    assert s.get("countdown_s") == 3 and s.get("run"), s
    tablet_send({"type": "response", "trial_id": s["trial_id"], "run": s["run"], "choice": "reject"})
    pump(a, 0.8)   # recorded automatically, no key press needed
    row = [t for t in a.project["trials"] if t["participant_id"] == pid][0]
    print("recorded:", row["action"], "rt", row["rt_s"], "| tablet now:", tablet_state()["screen"], tablet_state().get("text"))
    assert row["action"] == "reject" and 0.3 < row["rt_s"] < 2.0
    pump(a, 1.2)
    saved = json.loads(tmp.read_text())
    assert len(saved["trials"]) == 1, "trial autosaved"
    # pilot counts typed in tab 2, step 1 (replaces the pilot copy since version 3.8)
    pt = a.tabs[2]
    pt.counts.delete("1.0", "end"); pt.counts.insert("1.0", "15, 6\n15, 9\n15, 3\n15, 12")
    pt.pilot_counts(); pump(a)
    assert a.project["power"]["pilot"]["participants"] == 4
    print("pilot:", pt.blines.get("1.0", "end")[:90].replace("\n", " "), "| next:", core.next_step(a.project)[1])
    a.tablet.disconnect()
    a.destroy()
    print("desktop tablet test OK")


main()
