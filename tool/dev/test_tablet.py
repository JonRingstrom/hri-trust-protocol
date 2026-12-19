"""Participant tablet, file autosave and pilot copy in headless Chrome: python3 test_tablet.py [outdir]

Starts participant_server.py, opens the browser tool as the researcher and the tablet page in a
second, tablet-sized browser, and runs one participant through every step with the tablet."""
import json
import pathlib
import sys

from playwright.sync_api import sync_playwright

root = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(root))
import participant_server  # noqa: E402

out = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/tabletshots")
out.mkdir(exist_ok=True)
srv = participant_server.start(background=True)
errors, dialogs = [], []

# a stand-in for the file picker: the "file" lives in window.__file
MOCK_FS = """
window.__file = null; window.__writes = 0;
const mkHandle = (name) => ({ kind: "file", name,
  queryPermission: async () => "granted", requestPermission: async () => "granted",
  createWritable: async () => { let buf = ""; return { write: async (t) => { buf += t; }, close: async () => { window.__file = buf; window.__writes++; } }; },
  getFile: async () => new Blob([window.__file || ""]) });
window.showSaveFilePicker = async (o) => mkHandle(o && o.suggestedName || "study.json");
window.showOpenFilePicker = async () => [mkHandle("study.json")];
"""


def shot(page, name):
    page.screenshot(path=str(out / f"{name}.png"), full_page=True)


with sync_playwright() as pw:
    b = pw.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
    rctx = b.new_context(viewport={"width": 1280, "height": 900})
    rctx.add_init_script(MOCK_FS)
    r = rctx.new_page()
    r.on("pageerror", lambda e: errors.append("researcher: " + str(e)))
    r.on("console", lambda m: errors.append("researcher console: " + m.text) if m.type == "error" else None)
    r.on("dialog", lambda d: (dialogs.append(d.message), d.accept()))
    r.goto((root / "hri_protocol_tool.html").as_uri())
    r.wait_for_function("typeof P !== 'undefined' && P !== null")
    r.click("text=Start from the worked example")

    # autosave to a file
    r.click("header >> text=Save to file (autosave)")
    r.wait_for_function("window.__writes > 0")
    n0 = r.evaluate("window.__writes")
    r.click("#nav >> text=1 Plan")
    r.fill("input[data-bind='study.name']", "Tablet test study")
    r.wait_for_timeout(1500)
    on_disk = json.loads(r.evaluate("window.__file"))
    print("autosave: writes", n0, "->", r.evaluate("window.__writes"), "| name on disk:", on_disk["study"]["name"],
          "| header:", r.inner_text("#filestate"))

    # stake without points (rendering and checks), then back to points
    r.uncheck("input[data-bind='study.stake.scored']")
    shot(r, "01_plan_stake_without_points")
    print("unscored R3:", r.inner_text("#reqtable").split("\n")[3][:140])
    r.check("input[data-bind='study.stake.scored']")
    r.hover("text=Participants act on the robot's decisions >> .hq")
    shot(r, "02_plan_help_hover")

    # schedule and session with the tablet
    r.click("#nav >> text=3 Materials")
    r.click(".subnav >> text=Schedule")
    r.click("text=Build schedule")
    r.click("#nav >> text=4 Run sessions")
    r.click("text=Connect")
    t = b.new_context(viewport={"width": 1024, "height": 768}, has_touch=True).new_page()
    t.on("pageerror", lambda e: errors.append("tablet: " + str(e)))
    t.goto(f"http://127.0.0.1:{participant_server.PORT}/")
    t.wait_for_timeout(800)
    shot(t, "t01_welcome")
    r.click("text=Next new participant")
    r.wait_for_timeout(600)
    print("tablet at start:", t.inner_text("#app")[:60], "| badge:", r.inner_text("#tabletbadge"))
    r.click("#tbpbtn")
    t.wait_for_selector("#ba")
    shot(t, "t02_practice")
    t.click("#br")
    r.wait_for_function("document.querySelector('#tbpractice').textContent.includes('pressed')")
    print("practice seen by researcher:", r.inner_text("#tbpractice"))
    r.check("input[name=cp][value=yes]")
    r.click("text=Save and continue")

    def fill_form():
        t.wait_for_selector("form #next")
        while True:
            for opts in t.query_selector_all(".opts"):
                labels = opts.query_selector_all("label")
                if not opts.query_selector("input:checked"):
                    labels[min(5, len(labels) - 1)].click()
            for sel, val in (("#est", "20"), ("#age", "29")):
                if t.query_selector(sel):
                    t.fill(sel, val)
            last = t.inner_text("#next") == "Done"
            t.click("#next")
            t.wait_for_timeout(250)
            if last:
                break

    # baseline rating on the tablet
    t.wait_for_selector("form")
    shot(t, "t03_rating")
    fill_form()
    r.wait_for_function("document.querySelector('#tbnote') && document.querySelector('#tbnote').textContent.includes('received')")
    r.click("text=Save and continue")

    n_trials = 0
    for guard in range(500):
        h3 = r.inner_text("#panel h3")
        if h3.startswith("Phase"):
            if n_trials == 0:
                r.evaluate("P.study.tablet.countdown_s = 1; P.study.tablet.buttons_after_s = 0.5; P.study.decision_window_s = 3; changed()")
            r.keyboard.press("w")
            if n_trials == 0:
                t.wait_for_selector(".ready")
                shot(t, "t03b_countdown")
            if n_trials == 4:   # no answer: the tablet sends a timeout and the tool records it by itself
                t.wait_for_selector(".fb", timeout=15000)
                r.wait_for_function("document.querySelector('#panel .planline') && document.querySelector('#panel .planline').textContent.includes('No response')")
                n_trials += 1
                r.wait_for_timeout(300)
                continue
            t.wait_for_selector("#ba:not([disabled])")
            if n_trials == 1:
                shot(t, "t04_trial_buttons")
            choice = "#ba" if n_trials % 3 else "#br"
            t.click(choice)
            t.wait_for_selector(".fb")   # recorded automatically; the tablet shows the feedback
            r.wait_for_function("(document.querySelector('#panel .planline') && document.querySelector('#panel .planline').textContent.includes('recorded')) || document.querySelector('#panel h3').textContent.startsWith('Last trial')")
            n_trials += 1
            if n_trials == 2:
                shot(t, "t05_feedback")
                shot(r, "05_researcher_trial")
            r.wait_for_timeout(150)
            continue
        if h3.startswith("Last trial"):
            r.click("#panel >> text=Continue")
            continue
        if h3.startswith("End of phase"):
            t.wait_for_selector("form")
            if not (out / "t06_mdmt.png").exists():
                shot(t, "t06_mdmt")
            fill_form()
            r.wait_for_function("document.querySelector('#tbnote').textContent.includes('received')")
            r.click("text=Save and continue")
            continue
        if h3.startswith("End of session"):
            t.wait_for_selector("form")
            shot(t, "t07_about_you")
            fill_form()
            r.wait_for_function("document.querySelector('#tbnote').textContent.includes('received')")
            r.select_option("#a_suspicion", "no")
            shot(r, "06_researcher_after")
            r.click("#panel button:has-text(\"Save\")")
            break
    t.wait_for_timeout(600)
    shot(t, "t08_done")
    proj = json.loads(r.evaluate("dumpProject(P)"))
    pid = proj["trials"][0]["participant_id"]
    tr = [x for x in proj["trials"] if x["participant_id"] == pid]
    part = proj["participants"][pid]
    print(f"{pid}: trials {len(tr)}, rt from tablet {sum(1 for x in tr if x['rt_s'] is not None)}, "
          f"rt range {min(x['rt_s'] for x in tr if x['rt_s'] is not None):.2f} to {max(x['rt_s'] for x in tr if x['rt_s'] is not None):.2f} s, rejects {sum(x['action'] == 'reject' for x in tr)}, no response {sum(x['action'] == 'timeout' for x in tr)}")
    print("ratings", len([x for x in proj["ratings"] if x["participant_id"] == pid]), "| end of phase",
          [(e["estimate"], e["ess"]) for e in proj["end_of_phase"] if e["participant_id"] == pid],
          "| probe answers", len([x for x in proj["probe_responses"] if x["participant_id"] == pid]),
          "| age", part["age"], "| stake", part["stake_check"], "| experience", part["robot_experience"])
    print("tablet at end:", t.inner_text("#app")[:40], "| file on disk has trials:", len(json.loads(r.evaluate("window.__file"))["trials"]))

    # pilot counts typed in tab 2, step 1 (replaces the pilot copy since version 3.8)
    r.click("#nav >> text=2 Sample size")
    r.fill("#pcounts", "15, 6\n15, 9\n15, 3\n15, 12")
    r.click("text=Estimate from these counts")
    r.wait_for_timeout(300)
    print("pilot:", r.inner_text("#pilot"))
    assert r.evaluate("P.power.pilot.participants") == 4 and "pilot copy" not in r.inner_text("#main").lower()
    r.click("#nav >> text=Start")
    assert r.locator("text=Make a pilot copy").count() == 0
    print("start step 3:", [l for l in r.inner_text("#main").splitlines() if l.startswith("3 Pilot")])
    shot(r, "07_pilot_counts")
    b.close()
srv.shutdown()
print("dialogs:", [d[:70] for d in dialogs])
print("ERRORS:", errors or "none")
