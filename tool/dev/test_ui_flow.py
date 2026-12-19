"""Drive the desktop UI like a user (run under xvfb-run). Builds a schedule, runs one
participant through every session step by pressing the real buttons, codes one
explanation, computes results, and checks the saved project file."""
import json
import sys
import tempfile
from pathlib import Path
from tkinter import messagebox, ttk
import tkinter as tk

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "python"))
import app as A  # noqa: E402
import core  # noqa: E402

# dialogs answer themselves
messagebox.showinfo = lambda *a, **k: None
messagebox.showwarning = lambda *a, **k: None
messagebox.showerror = lambda *a, **k: (_ for _ in ()).throw(AssertionError(a))
messagebox.askyesno = lambda *a, **k: True


def widgets(w, cls):
    out = []
    for c in w.winfo_children():
        if isinstance(c, cls):
            out.append(c)
        out += widgets(c, cls)
    return out


def button(w, text):
    for b in widgets(w, (ttk.Button, ttk.Radiobutton, ttk.Checkbutton)):
        if b.cget("text") == text:
            return b
    raise AssertionError(f"no button '{text}'")


def main():
    ex = core.load_project((HERE.parent / "example_project.json").read_text())
    p = core.example_design()
    p["items"], p["probes"] = ex["items"], ex["probes"]
    p["study"]["participants_per_condition"] = 2
    path = Path(tempfile.mkdtemp()) / "ui_test.json"
    a = A.App()
    a.load(p, str(path))
    a.save()
    mt = a.tabs[3]
    a.nb.select(3); a.update()
    mt.build(); a.update()
    assert a.project["schedule"] and len(a.project["schedule"]["assignment"]) == 6
    st = a.tabs[4]
    a.nb.select(4); a.update()
    st.next_new(); a.update()
    pid = st.pid.get()
    assert pid == "P001"
    cond = a.project["participants"][pid]["condition"]
    # before
    button(st.panel, "yes").invoke(); button(st.panel, "Save and continue").invoke(); a.update()
    # baseline
    for cb in widgets(st.panel, ttk.Combobox):
        cb.set("5")
    button(st.panel, "Save and continue").invoke(); a.update()
    for phase in (1, 2):
        n = 0
        while True:
            try:
                b = button(st.panel, "Accept  (A)" if n % 3 else "Reject  (R)")
            except AssertionError:
                break
            go = [w for w in widgets(st.panel, ttk.Button) if w.cget("text").startswith("\u25b6")]
            assert go, "Start trial button"
            go[0].invoke(); a.update()
            st._lock_until = 0
            b.invoke(); a.update(); n += 1
            if phase == 1 and n == 5:  # a second press right away must not record the next trial
                n_before = len([t for t in a.project["trials"] if t["participant_id"] == pid])
                button(st.panel, "Accept  (A)").invoke(); a.update()
                assert len([t for t in a.project["trials"] if t["participant_id"] == pid]) == n_before, "double press recorded"
        assert n == 30, n
        assert "Tell the participant" in " ".join(l.cget("text") for l in widgets(st.panel, ttk.Label))
        button(st.panel, "Continue").invoke(); a.update()
        for cb in widgets(st.panel, ttk.Combobox):
            vals = cb.cget("values")
            cb.set(vals[min(4, len(vals) - 1)] if vals else "")
        for sp in widgets(st.panel, ttk.Spinbox):
            sp.set("25" if phase == 1 else "20")
        button(st.panel, "Save and continue").invoke(); a.update()
    # after
    combos = widgets(st.panel, ttk.Combobox)
    for cb in combos:
        cb.set(cb.cget("values")[0])
    button(st.panel, "Save").invoke(); a.update()
    saved = core.load_project(path.read_text())
    tr = [t for t in saved["trials"] if t["participant_id"] == pid]
    assert len(tr) == 60, len(tr)
    assert all(s["done"] for s in core.session_steps(saved, pid)), core.session_steps(saved, pid)
    assert sum(1 for r in saved["ratings"] if r["participant_id"] == pid) == 30
    exp_score = sum(core.score_change(saved["study"]["stake"], t["action"], t["robot_correct"]) for t in tr)
    assert abs(exp_score - sum(t["score_change"] for t in tr)) < 1e-9
    # correction of an earlier trial replaces it
    st.steps.selection_clear(0, "end"); st.steps.selection_set(2); st.show_step(); a.update()
    button(st.panel, "< previous trial").invoke(); a.update()
    st._lock_until = 0
    button(st.panel, "No response  (T)").invoke(); a.update()
    saved = core.load_project(path.read_text())
    assert len([t for t in saved["trials"] if t["participant_id"] == pid]) == 60
    # coding as coder 1
    ct = a.tabs[5]
    a.nb.select(5); a.update()
    ct.tv.selection_set("0"); ct.show(); a.update()
    save = [b for b in widgets(ct.qbox, ttk.Button) if b.cget("text").startswith("Save and next")][0]
    assert save.instate(["disabled"]), "Save is enabled before any answer"
    for k in range(3):
        [b for b in widgets(ct.qbox, ttk.Radiobutton) if b.cget("text") == "Yes"][k].invoke(); a.update()
    [b for b in widgets(ct.qbox, ttk.Button) if b.cget("text").startswith("Save and next")][0].invoke(); a.update()
    assert any(v.get("coder1") == "match" and v.get("q_coder1") == ["yes", "yes", "yes"] for v in a.project["coding"].values())
    [b for b in widgets(ct.qbox, ttk.Radiobutton) if b.cget("text") == "No"][0].invoke(); a.update()
    assert len(widgets(ct.qbox, ttk.Radiobutton)) == 2, "only the first question once 'No' sets the code"
    [b for b in widgets(ct.qbox, ttk.Button) if b.cget("text").startswith("Save and next")][0].invoke(); a.update()
    assert sum(v.get("coder1") == "partial" for v in a.project["coding"].values()) >= 1
    # results
    rt = a.tabs[6]
    a.nb.select(6); a.update()
    rt.compute(); a.update()
    assert "Per condition" in rt.txt.get("1.0", "end")
    # power tab: small run
    pt = a.tabs[2]
    a.nb.select(2); a.update()
    assert not pt.custom_sims.get() and pt.simple_vals()["sims"] == "200"
    pt.custom_sims.set(True); pt.show_sims(); pt.sv["sims"].set("750")
    assert pt.simple_vals()["sims"] == "750" and pt.sims_entry.winfo_manager() == "pack"
    pt.custom_sims.set(False); pt.show_sims()
    assert pt.simple_vals()["sims"] == "200" and not pt.sims_entry.winfo_manager()
    pt.v["ks"].set("10"); pt.v["ns"].set("10"); pt.v["diffs"].set("30"); pt.v["sds"].set("1.0"); pt.v["sims"].set("20")
    pt.run()
    while pt.worker.is_alive():
        a.update(); pt.worker.join(0.1)
    a.update(); pt.poll(); a.update()
    assert a.project["power"]["results"], "no power results"
    pt.res.selection_set("0"); pt.choose(); a.update()
    assert a.project["power"]["chosen"]["n"] == 10
    print(f"UI flow OK: {pid} ({cond}) 60 trials, steps complete, coding, results, power, saved to {path}")
    a.destroy()


if __name__ == "__main__":
    main()
