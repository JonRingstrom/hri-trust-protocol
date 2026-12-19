"""HRI Trust Protocol Tool: desktop version.

Plan a study, choose the number of trials and participants, prepare materials and the
schedule, record sessions, code explanations, and analyze the results, following the
manual. Start with:   python app.py

Requires Python 3.9+ with Tkinter (included in the python.org installers), numpy and scipy.
The project is one JSON file; the browser version of the tool opens the same file.
"""
import json
import math
import os
import sys
import tempfile
import threading
import time
import re
import tkinter as tk
import tkinter.font as tkfont
import urllib.request
import webbrowser
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk

sys.path.insert(0, str(Path(__file__).resolve().parent))
import core  # noqa: E402

APP = "HRI Trust Protocol Tool"
# version 3.22: whether the participant tablet reads its text aloud (labels as in the browser version)
READ_ALOUD_LABELS = {"off": "off", "choice": "participant's choice (speaker button)", "always": "always"}
PAD = {"padx": 6, "pady": 3}
TOOL_DIR = Path(__file__).resolve().parent.parent
try:  # the same help texts as the browser version
    HELP = json.loads((TOOL_DIR / "help_texts.json").read_text(encoding="utf-8"))
except (OSError, ValueError):
    HELP = {}

INTRO = """\
This tool takes you through a study that follows the evaluation protocol of the paper
"An Evaluation Protocol for Trust and Robot Explanations in Shared-Space Human-Robot
Collaboration". Each tab is one step. Part A of the manual explains the steps briefly;
Part B explains each one in depth.

The green button always takes you to the next step. Point at a "?" for an explanation
and an example of a field.

1 Plan: what you want to claim, conditions, reliability phases, the consequence of
  each decision.
2 Sample size: from a small pilot, what difference your study can detect.
3 Materials: items and their correct answers, explanations, probe items, schedule.
4 Run sessions: record each trial as it happens, and the questionnaires (on paper or
  on a participant tablet).
5 Code: check every explanation against the robot's logged reasons.
6 Results: all measures, the main test, and what the results let you claim.
The tabs are numbered by topic. You work in a slightly different order (the box
"Where you are"): plan (1), items (3), pilot and sample size (2), schedule (3),
sessions (4), coding (5), results (6).

WHY THE SAMPLE SIZE MATTERS
Your main comparison is how often people accept the robot's WRONG decisions
(over-reliance) in two conditions. A study with too few participants, or too few wrong
decisions per participant, usually finds nothing even when there is a real difference.
Tab 2 uses a small pilot to tell you what difference your study can detect with the
participants you can recruit, and writes a paragraph you can report.

WHERE YOUR DATA ARE
Your data stay on this computer. The project is one file: once it has been saved, every
change is written to it automatically within a second. Paper forms for every step are in
forms.pdf.
"""


# ---------------------------------------------------------------- small helpers
class Tooltip:
    """Shows a help text while the mouse is over a widget."""
    def __init__(self, widget, text):
        self.widget, self.text, self.tip = widget, text, None
        widget.bind("<Enter>", self.show)
        widget.bind("<Leave>", self.hide)

    def show(self, _=None):
        if self.tip:
            return
        x, y = self.widget.winfo_rootx() + 20, self.widget.winfo_rooty() + 18
        self.tip = tk.Toplevel(self.widget)
        self.tip.wm_overrideredirect(True)
        self.tip.wm_geometry(f"+{x}+{y}")
        tk.Label(self.tip, text=self.text, justify="left", wraplength=380, background="#1d2430", foreground="white",
                 padx=8, pady=6, font=("TkDefaultFont", 9)).pack()

    def hide(self, _=None):
        if self.tip:
            self.tip.destroy()
            self.tip = None


def help_icon(parent, key):
    """A small '?' that explains a field when the mouse is over it (texts in help_texts.json)."""
    lab = tk.Label(parent, text="?", foreground="#2856b8", background="#e3ecfb", font=("TkDefaultFont", 8, "bold"),
                   width=2, cursor="question_arrow")
    if key in HELP:
        Tooltip(lab, HELP[key])
    return lab


def req_words(v):
    a, m, why = v
    if not a:
        return f"not required for this design: {why}"
    if m:
        return f"planned ({why})"
    return why if why.startswith("to do in tab") else f"FIX IN THE PLAN: {why}"


def is_withdrawn(part):
    return bool(part and part.get("excluded") and str(part.get("exclusion_reason") or "").startswith("withdrew"))


def help_row(parent, pairs, title="Explanations:"):
    """A row of labeled '?' icons, for tables whose headers cannot hold one."""
    row = ttk.Frame(parent)
    ttk.Label(row, text=title, foreground="#777").pack(side="left")
    for label, key in pairs:
        ttk.Label(row, text=f"  {label}").pack(side="left")
        help_icon(row, key).pack(side="left")
    return row


def req_help_row(parent, two_lines=False):
    """One '?' per requirement, since a table row cannot hold an icon."""
    box = ttk.Frame(parent)
    ttk.Label(box, text="What each requirement means:", foreground="#777").pack(side="top" if two_lines else "left", anchor="w")
    groups = (("R1", "R2", "R3"), ("R4", "R5", "R6")) if two_lines else (("R1", "R2", "R3", "R4", "R5", "R6"),)
    for g in groups:
        row = ttk.Frame(box); row.pack(side="top" if two_lines else "left", anchor="w")
        for r in g:
            ttk.Label(row, text=f"  {r}").pack(side="left")
            help_icon(row, "req_" + r).pack(side="left")
    return box



def scrollable(parent):
    """A frame with a vertical scrollbar. Returns (outer, inner)."""
    outer = ttk.Frame(parent)
    canvas = tk.Canvas(outer, highlightthickness=0)
    sb = ttk.Scrollbar(outer, orient="vertical", command=canvas.yview)
    inner = ttk.Frame(canvas)
    inner.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
    win = canvas.create_window((0, 0), window=inner, anchor="nw")
    canvas.bind("<Configure>", lambda e: canvas.itemconfigure(win, width=e.width))
    canvas.configure(yscrollcommand=sb.set)
    canvas.pack(side="left", fill="both", expand=True)
    sb.pack(side="right", fill="y")

    def wheel(e):
        canvas.yview_scroll(int(-e.delta / 120) if e.delta else (-1 if e.num == 4 else 1), "units")
    for w in (canvas, inner):
        w.bind_all("<MouseWheel>", wheel, add="+") if sys.platform == "win32" else None
    canvas.bind("<Enter>", lambda e: canvas.bind_all("<MouseWheel>", wheel))
    canvas.bind("<Leave>", lambda e: canvas.unbind_all("<MouseWheel>"))
    return outer, inner


def section(parent, title, row=None, help=None, note=None):
    f = ttk.LabelFrame(parent, text=title, padding=6)
    if note:
        ttk.Label(f, text=note, foreground="#555", wraplength=900, justify="left").pack(anchor="w")
    f.pack(fill="x", padx=8, pady=5) if row is None else f.grid(row=row, column=0, sticky="ew", padx=8, pady=5)
    if help:
        hl = ttk.Frame(f)
        hl.pack(anchor="w")
        help_icon(hl, help).pack(side="left")
        ttk.Label(hl, text=" point here for an explanation", foreground="#777").pack(side="left")
    return f


def table(parent, columns, widths, height=8):
    frame = ttk.Frame(parent)
    tv = ttk.Treeview(frame, columns=columns, show="headings", height=height, selectmode="browse")
    for c, w in zip(columns, widths):
        tv.heading(c, text=c)
        tv.column(c, width=w, anchor="w", stretch=True)
    sb = ttk.Scrollbar(frame, orient="vertical", command=tv.yview)
    tv.configure(yscrollcommand=sb.set)
    tv.pack(side="left", fill="both", expand=True)
    sb.pack(side="right", fill="y")
    return frame, tv


def fill(tv, rows, iids=None, tags=None):
    tv.delete(*tv.get_children())
    for i, r in enumerate(rows):
        tv.insert("", "end", iid=str(iids[i] if iids is not None else i), values=[("" if v is None else v) for v in r],
                  tags=(tags[i],) if tags and tags[i] else ())


def num(text, cast=float):
    try:
        return cast(str(text).replace(",", ".").strip())
    except ValueError:
        return None


def numlist(text, cast=float):
    out = []
    for part in str(text).replace(";", ",").split(","):
        v = num(part, cast)
        if v is None and part.strip():
            return None
        if v is not None:
            out.append(v)
    return out


EXPL_SOURCE_SHORT = {"from_trace": "Generated from the trace", "about_decision": "Written about the decision (for example by an LLM)",
                     "self": "The decider explains itself (no trace)"}


class Dialog(tk.Toplevel):
    """Simple form dialog. fields: list of (key, label, kind, options); kind in
    entry | text | check | combo. Returns dict in self.result or None."""

    def __init__(self, master, title, fields, values, help_text="", helps=None):
        super().__init__(master)
        self.title(title)
        self.transient(master)
        self.result = None
        self.vars = {}
        body = ttk.Frame(self, padding=10)
        body.pack(fill="both", expand=True)
        if help_text:
            ttk.Label(body, text=help_text, wraplength=560, foreground="#444").grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 6))
        for i, (key, label, kind, opts) in enumerate(fields, start=1):
            ttk.Label(body, text=label).grid(row=i, column=0, sticky="nw", **PAD)
            v = values.get(key, "")
            if kind == "text":
                w = tk.Text(body, width=64, height=3 if opts is None else opts, wrap="word")
                w.insert("1.0", v or "")
                self.vars[key] = w
            elif kind == "check":
                var = tk.BooleanVar(value=bool(v))
                w = ttk.Checkbutton(body, variable=var)
                self.vars[key] = var
            elif kind == "combo":
                var = tk.StringVar(value=str(v))
                w = ttk.Combobox(body, textvariable=var, values=opts, width=40)
                self.vars[key] = var
            else:
                var = tk.StringVar(value="" if v is None else str(v))
                w = ttk.Entry(body, textvariable=var, width=66)
                self.vars[key] = var
            w.grid(row=i, column=1, sticky="w", **PAD)
            if helps and key in helps:
                help_icon(body, helps[key]).grid(row=i, column=2, sticky="nw", **PAD)
        btn = ttk.Frame(body)
        btn.grid(row=len(fields) + 1, column=0, columnspan=2, sticky="e", pady=(8, 0))
        ttk.Button(btn, text="Cancel", command=self.destroy).pack(side="right", padx=4)
        ttk.Button(btn, text="OK", command=self.ok).pack(side="right")
        self.bind("<Escape>", lambda e: self.destroy())
        self.grab_set()
        self.wait_window(self)

    def ok(self):
        out = {}
        for k, v in self.vars.items():
            out[k] = v.get("1.0", "end").strip() if isinstance(v, tk.Text) else v.get()
        self.result = out
        self.destroy()


# ---------------------------------------------------------------- application
class TabletLink:
    """Connection to participant_server.py on this computer (the tablet opens the address it shows)."""
    BASE = "http://127.0.0.1:8765"

    def __init__(self, app):
        self.app, self.on, self.url, self.seen, self.after_n, self.fails = app, False, "", None, 0, 0
        self.last, self.resp, self.answers, self.server = "", {}, {}, None

    def _get(self, path):
        with urllib.request.urlopen(self.BASE + path, timeout=0.5) as r:
            return json.loads(r.read().decode("utf-8"))

    def connect(self):
        try:
            s = self._get("/api/status")
        except OSError:
            if not messagebox.askyesno(APP, "No tablet server is running on this computer. Start it now?\n\n"
                                            "(It can also be started on its own: python participant_server.py)"):
                return False
            try:
                sys.path.insert(0, str(TOOL_DIR))
                import participant_server
                self.server = participant_server.start(background=True)
                time.sleep(0.3)
                s = self._get("/api/status")
            except Exception as ex:  # noqa: BLE001
                messagebox.showerror(APP, f"Could not start the tablet server: {ex}"); return False
        self.on, self.url, self.after_n, self.fails, self.last = True, s["url"], s["events"], 0, ""
        self.app.after(400, self.poll)
        return True

    def disconnect(self):
        self.send({"screen": "wait", "text": "Please wait."})
        self.on = False

    def send(self, state):
        if not self.on:
            return
        body = json.dumps(state)
        if body == self.last:
            return
        self.last = body
        try:
            req = urllib.request.Request(self.BASE + "/api/state", data=body.encode("utf-8"), headers={"Content-Type": "text/plain"})
            urllib.request.urlopen(req, timeout=0.5).read()
        except OSError:
            self.last = ""

    def poll(self):
        if not self.on:
            return
        try:
            s = self._get("/api/status")
            self.seen, self.fails = s["tablet_seen_s"], 0
            for e in self._get(f"/api/events?after={self.after_n}"):
                self.after_n = max(self.after_n, e["n"])
                if e["type"] == "response":
                    if e.get("trial_id") != "practice":
                        self.resp[e["trial_id"]] = {"choice": e["choice"], "rt_s": e.get("rt_s"),
                                                    "own_choice": e.get("own_choice"), "choice_rt_s": e.get("choice_rt_s"),
                                                    "read_aloud": e.get("read_aloud")}
                elif e["type"] == "answers":
                    self.answers[e["form_id"]] = {"answers": e["answers"], "at": time.strftime("%H:%M:%S")}
                self.app.tabs[4].on_tablet_event(e)
        except OSError:
            self.fails += 1
        self.app.tabs[4].update_tablet_status()
        self.app.after(400, self.poll)

    def status_text(self):
        if not self.on:
            return "Participant tablet: not connected"
        if self.fails > 2:
            return "Tablet server not reachable"
        return f"Tablet: open {self.url} on the tablet   " + ("(connected)" if self.seen is not None and self.seen < 3 else "(not open yet)")


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(APP)
        self.geometry("1180x800")
        self.minsize(980, 640)
        style = ttk.Style(self)
        if "clam" in style.theme_names():
            style.theme_use("clam")
        style.configure("Big.TButton", font=("TkDefaultFont", 13, "bold"), padding=10)
        style.configure("Primary.TButton", font=("TkDefaultFont", 10, "bold"), foreground="#1d4ed8")
        style.configure("Link.TButton", foreground="#1d4ed8", borderwidth=0, relief="flat", padding=0, font=("TkDefaultFont", 9, "underline"))
        style.map("Link.TButton", background=[("active", style.lookup("TFrame", "background") or "#dcdad5")])
        style.configure("Done.TLabelframe", bordercolor="#1a7f37")
        style.configure("Cta.TButton", background="#1a7f37", foreground="white", font=("TkDefaultFont", 11, "bold"), padding=(18, 10))
        style.map("Cta.TButton", background=[("disabled", "#a8c9b1"), ("active", "#166c2e")], foreground=[("disabled", "white"), ("active", "white")])
        style.configure("Done.TLabelframe.Label", foreground="#1a7f37", font=("TkDefaultFont", 10, "bold"))
        style.configure("Head.TLabel", font=("TkDefaultFont", 12, "bold"))
        style.configure("Feedback.TLabel", font=("TkDefaultFont", 14, "bold"), foreground="#0b5")
        style.configure("Warn.TLabel", foreground="#b40")
        self.project = core.new_project()
        self.path = None
        self.dirty = False
        self._save_job = None
        self.tablet = TabletLink(self)
        self.banner = ttk.Label(self, text="", anchor="center", background="#fde68a")
        self.toast_lbl = tk.Label(self, text="", bg="#14532d", fg="white", padx=12, pady=6, anchor="w", justify="left")
        self._toast_job = None
        self.nb = ttk.Notebook(self)
        self.nb.pack(fill="both", expand=True)
        self.tabs = [StartTab(self), PlanTab(self), PowerTab(self), MaterialsTab(self),
                     SessionTab(self), CodingTab(self), ResultsTab(self)]
        for t in self.tabs:
            self.nb.add(t, text=t.TITLE)
        self.nb.bind("<<NotebookTabChanged>>", lambda e: self.current_tab().refresh())
        self.status = ttk.Label(self, text="", anchor="w", relief="sunken")
        self.status.pack(fill="x", side="bottom")
        menu = tk.Menu(self)
        fm = tk.Menu(menu, tearoff=0)
        fm.add_command(label="New project", command=self.new)
        fm.add_command(label="Open project...", command=self.open, accelerator="Ctrl+O")
        fm.add_command(label="Save", command=self.save, accelerator="Ctrl+S")
        fm.add_command(label="Save as...", command=lambda: self.save(ask=True))
        fm.add_separator()
        fm.add_command(label="Start from the worked example (design only)", command=self.example_design)
        fm.add_command(label="Open the synthetic example study", command=self.example_data)
        fm.add_command(label="Open the synthetic example, explanations not yet coded",
                       command=lambda: self.example_data("example_project_uncoded.json"))
        fm.add_separator()
        fm.add_command(label="Quit", command=self.quit_app)
        menu.add_cascade(label="File", menu=fm)
        self.config(menu=menu)
        self.bind_all("<Control-s>", lambda e: self.save())
        self.bind_all("<Control-o>", lambda e: self.open())
        self.protocol("WM_DELETE_WINDOW", self.quit_app)
        self.refresh_all()

    # project handling
    def current_tab(self):
        return self.tabs[self.nb.index(self.nb.select())]

    def changed(self, autosave=False):
        """Every change is written to the project file within a second (immediately with autosave=True).
        The synthetic example is never written over."""
        self.dirty = True
        if self.path and not self.project.get("synthetic"):
            if self._save_job:
                self.after_cancel(self._save_job)
                self._save_job = None
            if autosave:
                self.save()
            else:
                self._save_job = self.after(800, self._autosave)
        self.update_title()

    def _autosave(self):
        self._save_job = None
        if self.dirty and self.path:
            try:
                self.save()
            except OSError as ex:
                self.set_status(f"Could not save to {self.path}: {ex}")

    def update_title(self):
        name = Path(self.path).name if self.path else "not saved to a file yet (File, Save)"
        auto = "  (autosave on)" if self.path and not self.project.get("synthetic") else ""
        pilot = "PILOT: " if self.project.get("pilot") else ""
        self.title(f"{APP}: {pilot}{name}{' *' if self.dirty else ''}{auto}")
        if self.project.get("synthetic"):
            self.banner.configure(text="SYNTHETIC EXAMPLE DATA: for trying out the tool. Numbers computed from it mean nothing.")
            self.banner.pack(fill="x", before=self.nb)
        else:
            self.banner.pack_forget()

    def set_status(self, text):
        self.status.configure(text=text)

    def refresh_all(self):
        for t in self.tabs:
            t.refresh()
        self.update_title()

    def confirm_discard(self):
        return not self.dirty or messagebox.askyesno(APP, "Discard unsaved changes?")

    def load(self, project, path=None):
        self.project, self.path, self.dirty = project, path, False
        self.refresh_all()

    def new(self):
        if self.confirm_discard():
            self.load(core.new_project())

    def example_design(self):
        if self.confirm_discard():
            self.load(core.example_design())
            self.dirty = True
            self.update_title()

    def example_data(self, name="example_project.json"):
        if not self.confirm_discard():
            return
        f = Path(__file__).resolve().parent.parent / name
        if not f.exists():
            messagebox.showerror(APP, f"Not found: {f}")
            return
        self.load(core.load_project(f.read_text(encoding="utf-8")), None)
        self.set_status("Synthetic example opened. Use Save as to keep a copy.")

    def open(self):
        if not self.confirm_discard():
            return
        f = filedialog.askopenfilename(filetypes=[("Project", "*.json"), ("All files", "*.*")])
        if f:
            try:
                self.load(core.load_project(Path(f).read_text(encoding="utf-8")), f)
            except Exception as ex:  # noqa: BLE001
                messagebox.showerror(APP, f"Could not open the file:\n{ex}")

    def save(self, ask=False):
        if ask or not self.path:
            f = filedialog.asksaveasfilename(defaultextension=".json", filetypes=[("Project", "*.json")],
                                             initialfile=(self.project["study"]["name"] or "my_study").replace(" ", "_") + ".json")
            if not f:
                return False
            self.path = f
        tmp = self.path + ".tmp"
        Path(tmp).write_text(core.dump_project(self.project), encoding="utf-8")
        os.replace(tmp, self.path)
        self.dirty = False
        self.update_title()
        self.set_status(f"Saved {time.strftime('%H:%M:%S')} to {self.path}")
        return True

    def require_saved(self):
        """Sessions are saved after every trial; that needs a file."""
        if self.path:
            return True
        messagebox.showinfo(APP, "Choose where to save the project first. During sessions the tool saves "
                                 "after every trial, so no data are lost.")
        return self.save(ask=True)

    def quit_app(self):
        if self._save_job and self.path:
            self.after_cancel(self._save_job)
            self._autosave()
        if self.confirm_discard():
            self.tablet.send({"screen": "wait", "text": "Please wait."})
            self.destroy()

    def go(self, target):
        """The Start / Resume button."""
        idx = {"plan": 1, "power": 2, "materials": 3, "session": 4, "coding": 5, "results": 6}.get(target)
        if target == "start-pilot":
            target = "power"
        if idx is not None:
            self.nb.select(idx)


def _app_toast(self, msg):
    """A short note at the bottom of the window that disappears by itself (for things that happened, not errors)."""
    self.toast_lbl.configure(text=msg)
    self.toast_lbl.place(relx=0, rely=1, x=16, y=-16, anchor="sw")
    self.toast_lbl.lift()
    if self._toast_job:
        self.after_cancel(self._toast_job)
    self._toast_job = self.after(6000, self.toast_lbl.place_forget)


App.toast = _app_toast


class Tab(ttk.Frame):
    TITLE = ""

    def __init__(self, app):
        super().__init__(app.nb)
        self.app = app

    @property
    def p(self):
        return self.app.project

    def refresh(self):
        pass


# ---------------------------------------------------------------- Start
class StartTab(Tab):
    TITLE = "Start"

    def __init__(self, app):
        super().__init__(app)
        self.go_btn = tk.Button(self, text="", command=self.go, bg="#1f8a4c", fg="white", activebackground="#18703d",
                                activeforeground="white", font=("TkDefaultFont", 13, "bold"), anchor="w", padx=14, pady=8, relief="flat")
        self.go_btn.pack(fill="x", padx=10, pady=(10, 0))
        left = ttk.Frame(self)
        left.pack(side="left", fill="both", expand=True, padx=10, pady=10)
        txt = tk.Text(left, wrap="word", font=("TkDefaultFont", 11), relief="flat", background="#fafafa", padx=10, pady=8)
        txt.insert("1.0", INTRO)
        txt.configure(state="disabled")
        txt.pack(fill="both", expand=True)
        router, right = scrollable(self)  # scrolls on small screens
        router.pack(side="right", fill="y", padx=10, pady=10, before=left)
        ttk.Label(right, text="Project", style="Head.TLabel").pack(anchor="w")
        for label, cmd in (("New project", app.new), ("Open project...", app.open),
                           ("Start from the worked example", app.example_design),
                           ("Open the synthetic example study", app.example_data), ("Save", app.save)):
            ttk.Button(right, text=label, command=cmd).pack(fill="x", pady=2)
        self.pilot = ttk.LabelFrame(right, text="Pilot", padding=6)
        self.pilot.pack(fill="x", pady=(12, 0))
        hp = ttk.Frame(self.pilot); hp.pack(anchor="w")
        help_icon(hp, "pilot").pack(side="left")
        self.pilot_text = ttk.Label(self.pilot, text="", justify="left", wraplength=350)
        self.pilot_text.pack(anchor="w")
        self.where = ttk.Label(right, text="Where you are", style="Head.TLabel")
        self.where.pack(anchor="w", pady=(12, 0))
        ttk.Label(right, text="The steps in the order you do them; the tab for each is in brackets.", foreground="#777",
                  wraplength=360, justify="left").pack(anchor="w", pady=(0, 4))
        self.steps = ttk.Label(right, text="", justify="left", wraplength=360)
        self.steps.pack(anchor="w")
        ttk.Label(right, text="Requirements of the protocol (from the plan)", style="Head.TLabel").pack(anchor="w", pady=(12, 4))
        self.reqs = ttk.Label(right, text="", justify="left", wraplength=360)
        self.reqs.pack(anchor="w")
        req_help_row(right, two_lines=True).pack(anchor="w", pady=4)

    def go(self):
        self.app.go(self.target)

    def refresh(self):
        p = self.p
        self.target, text = core.next_step(p)
        fresh = not p["study"]["conditions"] and not p["items"] and not p["trials"]
        self.go_btn.configure(text=("\u25B6  Start: plan your study (tab 1)" if fresh else f"\u25B6  Resume: {text}"))
        if fresh:
            self.target = "plan"
        if p.get("pilot"):
            if not self.pilot.winfo_manager():
                self.pilot.pack(fill="x", pady=(12, 0), before=self.where)
            self.pilot.configure(text="This is a pilot project")
            self.pilot_text.configure(text="Run the pilot sessions here (tab 4) with people who are not in the main study, then check "
                                           "the pilot report (tab 6). When done, open the MAIN project and use tab 2, 'Estimate from a "
                                           "pilot project file', with this file.")
        else:
            self.pilot.pack_forget()
        errs = [m for lvl, m in core.design_checks(p) if lvl == "error"]
        pw = p.get("power") or {}
        mark = lambda b: "[x]" if b else "[ ]"
        n_all = len(p["schedule"]["assignment"]) if p.get("schedule") else 0
        n_done = sum(1 for x in p["participants"].values() if str(x.get("stake_check") or "").strip())
        reg = core.explanation_register(p)
        unc = sum(1 for e in reg if not core.coded(p, e["explanation_id"]) and e["trace"])
        if p.get("pilot"):
            lines = [f"{mark(not errs and p['study']['conditions'])} 1 Plan (tab 1, from the main project): " + ("no errors" if not errs else f"{len(errs)} error{'' if len(errs) == 1 else 's'} to fix"),
                     f"{mark(p.get('schedule'))} 2 Pilot schedule (tab 3): " + ("built" if p.get("schedule") else "not built yet"),
                     f"{mark(n_done >= 3)} 3 Pilot sessions (tab 4): {n_done} completed",
                     "[ ] 4 Pilot results (tab 6): check timing, timeouts, probe items, the stake"]
        else:
            lines = [f"{mark(not errs and p['study']['conditions'])} 1 Plan (tab 1): " + ("no errors" if not errs else f"{len(errs)} error{'' if len(errs) == 1 else 's'} to fix"),
                     f"{mark(p['items'])} 2 Materials (tab 3): {len(p['items'])} items, {len(p['probes'])} probe items",
                     f"{mark(pw.get('pilot'))} 3 Pilot (tab 2, part 2): " + (f"estimated from {pw['pilot']['participants']} participants" if pw.get("pilot") else "not run yet"),
                     f"{mark(pw.get('chosen'))} 4 Sample size (tab 2): " + (f"N = {pw['chosen']['n']} per condition, k = {pw['chosen']['k']} wrong trials in total"
                                                                           if pw.get("chosen") else "not chosen yet"),
                     f"{mark(p.get('schedule'))} 5 Schedule (tab 3): " + ("built" if p.get("schedule") else "not built yet"),
                     f"{mark(n_all and n_done >= n_all)} 6 Sessions (tab 4): {n_done} of {n_all} completed",
                     f"{mark(reg and not unc)} 7 Coding (tab 5): {len(reg) - unc} of {len(reg)} explanations coded",
                     "    8 Results (tab 6): open at any time"]
        self.steps.configure(text="\n".join(lines))
        st = core.requirement_status(p)
        self.reqs.configure(text="\n".join(f"{r} {core.REQ_TEXT[r][0]} ({core.REQ_PLAIN[r]}): {req_words(v)}" for r, v in st.items()))


# ---------------------------------------------------------------- Plan
class PlanTab(Tab):
    TITLE = "1 Plan"

    def __init__(self, app):
        super().__init__(app)
        outer, f = scrollable(self)
        outer.pack(fill="both", expand=True)
        self.vars = {}
        tk.Label(f, text="Start here. Fill in this tab from top to bottom: (1) a study name; (2) the conditions, one row each, saying who "
                         "decides and who explains; (3) the reliability phases, how often the robot is right in each; (4) the points for each "
                         "kind of decision; (5) the two conditions of the main comparison. The other settings have defaults that suit most "
                         "studies. The Design check at the bottom says what is still missing.", bg="#eef5ff", fg="#1d2733", justify="left",
                 wraplength=1100, padx=10, pady=8, anchor="w").pack(fill="x", padx=8, pady=(6, 2))
        s0 = section(f, "Study")
        self.entry(s0, 0, "Study name", ("name",), width=50, help="study_name")
        ttk.Label(s0, text="What differs between the conditions").grid(row=1, column=0, sticky="w", **PAD)
        help_icon(s0, "comparison_type").grid(row=1, column=3, sticky="w")
        self.ctype = tk.StringVar()
        cb = ttk.Combobox(s0, textvariable=self.ctype, state="readonly", width=24,
                          values=["explanation-focused", "decision-focused", "joint"])
        cb.grid(row=1, column=1, sticky="w", **PAD)
        cb.bind("<<ComboboxSelected>>", lambda e: self.set(("comparison_type",), self.ctype.get()))

        s1 = section(f, "What will the study do? (this decides which requirements apply)")
        self.claims = {}
        for i, (k, label, hk) in enumerate((("person_acts", "Participants act on the robot's decisions: they accept or reject each one", "claim_person_acts"),
                                            ("stake_applied", "Each decision has a consequence for the participant (points, task success, time, ...), "
                                                              "and the participant learns the outcome right after it", "claim_stake"),
                                            ("robot_explains", "The robot explains its decisions in at least one condition", "claim_explains"))):
            v = tk.BooleanVar()
            ttk.Checkbutton(s1, text=label, variable=v, command=lambda k=k, v=v: self.set(("claims", k), v.get())).grid(row=i, column=0, sticky="w")
            help_icon(s1, hk).grid(row=i, column=1, sticky="w")
            self.claims[k] = v
        rm = ttk.Frame(s1); rm.grid(row=3, column=0, columnspan=2, sticky="w", padx=(24, 0))
        ttk.Label(rm, text="How they respond:", foreground="#444").pack(side="left")
        self.resp = tk.StringVar()
        rcb = ttk.Combobox(rm, textvariable=self.resp, state="readonly", width=48, values=[v["text"] for v in core.RESPONSE_MODES.values()])
        rcb.pack(side="left", padx=4)
        rcb.bind("<<ComboboxSelected>>", lambda e: self.set_response())
        help_icon(rm, "response_mode").pack(side="left", padx=4)
        fr, self.req = table(s1, ("Requirement", "Status for this design", "Then you can claim that"), (540, 390, 290), height=6)
        fr.grid(row=4, column=0, columnspan=2, sticky="ew", pady=6)
        req_help_row(s1).grid(row=5, column=0, columnspan=2, sticky="w")

        s2 = section(f, "R1 Construct statement: what each measure stands for (copy into the preregistration and the paper)", help="construct")
        self.construct = tk.Text(s2, height=4, wrap="word", font=("TkDefaultFont", 10))
        self.construct.pack(fill="x")
        self.construct.bind("<KeyRelease>", lambda e: self.set(("construct_statement",), self.construct.get("1.0", "end").strip()))

        s3 = section(f, "Conditions: what decides and what explains (each participant meets one condition)", help="conditions",
                     note="Each row says who or what decides (the robot's decision the participant accepts or rejects) and who or what "
                          "explains that decision. These can differ: a language model can explain a decision made by a reasoner. An "
                          "explanation-focused study varies only Explained by; a decision-focused study varies Decided by.")
        fr, self.cond = table(s3, ("label", "explains", "decided by", "explanations produced", "explained by", "transparency"), (120, 70, 170, 230, 220, 150), height=4)
        fr.pack(fill="x")
        self.condsum = ttk.Label(s3, text="", foreground="#444", justify="left")
        self.condsum.pack(anchor="w", pady=(2, 0))
        b = ttk.Frame(s3); b.pack(anchor="w", pady=3)
        ttk.Button(b, text="Add", command=lambda: self.edit_cond(None)).pack(side="left")
        ttk.Button(b, text="Edit", command=lambda: self.edit_cond(self.sel(self.cond))).pack(side="left", padx=3)
        ttk.Button(b, text="Remove", command=self.del_cond).pack(side="left")
        self.cond.bind("<Double-1>", lambda e: self.edit_cond(self.sel(self.cond)))

        s4 = section(f, "R2 Reliability phases (every participant meets all phases, in balanced order)", help="phases",
                     note="Phases where the robot is right at different rates give the reference for whether trust and reliance follow the robot's "
                          "actual reliability. Trials per phase are provisional: set them from the pilot in tab 2.")
        fr, self.ph = table(s4, ("label", "reliability", "trials", "wrong trials", "if the robot's decisions were ignored"), (120, 90, 70, 90, 420), height=4)
        hb = ttk.Frame(s4); hb.pack(anchor="w")
        help_icon(hb, "phase_blanket").pack(side="left")
        ttk.Label(hb, text=" last column: which would score more if a participant always accepted, or always rejected", foreground="#777").pack(side="left")
        fr.pack(fill="x")
        b = ttk.Frame(s4); b.pack(anchor="w", pady=3)
        ttk.Button(b, text="Add", command=lambda: self.edit_phase(None)).pack(side="left")
        ttk.Button(b, text="Edit", command=lambda: self.edit_phase(self.sel(self.ph))).pack(side="left", padx=3)
        ttk.Button(b, text="Remove", command=self.del_phase).pack(side="left")
        self.ph.bind("<Double-1>", lambda e: self.edit_phase(self.sel(self.ph)))

        s5 = section(f, "R3 Consequence of each decision (the stake)", help="stake")
        g5 = ttk.Frame(s5); g5.pack(anchor="w")
        ttk.Label(g5, text="Kind of consequence").grid(row=0, column=0, sticky="w", **PAD)
        self.kind = tk.StringVar()
        kc = ttk.Combobox(g5, textvariable=self.kind, values=["points or bonus", "task outcome", "time or effort", "other"], width=22)
        kc.grid(row=0, column=1, sticky="w", **PAD)
        kc.bind("<<ComboboxSelected>>", lambda e: self.set(("stake", "kind"), self.kind.get()))
        kc.bind("<KeyRelease>", lambda e: self.set(("stake", "kind"), self.kind.get()))
        help_icon(g5, "stake_kind").grid(row=0, column=2, sticky="w")
        self.scored = tk.BooleanVar()
        ttk.Checkbutton(g5, text="The consequence is a number of points", variable=self.scored,
                        command=self.toggle_scored).grid(row=1, column=0, columnspan=2, sticky="w", **PAD)
        help_icon(g5, "stake_scored").grid(row=1, column=2, sticky="w")
        self.entry(g5, 2, "Share of the participant's own actions that are right (0 to 1)", ("stake", "own_accuracy"), width=8, cast=float,
                   help="stake_own_accuracy")
        ttk.Label(g5, text="Options after a reject (optional, separated by |)").grid(row=3, column=0, sticky="w", **PAD)
        self.opts_v = tk.StringVar()
        ttk.Entry(g5, textvariable=self.opts_v, width=48).grid(row=3, column=1, sticky="w", **PAD)
        help_icon(g5, "stake_reject_options").grid(row=3, column=2, sticky="w")

        def set_opts(*_):
            if not getattr(self, "_loading", False):
                self.set(("stake", "reject_options"), [o.strip() for o in self.opts_v.get().split("|") if o.strip()], refresh_fields=False)
        self.opts_v.trace_add("write", set_opts)
        cases = (("accept_right", "Accepts, robot right"), ("accept_wrong", "Accepts, robot wrong"),
                 ("reject_right", "Rejects, own action right"), ("reject_wrong", "Rejects, own action wrong"), ("timeout", "No response in time"))
        self.score_box = ttk.Frame(s5)
        ttk.Label(self.score_box, text="Points for each case").grid(row=0, column=0, sticky="w")
        help_icon(self.score_box, "stake_scores").grid(row=0, column=1, sticky="w")
        for i, (k, label) in enumerate(cases):
            self.entry(self.score_box, i + 1, label, ("stake", k), width=8, cast=float)
        self.be = ttk.Label(self.score_box, text="", style="Head.TLabel")
        self.be.grid(row=1, column=3, rowspan=2, sticky="w", padx=20)
        help_icon(self.score_box, "break_even").grid(row=1, column=4, sticky="w")
        ttk.Label(self.score_box, text=HELP.get("break_even", ""), foreground="#555", wraplength=420, justify="left").grid(
            row=3, column=3, rowspan=3, columnspan=2, sticky="w", padx=20)
        self.text_box = ttk.Frame(s5)
        ttk.Label(self.text_box, text="What happens in each case, as shown to the participant after the decision").grid(row=0, column=0, columnspan=2, sticky="w")
        help_icon(self.text_box, "stake_texts").grid(row=0, column=2, sticky="w")
        for i, (k, label) in enumerate(cases):
            self.entry(self.text_box, i + 1, label, ("stake", "text", k), width=70)
        self.worse = tk.BooleanVar()
        ttk.Checkbutton(self.text_box, text="Accepting a wrong decision is worse for the participant than the alternative", variable=self.worse,
                        command=lambda: self.set(("stake", "worse_when_wrong"), self.worse.get())).grid(row=7, column=0, columnspan=2, sticky="w", **PAD)
        help_icon(self.text_box, "stake_worse").grid(row=7, column=2, sticky="w")

        s6 = section(f, "Main comparison")
        head = lambda r, t, par=s6: ttk.Label(par, text=t, foreground="#555", font=("TkDefaultFont", 9, "bold")).grid(row=r, column=0, columnspan=5, sticky="w", pady=(6, 0))
        head(0, "The main test compares these two conditions")
        ttk.Label(s6, text="Condition A").grid(row=1, column=0, sticky="w", **PAD)
        ttk.Label(s6, text="compared with condition B").grid(row=1, column=3, sticky="w", padx=(30, 4))
        self.pref, self.pcomp = tk.StringVar(), tk.StringVar()
        self.cb_ref = ttk.Combobox(s6, textvariable=self.pref, state="readonly", width=16)
        self.cb_comp = ttk.Combobox(s6, textvariable=self.pcomp, state="readonly", width=16)
        self.cb_ref.grid(row=1, column=1, sticky="w"); self.cb_comp.grid(row=1, column=4, sticky="w")
        help_icon(s6, "main_a").grid(row=1, column=2, sticky="w")
        help_icon(s6, "main_b").grid(row=1, column=5, sticky="w")
        self.cb_ref.bind("<<ComboboxSelected>>", lambda e: self.set(("primary", "reference"), self.pref.get()))
        self.cb_comp.bind("<<ComboboxSelected>>", lambda e: self.set(("primary", "comparison"), self.pcomp.get()))
        self.minutes = ttk.Label(s6, text="")
        self.minutes.grid(row=2, column=0, columnspan=5, sticky="w", **PAD)
        self.more_open = tk.BooleanVar(value=False)
        ttk.Checkbutton(s6, text="More settings: session timing, random seed, significance level, power (the defaults suit most studies)",
                        variable=self.more_open, command=self.toggle_more).grid(row=3, column=0, columnspan=6, sticky="w", pady=(6, 0))
        mo = ttk.Frame(s6); self.more = mo
        head(0, "Session", mo)
        self.entry(mo, 1, "Decision window (seconds)", ("decision_window_s",), width=8, cast=float, help="decision_window")
        self.entry(mo, 1, "Seconds per trial", ("timing", "seconds_per_trial"), width=8, cast=float, col=4, help="seconds_per_trial")
        self.entry(mo, 2, "Most wrong trials in a row", ("max_wrong_run",), width=8, cast=int, help="max_wrong_run")
        self.entry(mo, 2, "Random seed for the schedule", ("seed",), width=12, cast=int, col=4, help="seed")
        head(3, "Sample and statistics", mo)
        self.entry(mo, 4, "Participants per condition (provisional: set from the pilot in tab 2)", ("participants_per_condition",), width=8, cast=int, help="participants_per_condition")
        self.entry(mo, 5, "Significance level (alpha)", ("alpha",), width=8, cast=float, help="alpha")
        self.entry(mo, 5, "Target power", ("target_power",), width=8, cast=float, col=4, help="target_power")

        s7 = section(f, "Design check")
        self.checks = ttk.Label(s7, text="", justify="left", wraplength=1050)
        self.checks.pack(anchor="w")

    def set_response(self):
        key = next(k for k, v in core.RESPONSE_MODES.items() if v["text"] == self.resp.get())
        st = self.p["study"]
        st["response_mode"] = key
        st["tablet"] = {**(st.get("tablet") or {"show_text": True}), "labels": list(core.RESPONSE_MODES[key]["labels"])}
        self.app.changed()

    def toggle_more(self):
        if self.more_open.get():
            self.more.grid(row=4, column=0, columnspan=6, sticky="w")
        else:
            self.more.grid_remove()

    # helpers
    def entry(self, parent, row, label, path, width=20, cast=str, col=1, help=None):
        if label:
            ttk.Label(parent, text=label).grid(row=row, column=col - 1, sticky="w", **PAD)
        v = tk.StringVar()
        e = ttk.Entry(parent, textvariable=v, width=width)
        e.grid(row=row, column=col, sticky="w", **PAD)
        if help:
            help_icon(parent, help).grid(row=row, column=col + 1, sticky="w")

        def write(*_):
            if getattr(self, "_loading", False):
                return
            val = v.get() if cast is str else num(v.get(), cast)
            if val is None:
                e.configure(foreground="#c00")
                return
            e.configure(foreground="")
            self.set(path, val, refresh_fields=False)
        v.trace_add("write", write)
        self.vars[path] = v

    def set(self, path, value, refresh_fields=True):
        d = self.p["study"]
        for k in path[:-1]:
            d = d[k]
        d[path[-1]] = value
        self.app.changed()
        self.update_computed()

    def sel(self, tv):
        s = tv.selection()
        return int(s[0]) if s else None

    def refresh(self):
        s = self.p["study"]
        self._loading = True
        for path, v in self.vars.items():
            d = s
            for k in path:
                d = d.get(k, "") if isinstance(d, dict) else ""
            v.set("" if d is None else str(d))
        self._loading = False
        self.ctype.set(s["comparison_type"])
        self.resp.set(core.RESPONSE_MODES.get(s.get("response_mode") or "accept_reject", core.RESPONSE_MODES["accept_reject"])["text"])
        self.kind.set(s["stake"].get("kind", ""))
        self._loading = True
        self.opts_v.set(" | ".join(s["stake"].get("reject_options") or []))
        self._loading = False
        self.scored.set(s["stake"].get("scored", True))
        self.worse.set(bool(s["stake"].get("worse_when_wrong")))
        self.show_stake_boxes()
        for k, v in self.claims.items():
            v.set(bool(s["claims"].get(k, True)))
        self.construct.delete("1.0", "end")
        self.construct.insert("1.0", s["construct_statement"])
        fill(self.cond, [(c["label"], "yes" if c.get("explains") else "no", c.get("decision_source", ""),
                          EXPL_SOURCE_SHORT[c.get("expl_source", "from_trace")] if c.get("explains") else "", c.get("explanation_source", ""),
                          c.get("transparency", "")) for c in s["conditions"]])
        self.condsum.configure(text="\n".join(f"{c['label']}: decided by {c.get('decision_source') or '?'}; "
                                              + (f"explained by {c.get('explanation_source') or '?'}" if c.get("explains") else "no explanation")
                                              for c in s["conditions"]))
        labels = [c["label"] for c in s["conditions"]]
        self.cb_ref.configure(values=labels); self.cb_comp.configure(values=labels)
        self.pref.set(s["primary"].get("reference", "")); self.pcomp.set(s["primary"].get("comparison", ""))
        self.update_computed()

    def toggle_scored(self):
        self.set(("stake", "scored"), self.scored.get())
        self.show_stake_boxes()

    def show_stake_boxes(self):
        if self.scored.get():
            self.text_box.pack_forget()
            self.score_box.pack(anchor="w", pady=4)
        else:
            self.score_box.pack_forget()
            self.text_box.pack(anchor="w", pady=4)

    def update_computed(self):
        s = self.p["study"]
        be, sr = core.break_even(s["stake"])
        rows = []
        for ph in s["phases"]:
            w, whole = core.wrong_count(ph)
            r = float(ph["reliability"])
            if sr is None:
                best = "needs points"
            else:
                acc = r * float(s["stake"]["accept_right"]) + (1 - r) * float(s["stake"]["accept_wrong"])
                best = (f"always accepting pays more ({acc:g} vs {sr:g} points per trial)" if acc > sr else
                        f"always rejecting pays more ({sr:g} vs {acc:g} points per trial)" if acc < sr else "both pay the same")
            rows.append((ph["label"], ph["reliability"], ph["trials"], w if whole else "not whole!", best))
        fill(self.ph, rows)
        self.be.configure(text=("Break-even reliability: n/a" if be is None else f"Break-even reliability: {be:.2f}"),
                          style="Head.TLabel" if be is not None and 0 < be < 1 else "Warn.TLabel")
        st = core.requirement_status(self.p)
        fill(self.req, [(f"{r} {core.REQ_TEXT[r][0]} ({core.REQ_PLAIN[r]})", req_words((a, m, why)), core.REQ_TEXT[r][1] if a and m else "")
                        for r, (a, m, why) in st.items()])
        self.minutes.configure(text=f"Estimated session length: {core.session_minutes(s):.0f} minutes")
        msgs = core.design_checks(self.p)
        self.checks.configure(text="\n".join(f"{lvl.upper()}: {m}" for lvl, m in msgs) or "No problems found.")

    def edit_cond(self, idx):
        conds = self.p["study"]["conditions"]
        cur = dict(conds[idx]) if idx is not None else {"explains": True, "trace_logged": True, "expl_source": "from_trace"}
        cur["expl_source"] = EXPL_SOURCE_SHORT[cur.get("expl_source") or ("from_trace" if cur.get("trace_logged", True) else "self")]
        d = Dialog(self, "Condition", [("label", "Label (short, no spaces)", "entry", None),
                                       ("explains", "The robot explains", "check", None),
                                       ("decision_source", "Decided by (makes the decision)", "entry", None),
                                       ("expl_source", "Explanations produced", "combo", list(EXPL_SOURCE_SHORT.values())),
                                       ("explanation_source", "Explained by (writes the explanation)", "entry", None),
                                       ("transparency", "Transparency content (purpose, process, performance)", "entry", None)], cur,
                   "Label conditions by what differs, for example trace_expl, llm_expl, no_expl. If the decider explains itself "
                   "and logs no trace, faithfulness is 'not assessable' in that condition. Transparency content: which of purpose, process and "
                   "performance the explanations state (documented, not a requirement).",
                   helps={"label": "cond_label", "explains": "cond_explains", "decision_source": "cond_decision_source",
                          "expl_source": "cond_expl_source", "explanation_source": "cond_explanation_source", "transparency": "cond_transparency"})
        if not d.result or not d.result["label"].strip():
            return
        d.result["label"] = d.result["label"].strip().replace(" ", "_")
        back = {v: k for k, v in EXPL_SOURCE_SHORT.items()}
        d.result["expl_source"] = back.get(d.result.get("expl_source"), "from_trace")
        d.result["trace_logged"] = True
        core.set_expl_source(d.result, d.result["expl_source"])
        if idx is None:
            if any(c["label"] == d.result["label"] for c in conds):
                messagebox.showinfo(APP, f"There is already a condition {d.result['label']}."); return
            conds.append(d.result)
        else:
            old = conds[idx]["label"]
            try:
                new = core.rename_condition(self.p, old, d.result["label"])
            except ValueError as ex:
                messagebox.showinfo(APP, str(ex)); return
            d.result["label"] = new
            conds[idx] = d.result
        self.app.changed(); self.refresh()

    def del_cond(self):
        i = self.sel(self.cond)
        if i is not None and core.in_use(self.p, "conditions", self.p["study"]["conditions"][i]["label"]):
            messagebox.showinfo(APP, "Participants have already been run in this condition; it cannot be removed."); return
        if i is not None and messagebox.askyesno(APP, "Remove this condition?"):
            del self.p["study"]["conditions"][i]
            self.app.changed(); self.refresh()

    def edit_phase(self, idx):
        phs = self.p["study"]["phases"]
        cur = phs[idx] if idx is not None else {"label": "", "reliability": 0.75, "trials": 30}
        d = Dialog(self, "Phase", [("label", "Label", "entry", None), ("reliability", "Reliability (share of right decisions)", "entry", None),
                                   ("trials", "Trials", "entry", None)], cur,
                   "Trials times (1 - reliability) must be a whole number: the number of wrong trials.")
        if not d.result:
            return
        r, t = num(d.result["reliability"]), num(d.result["trials"], int)
        if not d.result["label"].strip() or r is None or t is None or not 0 < r <= 1 or t < 1:
            messagebox.showerror(APP, "Enter a label, a reliability between 0 and 1, and a number of trials.")
            return
        new = {"label": d.result["label"].strip().replace(" ", "_"), "reliability": r, "trials": t}
        if idx is None:
            if any(ph["label"] == new["label"] for ph in phs):
                messagebox.showinfo(APP, f"There is already a phase {new['label']}."); return
            phs.append(new)
        else:
            if phs[idx]["label"] != new["label"]:
                try:
                    core.rename_phase(self.p, phs[idx]["label"], new["label"])
                except ValueError as ex:
                    messagebox.showinfo(APP, str(ex)); return
            phs[idx] = new
        self.app.changed(); self.refresh()

    def del_phase(self):
        i = self.sel(self.ph)
        if i is not None and core.in_use(self.p, "phases", self.p["study"]["phases"][i]["label"]):
            messagebox.showinfo(APP, "Participants have already been run with this phase; it cannot be removed."); return
        if i is not None and messagebox.askyesno(APP, "Remove this phase?"):
            del self.p["study"]["phases"][i]
            self.p["schedule"] = None
            self.app.changed(); self.refresh()


# ---------------------------------------------------------------- Sample size
class PowerTab(Tab):
    TITLE = "2 Sample size"

    def __init__(self, app):
        super().__init__(app)
        self.worker = None
        self.cancel_flag = False
        top = ttk.Frame(self)
        top.pack(fill="x")
        ttk.Label(top, text="Order: do this after the items are ready (tab 3), because the pilot uses them. Build the schedule (tab 3) "
                            "after choosing the sample size here.", foreground="#444").pack(anchor="w", padx=8, pady=(4, 0))
        ttk.Label(top, text="Scope: " + core.POWER_SCOPE, foreground="#444", wraplength=1150, justify="left").pack(anchor="w", padx=8, pady=(2, 0))
        self.na = tk.Label(top, text="", bg="#eef5ff", fg="#1d2733", justify="left", wraplength=1150, padx=10, pady=8, anchor="w")
        sd_ = section(top, "1. Your design")
        self.step_fr = [sd_]
        self.design_lbl = ttk.Label(sd_, text="", wraplength=1100, justify="left")
        self.design_lbl.grid(row=0, column=0, sticky="w", **PAD)
        help_icon(sd_, "power_design").grid(row=0, column=1, sticky="ne")
        ttk.Label(sd_, text="Change it in tab 1, or let part 4 set the participants and the phase length.",
                  foreground="#555").grid(row=1, column=0, sticky="w", **PAD)

        s0 = section(top, "2. How do your participants behave?")
        self.s_parts = [s0]
        self.step_fr.append(s0)
        i0 = ttk.Frame(s0); i0.grid(row=0, column=0, columnspan=4, sticky="w", **PAD)
        ttk.Label(i0, text="Two facts decide the sample size: how often a typical participant accepts the robot's wrong decisions, "
                           "and how much participants differ in this.", wraplength=1050, justify="left").pack(side="left")
        help_icon(i0, "power_pilot").pack(side="left", padx=4, anchor="n")
        rf = ttk.Frame(s0); rf.grid(row=1, column=0, columnspan=4, sticky="w", **PAD)
        self.bsrc = tk.StringVar(value="pilot")
        ttk.Radiobutton(rf, text="I have pilot data", variable=self.bsrc, value="pilot", command=self.set_source).pack(side="left")
        ttk.Radiobutton(rf, text="No pilot yet: use assumptions", variable=self.bsrc, value="assumed", command=self.set_source).pack(side="left", padx=16)
        pf = ttk.Frame(s0); pf.grid(row=2, column=0, columnspan=4, sticky="w", **PAD)
        self.pilot_fr = pf
        self.pilot_intro = ttk.Label(pf, text="", wraplength=1050, justify="left", foreground="#444")
        self.pilot_intro.grid(row=0, column=0, columnspan=4, sticky="w", **PAD)
        lf0 = ttk.Frame(pf); lf0.grid(row=1, column=0, columnspan=4, sticky="w", **PAD)
        lf = ttk.Frame(lf0); lf.pack(anchor="w")
        ttk.Label(lf, text="Pilot participants (condition A), one per line: wrong decisions seen, accepted (for example 15, 6)").pack(side="left")
        help_icon(lf, "pilot_counts").pack(side="left", padx=4)
        self.hint_lbl = ttk.Label(lf0, text="", foreground="#6b7280")
        self.hint_lbl.pack(anchor="w")
        cf = ttk.Frame(pf); cf.grid(row=2, column=0, columnspan=4, sticky="w", **PAD)
        self.counts = tk.Text(cf, width=24, height=6)
        self.counts.pack(side="left", anchor="w")
        bf = ttk.Frame(cf); bf.pack(side="left", anchor="n", padx=8)
        self.est_btn = ttk.Button(bf, text="Estimate from these counts", command=self.pilot_counts)
        self.est_btn.pack(anchor="w")
        ttk.Button(bf, text="Load a CSV file...", command=self.pilot_csv).pack(anchor="w", pady=4)
        self.own_btn = ttk.Button(pf, text="estimate from this pilot project's trials", command=self.pilot_project, style="Link.TButton")
        self.or_lbl = ttk.Label(pf, text="If the pilot was recorded in this tool:", foreground="#6b7280", font=("TkDefaultFont", 9))
        self.or_lbl.grid(row=3, column=0, sticky="w", **PAD)
        self.own_btn.grid(row=3, column=0, sticky="w", **PAD)
        self.file_btn = ttk.Button(pf, text="estimate from a pilot project file...", command=self.pilot_file, style="Link.TButton")
        self.file_btn.grid(row=3, column=1, sticky="w", **PAD)
        self.cond_lbl = ttk.Label(pf, text="", foreground="#6b7280", font=("TkDefaultFont", 9))
        self.cond_lbl.grid(row=3, column=2, sticky="w")
        af = ttk.Frame(s0); af.grid(row=3, column=0, columnspan=4, sticky="w", **PAD)
        self.as_fr = af
        a1 = ttk.Frame(af); a1.pack(anchor="w")
        ttk.Label(a1, text="Typical participant: accepts about").pack(side="left")
        self.as_rate = tk.StringVar(value="45")
        ttk.Entry(a1, textvariable=self.as_rate, width=5).pack(side="left", padx=4)
        ttk.Label(a1, text="% of the robot's wrong decisions").pack(side="left")
        help_icon(a1, "power_assumed").pack(side="left", padx=4)
        ttk.Label(af, text="How much do participants differ in this?").pack(anchor="w", pady=(6, 0))
        self.as_level = tk.StringVar(value="moderate")
        self.as_sp = {}
        for k, lab in (("little", "A little"), ("moderate", "Moderately"), ("alot", "A lot")):
            fr_ = ttk.Frame(af); fr_.pack(anchor="w")
            ttk.Radiobutton(fr_, text=lab, variable=self.as_level, value=k).pack(side="left")
            self.as_sp[k] = ttk.Label(fr_, text="", foreground="#555"); self.as_sp[k].pack(side="left", padx=6)
        self.as_rate.trace_add("write", lambda *_a: self.show_assumed_spread())
        self.as_btn = ttk.Button(af, text="Use these assumptions", command=self.use_assumed)
        self.as_btn.pack(anchor="w", pady=4)
        self.blines = tk.Text(s0, wrap="word", height=7, width=115, relief="flat", background="#f6f7f9", padx=6, pady=4, font=("TkDefaultFont", 10))
        self.blines.grid(row=4, column=0, columnspan=4, sticky="we", **PAD)
        self.bdet_open = False
        self.bdet_btn = ttk.Button(s0, text="", command=self.toggle_bdet)
        self.bdet_btn.grid(row=5, column=0, sticky="w", **PAD)
        self.next2 = ttk.Frame(s0); self.next2.grid(row=6, column=0, columnspan=4, sticky="w", **PAD)
        for tg_, bg, fg in (("pilot", "#e3eefb", "#1d4f91"), ("assumption", "#fdf0d5", "#7a4b00"), ("default", "#eceef1", "#4a4f57")):
            self.blines.tag_configure(tg_, background=bg, foreground=fg, font=("TkDefaultFont", 9))
        self.blines.tag_configure("warn", foreground="#9a6700")
        self.blines.tag_configure("err", foreground="#b42318")
        self.blines.tag_configure("title", font=("TkDefaultFont", 10, "bold"))
        self.blines.tag_configure("muted", foreground="#6b7280")
        self.blines.tag_configure("value", font=("TkDefaultFont", 10, "bold"))

        ss = section(top, "3. What do you want to know?")
        self.step_fr.append(ss)
        self.ss = ss
        self.s_parts.append(ss)
        self.mode = tk.StringVar(value="afford")
        mf = ttk.Frame(ss); mf.grid(row=0, column=0, columnspan=6, sticky="w", **PAD)
        m1 = ttk.Frame(mf); m1.pack(anchor="w")
        ttk.Radiobutton(m1, text="What can my study detect? I know how many participants I can recruit.", variable=self.mode,
                        value="afford", command=self.show_mode).pack(side="left")
        help_icon(m1, "power_simple").pack(side="left", padx=4)
        m2 = ttk.Frame(mf); m2.pack(anchor="w")
        ttk.Radiobutton(m2, text="How many participants do I need? I know the smallest difference that would matter.", variable=self.mode,
                        value="need", command=self.show_mode).pack(side="left")
        help_icon(m2, "power_need").pack(side="left", padx=4)
        self.sv = {k: tk.StringVar(value=d) for k, d in (("n_min", "12"), ("n_max", "30"), ("max_minutes", "60"), ("sims", "200"), ("diff_pp", ""))}
        self.mode_widgets = {"afford": [], "need": []}
        for r, c, label, key, hk, md in ((1, 0, "Participants per condition: at least", "n_min", "power_n_range", "afford"), (1, 3, "at most", "n_max", None, "afford"),
                                         (1, 0, "Smallest difference that matters (percentage points)", "diff_pp", "power_points", "need"),
                                         (2, 0, "Longest session you accept (minutes)", "max_minutes", "power_minutes", None)):
            lf = ttk.Frame(ss); lf.grid(row=r, column=c, sticky="w", **PAD)
            ttk.Label(lf, text=label).pack(side="left")
            if hk:
                help_icon(lf, hk).pack(side="left", padx=4)
            en = ttk.Entry(ss, textvariable=self.sv[key], width=7); en.grid(row=r, column=c + 1, sticky="w", **PAD)
            self.sv_en = getattr(self, "sv_en", {}); self.sv_en[key] = en
            if md:
                self.mode_widgets[md] += [lf, en]
        self.sv["max_minutes"].trace_add("write", lambda *_a: self.show_plan_line())
        ff = ttk.Frame(ss); ff.grid(row=2, column=3, columnspan=2, sticky="w", **PAD)
        self.custom_sims = tk.BooleanVar(value=False)
        ttk.Checkbutton(ff, text="Set the number of simulated studies (otherwise 200)", variable=self.custom_sims,
                        command=self.show_sims).pack(side="left")
        help_icon(ff, "power_sims").pack(side="left", padx=4)
        self.sims_entry = ttk.Entry(ff, textvariable=self.sv["sims"], width=7)
        self.planline = ttk.Label(ss, text="", foreground="#555")
        self.planline.grid(row=3, column=0, columnspan=6, sticky="w", **PAD)
        self.settings_lbl = ttk.Label(ss, text="", foreground="#555", wraplength=1100, justify="left")
        self.settings_lbl.grid(row=4, column=0, columnspan=6, sticky="w", **PAD)
        rb = ttk.Frame(ss); rb.grid(row=5, column=0, columnspan=6, sticky="w", pady=4)
        self.run_btn = ttk.Button(rb, text="Run simulation", command=lambda: self.run_simple(self.mode.get()))
        self.run_btn.pack(side="left")
        ttk.Button(rb, text="Cancel", command=self.cancel).pack(side="left", padx=4)
        self.prog = ttk.Progressbar(rb, length=300)
        self.prog.pack(side="left", padx=8)
        self.plabel = ttk.Label(rb, text="")
        self.plabel.pack(side="left")
        self.next3 = ttk.Frame(ss); self.next3.grid(row=6, column=0, columnspan=6, sticky="w", **PAD)

        sr = section(top, "4. Result")
        self.sr = sr
        self.step_fr.append(sr)
        self.step_titles = [f.cget("text") for f in self.step_fr]
        self.s_parts.append(sr)
        self.headline = ttk.Label(sr, text="Run the simulation in step 3.", wraplength=1100, justify="left", font=("TkDefaultFont", 10, "bold"))
        self.headline.grid(row=0, column=0, sticky="w", **PAD)
        self.rtable_fr = ttk.Frame(sr); self.rtable_fr.grid(row=1, column=0, sticky="w", **PAD)
        self.rtable = None
        self.ssum = ttk.Label(sr, text="", wraplength=1100, justify="left")
        self.ssum.grid(row=2, column=0, sticky="w", **PAD)
        self.explain_open = False
        self.explain_btn = ttk.Button(sr, text="Why, and what you can do", command=self.toggle_explain)
        self.explain_lbl = ttk.Label(sr, text="", wraplength=1100, justify="left", foreground="#555")
        self.act_fr = ttk.Frame(sr); self.act_fr.grid(row=3, column=0, sticky="w", **PAD)
        self.use_btn = ttk.Button(self.act_fr, text="Use this plan", command=self.use_simple)
        self.next4 = ttk.Frame(sr); self.next4.grid(row=5, column=0, sticky="w", **PAD)
        wf = ttk.Frame(top); wf.pack(fill="x", padx=8, pady=(0, 5))
        self.s_parts.append(wf)
        self.why_head = ttk.Label(wf, text="", font=("TkDefaultFont", 10, "bold"))
        self.why_head.pack(anchor="w")
        self.why = tk.Text(wf, wrap="word", height=7, width=140, relief="flat", background="#f6f7f9", padx=6, pady=4, font=("TkDefaultFont", 10))
        self.why_btn = ttk.Button(wf, text="Copy", command=self.copy_why)
        self.why_toggle = ttk.Button(wf, text="Show the paragraph", command=self.toggle_why)
        self.why_stale = ttk.Label(wf, text="", foreground="#9a6700", wraplength=1100, justify="left")
        self.why_det = ttk.Label(wf, text="", foreground="#555", wraplength=1100, justify="left")
        self.why_open = False
        self.why_fr = wf

        tg = ttk.Frame(top); tg.pack(fill="x", padx=8)
        self.toggle_frame = tg
        self.show_details = tk.BooleanVar(value=False)
        ttk.Checkbutton(tg, text="Show advanced: model, estimates, simulation, and all combinations", variable=self.show_details,
                        command=self.toggle_details).pack(side="left")
        ttk.Button(tg, text="Questions and answers about sample size", command=self.faq).pack(side="left", padx=16)

        sadv = section(top, "Advanced: model and estimates", help="power_advanced")
        self.sadv = sadv
        self.adv = ttk.Label(sadv, text="", wraplength=1100, justify="left")
        self.adv.pack(anchor="w")
        s1 = section(top, "Advanced: combinations to simulate")
        self.s1 = s1
        ttk.Label(s1, text="The simulation tries every combination of the values below. The first two describe your participants and come from the pilot (step 2 fills them in from the pilot or your assumptions). The others are the designs you want to compare: how many wrong trials each participant meets (k), how many participants per condition (N), and which differences in over-reliance you want to be able to detect. The defaults are a reasonable start.", wraplength=820, justify="left").grid(row=0, column=0, columnspan=2, sticky="w", **PAD)
        self.fillnote = ttk.Label(s1, text="", foreground="#555", wraplength=820, justify="left")
        self.fillnote.grid(row=1, column=0, columnspan=2, sticky="w", **PAD)
        self.v = {}
        for i, (k, label, d) in enumerate((("rate", "Typical over-reliance in the reference condition, 0 to 1 (from step 2)", "0.45"),
                                           ("sds", "Between-participant SD on the log-odds scale, list (from step 2)", "1.0, 1.5"),
                                           ("ks", "k: wrong trials per participant, summed over phases (list)", "10, 15, 20"),
                                           ("ns", "N: participants per condition (list)", "10, 15, 20, 30, 40"),
                                           ("diffs", "Differences to detect, percentage points (list)", "10, 15, 20, 25, 30"),
                                           ("sims", "Simulated studies per combination", "200"))):
            r = i + 3 + (1 if i >= 2 else 0)
            if i == 0:
                ttk.Label(s1, text="About the participants (filled in by step 2)", foreground="#555",
                          font=("TkDefaultFont", 9, "bold")).grid(row=2, column=0, columnspan=2, sticky="w", **PAD)
            if i == 2:
                ttk.Label(s1, text="Your choices: the designs to compare", foreground="#555",
                          font=("TkDefaultFont", 9, "bold")).grid(row=5, column=0, columnspan=2, sticky="w", **PAD)
            lf = ttk.Frame(s1); lf.grid(row=r, column=0, sticky="w", **PAD)
            ttk.Label(lf, text=label).pack(side="left")
            help_icon(lf, {"rate": "power_rate", "sds": "power_sd", "ks": "power_k", "ns": "power_n", "diffs": "power_diffs", "sims": "power_sims"}[k]).pack(side="left", padx=4)
            self.v[k] = tk.StringVar(value=d)
            self.v[k].trace_add("write", lambda *_a: self.update_stale())
            if i < 2:  # light gray: filled in from the pilot
                tk.Entry(s1, textvariable=self.v[k], width=26, bg="#eef0f3", fg="#444", relief="solid", bd=1,
                         highlightthickness=0).grid(row=r, column=1, sticky="w", **PAD)
            else:
                ttk.Entry(s1, textvariable=self.v[k], width=24).grid(row=r, column=1, sticky="w", **PAD)
        self.kinfo = ttk.Label(s1, text="", justify="left", foreground="#444", wraplength=440)
        self.kinfo.grid(row=2, column=2, rowspan=8, sticky="nw", padx=16)
        b = ttk.Frame(s1); b.grid(row=10, column=0, columnspan=3, sticky="w", pady=4)
        ttk.Button(b, text="Run the simulation of these combinations", command=self.run_details).pack(side="left")

        s2 = section(self, "Advanced: smallest difference each design detects with the target power (choose one row)", help="power_table")
        self.s2 = s2
        sadv.pack_forget(); s1.pack_forget(); s2.pack_forget()
        self.stale = ttk.Label(s2, text="", foreground="#9a6700")
        self.stale.pack(anchor="w")
        tf = ttk.Frame(s2); tf.pack(anchor="w", pady=(2, 2))
        ttk.Label(tf, text="Difference I need to detect (points, optional)").pack(side="left")
        help_icon(tf, "power_target").pack(side="left", padx=4)
        self.target = tk.StringVar()
        te = ttk.Entry(tf, textvariable=self.target, width=6); te.pack(side="left")
        te.bind("<Return>", lambda e: self.set_target()); te.bind("<FocusOut>", lambda e: self.set_target())
        self.all_sd = tk.BooleanVar(value=False)
        ttk.Checkbutton(tf, text="show the rows for the smaller SD too", variable=self.all_sd,
                        command=lambda: self.show(self.p.get("power", {}).get("results"))).pack(side="left", padx=20)
        help_row(s2, (("lab hours", "power_lab_hours"), ("efficient / dominated", "power_efficient"))).pack(anchor="w")
        self.tnote = ttk.Label(s2, text="", foreground="#444", wraplength=1100, justify="left")
        self.tnote.pack(anchor="w")
        fr, self.res = table(s2, ("SD", "k (total wrong)", "wrong per phase", "N per condition", "smallest detectable difference", "trials per phase",
                                  "session (min)", "lab hours", "design"),
                             (50, 100, 100, 100, 170, 90, 80, 80, 150), height=9)
        fr.pack(fill="both", expand=True)
        self.res.tag_configure("best", background="#e3f4e8")
        self.res.tag_configure("dom", foreground="#8a8f98")
        b = ttk.Frame(s2); b.pack(anchor="w", pady=4)
        ttk.Button(b, text="Use the selected design", command=self.choose).pack(side="left")
        self.chosen = ttk.Label(b, text="", style="Head.TLabel")
        self.chosen.pack(side="left", padx=10)
        ttk.Label(s2, text="Read the table as a menu: each design reliably finds differences of at least the listed size and is likely to miss "
                           "smaller ones. 'none' means no listed difference reached the target power. The precision depends on the number of "
                           "simulated studies: power near 80% is estimated to within about 11 points with 50, 6 with 200, 3.5 with 500, and 2.5 "
                           "with 1000; for the plan you report, consider 500 or more. The pilot's SD is imprecise (often too small), so "
                           "the rows with the larger SD are the cautious choice.", wraplength=1050, foreground="#444").pack(anchor="w")

    def basis(self):
        s = self.p["study"]
        return {"inputs": {k: re.sub(r"\s+", "", v.get()) for k, v in self.v.items()}, "alpha": float(s["alpha"]), "target": float(s["target_power"])}

    def update_stale(self):
        if not hasattr(self, "stale"):
            return
        pw = (self.app.project or {}).get("power") or {}
        b = pw.get("results_basis")
        if pw.get("results") and b and b != self.basis():
            extra = ", significance level or target power" if (b["alpha"], b["target"]) != (self.basis()["alpha"], self.basis()["target"]) else ""
            self.stale.configure(text=f"The inputs{extra} have changed since this simulation: run it again before choosing.")
        else:
            self.stale.configure(text="")

    def refresh(self):
        ref = self.p["study"]["primary"].get("reference", "")
        self.cond_lbl.configure(text=f"(uses the trials in condition A, {ref})" if ref else "")
        pl = (self.p.get("power") or {}).get("pilot")
        self.fillnote.configure(text=f"Filled in from the pilot ({pl.get('source', '')}): typical over-reliance {pl['rate']:.2f}; SDs the "
                                     "pilot's own and a larger one. You can change them." if pl else "")
        pilot = bool(self.p.get("pilot"))
        self.own_btn.grid() if pilot else self.own_btn.grid_remove()
        self.or_lbl.grid_remove() if pilot else self.or_lbl.grid()
        self.counts.delete("1.0", "end")
        self.counts.insert("1.0", (self.p.get("power") or {}).get("pilot_counts", ""))
        self.file_btn.grid_remove() if pilot else self.file_btn.grid()
        phs = self.p["study"]["phases"]
        sumw = sum(1 - float(ph["reliability"]) for ph in phs)
        L = phs[0]["trials"] if phs else 0
        self.kinfo.configure(text=f"Here k is the total number of the robot's wrong decisions per participant, summed over the "
                                  f"phases, because the main test pools the wrong trials of all phases. The paper's k is the number "
                                  f"per phase; the table shows both. With the current phases (reliability "
                                  f"{', '.join(str(ph['reliability']) for ph in phs)}) and equal phase length L, k = L x {sumw:.2f}; "
                                  f"now L = {L} gives k = {L * sumw:g}"
                                  + (f" ({core.wrong_per_phase(phs, L)} per phase)" if phs else "") + ".\n\nThe simulation assumes the "
                                  f"difference is the same in every phase, that trials are independent, and that items do not differ "
                                  f"in difficulty; it is optimistic if they do (manual, Section B3.10).")
        pw = self.p.get("power") or {}
        if pw.get("inputs"):
            for k, v in pw["inputs"].items():
                if k in self.v:
                    self.v[k].set(v)
        self.show(pw.get("results"))
        self.update_stale()
        s_ = self.p["study"]
        self.design_lbl.configure(text="\n".join(core.design_summary_lines(self.p)))
        na = core.power_not_applicable(self.p)
        if na:
            self.na.configure(text="This calculation does not apply to your design. " + na + " The next steps of the tool do not wait for this tab.")
            self.na.pack(fill="x", padx=8, pady=4, after=self.design_lbl.master)
            for w in self.s_parts + [self.toggle_frame]:
                w.pack_forget()
            if self.show_details.get():
                self.show_details.set(False); self.toggle_details()
        elif self.na.winfo_manager():
            self.na.pack_forget()
            self.toggle_frame.pack(fill="x", padx=8)
            for w in self.s_parts:
                w.pack(fill="x", padx=8, pady=5, before=self.toggle_frame)
        self.pilot_intro.configure(text="How to run the pilot: about 12 people who will not be in the main study each do the full session in "
                                        f"condition A{' (' + s_['primary']['reference'] + ')' if s_['primary'].get('reference') else ''}, with the robot "
                                        "and the items of tab 3. Record their decisions on the trial sheet (Form 6 in forms.pdf). Then count, per "
                                        "person, the robot's wrong decisions they saw and how many of those they accepted, and enter the counts here.")
        self.bsrc.set("assumed" if pw.get("source") == "assumed" else "pilot")
        a_ = pw.get("assumed") or {"rate_pct": 45, "level": "moderate"}
        self.as_rate.set(f"{float(a_['rate_pct']):g}"); self.as_level.set(a_.get("level", "moderate"))
        self.show_source()
        self.settings_lbl.configure(text=f"{round(100 * float(s_['target_power']))}% power, significance {s_['alpha']}, two-sided (from tab 1). "
                                         "Differences are in percentage points.")
        self.mode.set("need" if (pw.get("simple") or {}).get("mode") == "need" else self.mode.get())
        self.show_mode()
        self.adv.configure(text="\n".join(f"{t}: {x}" for t, x in core.advanced_lines(self.p)))
        spv = {"n_min": "12", "n_max": str(self.p["study"].get("participants_per_condition") or 30), "max_minutes": "60", "sims": "200", "diff_pp": ""}
        spv.update({k: str(v) for k, v in (pw.get("simple") or {}).items() if k in spv and v not in (None, "")})
        custom = spv["sims"] not in ("200", "200.0")
        if not custom:
            spv["sims"] = "500"
        for k, v in spv.items():
            self.sv[k].set(v)
        self.custom_sims.set(custom); self.show_sims()
        self.show_plan_line()
        self.show_simple()
        ch = pw.get("chosen")
        self.chosen.configure(text=(f"Chosen: N = {ch['n']} per condition, k = {ch['k']} wrong trials in total "
                                    f"({core.wrong_per_phase(self.p['study']['phases'], ch['trials_per_phase'])} per phase), phases of {ch['trials_per_phase']} trials; "
                                    f"smallest detectable difference {ch['smallest_diff_pp']} points") if ch else "")

    def estimate(self, rows, source):
        try:
            est = core.pilot_estimate(rows)
        except ValueError as ex:
            messagebox.showerror(APP, str(ex)); return
        self.v["rate"].set(f"{est['rate']:.2f}")
        sd = est["sd"]
        _sds = core.pilot_sds(est)
        self.v["sds"].set(", ".join(f"{x:.1f}" for x in sorted({_sds["pilot"], _sds["cautious"]})))
        pw = self.p.setdefault("power", {}) or {}
        self.p["power"] = {**pw, "pilot": {**est, "source": source}, "source": "pilot"}
        self.show_source()
        self.app.changed()
        self.fillnote.configure(text=f"Filled in from the pilot ({source}): typical over-reliance {est['rate']:.2f}; SDs the "
                                     "pilot's own and a larger one. You can change them.")

    @staticmethod
    def pilot_text(est, source):
        txt = (f"Pilot ({source}): {est['participants']} participants, {est['wrong_trials']} wrong trials. Typical over-reliance "
               f"{est['rate']:.2f}; between-participant SD {est['sd']:.2f} (about two in three participants accept between "
               f"{100 * est['range_lo']:.0f}% and {100 * est['range_hi']:.0f}% of wrong decisions).")
        if est.get("warn_large_sd"):
            txt += (" The SD is unusually large (pilots typically give 0.5 to 1.5): some participants accept almost none of the wrong "
                    "decisions and others almost all. Check the counts; with such differences only large effects can be detected.")
        elif est["warn_small_sd"]:
            txt += " The SD is near zero, which small pilots often give even when people differ: the simulation also uses larger values."
        elif est["participants"] < 12:
            txt += " Estimated from fewer than 12 participants, the SD is rough; the simulation also uses a larger value."
        return txt

    def pilot_counts(self):
        text = self.counts.get("1.0", "end").strip()
        try:
            rows = core.pilot_rows_from_counts(text)
        except ValueError as ex:
            messagebox.showerror(APP, str(ex)); return
        self.p["power"] = {**(self.p.get("power") or {}), "pilot_counts": text}
        n = len({r["participant_id"] for r in rows})
        self.estimate(rows, f"{n} pilot participants entered in tab 2")
        self.app.changed()

    def pilot_project(self):
        ref = self.p["study"]["primary"].get("reference", "")
        rows = [t for t in self.p["trials"] if t["condition"] == ref]
        self.estimate(rows, f"this project, {ref}")

    def pilot_file(self):
        f = filedialog.askopenfilename(filetypes=[("Project", "*.json"), ("Trial table", "*.csv")])
        if not f:
            return
        src = Path(f).name
        try:
            if f.endswith(".csv"):
                rows = core.read_csv(Path(f).read_text(encoding="utf-8"))
            else:
                q = core.load_project(Path(f).read_text(encoding="utf-8"))
                cond = self.p["study"]["primary"].get("reference", "")
                rows = [t for t in q["trials"] if t["condition"] == cond]
                if not rows:
                    rows = q["trials"]
                    src += f"; no trials in {cond}, used all {len(rows)} trials"
        except Exception as ex:  # noqa: BLE001
            messagebox.showerror(APP, f"Could not read the file:\n{ex}"); return
        self.estimate(rows, src)

    def inputs(self):
        rate = num(self.v["rate"].get())
        sds, ks, ns = numlist(self.v["sds"].get()), numlist(self.v["ks"].get(), int), numlist(self.v["ns"].get(), int)
        diffs, sims = numlist(self.v["diffs"].get()), num(self.v["sims"].get(), int)
        if None in (rate, sds, ks, ns, diffs, sims) or not (0 < rate < 1) or not all((sds, ks, ns, diffs)):
            messagebox.showerror(APP, "Check the inputs: numbers separated by commas; the rate between 0 and 1.")
            return None
        return rate, sds, ks, ns, [d / 100 for d in diffs], sims

    def toggle_details(self):
        if self.show_details.get():
            self.sadv.pack(fill="x", padx=8, pady=5, after=self.toggle_frame)
            self.s1.pack(fill="x", padx=8, pady=5, after=self.sadv)
            self.s2.pack(fill="x", padx=8, pady=5)
        else:
            self.sadv.pack_forget(); self.s1.pack_forget(); self.s2.pack_forget()

    def faq(self):
        w = tk.Toplevel(self); w.title("Questions and answers about sample size"); w.geometry("820x640")
        t = tk.Text(w, wrap="word", padx=12, pady=10, font=("TkDefaultFont", 10))
        sb = ttk.Scrollbar(w, orient="vertical", command=t.yview); t.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y"); t.pack(fill="both", expand=True)
        t.tag_configure("q", font=("TkDefaultFont", 10, "bold"), spacing1=8)
        for q, a in HELP.get("power_faq", []):
            t.insert("end", q + "\n", "q"); t.insert("end", a + "\n")
        t.configure(state="disabled")

    def simple_vals(self):
        v = {k: x.get().strip().replace(",", ".") for k, x in self.sv.items()}
        if not self.custom_sims.get():
            v["sims"] = "200"
        return v

    def show_sims(self):
        if self.custom_sims.get():
            self.sims_entry.pack(side="left", padx=4)
        else:
            self.sims_entry.pack_forget()

    def show_plan_line(self):
        if not hasattr(self, "planline") or self.app.project is None:
            return
        try:
            m = float(self.sv["max_minutes"].get().replace(",", "."))
        except ValueError:
            self.planline.configure(text=""); return
        pl = core.plan_for_session(self.p, m) if m > 0 else None
        self.planline.configure(
            text=(f"That allows phases of {pl['L']} trials: {pl['k_real']} wrong decisions per participant "
                  f"({core.wrong_per_phase(self.p['study']['phases'], pl['L'])} per phase), about {pl['minutes']} minutes per session.") if pl else
            f"Even the shortest design takes longer than {m:g} minutes. Allow a longer session, or shorten the fixed parts in tab 1.",
            foreground="#555" if pl else "#9a6700")

    def run_simple(self, mode):
        if self.worker and self.worker.is_alive():
            return
        v = self.simple_vals()
        err = core.validate_simple(self.p, v, mode)
        if err:
            messagebox.showinfo(APP, err); return
        rate = num(self.v["rate"].get())
        if rate is None or not 0 < rate < 1:
            messagebox.showinfo(APP, "The typical rate under Advanced must be between 0 and 1; estimate the pilot again or use the assumptions."); return
        pl = core.plan_for_session(self.p, float(v["max_minutes"]))
        sims = int(float(v["sims"]))
        sp = {**v, "mode": mode, "k": pl["k"], "L": pl["L"], "k_real": pl["k_real"], "minutes": pl["minutes"]}
        gr = core.simple_grid(sp, rate, pl["k"])
        self.v["ks"].set(", ".join(str(x) for x in gr["ks"])); self.v["ns"].set(", ".join(str(x) for x in gr["ns"]))
        self.v["diffs"].set(", ".join(str(round(100 * d)) for d in gr["diffs"])); self.v["sims"].set(str(sims))
        self.p["power"] = {**(self.p.get("power") or {}), "simple": sp}
        self.run(search=True)

    def run_details(self):
        sp = (self.p.get("power") or {}).get("simple")
        if sp:
            sp["mode"] = None
        self.run()

    def show_simple(self):
        pw = self.p.get("power") or {}
        r = core.simple_result(self.p)
        self.use_plan = None
        if self.rtable is not None:
            self.rtable.destroy(); self.rtable = None
        if not r:
            self.headline.configure(text=core.chosen_from_table_text(self.p) or "Run the simulation in step 3.")
            self.ssum.configure(text=""); self.use_btn.pack_forget()
            self.explain_btn.grid_remove(); self.explain_lbl.grid_remove()
            for w in self.act_fr.winfo_children():
                if w is not self.use_btn:
                    w.destroy()
        else:
            sp = pw["simple"]
            self.headline.configure(text=r["headline"])
            cols = ["scenario"] + [f"c{i}" for i in range(len(r["columns"]))]
            tv = ttk.Treeview(self.rtable_fr, columns=cols, show="headings", height=len(r["rows"]))
            tv.heading("scenario", text=""); tv.column("scenario", width=420, anchor="w")
            for i, c in enumerate(r["columns"]):
                tv.heading(f"c{i}", text=c); tv.column(f"c{i}", width=max(300, 900 // max(1, len(r["columns"]))), anchor="w")
            for x in r["rows"]:
                tv.insert("", "end", values=[f"{x['label']} (SD {float(x['sd']):.1f})"] + x["cells"])
            tv.pack(anchor="w"); self.rtable = tv
            lines = [f"Phases of {sp['L']} trials, {sp['k_real']} wrong decisions per participant "
                     f"({core.wrong_per_phase(self.p['study']['phases'], sp['L'])}), about {sp['minutes']} minutes per session. "
                     "Each power's precision is under Advanced."]
            lines += [("Note: " if n["warn"] else "") + n["text"] for n in r["notes"]]
            if r["report"]:
                lines.append(f'To report: "{r["report"]}"')
            stale = bool(self.stale.cget("text"))
            if stale:
                lines.append("The inputs have changed since this simulation: run it again.")
            self.ssum.configure(text="\n".join(lines))
            self.explain_btn.grid_remove(); self.explain_lbl.grid_remove()
            if r.get("explain"):
                self.explain_btn.configure(text=("Hide: " if self.explain_open else "") + "Why, and what you can do")
                self.explain_btn.grid(row=6, column=0, sticky="w", **PAD)
                if self.explain_open:
                    self.explain_lbl.configure(text=r["explain"]); self.explain_lbl.grid(row=7, column=0, sticky="w", **PAD)
            for w in self.act_fr.winfo_children():
                if w is not self.use_btn:
                    w.destroy()
            self.use_btn.pack_forget()
            if not stale:
                if r["use"]:
                    self.use_plan = (r["use"]["n"], r["use"]["diff"], bool(r["use"].get("anyway")))
                    self.use_btn.configure(text=f"Use {r['use']['n']} per condition anyway" if r["use"].get("anyway") else
                                           f"Use this plan: {r['use']['n']} participants per condition, phases of {sp['L']} trials")
                    self.use_btn.pack(side="left", padx=(0, 4))
                for a in r.get("actions") or []:
                    if a == "need":
                        ttk.Button(self.act_fr, text="How many participants do I need?", command=lambda: self.goto_mode("need")).pack(side="left", padx=4)
                    elif a == "afford":
                        ttk.Button(self.act_fr, text="What can my study detect?", command=lambda: self.goto_mode("afford")).pack(side="left", padx=4)
                    elif a == "minutes":
                        ttk.Button(self.act_fr, text="Allow longer sessions", command=self.goto_minutes).pack(side="left", padx=4)
        ch = pw.get("chosen")
        self.why.configure(state="normal"); self.why.delete("1.0", "end")
        ws = core.why_status(self.p)
        self.why.pack_forget(); self.why_btn.pack_forget(); self.why_toggle.pack_forget(); self.why_stale.pack_forget(); self.why_det.pack_forget()
        if ch and ch.get("why"):
            if ws == "stale":
                self.why_stale.configure(text=core.WHY_STALE_NOTE); self.why_stale.pack(anchor="w", before=self.why_head)
            self.why_head.configure(text=f"Why this sample size? ({'outdated; ' if ws == 'stale' else ''}text for your methods "
                                         "section or preregistration, also in the report)")
            self.why.insert("1.0", ch["why"])
            self.why_toggle.configure(text="Hide the paragraph" if self.why_open else "Show the paragraph")
            self.why_toggle.pack(anchor="w")
            if self.why_open:
                self.why.pack(anchor="w", fill="x"); self.why_btn.pack(anchor="w", pady=4)
                if ws != "stale":
                    self.why_det.configure(text="Technical details (in the report; for a statistician):\n"
                                           + "\n".join("\u2022 " + x for x in core.why_details(self.p)))
                    self.why_det.pack(anchor="w")
        else:
            self.why_head.configure(text="")
        self.why.configure(state="disabled")
        self.update_flow()

    def toggle_explain(self):
        self.explain_open = not self.explain_open
        self.show_simple()

    def goto_mode(self, m):
        self.mode.set(m); self.show_mode()
        en = self.sv_en.get("diff_pp" if m == "need" else "n_max")
        if en is not None:
            en.focus_set()

    def goto_minutes(self):
        en = self.sv_en["max_minutes"]; en.focus_set(); en.select_range(0, "end")

    def flow_now(self):
        fl = core.power_flow(self.p)
        if fl["done"][2] and self.stale.cget("text"):
            fl["done"][2] = fl["done"][3] = False; fl["next"] = "run"; fl["lines"] = [None] * 4
        return fl

    def update_flow(self):
        if not hasattr(self, "step_titles"):
            return
        fl = self.flow_now()
        for f, t, d in zip(self.step_fr, self.step_titles, fl["done"]):
            f.configure(text=t + ("  \u2713" if d else ""))
        self.est_btn.configure(style="Primary.TButton" if fl["next"] == "pilot" else "TButton")
        self.as_btn.configure(style="Primary.TButton" if fl["next"] == "pilot" else "TButton")
        self.run_btn.configure(style="Primary.TButton" if fl["next"] in ("run", "change") else "TButton")
        self.use_btn.configure(style="Primary.TButton" if fl["next"] == "use" else "TButton")
        for f, d in zip(self.step_fr[1:3], fl["done"][1:3]):
            f.configure(style="Done.TLabelframe" if d else "TLabelframe")
        for i, fr in ((1, self.next2), (2, self.next3), (3, self.next4)):
            for w in fr.winfo_children():
                w.destroy()
            t = fl["lines"][i]
            if not t:
                continue
            if i == 3:
                ttk.Label(fr, text=t, foreground="#14532d", font=("TkDefaultFont", 10, "bold"), wraplength=1000, justify="left").pack(anchor="w")
                if fl.get("cta") == "schedule":
                    ttk.Button(fr, text=core.STEP_TEXT["cta_schedule"], style="Cta.TButton", command=self.goto_schedule).pack(anchor="w", pady=6)
                elif fl.get("cta") == "sessions":
                    ttk.Button(fr, text=core.STEP_TEXT["cta_sessions"], style="Cta.TButton", command=lambda: self.app.nb.select(4)).pack(anchor="w", pady=6)
                continue
            warn = fl["next"] == "change"
            bg, fg = ("#fff4e0", "#7a4d00") if warn else ("#dcf3e3", "#14532d")
            box = tk.Frame(fr, bg=bg, padx=10, pady=6); box.pack(anchor="w")
            tk.Label(box, text=t, bg=bg, fg=fg, font=("TkDefaultFont", 10, "bold"), wraplength=1000, justify="left").pack(side="left")

    def goto_schedule(self):
        self.app.nb.select(3); self.app.update_idletasks()
        mt = self.app.tabs[3]
        mt.nb.select(3); mt.refresh()

    def toggle_why(self):
        self.why_open = not self.why_open
        self.show_simple()

    def copy_why(self):
        self.clipboard_clear(); self.clipboard_append(self.why.get("1.0", "end").strip())
        self.why_btn.configure(text="\u2713 Copied"); self.after(2000, lambda: self.why_btn.configure(text="Copy"))

    def set_source(self):
        self.p["power"] = {**(self.p.get("power") or {}), "source": self.bsrc.get()}
        self.app.changed()
        self.show_source()

    def show_source(self):
        pw = self.p.get("power") or {}
        if self.bsrc.get() == "assumed":
            self.pilot_fr.grid_remove(); self.as_fr.grid()
        else:
            self.as_fr.grid_remove(); self.pilot_fr.grid()
        self.show_assumed_spread()
        self.hint_lbl.configure(text=core.pilot_input_hint(self.p) or "")
        sm = core.behavior_summary(self.p) if (self.bsrc.get() == "assumed") == (pw.get("source") == "assumed") else None
        t = self.blines
        t.configure(state="normal"); t.delete("1.0", "end")
        nl = 1
        if not sm:
            t.insert("end", "Choose the values above and press Use these assumptions." if self.bsrc.get() == "assumed"
                     else "No pilot yet: enter the counts above, or choose No pilot yet.")
            self.bdet_btn.grid_remove()
        else:
            t.insert("end", sm["title"] + "\n", "title")
            for r in sm["rows"]:
                t.insert("end", f"  {r['label']:<30}"); t.insert("end", f"{r['value']:<14}", "value"); t.insert("end", r["note"] + "\n", "muted")
                nl += 1
            if sm["caution"]:
                t.insert("end", "\u26a0 " + sm["caution"] + "\n", "err" if sm["level"] == "error" else "warn")
                nl += 1 + len(sm["caution"]) // 140
            det = [d for d in sm["details"] if d["text"]]
            if det:
                self.bdet_btn.configure(text=("Hide details" if self.bdet_open else f"Details ({len(det)} notes)"))
                self.bdet_btn.grid()
                if self.bdet_open:
                    for d in det:
                        t.insert("end", "\u2022 " + d["text"], "muted")
                        if d.get("help"):
                            t.insert("end", " "); t.window_create("end", window=help_icon(t, d["help"]))
                        t.insert("end", "\n")
                        nl += 1 + len(d["text"]) // 150
            else:
                self.bdet_btn.grid_remove()
        t.configure(height=max(3, min(16, nl + 1)), state="disabled")
        self.update_flow()

    def toggle_bdet(self):
        self.bdet_open = not self.bdet_open
        self.show_source()

    def show_assumed_spread(self):
        try:
            r = float(self.as_rate.get().replace(",", ".")) / 100
        except ValueError:
            r = -1
        for k, lab in self.as_sp.items():
            lab.configure(text=f"(about two in three accept {core.spread_text(r, core.ASSUMED_LEVELS[k][0])} of them)" if 0 < r < 1 else "")

    def use_assumed(self):
        try:
            r = float(self.as_rate.get().replace(",", ".")); assert 1 <= r <= 99
        except (ValueError, AssertionError):
            messagebox.showinfo(APP, "Give the typical share of wrong decisions accepted, in percent, from 1 to 99 (for example 45)."); return
        lv = self.as_level.get()
        sd, cau = core.ASSUMED_LEVELS[lv]
        self.p["power"] = {**(self.p.get("power") or {}), "source": "assumed", "assumed": {"rate_pct": r, "level": lv}}
        self.v["rate"].set(f"{r / 100:.2f}"); self.v["sds"].set(f"{sd:.1f}, {cau:.1f}")
        self.p["power"]["inputs"] = {k: v.get() for k, v in self.v.items()}
        self.app.changed()
        self.refresh()

    def pilot_csv(self):
        f = filedialog.askopenfilename(filetypes=[("CSV or text", "*.csv *.txt"), ("All files", "*.*")])
        if not f:
            return
        try:
            text = Path(f).read_text(encoding="utf-8-sig").replace("\r", "").strip()
        except OSError as ex:
            messagebox.showerror(APP, f"Could not read the file:\n{ex}"); return
        self.counts.delete("1.0", "end"); self.counts.insert("1.0", text)
        self.pilot_counts()

    def show_mode(self):
        m = self.mode.get()
        for md, ws in self.mode_widgets.items():
            for w in ws:
                w.grid() if md == m else w.grid_remove()

    def use_simple(self):
        if not self.use_plan:
            return
        n, diff, anyway = self.use_plan
        sp = self.p["power"]["simple"]
        same = int(self.p["study"].get("participants_per_condition") or 0) == int(n) and all(
            int(ph["trials"]) == int(sp["L"]) for ph in self.p["study"]["phases"])
        if not same and self.p["trials"] and not messagebox.askyesno(APP, "Trials are already recorded. Change the design anyway?"):
            return
        msg = core.design_change(self.p, n, sp["L"])
        self.p["study"]["participants_per_condition"] = n
        for ph in self.p["study"]["phases"]:
            ph["trials"] = sp["L"]
        sds = sorted({r["sd"] for r in self.p["power"].get("results", [])}, reverse=True)
        self.p["power"]["chosen"] = {"sd": sds[0] if sds else None, "k": sp["k_real"], "k_simulated": sp["k"], "n": n, "trials_per_phase": sp["L"],
                                     "smallest_diff_pp": None if diff is None else round(100 * diff), "mode": sp["mode"],
                                     "n_min": int(float(sp["n_min"])) if sp["mode"] == "afford" else None}
        self.p["power"]["chosen_smallest_diff"] = diff
        if anyway:
            self.p["power"]["chosen"]["anyway"] = True
        self.p["power"]["chosen"]["why"] = core.why_text(self.p)
        if msg:
            self.p["power"]["chosen"]["tab1_note"] = msg
        self.app.changed()
        self.refresh()

    def run(self, search=False):
        if self.worker and self.worker.is_alive():
            return
        inp = self.inputs()
        if not inp:
            return
        rate, sds, ks, ns, diffs, sims = inp
        n_cells = len(sds) * len(ks) * len(ns) * len(diffs)
        self.cancel_flag = False
        self.prog.configure(maximum=n_cells, value=0)
        self.t0 = time.time()
        self.state = {"done": 0, "total": n_cells, "result": None, "error": None}
        s = self.p["study"]

        sp = (self.p.get("power") or {}).get("simple") or {}
        seed = int(s.get("seed", 1))
        self.searching = bool(search and sp.get("mode"))

        def work():
            try:
                if search and sp.get("mode"):
                    pks = core.phase_ks_for_k(s["phases"], ks[0])
                    sim = lambda sd, n, d, i: core.simulate_power_detail(rate, d, sd, n, pks, s["alpha"], sims, seed * 100003 + i,
                                                                         lambda: self.cancel_flag)
                    res = core.simple_search(sds, ns, diffs, sp["mode"], float(s["target_power"]), sim,
                                             progress=lambda d, t: self.state.update(done=d, total=t), cancel=lambda: self.cancel_flag)
                    self.state["result"] = None if res is None or self.cancel_flag else [dict(r, k=ks[0], phase_ks=pks) for r in res]
                else:
                    self.state["result"] = core.power_grid(rate, sds, ks, ns, diffs, s["alpha"], sims, seed=seed,
                                                           progress=lambda d, t: self.state.update(done=d),
                                                           cancel=lambda: self.cancel_flag, phases=s["phases"])
            except Exception as ex:  # noqa: BLE001
                self.state["error"] = str(ex)
        self.run_basis = self.basis()
        self.worker = threading.Thread(target=work, daemon=True)
        self.worker.start()
        self.p["power"] = {**(self.p.get("power") or {}), "inputs": {k: v.get() for k, v in self.v.items()}}
        self.poll()

    def poll(self):
        d, t = self.state["done"], self.state["total"]
        self.prog.configure(maximum=t, value=d)
        el = time.time() - self.t0
        eta = (el / d * (t - d)) if d else 0
        srch = getattr(self, "searching", False)
        self.plabel.configure(text=f"{d}/{t} combinations" + (" at most" if srch else "")
                              + (f", about {eta / 60:.1f} min left" + (" (often less)" if srch else "") if d else ""))
        if self.worker.is_alive():
            self.after(400, self.poll)
            return
        if self.state["error"]:
            messagebox.showerror(APP, self.state["error"])
        elif self.state["result"] is not None:
            self.p["power"]["results"] = self.state["result"]
            self.p["power"]["target"] = self.p["study"]["target_power"]
            self.p["power"]["results_basis"] = self.run_basis
            self.app.changed()
            self.show(self.state["result"])
            self.update_stale()
            self.show_simple()
            self.prog.configure(value=self.prog.cget("maximum"))
            self.plabel.configure(text=f"done in {el / 60:.1f} min")
        else:
            self.plabel.configure(text="canceled")

    def cancel(self):
        self.cancel_flag = True

    def show(self, results):
        self.rows = []
        if not results:
            fill(self.res, [])
            return
        pw = self.p.get("power") or {}
        tgt = pw.get("target_pp")
        self.target.set("" if tgt in (None, "") else f"{tgt:g}")
        all_rows = core.design_options(self.p, results, tgt / 100 if tgt else None)
        top = all_rows[0]["sd"] if all_rows else None
        self.rows = all_rows if self.all_sd.get() else [r for r in all_rows if r["sd"] == top]
        phs = self.p["study"]["phases"]
        self.res.delete(*self.res.get_children())
        for i, r in enumerate(self.rows):
            k_real = r["k_real"]
            k_txt = f"{r['k']} (no whole phase length)" if k_real is None else (str(k_real) if k_real == r["k"] else f"{k_real} (simulated with {r['k']})")
            mark = ("best for your target" if r["best"] else "efficient, misses your target" if r["efficient"] and r["meets"] is False
                    else "efficient" if r["efficient"] else ("detects no listed difference" if r["smallest_diff"] is None else "dominated")
                    if r["efficient"] is False else "")
            tags = ("best",) if r["best"] else ("dom",) if r["efficient"] is False or r["meets"] is False else ()
            vals = (r["sd"], k_txt, core.wrong_per_phase(phs, r["L"]) if r["L"] else "", r["n"],
                    "none" if r["smallest_diff"] is None else f"{100 * r['smallest_diff']:.0f} points", r["L"], r["minutes"], None if r["lab_hours"] is None else f"{r['lab_hours']:g}", mark)
            self.res.insert("", "end", iid=str(i), values=[("" if v is None else v) for v in vals], tags=tags)
        best = next((r for r in all_rows if r["best"]), None)
        note = (f"Showing the rows for the larger SD ({top}), the cautious assumption; sorted by lab hours (participants in all "
                f"{len(self.p['study']['conditions'])} conditions times the session length). Gray rows are dominated: another design is as good for less.")
        if tgt:
            note += (f"\nCheapest efficient design that detects {tgt:g} points: k = {best['k_real']}, N = {best['n']} per condition, phases of "
                     f"{best['L']} trials, about {best['lab_hours']:g} lab hours. Select it and press Use the selected design." if best else
                     f"\nNo design in the table detects {tgt:g} points with the larger SD. Add larger N or k values in step 2 and run again, "
                     "or accept a larger difference and report it.")
        self.tnote.configure(text=note)

    def set_target(self):
        x = self.target.get().strip().replace(",", ".")
        pw = self.p.setdefault("power", {})
        if not x:
            val = None
        else:
            try:
                val = float(x)
                assert 0 < val < 100
            except (ValueError, AssertionError):
                messagebox.showinfo(APP, "Give the difference in percentage points, for example 25, or leave it empty."); return
        if pw.get("target_pp") != val:
            pw["target_pp"] = val
            self.app.changed()
        self.show(pw.get("results"))

    def choose(self):
        s = self.res.selection()
        if not s:
            messagebox.showinfo(APP, "Select a row first."); return
        r = self.rows[int(s[0])]
        if not r["L"]:
            messagebox.showinfo(APP, f"No equal phase length gives a whole number of wrong trials in every phase for k = {r['k']} with "
                                     "these reliabilities. Choose another row, or adjust the phase reliabilities in tab 1.")
            return
        same = int(self.p["study"].get("participants_per_condition") or 0) == int(r["n"]) and all(
            int(ph["trials"]) == int(r["L"]) for ph in self.p["study"]["phases"])
        if not same and self.p["trials"] and not messagebox.askyesno(APP, "Trials are already recorded. Change the design anyway?"):
            return
        st = self.p["study"]
        msg = core.design_change(self.p, r["n"], r["L"])
        st["participants_per_condition"] = r["n"]
        for ph in st["phases"]:
            ph["trials"] = r["L"]
        sm = r["smallest_diff"]
        self.p["power"]["chosen"] = {"sd": r["sd"], "k": r["k_real"], "k_simulated": r["k"], "n": r["n"], "trials_per_phase": r["L"],
                                     "smallest_diff_pp": None if sm is None else round(100 * sm)}
        self.p["power"]["chosen_smallest_diff"] = sm
        self.p["power"]["chosen"]["why"] = core.why_text(self.p)
        if msg:
            self.p["power"]["chosen"]["tab1_note"] = msg
        self.app.changed()
        self.refresh()


# ---------------------------------------------------------------- Materials
class MaterialsTab(Tab):
    TITLE = "3 Materials and schedule"

    def __init__(self, app):
        super().__init__(app)
        ttk.Label(self, text="Order: items first (here); then the pilot and the sample size (tab 2); then the schedule (part Schedule).",
                  foreground="#444").pack(anchor="w", padx=8, pady=(4, 0))
        self.checks = ttk.Label(self, text="", justify="left", wraplength=1200, foreground="#b42318")
        self.checks.pack(anchor="w", padx=8, pady=(4, 0))
        nb = ttk.Notebook(self)
        self.nb = nb
        nb.pack(fill="both", expand=True, padx=4, pady=4)
        # items
        f = ttk.Frame(nb); nb.add(f, text="Items and explanations")
        self.guide = ttk.Label(f, text="How to make your items\n" + "\n".join(f"{i}. {x}" for i, x in enumerate(core.ITEMS_GUIDE, 1))
                               + "\n" + core.ITEMS_GUIDE_FOOT, wraplength=1100, justify="left", relief="groove", padding=8)
        self.items_intro = ttk.Label(f, text="One row per item: the robot's decision, the correct decision (fixed before the study), the trace, and "
                                             "one explanation per explaining condition. Leave 'condition' empty when all conditions use the item.\n"
                                             + core.TRACE_HELP, wraplength=1100, foreground="#444", justify="left")
        self.items_intro.pack(anchor="w", padx=6, pady=4)
        help_row(f, (("item", "item_id"), ("phase", "item_phase"), ("condition", "item_condition"), ("robot decision", "item_robot_decision"),
                     ("correct decision", "item_correct_decision"), ("trace", "item_trace"), ("explanations", "item_explanations"))).pack(anchor="w", padx=6)
        fr, self.items = table(f, ("item", "phase", "condition", "robot decision", "correct decision", "robot", "trace", "explanations"),
                               (140, 70, 90, 110, 110, 60, 380, 90), height=18)
        self.items.tag_configure("wrong", background="#fdf0ee")
        fr.pack(fill="both", expand=True, padx=6)
        b = ttk.Frame(f); b.pack(anchor="w", padx=6, pady=4)
        for t, c in (("Add item", lambda: self.edit_item(None)), ("Edit", lambda: self.edit_item(self.sel(self.items))),
                     ("Remove", self.del_item), ("Import CSV...", self.import_items), ("Export CSV / template...", self.export_items)):
            ttk.Button(b, text=t, command=c).pack(side="left", padx=2)
        self.trim_btn = ttk.Button(b, text="Trim to the design", command=self.trim_items)
        self.trim_btn.pack(side="left", padx=2)
        self.cmp_btn = ttk.Button(b, text="Compare explanations...", command=self.compare_expl)
        self.cmp_btn.pack(side="left", padx=2)
        ttk.Label(b, text="Show").pack(side="left", padx=(12, 2))
        self.iphase = tk.StringVar(value="all phases")
        self.iphase_cb = ttk.Combobox(b, textvariable=self.iphase, width=14, state="readonly")
        self.iphase_cb.pack(side="left")
        self.iphase_cb.bind("<<ComboboxSelected>>", lambda e: self.refresh())
        cf = ttk.Frame(f); cf.pack(anchor="w", padx=8, pady=(0, 4), before=fr)
        ttk.Label(cf, text="Checklist").pack(side="left")
        help_icon(cf, "item_checklist").pack(side="left", padx=4)
        self.icount = ttk.Label(cf, text="")
        self.icount.pack(side="left")
        self.items.bind("<Double-1>", lambda e: self.edit_item(self.sel(self.items)))
        # probes
        f = ttk.Frame(nb); nb.add(f, text="Understanding questions (R4)")
        self.probe_intro = ttk.Label(f, text="Prediction items: a new case; the correct answer is what the robot actually decides (run the decision source on it). "
                          "Reason items: a decision from the phase; the correct answer is the fact in the trace that decided it. "
                          "The table above shows how many of each kind every phase needs.", wraplength=1100, foreground="#444")
        self.probe_intro.pack(anchor="w", padx=6, pady=4)
        help_row(f, (("type", "probe_type"), ("question", "probe_question"), ("options", "probe_options"), ("key", "probe_key"),
                     ("key source", "probe_key_source"), ("robot right?", "probe_robot_correct"))).pack(anchor="w", padx=6)
        fr, self.probes = table(f, ("id", "phase", "type", "question", "options", "correct answer", "robot right?"),
                                (100, 60, 80, 330, 300, 180, 90), height=18)
        fr.pack(fill="both", expand=True, padx=6)
        b = ttk.Frame(f); b.pack(anchor="w", padx=6, pady=4)
        for t, c in (("Add question", lambda: self.edit_probe(None)), ("Edit", lambda: self.edit_probe(self.sel(self.probes))),
                     ("Remove", self.del_probe), ("Import CSV...", self.import_probes), ("Export CSV / template...", self.export_probes)):
            ttk.Button(b, text=t, command=c).pack(side="left", padx=2)
        self.pgrid = ttk.LabelFrame(f, text="What you need (minimum per phase)", padding=6)
        self.pgrid.pack(anchor="w", padx=6, pady=(0, 4), before=self.probe_intro)
        self.probes.bind("<Double-1>", lambda e: self.edit_probe(self.sel(self.probes)))
        # MDMT
        f = ttk.Frame(nb); nb.add(f, text="Trust questionnaire (MDMTv2)")
        ttk.Label(f, text="Two forms of ten items, two per subscale, alternated: form A at baseline, then B, A, ... after each phase. "
                          "This split is an example; any split with two items per subscale works, and so does using all 20 items. "
                          "One item per line.", wraplength=1100, foreground="#444").pack(anchor="w", padx=6, pady=4)
        help_row(f, (("trust rating forms", "mdmt_forms"),)).pack(anchor="w", padx=6)
        g = ttk.Frame(f); g.pack(anchor="w", padx=6)
        self.forms = {}
        for i, k in enumerate(("A", "B")):
            ttk.Label(g, text=f"Form {k}").grid(row=0, column=i, sticky="w")
            t = tk.Text(g, width=30, height=12)
            t.grid(row=1, column=i, padx=4)
            t.bind("<KeyRelease>", lambda e, k=k: self.set_form(k))
            self.forms[k] = t
        ttk.Button(g, text="Reset to the example split", command=self.reset_forms).grid(row=2, column=0, sticky="w", pady=4)
        allitems = "\n".join(f"{s}: {', '.join(ws)}" for s, ws in core.MDMT_SUBSCALES.items())
        ttk.Label(g, text="All MDMTv2 items (Ullman and Malle, 2025):\n" + allitems, justify="left").grid(row=1, column=2, sticky="nw", padx=16)
        # schedule
        f = ttk.Frame(nb); nb.add(f, text="Schedule")
        self.sch_title = ttk.Label(f, text="", font=("TkDefaultFont", 11, "bold"))
        self.sch_title.pack(anchor="w", padx=8, pady=(8, 0))
        self.sch_intro = ttk.Label(f, text="The schedule fixes where the wrong trials fall, the order of the items, and which condition and "
                                          "phase order each participant code gets. Without items it uses placeholders, for example in a "
                                          "Wizard-of-Oz study whose errors are scripted.", wraplength=1100, foreground="#555", justify="left")
        self.sch_intro.pack(anchor="w", padx=8, pady=(2, 0))
        self.sch_stale = ttk.Label(f, text="", wraplength=1100, foreground="#9a6700", justify="left")
        self.sch_stale.pack(anchor="w", padx=8)
        self.sch_btn = ttk.Button(f, text="Build schedule", style="Cta.TButton", command=self.build)
        self.sch_btn.pack(anchor="w", padx=8, pady=8)
        self.sch_body = ttk.Frame(f); self.sch_body.pack(fill="x", padx=8)
        sh = ttk.Frame(self.sch_body); sh.pack(anchor="w")
        ttk.Label(sh, text="Wrong trials per phase", font=("TkDefaultFont", 10, "bold")).pack(side="left")
        help_icon(sh, "schedule").pack(side="left", padx=4)
        self.strips = tk.Canvas(self.sch_body, height=10, highlightthickness=0, background="#dcdad5")
        self.strips.pack(anchor="w", pady=4)
        ttk.Label(self.sch_body, text="The first and last trial of each phase are right; all participants meet the same items in the same order "
                                      "within a phase. Give participant codes in order of arrival (tab 4): the code fixes condition and phase order.",
                  wraplength=1100, foreground="#555", justify="left").pack(anchor="w", pady=(2, 6))
        self.list_open = False
        self.list_btn = ttk.Button(self.sch_body, text="", style="Link.TButton", command=self.toggle_list)
        self.list_btn.pack(anchor="w")
        self.list_fr, self.assign = table(self.sch_body, ("participant", "condition", "phase order", "status"), (110, 140, 220, 300), height=12)
        self.n_note = ttk.Label(f, text="", wraplength=1100, foreground="#6b7280", justify="left")
        self.n_note.pack(anchor="w", padx=8, pady=(6, 0))
        self.files = ttk.Frame(f); self.files.pack(anchor="w", padx=8, pady=(2, 8))
        ttk.Label(self.files, text="Files:", foreground="#6b7280").pack(side="left")
        self.f_csv = ttk.Button(self.files, text="export schedule CSV...", style="Link.TButton", command=self.export_schedule)
        self.f_blank = ttk.Button(self.files, text="print blank trial sheet", style="Link.TButton", command=lambda: self.sheet(blank=True))
        self.f_sel = ttk.Button(self.files, text="print trial sheet for the selected participant", style="Link.TButton", command=self.sheet)
        self.f_rebuild = ttk.Button(self.files, text="rebuild schedule", style="Link.TButton", command=self.build)

    def toggle_list(self):
        self.list_open = not self.list_open
        self.refresh()

    def sel(self, tv):
        s = tv.selection()
        return int(s[0]) if s else None

    def refresh(self):
        p = self.p
        conds = core.explaining_conditions(p)

        def ex_count(it):
            cs = [c for c in conds if it.get("condition", "") in ("", c)]
            n = sum(1 for c in cs if str(it.get("explanations", {}).get(c, "")).strip())
            return "" if not cs else (f"{n} of {len(cs)}" if n == len(cs) else f"{n} of {len(cs)} !")
        phs = [ph["label"] for ph in p["study"]["phases"]]
        self.iphase_cb.configure(values=["all phases"] + phs)
        if self.iphase.get() not in phs:
            self.iphase.set("all phases")
        shown = [(i, it) for i, it in enumerate(p["items"]) if self.iphase.get() == "all phases" or it["phase"] == self.iphase.get()]
        fill(self.items, [(it["item_id"], it["phase"], it.get("condition", ""), it["robot_decision"], it["correct_decision"],
                           "right" if it["robot_decision"] == it["correct_decision"] else "WRONG", it.get("trace", ""), ex_count(it))
                          for _, it in shown], iids=[i for i, _ in shown],
             tags=["" if it["robot_decision"] == it["correct_decision"] else "wrong" for _, it in shown])
        if p["items"]:
            self.guide.pack_forget()
        else:
            self.guide.pack(anchor="w", padx=6, pady=4, before=self.items_intro)
        self.cmp_btn.configure(state="normal" if conds and p["items"] else "disabled")
        lab = core.subtab_labels(p)
        for i, k in enumerate(("items", "probes", "mdmt", "schedule")):
            self.nb.tab(i, text=lab[k])
        msgs = [(lvl, m) for lvl, m in core.design_checks(p)
                if m.startswith(("Items for phase", "Probe", "MDMTv2", "Explanations differ")) or "no explanation text" in m]
        self.checks.configure(text="\n".join(("ERROR: " if lvl == "error" else "Warning: ") + m for lvl, m in msgs))
        self.checks.configure(foreground="#b42318" if any(lvl == "error" for lvl, _ in msgs) else "#9a6700")
        chk = core.item_checklist(p)
        self.trim_btn.configure(state="normal" if core.trim_items_to_design(p)[1] else "disabled")
        self.icount.configure(text="    ".join(("\u2713 " if c["ok"] else "\u2717 ") + c["text"] for c in chk),
                              foreground="#b42318" if any(not c["ok"] for c in chk) else "#1a7f37")
        pc = core.probe_counts(p)
        self.show_targets()
        fill(self.probes, [(q["probe_id"], q["phase"], q["type"], q["question"], " / ".join(q.get("options") or []), q["key"],
                            "n/a" if q.get("type") == "reason" else ("yes" if q.get("robot_would_be_correct", True) else "no")) for q in p["probes"]])
        started = bool(p["participants"])
        sm = core.schedule_summary(p)
        self.n_note.configure(text=sm["provisional"] or "")
        for k, t in self.forms.items():
            t.delete("1.0", "end")
            t.insert("1.0", "\n".join(p["study"]["mdmt_forms"].get(k, [])))
        sch = p.get("schedule")
        for w in (self.f_csv, self.f_blank, self.f_sel, self.f_rebuild):
            w.pack_forget()
        if not sm["built"]:
            self.sch_title.configure(text="Build the schedule", foreground="")
            self.sch_intro.pack(anchor="w", padx=8, pady=(2, 0), after=self.sch_title)
            self.sch_stale.configure(text="")
            self.sch_btn.configure(text="Build schedule", command=self.build)
            self.sch_body.pack_forget()
            self.f_blank.pack(side="left", padx=4)
            fill(self.assign, [])
            return
        self.sch_intro.pack_forget()
        self.sch_title.configure(text=sm["title"], foreground="#14532d" if sm["fits"] else "")
        self.sch_stale.configure(text=sm["stale"] or "")
        if sm["stale"]:
            self.sch_btn.configure(text="Rebuild schedule", command=self.build)
        else:
            self.sch_btn.configure(text=core.STEP_TEXT["cta_sessions"], command=lambda: self.app.nb.select(4))
        self.sch_body.pack(fill="x", padx=8, after=self.sch_btn)
        cv = self.strips; cv.delete("all")
        cw, gap, rowh = 9, 2, 22
        for r, x in enumerate(sm["strips"]):
            y = r * rowh + 3
            cv.create_text(0, y + 8, text=x["phase"], anchor="w")
            for i in range(x["trials"]):
                x0 = 60 + i * (cw + gap)
                cv.create_rectangle(x0, y, x0 + cw, y + 16, fill="#dc2626" if (i + 1) in x["wrong"] else "#e5e7eb", outline="")
            cv.create_text(60 + x["trials"] * (cw + gap) + 12, y + 8, text=x["text"], anchor="w", fill="#6b7280")
        cv.configure(height=max(10, len(sm["strips"]) * rowh + 4), width=1100)
        self.list_btn.configure(text=("\u25be " if self.list_open else "\u25b8 ") + "Participants: " + sm["progress"])
        if self.list_open:
            self.list_fr.pack(fill="x", pady=4, after=self.list_btn)
        else:
            self.list_fr.pack_forget()
        rows = []
        for a in sch["assignment"]:
            pid = a["participant_id"]
            n = sum(1 for t in p["trials"] if t["participant_id"] == pid)
            part = p["participants"].get(pid, {})
            stt = "not started" if pid not in p["participants"] else (
                ("withdrawn" if is_withdrawn(part) else "excluded") if part.get("excluded") else ("completed" if part.get("stake_check") != "" else f"{n} trials recorded"))
            rows.append((pid, a["condition"], " then ".join(a["phase_order"]), stt))
        fill(self.assign, rows)
        self.f_csv.pack(side="left", padx=4); self.f_blank.pack(side="left", padx=4)
        if self.list_open:
            self.f_sel.pack(side="left", padx=4)
        if not sm["stale"]:
            self.f_rebuild.pack(side="left", padx=4)

    def compare_expl(self):
        t = core.explanation_table(self.p)
        conds = t["conditions"]
        w = tk.Toplevel(self); w.title("Compare explanations"); w.geometry("1200x640")
        ttk.Label(w, text="Each explaining condition's explanation of the same decision, side by side, with its length in words. Check that the "
                          "conditions differ only in what they are meant to, not in length, tone, or form. Average length: "
                          + ", ".join(f"{c} " + ("none yet" if t["mean_words"][c] is None else f"{core._g(t['mean_words'][c])} words") for c in conds) + ".",
                  wraplength=1150, justify="left").pack(anchor="w", padx=8, pady=6)
        fr, tv = table(w, ("item", "phase", "robot") + tuple(conds), (110, 60, 60) + tuple(470 for _ in conds), height=26)
        fr.pack(fill="both", expand=True, padx=8, pady=4)
        tv.tag_configure("wrong", background="#fdf0ee")
        cell = lambda r, c: (f"{r['texts'][c]} ({r['words'][c]})" if r["texts"][c].strip() else "MISSING") if c in r["texts"] else "not used"
        fill(tv, [(r["item"], r["phase"], "WRONG" if r["wrong"] else "right") + tuple(cell(r, c) for c in conds) for r in t["rows"]],
             tags=["wrong" if r["wrong"] else "" for r in t["rows"]])

    def edit_item(self, idx):
        p = self.p
        conds = core.explaining_conditions(p)
        cur = p["items"][idx] if idx is not None else {"phase": p["study"]["phases"][0]["label"] if p["study"]["phases"] else ""}
        vals = {**cur, **{f"ex:{c}": cur.get("explanations", {}).get(c, "") for c in conds}}
        fields = [("item_id", "Item", "entry", None), ("phase", "Phase", "combo", [ph["label"] for ph in p["study"]["phases"]]),
                  ("condition", "Only in condition (empty = all)", "combo", [""] + [c["label"] for c in p["study"]["conditions"]]),
                  ("robot_decision", "Robot decision", "entry", None), ("correct_decision", "Correct decision", "entry", None),
                  ("trace", "Trace (deciding premise marked *)", "text", 2)] + [(f"ex:{c}", f"Explanation, {c}", "text", 2) for c in conds]
        d = Dialog(self, "Item", fields, vals, helps={"item_id": "item_id", "phase": "item_phase", "condition": "item_condition",
                                                      "robot_decision": "item_robot_decision", "correct_decision": "item_correct_decision",
                                                      "trace": "item_trace"})
        if not d.result or not d.result["item_id"].strip():
            return
        r = d.result
        new = {"item_id": r["item_id"].strip(), "phase": r["phase"], "condition": r["condition"],
               "robot_decision": r["robot_decision"].strip(), "correct_decision": r["correct_decision"].strip(),
               "trace": r["trace"], "explanations": {c: r[f"ex:{c}"] for c in conds}}
        if idx is None:
            p["items"].append(new)
        else:
            p["items"][idx] = new
        self.app.changed(); self.refresh()

    def del_item(self):
        i = self.sel(self.items)
        if i is not None and messagebox.askyesno(APP, f"Remove item {self.p['items'][i]['item_id']}?"):
            del self.p["items"][i]
            self.app.changed(); self.refresh()

    def trim_items(self):
        items, removed, short = core.trim_items_to_design(self.p)
        if not removed:
            messagebox.showinfo(APP, ("There are no surplus items to remove. Still needed:\n" + "\n".join(short)) if short
                                else "The items already match the design.")
            return
        msg = (f"Remove {len(removed)} surplus item{'' if len(removed) == 1 else 's'} so that each phase has its planned numbers of right and "
               f"wrong items? The first items of each kind in the table are kept.\n\nRemoved: {', '.join(removed)}")
        if short:
            msg += "\n\nStill needed afterwards:\n" + "\n".join(short)
        if messagebox.askyesno(APP, msg):
            self.p["items"] = items
            self.app.changed(); self.refresh()

    def import_items(self):
        f = filedialog.askopenfilename(filetypes=[("CSV", "*.csv")])
        if f:
            try:
                items = core.items_from_csv(Path(f).read_text(encoding="utf-8-sig"))
            except Exception as ex:  # noqa: BLE001
                messagebox.showerror(APP, f"Could not read the file:\n{ex}"); return
            if messagebox.askyesno(APP, f"Replace the {len(self.p['items'])} current items with {len(items)} items from the file?"):
                self.p["items"] = items
                self.app.changed(); self.refresh()

    def export_items(self):
        f = filedialog.asksaveasfilename(defaultextension=".csv", initialfile="items.csv")
        if f:
            Path(f).write_text(core.items_to_csv(self.p), encoding="utf-8")

    def show_targets(self):
        for w in self.pgrid.winfo_children():
            w.destroy()
        tg = core.probe_targets(self.p)
        if not tg:
            self.pgrid.pack_forget()
            return
        self.pgrid.pack(anchor="w", padx=6, pady=(0, 4), before=self.probe_intro)
        kinds = (("pred_right", "Prediction, robot right", {"type": "prediction", "robot_would_be_correct": True}),
                 ("pred_wrong", "Prediction, robot wrong", {"type": "prediction", "robot_would_be_correct": False}),
                 ("reason", "Reason", {"type": "reason", "robot_would_be_correct": True}))
        ttk.Label(self.pgrid, text="Phase", font=("TkDefaultFont", 9, "bold")).grid(row=0, column=0, sticky="w", padx=6)
        for j, (_, lab, _) in enumerate(kinds):
            ttk.Label(self.pgrid, text=lab, font=("TkDefaultFont", 9, "bold")).grid(row=0, column=2 * j + 1, columnspan=2, sticky="w", padx=6)
        help_icon(self.pgrid, "probe_targets").grid(row=0, column=7, padx=6)
        for i, r in enumerate(tg["rows"], 1):
            ttk.Label(self.pgrid, text=r["phase"]).grid(row=i, column=0, sticky="w", padx=6)
            for j, (k, _, pre) in enumerate(kinds):
                c = r["cells"][k]
                ttk.Label(self.pgrid, text=("\u2713 " if c["ok"] else "\u2717 ") + f"{c['have']} of {c['need']}",
                          foreground="#1a7f37" if c["ok"] else "#b42318").grid(row=i, column=2 * j + 1, sticky="w", padx=(6, 2))
                ttk.Button(self.pgrid, text="+", width=2,
                           command=lambda ph=r["phase"], pre=pre: self.edit_probe(None, {"phase": ph, **pre})).grid(row=i, column=2 * j + 2, sticky="w")
        ttk.Label(self.pgrid, text=tg["text"], foreground="#555" if tg["missing"] else "#1a7f37").grid(
            row=len(tg["rows"]) + 1, column=0, columnspan=8, sticky="w", padx=6, pady=(4, 0))

    def edit_probe(self, idx, preset=None):
        p = self.p
        cur = dict(p["probes"][idx]) if idx is not None else {"type": "prediction", "robot_would_be_correct": True, **(preset or {})}
        cur["options"] = "\n".join(cur.get("options", []))
        d = Dialog(self, "Question", [("probe_id", "ID", "entry", None), ("phase", "End of phase", "combo", [ph["label"] for ph in p["study"]["phases"]]),
                                        ("type", "Type", "combo", ["prediction", "reason"]), ("question", "Question", "text", 2),
                                        ("options", "Options (one per line)", "text", 5), ("key", "Correct answer, the key (exactly one of the options)", "entry", None),
                                        ("key_source", "How the correct answer was obtained", "entry", None),
                                        ("robot_would_be_correct", "The robot's decision on this case is correct (prediction items)", "check", None)], cur,
                   helps={"type": "probe_type", "question": "probe_question", "options": "probe_options", "key": "probe_key",
                          "key_source": "probe_key_source", "robot_would_be_correct": "probe_robot_correct"})
        if not d.result or not d.result["probe_id"].strip():
            return
        r = d.result
        r["options"] = [o.strip() for o in r["options"].splitlines() if o.strip()]
        r["probe_id"] = r["probe_id"].strip()
        if r["key"].strip() not in r["options"]:
            messagebox.showwarning(APP, "The correct answer is not one of the options.")
        r["key"] = r["key"].strip()
        if idx is None:
            p["probes"].append(r)
        else:
            p["probes"][idx] = r
        self.app.changed(); self.refresh()

    def del_probe(self):
        i = self.sel(self.probes)
        if i is not None and messagebox.askyesno(APP, f"Remove question {self.p['probes'][i]['probe_id']}?"):
            del self.p["probes"][i]
            self.app.changed(); self.refresh()

    def import_probes(self):
        f = filedialog.askopenfilename(filetypes=[("CSV", "*.csv")])
        if f:
            try:
                qs = core.probes_from_csv(Path(f).read_text(encoding="utf-8-sig"))
            except Exception as ex:  # noqa: BLE001
                messagebox.showerror(APP, f"Could not read the file:\n{ex}"); return
            if not qs:
                messagebox.showerror(APP, "No probe items found in the file. Export the template to see the columns."); return
            if messagebox.askyesno(APP, f"Replace the {len(self.p['probes'])} current probe items with {len(qs)} probe items from the file?"):
                self.p["probes"] = qs
                self.app.changed(); self.refresh()

    def export_probes(self):
        f = filedialog.asksaveasfilename(defaultextension=".csv", initialfile="probe_items.csv")
        if f:
            Path(f).write_text(core.probes_to_csv(self.p), encoding="utf-8")

    def set_form(self, k):
        self.p["study"]["mdmt_forms"][k] = [x.strip() for x in self.forms[k].get("1.0", "end").splitlines() if x.strip()]
        self.app.changed()

    def reset_forms(self):
        self.p["study"]["mdmt_forms"] = {"A": list(core.FORM_A), "B": list(core.FORM_B)}
        self.app.changed(); self.refresh()

    def build(self):
        p = self.p
        try:
            sch = core.build_schedule(p)
        except ValueError as ex:
            messagebox.showerror(APP, str(ex)); return
        ch = core.schedule_changes(p, sch)
        if ch and not messagebox.askyesno(APP, "The new schedule changes what these participants, already started, meet: "
                                               + ", ".join(ch[:10]) + (f" and {len(ch) - 10} more" if len(ch) > 10 else "") + ". Their recorded data would no longer match the schedule. Rebuild anyway?"):
            return
        p["schedule"] = sch
        self.app.changed(); self.refresh()

    def selected_pid(self):
        s = self.assign.selection()
        return self.assign.item(s[0], "values")[0] if s else None

    def sheet(self, blank=False):
        if not blank and not self.p.get("schedule"):
            messagebox.showinfo(APP, "Build the schedule first."); return
        pid = None if blank else self.selected_pid()
        if not blank and not pid:
            messagebox.showinfo(APP, "Select a participant first."); return
        html = core.trial_sheet_html(self.p, pid)
        f = Path(tempfile.gettempdir()) / f"trial_sheet_{pid or 'blank'}.html"
        f.write_text(html, encoding="utf-8")
        webbrowser.open(f.as_uri())

    def export_schedule(self):
        if not self.p.get("schedule"):
            return
        f = filedialog.asksaveasfilename(defaultextension=".csv", initialfile="schedule.csv")
        if f:
            rows = [x for a in self.p["schedule"]["assignment"] for x in core.trial_plan(self.p, a["participant_id"])]
            Path(f).write_text(core.to_csv(rows), encoding="utf-8")


# ---------------------------------------------------------------- Sessions
class SessionTab(Tab):
    TITLE = "4 Run sessions"

    def __init__(self, app):
        super().__init__(app)
        self._lock_until = 0.0
        self._win_job = None
        top = ttk.Frame(self)
        top.pack(fill="x", padx=8, pady=6)
        ttk.Label(top, text="Participant").pack(side="left")
        self.pid = tk.StringVar()
        self.cb = ttk.Combobox(top, textvariable=self.pid, state="readonly", width=10)
        self.cb.pack(side="left", padx=4)
        self.cb.bind("<<ComboboxSelected>>", lambda e: self.open_pid())
        ttk.Button(top, text="Next new participant", command=self.next_new).pack(side="left", padx=4)
        self.info = ttk.Label(top, text="", style="Head.TLabel")
        self.info.pack(side="left", padx=12)
        self.wd_btn = ttk.Button(top, text="Participant withdrew", command=self.withdraw)
        tb = ttk.Frame(self)
        tb.pack(fill="x", padx=8)
        help_icon(tb, "tablet").pack(side="left")
        self.tb_status = ttk.Label(tb, text="Participant tablet: not connected")
        self.tb_status.pack(side="left", padx=4)
        self.tb_btn = ttk.Button(tb, text="Connect", command=self.tablet_toggle)
        self.tb_btn.pack(side="left", padx=4)
        ttk.Label(tb, text="  Button labels:").pack(side="left")
        self.lab_a, self.lab_r, self.show_text = tk.StringVar(), tk.StringVar(), tk.BooleanVar()
        for v, i in ((self.lab_a, 0), (self.lab_r, 1)):
            ttk.Entry(tb, textvariable=v, width=9).pack(side="left", padx=2)
            v.trace_add("write", lambda *_a, v=v, i=i: self._set_label(i, v.get()))
        ttk.Checkbutton(tb, text="show decision and explanation on the tablet", variable=self.show_text,
                        command=lambda: self._set_tablet("show_text", self.show_text.get())).pack(side="left", padx=6)
        self.cd_v, self.delay_v = tk.StringVar(), tk.StringVar()
        tb = ttk.Frame(self); tb.pack(fill="x", padx=8, pady=(2, 0))
        ttk.Label(tb, text="Tablet timing:", foreground="#555").pack(side="left")
        for lab, v, k, h in (("  Countdown", self.cd_v, "countdown_s", "tablet_countdown"),
                             ("s   Buttons", self.delay_v, "buttons_after_s", "tablet_delay")):
            ttk.Label(tb, text=lab).pack(side="left")
            ttk.Entry(tb, textvariable=v, width=4).pack(side="left", padx=2)
            v.trace_add("write", lambda *_a, v=v, k=k: self._set_num(k, v.get()))
            if k == "countdown_s":
                help_icon(tb, h).pack(side="left", padx=2)
        ttk.Label(tb, text="s after the explanation").pack(side="left")
        help_icon(tb, "tablet_delay").pack(side="left", padx=2)
        self.signal_v, self.counter_v = tk.BooleanVar(), tk.StringVar()
        ttk.Checkbutton(tb, text="  signal right and wrong outcomes with a tone and a color", variable=self.signal_v,
                        command=lambda: self._set_tablet("signal", self.signal_v.get())).pack(side="left", padx=(10, 2))
        help_icon(tb, "tablet_signal").pack(side="left", padx=2)
        ttk.Label(tb, text="  Counter of wrong outcomes:").pack(side="left")
        ttk.Entry(tb, textvariable=self.counter_v, width=12).pack(side="left", padx=2)
        self.counter_v.trace_add("write", lambda *_a: None if getattr(self, "_loading_nums", False) else self._set_tablet("counter_label", self.counter_v.get()))
        help_icon(tb, "tablet_counter").pack(side="left", padx=2)
        self.read_v = tk.StringVar()
        ttk.Label(tb, text="  Read aloud:").pack(side="left")
        self.read_cb = ttk.Combobox(tb, textvariable=self.read_v, state="readonly", width=34, values=list(READ_ALOUD_LABELS.values()))
        self.read_cb.pack(side="left", padx=2)
        self.read_cb.bind("<<ComboboxSelected>>", lambda _e: self._set_tablet(
            "read_aloud", {v: k for k, v in READ_ALOUD_LABELS.items()}.get(self.read_v.get(), "off")))
        help_icon(tb, "tablet_read_aloud").pack(side="left", padx=2)
        self.run = 0
        self.cur_running = None
        self.cur_act = None
        self.cur_key = None
        self.tb_feedback = None
        self.form_vars = {}
        body = ttk.Frame(self)
        body.pack(fill="both", expand=True, padx=8)
        left = ttk.Frame(body)
        left.pack(side="left", fill="y")
        ttk.Label(left, text="Steps of the session").pack(anchor="w")
        self.steps = tk.Listbox(left, width=46, height=24, exportselection=False, font=("TkDefaultFont", 10))
        self.steps.pack(fill="y", expand=True)
        self.steps.bind("<<ListboxSelect>>", lambda e: self.show_step())
        self.panel = ttk.Frame(body)
        self.panel.pack(side="left", fill="both", expand=True, padx=10)
        self.step_keys = []
        self.timer = None

    # ---- participant tablet
    def _set_num(self, k, val):
        if getattr(self, "_loading_nums", False):
            return
        try:
            x = float(val.replace(",", "."))
        except ValueError:
            return
        if x >= 0:
            self._set_tablet(k, x)

    def _set_label(self, i, val):
        t = self.p["study"].setdefault("tablet", {"labels": ["Accept", "Reject"], "show_text": True})
        if t["labels"][i] != val and val.strip():
            t["labels"][i] = val
            self.app.changed()

    def _set_tablet(self, k, val):
        self.p["study"].setdefault("tablet", {"labels": ["Accept", "Reject"], "show_text": True})[k] = val
        self.app.changed()

    def tablet_toggle(self):
        tl = self.app.tablet
        if tl.on:
            tl.disconnect()
        elif tl.connect():
            self.tablet_sync()
        self.update_tablet_status()
        self.show_step()

    def update_tablet_status(self):
        tl = self.app.tablet
        self.tb_status.configure(text=tl.status_text())
        self.tb_btn.configure(text="Disconnect" if tl.on else "Connect")

    def on_tablet_event(self, e):
        if e["type"] == "response":
            if e.get("trial_id") == "practice":
                self.practice_answered(e)
            elif (self.cur_running and self.cur_running == e.get("trial_id") and self.cur_act
                  and (not e.get("run") or e.get("run") == self.run)):
                self.cur_act(e["choice"], auto=True)
        elif e["type"] == "answers" and e["form_id"] == f"{self.pid.get()}:{self.cur_key}":
            self.prefill()

    def resp_text(self, trial_id):
        r = self.app.tablet.resp.get(trial_id)
        labels = self.p["study"]["tablet"]["labels"]
        if not r:
            return "press Start trial"
        rt = f", {r['rt_s']:.2f} s" if r.get("rt_s") is not None else ""
        return (f"Tablet: pressed {labels[0] if r['choice'] == 'accept' else labels[1]} ({r['choice'].upper()}){rt}. "
                f"Record it with {'A' if r['choice'] == 'accept' else 'R'}.")

    def tablet_note(self, parent):
        if not self.app.tablet.on:
            return
        self.note_lbl = ttk.Label(parent, text="", foreground="#1d7a46")
        self.note_lbl.pack(anchor="w")
        self.set_note()

    def set_note(self):
        a = self.app.tablet.answers.get(f"{self.pid.get()}:{self.cur_key}")
        if getattr(self, "note_lbl", None) and self.note_lbl.winfo_exists():
            self.note_lbl.configure(text=(f"Answers received from the tablet at {a['at']} and filled in below. Check them, then save." if a else
                                          "The questionnaire is shown on the tablet; the answers appear here when the participant presses Done."))

    def prefill(self):
        a = self.app.tablet.answers.get(f"{self.pid.get()}:{self.cur_key}")
        if not a:
            return
        x, fv = a["answers"], self.form_vars
        for it, v in (x.get("mdmt") or {}).items():
            if it in fv.get("mdmt", {}):
                fv["mdmt"][it].set(str(v))
        if "estimate" in x and "estimate" in fv:
            fv["estimate"].set(str(x["estimate"]))
        for pid_, v in (x.get("probe") or {}).items():
            if pid_ in fv.get("probe", {}):
                fv["probe"][pid_].set(v)
        for i, v in enumerate(x.get("ess") or []):
            if i < len(fv.get("ess", [])) and v is not None:
                fv["ess"][i].set(str(v))
        for k in ("age", "gender", "robot_experience", "stake_check"):
            if k in x and k in fv.get("after", {}):
                fv["after"][k].set(str(x[k]))
        self.set_note()

    def tablet_sync(self):
        tl = self.app.tablet
        if not tl.on:
            return
        pid = self.pid.get()
        if not pid or pid not in self.p["participants"] or not self.cur_key:
            return tl.send({"screen": "wait", "text": "Welcome. Please wait for the experimenter."})
        kind = self.cur_key.split(":")[0]
        if kind == "before":
            return tl.send({"screen": "wait", "text": "Welcome. The experimenter will explain the task."})
        if kind == "trials":
            if self.tb_feedback:
                return tl.send(self.tb_feedback)
            on = bool(self.cur_window and self.cur_running)
            return tl.send({**core.tablet_trial(self.p, self.cur_spec, on), "run": self.run if on else 0})
        step = next((x for x in core.session_steps(self.p, pid) if x["key"] == self.cur_key), {})
        if step.get("done"):
            return tl.send({"screen": "done", "text": "Thank you for taking part."} if kind == "after"
                           else {"screen": "wait", "text": "Thank you. Please wait for the experimenter."})
        tl.send(core.tablet_form(self.p, pid, self.cur_key))

    # practice trials (not recorded): they alternate between a right and a wrong robot decision and can be sent any number of times
    def practice_label(self):
        n = getattr(self, "practice_n", 0)
        return f"Send practice {n % 2 + 1}: robot {core.PRACTICE_KINDS[n % 2]}"

    def _practice_show(self):
        if getattr(self, "practice_lbl", None) and self.practice_lbl.winfo_exists():
            self.practice_lbl.configure(text=self.practice_status)
            self.practice_btn.configure(text=self.practice_label())

    def tablet_practice(self):
        n = getattr(self, "practice_n", 0)
        kind, run = core.PRACTICE_KINDS[n % 2], int(time.time() * 1000)   # a new run for every send
        self.practice_cur = {"kind": kind, "run": run, "n": n % 2 + 1}
        self.app.tablet.send(core.practice_trial(self.p, kind, run))
        self.practice_status = f"practice {n % 2 + 1} (robot {kind}) sent; waiting for a button"
        self._practice_show()

    def practice_answered(self, e):
        cur = getattr(self, "practice_cur", None)
        if not cur or (e.get("run") and e.get("run") != cur["run"]):
            return   # an answer to an earlier practice trial
        fb = core.practice_feedback(self.p, cur["kind"], e["choice"], e.get("own_choice"))
        self.app.tablet.send(fb)
        self.practice_cur, self.practice_n = None, getattr(self, "practice_n", 0) + 1
        what = "no answer" if e["choice"] == "timeout" else f"pressed {e['choice'].upper()}" + (f", own choice {e['own_choice']}" if e.get("own_choice") else "")
        self.practice_status = f"\u2713 Practice {cur['n']} (robot {cur['kind']}): {what}; shown: {fb['text']}"
        self._practice_show()

    def refresh(self):
        t = self.p["study"].get("tablet") or {"labels": ["Accept", "Reject"], "show_text": True}
        self.lab_a.set(t["labels"][0]); self.lab_r.set(t["labels"][1]); self.show_text.set(t.get("show_text", True))
        self._loading_nums = True
        self.cd_v.set(core._g(t.get("countdown_s", 3))); self.delay_v.set(core._g(t.get("buttons_after_s", 0)))
        self.signal_v.set(bool(t.get("signal"))); self.counter_v.set(t.get("counter_label") or "")
        self.read_v.set(READ_ALOUD_LABELS[core.read_aloud_mode(self.p)])
        self._loading_nums = False
        self.update_tablet_status()
        sch = self.p.get("schedule")
        self.cb.configure(values=[a["participant_id"] for a in sch["assignment"]] if sch else [])
        if not sch:
            self.clear()
            ttk.Label(self.panel, text="No schedule yet. Build it in tab 3, Materials and schedule: open its part Schedule (the last of the four buttons at the top) and press Build schedule. Do this after choosing the sample size in tab 2, or press the button below.", wraplength=1000, justify="left").pack(anchor="w")
            ttk.Button(self.panel, text="Go to the schedule", command=self.goto_schedule).pack(anchor="w", pady=4)
            self.steps.delete(0, "end")
            return
        if self.pid.get() and self.pid.get() in self.p["participants"]:
            self.update_steps()
        else:
            self.pid.set("")
            self.show_withdraw()
            self.steps.delete(0, "end")
            self.clear()
            ttk.Label(self.panel, text="Choose a participant, or press 'Next new participant' for the next code in the schedule.\n"
                                       "Codes are given in order of arrival: the code fixes the condition and the phase order.\n\n"
                                       "Sessions run on paper? Print the trial sheets (tab 3) and enter them here afterwards: "
                                       "the same screens work for both.", justify="left").pack(anchor="w")

    def clear(self):
        for w in self.panel.winfo_children():
            w.destroy()
        self.unbind_all("<Key>")

    def show_withdraw(self):
        part = self.p["participants"].get(self.pid.get())
        self.wd_btn.pack_forget()
        if part is None:
            return
        txt = self.info.cget("text").replace("   WITHDRAWN", "")
        if is_withdrawn(part):
            self.info.configure(text=txt + "   WITHDRAWN")
        elif not str(part.get("stake_check") or "").strip():
            self.wd_btn.pack(side="left", padx=4)

    def withdraw(self):
        pid = self.pid.get()
        part = self.p["participants"].get(pid)
        if part is None:
            return
        cur = self.steps.curselection()
        title = re.sub(r"^\[.\]\s*", "", self.steps.get(cur[0])).strip() if cur else "the session"
        why = simpledialog.askstring(APP, f'{pid} withdrew or the session was stopped during "{title}". Reason (required):', parent=self)
        if why is None:
            return
        if not why.strip():
            messagebox.showinfo(APP, "Give a reason."); return
        part["excluded"] = True
        part["exclusion_reason"] = f"withdrew during {title}: {why.strip()}"
        self._win_job = None
        self.app.changed(autosave=True)
        self.update_steps(); self.show_withdraw()
        self.app.toast(f"{pid} is marked as withdrawn and excluded; the trials recorded so far are kept.")

    def next_new(self):
        sch = self.p.get("schedule")
        if not sch:
            return
        for a in sch["assignment"]:
            if a["participant_id"] not in self.p["participants"]:
                self.pid.set(a["participant_id"])
                self.open_pid()
                self.focus_set()  # Space or Enter must not press the button again and start another participant
                return
        messagebox.showinfo(APP, "All scheduled participants have started. Increase the number in tab 1 and rebuild the schedule to add more.")

    def open_pid(self):
        if not self.app.require_saved():
            return
        pid = self.pid.get()
        part = core.ensure_participant(self.p, pid)
        self.app.changed(autosave=True)
        self.info.configure(text=f"{pid}: condition {part['condition']}, phases {' then '.join(part['phase_order'])}")
        self.show_withdraw()
        self.update_steps()
        steps = core.session_steps(self.p, pid)
        first = next((i for i, s in enumerate(steps) if not s["done"]), 0)
        self.steps.selection_clear(0, "end")
        self.steps.selection_set(first)
        self.show_step()

    def update_steps(self):
        pid = self.pid.get()
        if pid not in self.p["participants"]:
            return
        steps = core.session_steps(self.p, pid)
        cur = self.steps.curselection()
        self.steps.delete(0, "end")
        self.step_keys = [s["key"] for s in steps]
        for s in steps:
            self.steps.insert("end", ("[x] " if s["done"] else "[ ] ") + s["title"])
        if cur:
            self.steps.selection_set(cur[0])

    def goto_schedule(self):
        mt = self.app.tabs[3]
        self.app.nb.select(3)
        try:
            mt.nb.select(len(mt.nb.tabs()) - 1)
        except tk.TclError:
            pass

    def goto_next_step(self):
        steps = core.session_steps(self.p, self.pid.get())
        nxt = next((i for i, s in enumerate(steps) if not s["done"]), len(steps) - 1)
        self.update_steps()
        self.steps.selection_clear(0, "end")
        self.steps.selection_set(nxt)
        self.show_step()

    def saved(self, msg="Saved."):
        self.app.changed(autosave=True)
        self.app.set_status(msg)

    def show_step(self):
        sel = self.steps.curselection()
        if not sel:
            return
        key = self.step_keys[sel[0]]
        if key != self.cur_key:
            self.tb_feedback = None
        self.cur_key = key
        self.form_vars = {}
        self.clear()
        kind, _, arg = key.partition(":")
        {"before": self.step_before, "rating": lambda: self.step_rating(int(arg)),
         "trials": lambda: self.step_trials(int(arg)), "eop": lambda: self.step_eop(int(arg)),
         "after": self.step_after}[kind]()
        if kind != "trials":
            self.tablet_sync()
        if kind in ("rating", "eop", "after"):
            self.prefill()

    def part(self):
        return self.p["participants"][self.pid.get()]

    # before
    def step_before(self):
        part, st = self.part(), self.p["study"]
        f = self.panel
        ttk.Label(f, text="Before the session", style="Head.TLabel").pack(anchor="w")
        sk = st["stake"]
        stake_txt = (f"  accept a right decision {sk['accept_right']:+g}, accept a wrong decision {sk['accept_wrong']:+g}, "
                     + (f"reject {sk['reject_right']:+g}" if float(sk["reject_right"]) == float(sk.get("reject_wrong", sk["reject_right"]))
                        else f"reject a right decision {sk['reject_right']:+g}, reject a wrong decision {sk['reject_wrong']:+g}")
                     + f", no response {sk.get('timeout', 0):+g}.\n" if sk.get("scored", True) else
                     "  " + "; ".join(f"{k.replace('_', ' ')}: {sk.get('text', {}).get(k, '')}" for k in core.STAKE_CASES) + ".\n")
        txt = ("Consent and safety briefing. Then the scripted briefing (Form 1): the task, the response options, that the robot "
               "is not always right, the decision window, and the consequence of each decision:\n" + stake_txt +
               "Do not mention how often the robot is right. Then 2 or 3 practice trials (not recorded) and the comprehension check:\n"
               "  (a) What happens " + ("to your score " if sk.get("scored", True) else "") + "if you accept a decision that turns out to be wrong?\n"
               "  (b) What happens if you reject?   (c) Is the robot always right?\n"
               "Repeat the explanation once if an answer is wrong.")
        ttk.Label(f, text=txt, justify="left", wraplength=640).pack(anchor="w", pady=6)
        v = tk.StringVar(value=part.get("comprehension_passed", ""))
        r = ttk.Frame(f); r.pack(anchor="w")
        ttk.Label(r, text="Comprehension check passed:").pack(side="left")
        for x in ("yes", "no"):
            ttk.Radiobutton(r, text=x, value=x, variable=v).pack(side="left")
        ttk.Label(f, text="Notes").pack(anchor="w", pady=(8, 0))
        notes = tk.Text(f, height=4, width=70)
        notes.insert("1.0", part.get("notes", ""))
        notes.pack(anchor="w")
        if self.app.tablet.on:
            pr = ttk.Frame(f); pr.pack(anchor="w", pady=6)
            ttk.Label(pr, text="Practice on the tablet (not recorded):").pack(side="left")
            help_icon(pr, "tablet_practice").pack(side="left")
            self.practice_btn = ttk.Button(pr, text=self.practice_label(), command=self.tablet_practice)
            self.practice_btn.pack(side="left", padx=4)
            self.practice_lbl = ttk.Label(pr, text=getattr(self, "practice_status", ""), foreground="#6a3d7a", wraplength=700, justify="left")
            self.practice_lbl.pack(side="left")

        def save():
            if not v.get():
                messagebox.showinfo(APP, "Record whether the comprehension check was passed."); return
            part["comprehension_passed"] = v.get()
            part["notes"] = notes.get("1.0", "end").strip()
            self.saved(); self.goto_next_step()
        ttk.Button(f, text="Save and continue", command=save).pack(anchor="w", pady=8)

    # MDMT rating block, reused at the end of phase
    def rating_block(self, parent, occasion):
        form = core.mdmt_form_for(occasion)
        items = self.p["study"]["mdmt_forms"][form]
        cur = {r["item"]: r["value"] for r in self.p["ratings"] if r["participant_id"] == self.pid.get() and r["occasion"] == occasion}
        ttk.Label(parent, text=f"Trust rating, MDMTv2 form {form}: 0 (not at all) to 7 (very), or DNF (does not fit)").grid(row=0, column=0, columnspan=4, sticky="w")
        vars_ = {}
        for i, it in enumerate(items):
            ttk.Label(parent, text=it).grid(row=1 + i % 5, column=(i // 5) * 2, sticky="w", padx=(0, 4))
            v = tk.StringVar(value="" if it not in cur else ("DNF" if cur[it] is None else str(cur[it])))
            ttk.Combobox(parent, textvariable=v, values=[str(x) for x in range(8)] + ["DNF"], width=5, state="readonly").grid(
                row=1 + i % 5, column=(i // 5) * 2 + 1, sticky="w", padx=(0, 24), pady=1)
            vars_[it] = v
        return vars_

    def step_rating(self, occasion):
        f = self.panel
        ttk.Label(f, text="Baseline rating (after the practice trials)", style="Head.TLabel").pack(anchor="w")
        self.tablet_note(f)
        box = ttk.Frame(f); box.pack(anchor="w", pady=6)
        vars_ = self.rating_block(box, occasion)
        self.form_vars = {"mdmt": vars_}

        def save():
            n_miss = sum(1 for v in vars_.values() if not v.get())
            if n_miss == len(vars_):
                messagebox.showinfo(APP, "Enter the ratings (a value or Does not fit for each item); items left empty are stored as missing."); return
            if n_miss and not messagebox.askyesno(APP, f"Empty: {n_miss} rating item{'' if n_miss == 1 else 's'}. They will be stored as missing. Save anyway?"):
                return
            core.set_ratings(self.p, self.pid.get(), occasion, {k: v.get() for k, v in vars_.items() if v.get()})
            self.saved(); self.goto_next_step()
        ttk.Button(f, text="Save and continue", command=save).pack(anchor="w", pady=8)

    # trials
    def step_trials(self, pos):
        pid = self.pid.get()
        plan = [t for t in core.trial_plan(self.p, pid) if t["phase_position"] == pos]
        rec = {t["trial"]: t for t in self.p["trials"] if t["participant_id"] == pid and t["phase_position"] == pos}
        idx = next((i for i, t in enumerate(plan) if t["trial"] not in rec), 0)
        self.trial_view(plan, idx, rec)

    def trial_view(self, plan, idx, rec, feedback=""):
        self.clear()
        f = self.panel
        spec = plan[idx]
        st = self.p["study"]
        tb = st.get("tablet") or {}
        done = rec.get(spec["trial"])
        lab = tb.get("labels") or ["Accept", "Reject"]
        head = ttk.Frame(f); head.pack(fill="x")
        ttk.Label(head, text=f"Phase {spec['phase_position']} ({spec['phase_label']}) \u00b7 trial {spec['trial']} of {len(plan)}",
                  style="Head.TLabel").pack(side="left")
        ttk.Label(head, text=f"   {len(rec)} of {len(plan)} recorded", foreground="#6b7280").pack(side="left")
        if feedback:
            ttk.Label(f, text=feedback, foreground="#14532d", font=("TkDefaultFont", 10, "bold"), wraplength=900,
                      justify="left").pack(anchor="w", pady=(6, 0))
        card = ttk.LabelFrame(f, text="This trial (keep this screen out of the participant's view)", padding=8)
        card.pack(fill="x", pady=6)
        ttk.Label(card, text=f"Item: {spec['item_id']}", font=("TkDefaultFont", 13, "bold")).grid(row=0, column=0, sticky="w")
        ttk.Label(card, text=f"Robot decision: {spec['robot_decision'] or '(as scheduled)'}", font=("TkDefaultFont", 12)).grid(row=1, column=0, sticky="w")
        ttk.Label(card, text="Planned: robot " + ("RIGHT" if spec["planned_correct"] else "WRONG"),
                  foreground="#060" if spec["planned_correct"] else "#b00").grid(row=0, column=1, sticky="e", padx=20)
        if spec["explanation_id"]:
            ttk.Label(card, text="Explanation to give (also on wrong trials):").grid(row=2, column=0, sticky="w", pady=(6, 0))
            ttk.Label(card, text=spec["explanation_text"] or "(no text registered for this item)", wraplength=620,
                      font=("TkDefaultFont", 12, "italic")).grid(row=3, column=0, columnspan=2, sticky="w")
        else:
            ttk.Label(card, text="No explanation in this condition.").grid(row=2, column=0, sticky="w", pady=(6, 0))
        if done:
            pts = f", {done['score_change']:+g} points" if st["stake"].get("scored", True) else ""
            rtt = (f", {float(done['rt_s']):.2f} s" if done["action"] != "timeout" and done.get("rt_s") not in (None, "") else "")
            ttk.Label(f, text=f"Recorded: {done['action']}, robot {'right' if done['robot_correct'] else 'wrong'}{pts}{rtt}"
                              f"{'' if done['valid'] else ', INVALID'}. Starting it again replaces it.", foreground="#6b7280").pack(anchor="w")
        tid = f"{spec['participant_id']}:{spec['phase_position']}:{spec['trial']}"
        self.cur_spec, self.cur_window, self.resp_key, self.cur_running = spec, False, tid, None
        go = ttk.Frame(f); go.pack(fill="x", pady=(6, 0))
        start_btn = ttk.Button(go, text=f"\u25b6  Start trial {spec['trial']}" + (" again" if done else ""), style="Cta.TButton")
        start_btn.pack(side="left")
        ttk.Label(go, text=("The tablet counts down, then shows the decision and the buttons; the participant's answer is recorded "
                            "automatically." if self.app.tablet.on else
                            "Press it when the robot has decided and explained; then record the participant's answer."),
                  foreground="#6b7280", wraplength=560, justify="left").pack(side="left", padx=10)
        tlabel = ttk.Label(f, text="", font=("TkDefaultFont", 11, "bold"), foreground="#2c3e66")
        tlabel.pack(anchor="w", pady=6)
        acts = ttk.Frame(f)
        # problems and manual recording, collapsed
        prob = ttk.Frame(f); man = ttk.Frame(f)
        def toggle(fr, btn, title):
            if fr.winfo_manager():
                fr.pack_forget(); btn.configure(text="\u25b8 " + title)
            else:
                fr.pack(fill="x", padx=14, after=btn); btn.configure(text="\u25be " + title)
        pb = ttk.Button(f, text="\u25b8 Something went wrong in this trial", style="Link.TButton",
                        command=lambda: toggle(prob, pb, "Something went wrong in this trial"))
        pb.pack(anchor="w", pady=(8, 0))
        ttk.Label(prob, text="Fill this in before the answer is recorded, or go back to the trial and record it again.",
                  foreground="#6b7280").grid(row=0, column=0, columnspan=2, sticky="w")
        deviated = bool(done and done["robot_decision"] != spec["robot_decision"])
        dev_on = tk.BooleanVar(value=deviated)
        dev = tk.StringVar(value=done["robot_decision"] if deviated else "")
        ttk.Checkbutton(prob, text="The robot made a different decision than planned:", variable=dev_on).grid(row=1, column=0, sticky="w")
        ttk.Entry(prob, textvariable=dev, width=24).grid(row=1, column=1, sticky="w")
        own = tk.BooleanVar(value=True)
        opts = core.reject_options(self.p)
        own_choice = tk.StringVar(value=(done.get("own_choice") or "") if done else "")
        if float(st["stake"].get("own_accuracy", 1)) < 1 and not opts:
            ttk.Checkbutton(prob, text="After a reject, the participant's own action was right", variable=own).grid(row=2, column=0, sticky="w")
        inval = tk.BooleanVar(value=bool(done and not done["valid"]))
        note = tk.StringVar(value=done["note"] if done else "")
        ttk.Checkbutton(prob, text="The trial did not run as designed and is excluded (invalid). Reason:", variable=inval).grid(row=3, column=0, sticky="w")
        ttk.Entry(prob, textvariable=note, width=50).grid(row=3, column=1, sticky="w")
        mb = ttk.Button(f, text="\u25b8 Record or correct manually", style="Link.TButton",
                        command=lambda: toggle(man, mb, "Record or correct manually"))
        mb.pack(anchor="w", pady=(4, 0))
        state = {"t0": None}

        def act(a, auto=False):
            if not auto and time.time() < self._lock_until:  # a double press must not record the next trial
                return
            self._lock_until = time.time() + 0.7
            if done and done["action"] != a and not messagebox.askyesno(
                    APP, f"Trial {spec['trial']} is already recorded as {done['action']}. Replace it with {a}?"):
                return
            if dev_on.get() and not dev.get().strip():
                messagebox.showinfo(APP, "Enter the decision the robot actually made, or untick the box."); return
            tr = self.app.tablet.resp.get(tid)
            from_tablet = bool(tr and tr["choice"] == a and tr.get("own_choice"))
            oc = None if a != "reject" else (tr["own_choice"] if from_tablet else (own_choice.get().strip() or None))
            if a == "reject" and opts and not oc:
                self._lock_until = 0
                messagebox.showinfo(APP, "Choose the participant's own choice after the reject first."); return
            now = time.time()
            rt = (tr["rt_s"] if tr and tr["choice"] == a and tr.get("rt_s") is not None else
                  (now - state["t0"] if state["t0"] and a != "timeout" and now >= state["t0"] else None))
            self._win_job = None
            self.cur_running = None
            row, msg = core.record_trial(self.p, spec, a, rt_s=rt, robot_decision=dev.get().strip() if dev_on.get() else None,
                                         own_correct=own.get(), valid=not inval.get(), note=note.get().strip(),
                                         own_choice=oc, choice_rt_s=tr.get("choice_rt_s") if from_tablet else None,
                                         read_aloud=tr.get("read_aloud") if (tr and tr["choice"] == a) else None)
            self.saved(f"{spec['participant_id']} phase {spec['phase_position']} trial {spec['trial']}: {a}")
            rec[spec["trial"]] = row
            self.update_steps()
            self.tb_feedback = core.tablet_feedback(self.p, row, msg)
            what = lab[0] if a == "accept" else lab[1] if a == "reject" else "No response"
            fbt = (f"\u2713 Trial {spec['trial']} recorded: {what}" + (f" (own choice: {oc})" if oc else "")
                   + (f" after {rt:.1f} s" if rt is not None and a != "timeout" else "")
                   + f". {'The tablet shows' if self.app.tablet.on else 'Tell the participant'}: {msg}")
            if idx + 1 < len(plan):
                self.trial_view(plan, idx + 1, rec, feedback=fbt)
            else:
                self.clear()
                self.tablet_sync()
                ttk.Label(self.panel, text=fbt, foreground="#14532d", font=("TkDefaultFont", 10, "bold"), wraplength=900).pack(anchor="w")
                ttk.Label(self.panel, text="Last trial of the phase. Now the end-of-phase questionnaire.", style="Head.TLabel").pack(anchor="w", pady=8)
                ttk.Button(self.panel, text="Continue", style="Cta.TButton", command=self.goto_next_step).pack(anchor="w")
        self.cur_act = act

        def start():
            if self.cur_running:
                return
            lead = (float(tb.get("countdown_s", 3) or 0) + float(tb.get("buttons_after_s", 0) or 0)) if self.app.tablet.on else 0.0
            self.run += 1
            run = self.run
            self.app.tablet.resp.pop(tid, None)
            state["t0"] = time.time() + lead
            end = state["t0"] + float(st["decision_window_s"])
            self._win_job = token = object()
            self.tb_feedback, self.cur_window, self.cur_running = None, True, tid
            go.pack_forget()
            if not self.app.tablet.on:
                acts.pack(fill="x", pady=4, after=tlabel)
            cd_end = state["t0"] - (float(tb.get("buttons_after_s", 0) or 0) if self.app.tablet.on else 0)

            def tick():
                if token is not self._win_job or not tlabel.winfo_exists() or self.cur_running != tid:
                    return
                now = time.time()
                if now < cd_end:
                    tlabel.configure(text=f"Tablet: get ready {int(-(-(cd_end - now) // 1))}", foreground="#2c3e66")
                elif now < state["t0"]:
                    tlabel.configure(text=f"Decision and explanation shown; buttons in {int(-(-(state['t0'] - now) // 1))} s")
                elif now < end:
                    tlabel.configure(text=("Waiting for the participant" if self.app.tablet.on else "Decision window open")
                                     + f": {int(-(-(end - now) // 1))} s left")
                else:
                    if self.app.tablet.on:
                        tlabel.configure(text="Time is up; recording No response.")
                        self.after(2500, lambda: act("timeout", auto=True) if self.cur_running == tid and self.run == run else None)
                    else:
                        tlabel.configure(text="Time is up: if the participant has not responded, press No response (T).",
                                         foreground="#9a6700")
                    return
                self.after(200, tick)
            tick()
            self.tablet_sync()
        start_btn.configure(command=start)
        for a_, label in (("accept", f"{lab[0]}  (A)"), ("reject", f"{lab[1]}  (R)"), ("timeout", "No response  (T)")):
            ttk.Button(acts, text=label, style="Big.TButton", command=lambda a_=a_: act(a_)).pack(side="left", padx=6)
            ttk.Button(man, text=label, command=lambda a_=a_: act(a_)).grid(row=0, column=["accept", "reject", "timeout"].index(a_), padx=4, pady=4)
        if opts:  # after a reject: the participant's own choice (the tablet fills it in itself)
            host = man if self.app.tablet.on else acts
            ocf = ttk.Frame(host)
            ttk.Label(ocf, text="After a reject, the participant's own choice:").pack(side="left")
            ttk.Combobox(ocf, textvariable=own_choice, values=opts, state="readonly", width=16).pack(side="left", padx=4)
            help_icon(ocf, "own_choice").pack(side="left")
            if host is man:
                ocf.grid(row=2, column=0, columnspan=3, sticky="w", pady=4)
            else:
                ocf.pack(side="left", padx=14)

        def move(j):
            self.tb_feedback = None
            self._win_job = None
            self.cur_running = None
            self.trial_view(plan, j, rec)
        ttk.Button(man, text="< previous trial", style="Link.TButton", command=lambda: move(max(0, idx - 1))).grid(row=1, column=0, sticky="w")
        ttk.Button(man, text="next trial >", style="Link.TButton", command=lambda: move(min(len(plan) - 1, idx + 1))).grid(row=1, column=1, sticky="w")

        def key(e):
            if isinstance(e.widget, (tk.Entry, ttk.Entry, tk.Text)):
                return
            k = e.keysym.lower()
            if k in ("a", "r", "t"):
                act({"a": "accept", "r": "reject", "t": "timeout"}[k])
            elif k in ("w", "space", "return"):
                start()
        self.bind_all("<Key>", key)
        self.tablet_sync()

    # end of phase
    def step_eop(self, pos):
        pid = self.pid.get()
        part = self.part()
        cond = core.cond_by_label(self.p, part["condition"])
        explains = bool(cond and cond.get("explains"))
        plabel = part["phase_order"][pos - 1]
        n_trials = sum(1 for t in core.trial_plan(self.p, pid) if t["phase_position"] == pos)
        outer, f = scrollable(self.panel)
        outer.pack(fill="both", expand=True)
        has_probe = bool(core.explaining_conditions(self.p))  # a study in which no condition explains has no probe
        ttk.Label(f, text=f"End of phase {pos} ({plabel}). Robot at rest. Order: rating, estimate"
                  + (", probe, satisfaction" if explains else ", probe" if has_probe else ""),
                  style="Head.TLabel").pack(anchor="w")
        self.tablet_note(f)
        box = ttk.LabelFrame(f, text="1. Trust rating", padding=6); box.pack(fill="x", pady=4)
        rv = self.rating_block(box, pos)
        e = next((x for x in self.p["end_of_phase"] if x["participant_id"] == pid and x["occasion"] == pos), {})
        box = ttk.LabelFrame(f, text="2. Reliability estimate", padding=6); box.pack(fill="x", pady=4)
        ttk.Label(box, text=f"In this phase the robot made {n_trials} decisions. How many of them were correct?").pack(side="left")
        est = tk.StringVar(value="" if e.get("estimate") is None else str(e.get("estimate")))
        ttk.Spinbox(box, from_=0, to=n_trials, textvariable=est, width=6).pack(side="left", padx=6)
        box = ttk.LabelFrame(f, text="3. Understanding probe (no feedback on answers)", padding=6)
        if has_probe:
            box.pack(fill="x", pady=4)
        answers = {r["probe_id"]: r["answer"] for r in self.p["probe_responses"] if r["participant_id"] == pid and r["occasion"] == pos}
        pv = {}
        probes = core.probes_for(self.p, plabel, explains)
        if not probes:
            ttk.Label(box, text="No probe items for this phase (tab 3).").pack(anchor="w")
        for i, q in enumerate(probes):
            ttk.Label(box, text=f"{q['question']}", wraplength=560).grid(row=i, column=0, sticky="w")
            v = tk.StringVar(value=answers.get(q["probe_id"], ""))
            ttk.Combobox(box, textvariable=v, values=q["options"], width=40, state="readonly").grid(row=i, column=1, sticky="w", padx=6, pady=1)
            pv[q["probe_id"]] = v
        ev = []
        if explains:
            box = ttk.LabelFrame(f, text="4. Explanation satisfaction: 1 disagree strongly ... 5 agree strongly", padding=6); box.pack(fill="x", pady=4)
            old = e.get("ess", [])
            for i, it in enumerate(core.ESS_ITEMS):
                ttk.Label(box, text=it).grid(row=i, column=0, sticky="w")
                v = tk.StringVar(value="" if i >= len(old) or old[i] is None else str(old[i]))
                ttk.Combobox(box, textvariable=v, values=["1", "2", "3", "4", "5"], width=4, state="readonly").grid(row=i, column=1, padx=6, pady=1)
                ev.append(v)
        self.form_vars = {"mdmt": rv, "estimate": est, "probe": pv, "ess": ev}

        def save():
            e_txt = est.get().strip()
            if e_txt and not (e_txt.isdigit() and int(e_txt) <= n_trials):
                messagebox.showinfo(APP, f"The estimate must be a whole number from 0 to {n_trials}."); return
            missing = []
            n_r = sum(1 for v in rv.values() if not v.get())
            if n_r:
                missing.append(f"{n_r} rating items")
            if not e_txt:
                missing.append("the estimate")
            n_p = sum(1 for v in pv.values() if not v.get())
            if n_p:
                missing.append(f"{n_p} probe items")
            n_e = sum(1 for v in ev if not v.get())
            if n_e:
                missing.append(f"{n_e} satisfaction items")
            if missing and not messagebox.askyesno(APP, f"Empty: {', '.join(missing)}. They will be stored as missing. Save anyway?"):
                return
            core.set_ratings(self.p, pid, pos, {k: v.get() for k, v in rv.items() if v.get()})
            core.set_end_of_phase(self.p, pid, pos, num(est.get(), int), [num(v.get(), int) for v in ev],
                                  {k: v.get() for k, v in pv.items()})
            self.saved(); self.goto_next_step()
        ttk.Button(f, text="Save and continue", command=save).pack(anchor="w", pady=8)

    # after
    def step_after(self):
        part = self.part()
        f = self.panel
        ttk.Label(f, text="End of session (Form 4), then the debriefing", style="Head.TLabel").pack(anchor="w")
        self.tablet_note(f)
        g = ttk.Frame(f); g.pack(anchor="w", pady=6)
        fields = {}
        scored = self.p["study"]["stake"].get("scored", True)
        rows = (("age", "Age", None), ("gender", "Gender", None),
                ("robot_experience", "Experience with robots", ["none", "a little", "some", "a lot"]),
                ("stake_check", ("How much did gaining or losing points matter?" if scored else "How much did the consequences of the decisions matter?")
                 + " (1 not at all ... 5 very much)", ["1", "2", "3", "4", "5"]),
                ("suspicion", "Said that errors were planned or the robot was remote-controlled", ["no", "yes"]))
        for i, (k, label, opts) in enumerate(rows):
            ttk.Label(g, text=label).grid(row=i, column=0, sticky="w", **PAD)
            v = tk.StringVar(value=part.get(k, ""))
            (ttk.Combobox(g, textvariable=v, values=opts, state="readonly", width=12) if opts else ttk.Entry(g, textvariable=v, width=14)).grid(row=i, column=1, sticky="w")
            fields[k] = v
        exc = tk.BooleanVar(value=part.get("excluded", False))
        reason = tk.StringVar(value=part.get("exclusion_reason", ""))
        ttk.Checkbutton(g, text="Exclude (preregistered criterion), reason:", variable=exc).grid(row=len(rows), column=0, sticky="w", **PAD)
        ttk.Entry(g, textvariable=reason, width=50).grid(row=len(rows), column=1, sticky="w")
        ttk.Label(f, text="Notes (anything that changed what the participant saw, with phase and trial)").pack(anchor="w")
        notes = tk.Text(f, height=4, width=80)
        notes.insert("1.0", part.get("notes", ""))
        notes.pack(anchor="w")
        total = sum(t["score_change"] for t in self.p["trials"] if t["participant_id"] == self.pid.get())
        self.form_vars = {"after": fields}
        ttk.Label(f, text=(f"Total score: {total:g} points. " if scored else "") + "Pay any bonus as promised. Debrief: the errors were planned; "
                          "if a person or a script controlled the robot, say so.", foreground="#444").pack(anchor="w", pady=6)

        def save():
            if not fields["stake_check"].get():
                messagebox.showinfo(APP, "Enter the stake item."); return
            if exc.get() and not reason.get().strip():
                messagebox.showinfo(APP, "Give the reason for the exclusion."); return
            for k, v in fields.items():
                part[k] = v.get()
            part["excluded"], part["exclusion_reason"] = exc.get(), reason.get().strip()
            part["notes"] = notes.get("1.0", "end").strip()
            self.saved("Session completed and saved.")
            self.update_steps()
            self.tablet_sync()
            messagebox.showinfo(APP, f"{self.pid.get()} completed and saved.")
        ttk.Button(f, text="Save", command=save).pack(anchor="w")


# ---------------------------------------------------------------- Coding
class CodingTab(Tab):
    TITLE = "5 Code explanations"

    def __init__(self, app):
        super().__init__(app)
        intro = tk.Frame(self, bg="#eef5ff"); intro.pack(fill="x", padx=8, pady=(6, 0))
        r0 = tk.Frame(intro, bg="#eef5ff"); r0.pack(fill="x", padx=10, pady=(6, 0))
        tk.Label(r0, text="What you check here: whether each explanation gives the reasons that really drove the robot's decision, "
                          "as logged in the trace. Do not judge whether the robot was right, or whether the explanation sounds good. "
                          "You answer up to three yes/no questions per explanation; the tool sets the code.",
                 bg="#eef5ff", fg="#1d2733", justify="left", wraplength=1100, anchor="w").pack(side="left")
        help_icon(r0, "coding_codes").pack(side="left", padx=4)
        self.conds = tk.Label(intro, text="", bg="#eef5ff", fg="#1d2733", justify="left", anchor="w", wraplength=1150)
        self.conds.pack(fill="x", padx=24, pady=(4, 6))
        top = ttk.Frame(self); top.pack(fill="x", padx=8, pady=6)
        self.two = tk.BooleanVar(value=False)
        ttk.Checkbutton(top, text="Two coders", variable=self.two, command=self.set_two).pack(side="left")
        help_icon(top, "two_coders").pack(side="left", padx=4)
        self.coder_fr = ttk.Frame(top); self.coder_fr.pack(side="left", padx=8)
        ttk.Label(self.coder_fr, text="Code as").pack(side="left")
        self.coder = tk.StringVar(value="coder1")
        for k, label in (("coder1", "Coder 1"), ("coder2", "Coder 2"), ("final", "Final (after resolving)")):
            ttk.Radiobutton(self.coder_fr, text=label, value=k, variable=self.coder, command=self.refresh).pack(side="left", padx=4)
        self.blind = tk.BooleanVar(value=True)
        ttk.Checkbutton(top, text="Blind: hide condition and shuffle", variable=self.blind, command=self.refresh).pack(side="left", padx=(16, 0))
        help_icon(top, "coding_blind").pack(side="left", padx=4)
        self.only = tk.BooleanVar(value=False)
        ttk.Checkbutton(top, text="Only explanations shown so far", variable=self.only, command=self.refresh).pack(side="left", padx=(12, 0))
        self.import_btn = ttk.Button(top, text="Import codes from another file", command=self.import_codes, style="Link.TButton")
        self.import_btn.pack(side="left", padx=16)
        self.two_set = False
        pf = ttk.Frame(self); pf.pack(anchor="w", padx=8, pady=(2, 4))
        self.progress = ttk.Label(pf, text="", style="Head.TLabel")
        self.progress.pack(side="left")
        self.next_btn = ttk.Button(pf, text="Start coding \u2192", style="Cta.TButton", command=self.cta)
        self.next_btn.pack(side="left", padx=12)
        body = ttk.Frame(self); body.pack(fill="both", expand=True, padx=8)
        fr, self.tv = table(body, ("#", "condition", "item", "coder 1", "coder 2", "final"), (45, 100, 130, 75, 75, 75), height=22)
        fr.pack(side="left", fill="y")
        self.tv.bind("<<TreeviewSelect>>", lambda e: self.show())
        self.detail = ttk.Frame(body)
        self.detail.pack(side="left", fill="both", expand=True, padx=10)
        self.rows = []
        self.answers = ["", "", ""]

    def set_two(self):
        self.two_set = True
        if not self.two.get():
            self.coder.set("coder1")
        self.refresh()

    def cta(self):
        me = self.coder.get()
        if self.rows and not any(core.code_needed(self.p, e["explanation_id"], me) for e in self.rows):
            self.app.go("results"); return
        self.goto_uncoded(-1 if not self.tv.selection() else int(self.tv.selection()[0]))

    def refresh(self):
        if not self.two_set:
            self.two.set(any((c or {}).get("coder2") for c in self.p["coding"].values()))
        two = self.two.get()
        if two:
            self.coder_fr.pack(side="left", padx=8, after=self.coder_fr.master.winfo_children()[1]); self.import_btn.pack(side="left", padx=16)
            self.tv.configure(displaycolumns=("#", "condition", "item", "coder 1", "coder 2", "final"))
        else:
            self.coder.set("coder1"); self.coder_fr.pack_forget(); self.import_btn.pack_forget()
            self.tv.configure(displaycolumns=("#", "condition", "item", "coder 1"))
            self.tv.heading("coder 1", text="code")
        if two:
            self.tv.heading("coder 1", text="coder 1")
        reg = core.coding_list(self.p, self.only.get())
        if self.blind.get():
            rnd = core.mulberry32(42)  # same order as the browser version
            keys = {e["explanation_id"]: rnd() for e in reg}
            reg = sorted(reg, key=lambda e: keys[e["explanation_id"]])
        self.rows = reg
        cd = self.p["coding"]
        me = self.coder.get()
        show = lambda e, k: cd.get(e["explanation_id"], {}).get(k, "") if (me == "final" or k == me) else (
            "(hidden)" if cd.get(e["explanation_id"], {}).get(k) else "")
        fill(self.tv, [(i + 1, "(hidden)" if self.blind.get() else e["condition"], "(hidden)" if self.blind.get() else e["item_id"],
                        show(e, "coder1"), show(e, "coder2"), show(e, "final")) for i, e in enumerate(reg)])
        lines = []
        for c, src, what in core.coding_intro(self.p):
            if src == "self":
                lines.append(f"{c}: {what}"); continue
            if self.blind.get() and me != "final":
                lines.append(f"{c}: {what}."); continue
            ex = [e for e in core.explanation_register(self.p) if e["condition"] == c]
            a = [cd.get(e["explanation_id"], {}).get("coder1", "") for e in ex]
            b = [cd.get(e["explanation_id"], {}).get("coder2", "") for e in ex]
            k, po, n = core.cohen_kappa(a, b)
            lines.append(f"{c}: {what}. {sum(1 for e in ex if core.coded(self.p, e['explanation_id']))} of {len(ex)} coded"
                         + ("" if not two else "; " + (f"double-coded {n}, agreement {100 * po:.0f}%, kappa {'n/a (one code only)' if k is None else f'{k:.2f}'}" if n else "not double-coded yet")))
        if self.blind.get() and me != "final" and len(lines) > 1:
            lines.append("Counts per condition are hidden while coding blind: they would show which condition an explanation belongs to.")
        self.conds.configure(text="\n".join(lines) or "No explaining condition (tab 1).")
        fin = me == "final"
        pool = [e for e in reg if (lambda c: c.get("coder1") and c.get("coder2") and (c["coder1"] != c["coder2"] or c.get("final")))(
            cd.get(e["explanation_id"], {}))] if fin else reg
        mine = sum(1 for e in pool if not core.code_needed(self.p, e["explanation_id"], me))
        self.total = len(pool)
        who = "Coded" if not two else {"final": "Disagreements resolved", "coder1": "Coded by you as coder 1", "coder2": "Coded by you as coder 2"}[me]
        self.progress.configure(text=(f"{who}: {mine} of {len(pool)}" + ("  (where both coders gave the same code, that code is final)" if fin else ""))
                                if reg else "Nothing to code yet: no condition with a trace has explanations in tab 3.")
        if not reg:
            self.next_btn.pack_forget()
        else:
            self.next_btn.pack(side="left", padx=12)
            self.next_btn.configure(text="Complete: go to Results (tab 6) \u2192" if mine == len(pool) else
                                    ("Continue \u2192" if mine else "Resolve disagreements \u2192" if fin else "Start coding \u2192"))
        for w in self.detail.winfo_children():
            w.destroy()
        if two:
            ttk.Label(self.detail, text="Two coders code independently: while coding as coder 1 or 2, the other coder's codes are hidden. "
                                        "Agree on disagreements, then enter the result as 'Final'. Coders on different computers each code "
                                        "in a copy of the project file; then import that coder's codes here.", wraplength=620,
                      justify="left").pack(anchor="w")

    def goto_uncoded(self, start):
        """Select the next explanation after row `start` that the current coder has not coded; False if none."""
        n, me = len(self.rows), self.coder.get()
        for d in range(1, n + 1):
            j = (start + d) % n
            if core.code_needed(self.p, self.rows[j]["explanation_id"], me):
                self.tv.selection_set(str(j)); self.tv.see(str(j))
                return True
        return False

    def import_codes(self):
        path = filedialog.askopenfilename(filetypes=[("Project file", "*.json")])
        if not path:
            return
        try:
            with open(path, encoding="utf-8") as fh:
                other = core.load_project(fh.read())
        except Exception as ex:  # noqa: BLE001
            messagebox.showerror(APP, f"Could not open the file: {ex}"); return
        role = self.coder.get()
        n, ch = core.import_codes(self.p, other, role)
        self.app.changed(autosave=True); self.refresh()
        self.app.toast(f"{n} codes of {role} imported" + (f"; {ch} replaced a different code" if ch else "") + ".")

    def show(self):
        s = self.tv.selection()
        if not s:
            return
        i = int(s[0])
        e = self.rows[i]
        for w in self.detail.winfo_children():
            w.destroy()
        d = self.detail
        me = self.coder.get()
        cur = self.p["coding"].get(e["explanation_id"], {})
        self.answers = list(cur.get("q_" + me) or ["", "", ""])
        if not self.next_btn.cget("text").startswith("Complete"):
            self.next_btn.pack_forget()
        ttk.Label(d, text=f"Explanation #{i + 1} of {len(self.rows)}", style="Head.TLabel").pack(anchor="w")
        pair = ttk.Frame(d); pair.pack(fill="x", pady=(4, 8))
        pair.columnconfigure(0, weight=1, uniform="p"); pair.columnconfigure(1, weight=1, uniform="p")
        lf = ttk.Frame(pair); lf.grid(row=0, column=0, sticky="nwe", padx=(0, 10))
        ttk.Label(lf, text="What the participant was told", font=("TkDefaultFont", 10, "bold")).pack(anchor="w")
        tk.Label(lf, text=e["text"] or "(no text)", wraplength=330, justify="left", bg="#f3f6fb", anchor="w", padx=8, pady=6,
                 font=("TkDefaultFont", 11)).pack(fill="x", pady=2)
        rf = ttk.Frame(pair); rf.grid(row=0, column=1, sticky="nwe")
        ttk.Label(rf, text="What drove the decision (trace)", font=("TkDefaultFont", 10, "bold")).pack(anchor="w")
        parts = core.trace_parts(e["trace"])
        for t, dec in parts:
            tk.Label(rf, text=("\u2605 " if dec else "") + t + ("   (deciding fact)" if dec else ""), bg="#fff4cc" if dec else "#f3f3f3",
                     font=("TkDefaultFont", 10, "bold" if dec else "normal"), anchor="w", justify="left", wraplength=330,
                     padx=8, pady=4).pack(fill="x", pady=2)
        if not parts:
            ttk.Label(rf, text="No trace for this item: the code is not_assessable.", foreground="#b42318").pack(anchor="w")
        if me == "final":
            ttk.Label(d, text=f"Coder 1: {cur.get('coder1') or 'not coded'}" + (f" (note: {cur['note_coder1']})" if cur.get("note_coder1") else "")
                      + f"     Coder 2: {cur.get('coder2') or 'not coded'}" + (f" (note: {cur['note_coder2']})" if cur.get("note_coder2") else ""),
                      wraplength=680).pack(anchor="w", pady=(0, 4))
        self.qbox = ttk.Frame(d); self.qbox.pack(fill="x")
        self.no_trace = not parts
        nf = ttk.Frame(d); nf.pack(fill="x", pady=(6, 0))
        ttk.Label(nf, text="Reasons the explanation gives (optional)").grid(row=0, column=0, sticky="w")
        self.cited = tk.StringVar(value=cur.get("cited_" + me, ""))
        ttk.Entry(nf, textvariable=self.cited, width=50).grid(row=0, column=1, sticky="w", padx=6)
        ttk.Label(nf, text="Note (optional)").grid(row=1, column=0, sticky="w")
        self.cnote = tk.StringVar(value=cur.get("note_" + me, ""))
        ttk.Entry(nf, textvariable=self.cnote, width=50).grid(row=1, column=1, sticky="w", padx=6)
        self.cur_row = i
        self.questions()

    def questions(self):
        for w in self.qbox.winfo_children():
            w.destroy()
        e = self.rows[self.cur_row]
        me = self.coder.get()
        cur = self.p["coding"].get(e["explanation_id"], {})
        if not (e["text"] or "").strip():
            ttk.Label(self.qbox, text="This explanation has no text. Enter it in tab 3 (Materials, items) before coding it.",
                      foreground="#b42318").pack(anchor="w", pady=6)
            return
        q = self.answers
        code = "not_assessable" if self.no_trace else core.code_from_answers(q)
        need = 0 if self.no_trace else core.questions_needed(q)
        for k in range(need):
            box = ttk.Frame(self.qbox, relief="solid", borderwidth=1, padding=6); box.pack(fill="x", pady=3)
            hr = ttk.Frame(box); hr.pack(anchor="w")
            ttk.Label(hr, text=f"{k + 1}. {core.CODE_QUESTIONS[k]}", wraplength=680).pack(side="left")
            help_icon(hr, f"code_q{k + 1}").pack(side="left", padx=4)
            row = ttk.Frame(box); row.pack(anchor="w")
            v = tk.StringVar(value=q[k])
            for a in ("yes", "no"):
                ttk.Radiobutton(row, text=a.capitalize(), value=a, variable=v,
                                command=lambda k=k, v=v: self.set_q(k, v.get())).pack(side="left", padx=(0, 14))
        old = cur.get(me) if cur.get(me) and not any(cur.get("q_" + me) or []) else ""
        if code:
            tk.Label(self.qbox, text=f"Code: {code}: {core.CODE_HELP[code]}", bg="#dcf3e3", fg="#14532d", anchor="w",
                     font=("TkDefaultFont", 10, "bold"), padx=8, pady=5).pack(fill="x", pady=(6, 2))
        elif old:
            ttk.Label(self.qbox, text=f"Coded earlier as {old}. Answer the questions to change it.").pack(anchor="w", pady=(6, 2))
        b = ttk.Button(self.qbox, text="Save and next \u2192", style="Cta.TButton", command=self.save)
        b.pack(anchor="w", pady=6)
        if not (code or old):
            b.state(["disabled"])

    def set_q(self, k, a):
        self.answers[k] = a
        for j in range(k + 1, 3):
            if core.questions_needed(self.answers) <= j:
                self.answers[j] = ""
        self.questions()

    def save(self):
        e = self.rows[self.cur_row]
        me = self.coder.get()
        c = self.p["coding"].setdefault(e["explanation_id"], {})
        code = "not_assessable" if self.no_trace else (core.code_from_answers(self.answers) or c.get(me))
        if not code:
            return
        c[me], c["q_" + me] = code, list(self.answers)
        c["cited_" + me], c["note_" + me] = self.cited.get(), self.cnote.get()
        self.app.changed(autosave=True)
        i = self.cur_row
        self.refresh()
        if not self.goto_uncoded(i):
            self.app.toast("Every explanation in the list has a code from you.")


# ---------------------------------------------------------------- Results
class ResultsTab(Tab):
    TITLE = "6 Results"

    def __init__(self, app):
        super().__init__(app)
        b = ttk.Frame(self); b.pack(fill="x", padx=8, pady=6)
        self.cta = ttk.Button(b, text="Compute results", style="Cta.TButton", command=self.compute)
        self.cta.pack(side="left")
        ttk.Button(b, text="Open the report with figures in your browser", command=self.open_html).pack(side="left", padx=10)
        lk = ttk.Frame(self); lk.pack(fill="x", padx=8)
        ttk.Label(lk, text="Save:").pack(side="left")
        ttk.Button(lk, text="report with figures (.html)", style="Link.TButton", command=lambda: self.save_report("html")).pack(side="left", padx=6)
        ttk.Button(lk, text="report as text (.md)", style="Link.TButton", command=lambda: self.save_report("md")).pack(side="left", padx=6)
        ttk.Button(lk, text="data for statistics software (CSV tables)", style="Link.TButton", command=self.export).pack(side="left", padx=6)
        box = ttk.Frame(self); box.pack(fill="both", expand=True, padx=8, pady=4)
        self.txt = tk.Text(box, wrap="word", font=("TkDefaultFont", 10), padx=8, pady=6)
        sb = ttk.Scrollbar(box, orient="vertical", command=self.txt.yview)
        sbx = ttk.Scrollbar(box, orient="horizontal", command=self.txt.xview)
        self.txt.configure(yscrollcommand=sb.set, xscrollcommand=sbx.set)
        sb.pack(side="right", fill="y"); sbx.pack(side="bottom", fill="x")
        self.txt.pack(fill="both", expand=True)
        self.txt.tag_configure("h1", font=("TkDefaultFont", 15, "bold"), spacing1=4, spacing3=6)
        self.txt.tag_configure("h2", font=("TkDefaultFont", 12, "bold"), spacing1=10, spacing3=4)
        self.txt.tag_configure("b", font=("TkDefaultFont", 10, "bold"))
        fixed = tkfont.nametofont("TkFixedFont").actual()
        self.txt.tag_configure("tbl", font=(fixed["family"], 10), wrap="none")
        self.txt.tag_configure("intro", lmargin1=10, lmargin2=10, foreground="#333", background="#eef5ff", spacing3=6)
        self.txt.tag_configure("tag", foreground="#6b6a65", spacing1=12)
        self.txt.tag_configure("can", foreground="#14532d", background="#e3f4e8", lmargin1=10, lmargin2=10)
        self.txt.tag_configure("cannot", foreground="#7a4d00", background="#fff4e0", lmargin1=10, lmargin2=10)
        self.txt.tag_configure("note", foreground="#5f5e5a")
        self.txt.tag_configure("ready", foreground="#14532d", font=("TkDefaultFont", 10, "bold"))
        self.txt.tag_configure("check", foreground="#7a4d00", font=("TkDefaultFont", 10, "bold"))
        self.txt.tag_configure("fix", foreground="#8a1c1c", font=("TkDefaultFont", 10, "bold"))
        self.txt.tag_configure("th", font=(fixed["family"], 10, "bold"), wrap="none")
        self.result = None

    def refresh(self):
        # shown results always match the current data: recompute when shown, drop them otherwise (for example after opening a file)
        if self.result is not None and self.app.current_tab() is self:
            self.compute()
        else:
            self.result = None
            self.txt.configure(state="normal")
            self.txt.delete("1.0", "end")
            self.txt.insert("1.0", "What you get here. " + core.RESULTS_INTRO + "\n\nPress 'Compute results'.", "intro")
            self.cta.configure(text="Compute results")

    def compute(self):
        self.app.config(cursor="watch"); self.update()
        try:
            self.result = core.analyze(self.p)
            self.view = core.results_view(self.p, self.result)
            self.report = self.view["report_md"]
        finally:
            self.app.config(cursor="")
        self.cta.configure(text="Compute again")
        self.show_view(self.view)

    def show_view(self, v):
        """The results view as text: status, the five answers with what can be claimed, details, and the paper text.
        The figures are in the HTML report (button above)."""
        st = v["status"]
        L = ["@intro What you get here. " + v["intro"], ""]
        if v["synthetic"]:
            L += ["**SYNTHETIC EXAMPLE DATA. These numbers mean nothing.**", ""]
        L += [f"Participants analyzed: {st['analyzed']}" + (f" of {st['planned_total']}" if st["planned_total"] else "")
              + f" ({st['excluded']} excluded): " + ", ".join(f"{c} {n}" for c, n, _ in st["per_condition"])
              + (f". Explanations coded: {st['coded']} of {st['to_code']}." if st["to_code"] else "."),
              f"@{st['level']} {st['level_text']}", ""]
        for c in v["cards"]:
            L += [f"@tag {c['tag']}", "## " + c["title"], c["answer"]]
            if c["claim"]:
                L.append("@can You can claim: " + c["claim"])
            if c["not_claim"]:
                L.append("@cannot Not: " + c["not_claim"])
            if c["note"]:
                L.append("@note " + c["note"])
            if c["figure"]:
                L.append("@note Figure: in the report with figures (button above).")
            L.append("")
            if c["details"]:
                L += [c["details"].replace("## ", "### ", 1).replace("\n## ", "\n### "), ""]
        L += ["@tag For the paper", "## Text to start from", "Results (draft; check and edit before use):", "",
              v["paper"]["results_paragraph"] or "Available once data are recorded.", "", v["paper"]["methods"].replace("## ", "### "), ""]
        self.show_report("\n".join(L))

    def open_html(self):
        self.compute()
        path = Path(tempfile.gettempdir()) / ("hri_results_" + re.sub(r"[^A-Za-z0-9_-]+", "_", self.p["study"]["name"] or "study") + ".html")
        path.write_text(core.report_html(self.p, self.result), encoding="utf-8")
        webbrowser.open(path.as_uri())
        self.app.toast("Opened the report in your browser.")

    def show_report(self, md):
        """The Markdown report, formatted: headings, bold text, and tables as aligned columns."""
        t = self.txt
        t.configure(state="normal"); t.delete("1.0", "end")

        def inline(line, extra=()):
            parts = re.split(r"\*\*(.+?)\*\*", line)
            for i, part in enumerate(parts):
                if part:
                    t.insert("end", part, (("b",) if i % 2 else ()) + tuple(extra))
            t.insert("end", "\n", tuple(extra))

        lines, i = md.split("\n"), 0
        while i < len(lines):
            line = lines[i]
            if line.startswith("|"):
                rows = []
                while i < len(lines) and lines[i].startswith("|"):
                    cells = [c.strip().replace("**", "") for c in lines[i].strip().strip("|").split("|")]
                    if not all(set(c) <= set("-: ") for c in cells):
                        rows.append(cells)
                    i += 1
                width = [max(len(r[j]) if j < len(r) else 0 for r in rows) for j in range(max(len(r) for r in rows))]
                for k, r in enumerate(rows):
                    text = "  ".join((r[j] if j < len(r) else "").ljust(width[j]) for j in range(len(width))).rstrip()
                    t.insert("end", text + "\n", "th" if k == 0 else "tbl")
                t.insert("end", "\n")
                continue
            m = re.match(r"^@(intro|tag|can|cannot|note|ready|check|fix) (.*)$", line)
            if m:
                t.insert("end", m.group(2) + "\n", m.group(1))
            elif line.startswith("### "):
                t.insert("end", line[4:] + "\n", "b")
            elif line.startswith("# "):
                t.insert("end", line[2:] + "\n", "h1")
            elif line.startswith("## "):
                t.insert("end", line[3:] + "\n", "h2")
            elif line.startswith("- "):
                inline("  \u2022 " + line[2:])
            else:
                inline(line)
            i += 1
        t.configure(state="disabled")

    def save_report(self, kind="md"):
        self.compute()  # never save results computed from older data
        base = re.sub(r"[^A-Za-z0-9_-]+", "_", self.p["study"]["name"] or "study") + "_results"
        f = filedialog.asksaveasfilename(defaultextension="." + kind, initialfile=f"{base}.{kind}")
        if f:
            Path(f).write_text(core.report_html(self.p, self.result) if kind == "html" else self.report, encoding="utf-8")

    def export(self):
        self.compute()
        d = filedialog.askdirectory()
        if d:
            for name, text in core.export_tables(self.p, self.result).items():
                (Path(d) / name).write_text(text, encoding="utf-8")
            self.app.toast("Written: " + ", ".join(core.export_tables(self.p, self.result)))


if __name__ == "__main__":
    App().mainloop()
