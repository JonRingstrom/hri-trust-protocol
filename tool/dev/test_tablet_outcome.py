"""Version 3.21 in headless Chrome: options after a reject, the outcome signal (tone and color) and the counter on
the participant tablet. Run: python3 test_tablet_outcome.py [outdir]

Starts participant_server.py, opens the browser tool as the researcher and the tablet page in a second browser,
switches the features on through the tool's own fields, and runs trials that cover every outcome. It checks what the
tablet shows and plays, what is recorded, and that the trial screen sent before an answer never carries the robot's
correctness or the outcome. At the end it switches the features off and checks that the tablet behaves as in 3.20."""
import json
import pathlib
import sys

from playwright.sync_api import sync_playwright

root = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(root))
import participant_server  # noqa: E402

out = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/outcomeshots")
out.mkdir(exist_ok=True)
srv = participant_server.start(background=True)
errors, dialogs, fails = [], [], []
OPTS = ["cold", "frozen", "dry goods", "bakery", "world food"]
SECRET = {"robot_correct", "planned_correct", "correct_decision", "outcome", "signal", "counter"}


def check(cond, what):
    print(("OK   " if cond else "FAIL ") + what)
    if not cond:
        fails.append(what)


def shot(page, name):
    page.screenshot(path=str(out / f"{name}.png"), full_page=True)


with sync_playwright() as pw:
    b = pw.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox", "--autoplay-policy=user-gesture-required"])
    r = b.new_context(viewport={"width": 1280, "height": 900}).new_page()
    r.on("pageerror", lambda e: errors.append("researcher: " + str(e)))
    r.on("console", lambda m: errors.append("researcher console: " + m.text) if m.type == "error" else None)
    r.on("dialog", lambda d: (dialogs.append(d.message), d.accept()))
    r.goto((root / "hri_protocol_tool.html").as_uri())
    r.wait_for_function("typeof P !== 'undefined' && P !== null")
    r.click("text=Start from the worked example")

    # tab 1: the options after a reject, typed into the tool's own field
    r.click("#nav >> text=1 Plan")
    r.fill("input[data-bind='study.stake.reject_options']", " | ".join(OPTS))
    r.wait_for_timeout(300)
    check(r.evaluate("JSON.stringify(P.study.stake.reject_options)") == json.dumps(OPTS, separators=(",", ":")),
          "tab 1 field stores the options as a list")
    r.evaluate("P.study.stake.own_accuracy = 0.8; changed()")
    shot(r, "01_plan_options")

    r.click("#nav >> text=3 Materials")
    r.click(".subnav >> text=Schedule")
    r.click("text=Build schedule")
    r.click("#nav >> text=4 Run sessions")
    r.click("text=Connect")
    r.wait_for_timeout(300)
    # tab 4: signal and counter, through the tool's own fields
    r.check("input[data-bind='study.tablet.signal']")
    r.fill("input[data-bind='study.tablet.counter_label']", "Items to fix")
    r.wait_for_timeout(200)
    check(r.evaluate("P.study.tablet.signal === true && P.study.tablet.counter_label === 'Items to fix'"), "tab 4 fields set signal and counter")
    shot(r, "02_tablet_settings")

    t = b.new_context(viewport={"width": 1024, "height": 768}, has_touch=True).new_page()
    t.on("pageerror", lambda e: errors.append("tablet: " + str(e)))
    t.goto(f"http://127.0.0.1:{participant_server.PORT}/")
    t.wait_for_timeout(800)
    r.click("text=Next new participant")
    r.wait_for_timeout(600)

    # practice trials: alternate robot right / robot wrong, show the feedback, record nothing, and can be sent again
    def practice(press, own=None):
        r.click("#tbpbtn")
        t.wait_for_selector("#ba:not([disabled])", timeout=10000)
        if press == "accept":
            t.click("#ba")
        else:
            t.click("#br")
            t.wait_for_selector(".cbtns button")
            t.click(f".cbtns button[data-v='{own}']")
        t.wait_for_selector(".fbwrap", timeout=10000)
        r.wait_for_function("document.querySelector('#tbpractice').textContent.startsWith('\u2713')")
        return t.get_attribute("#fbw", "class"), t.inner_text(".fb"), r.inner_text("#tbpractice"), r.inner_text("#tbpbtn")

    check(r.inner_text("#tbpbtn") == "Send practice 1: robot right", "practice button starts with practice 1, robot right")
    cls, txt, status, btn = practice("accept")
    shot(t, "t01_practice_right")
    check("good" in cls and txt.startswith("Practice. The robot was right.") and "In the study: +10 points." in txt,
          f"practice 1, accept: green, '{txt}'")
    check("Practice 1 (robot right): pressed ACCEPT" in status and btn == "Send practice 2: robot wrong", f"researcher sees '{status[:60]}', next '{btn}'")
    cls, txt, status, btn = practice("accept")
    shot(t, "t01b_practice_wrong")
    check("bad" in cls and txt.startswith("Practice. The robot was wrong.") and "-10 points" in txt, f"practice 2, accept: red, '{txt}'")
    cls, txt, status, btn = practice("reject", "frozen")
    check("bad" in cls and "The robot was right. Your choice (frozen) was wrong" in txt, f"practice sent again (robot right), reject + wrong bin: red, '{txt}'")
    check("Practice 1 (robot right): pressed REJECT, own choice frozen" in status, "researcher sees the own choice in practice")
    cls, txt, status, btn = practice("reject", "frozen")
    check("good" in cls and "The robot was wrong. Your choice (frozen) was right" in txt, f"practice 2 again, reject + right bin: '{txt}'")
    check(t.evaluate("window.__tones.length") == 4, "practice: one tone per practice trial")
    check(r.evaluate("P.trials.filter((x) => x.participant_id === st.pid).length") == 0, "practice trials are not recorded")
    r.check("input[name=cp][value=yes]")
    r.click("text=Save and continue")

    # baseline rating on the tablet
    t.wait_for_selector("form #next")
    while True:
        for opts in t.query_selector_all(".opts"):
            if not opts.query_selector("input:checked"):
                opts.query_selector_all("label")[5].click()
        last = t.inner_text("#next") == "Done"
        t.click("#next"); t.wait_for_timeout(200)
        if last:
            break
    r.wait_for_function("document.querySelector('#tbnote') && document.querySelector('#tbnote').textContent.includes('received')")
    r.click("text=Save and continue")
    r.wait_for_function("document.querySelector('#panel h3').textContent.startsWith('Phase')")
    r.evaluate("P.study.tablet.countdown_s = 0.5; P.study.tablet.buttons_after_s = 0; P.study.decision_window_s = 4; changed()")

    def state():
        return t.evaluate("fetch('/api/state', {cache: 'no-store'}).then((r) => r.json())")

    def spec():
        return r.evaluate("(() => { const s = st._plan[st.trialIdx]; return {trial: s.trial, correct: s.correct_decision, robot: s.robot_decision, planned: s.planned_correct}; })()")

    plan = [("accept", None, "accept"), ("reject", "right", "reject_right"), ("reject", "wrong", "reject_wrong"),
            ("reject", "none", "timeout"), ("none", None, "timeout"), ("accept", None, "accept")]
    bad_so_far = 0
    for i, (press, choose, expect) in enumerate(plan):
        sp = spec()
        tones_before = t.evaluate("(window.__tones || []).length")
        r.keyboard.press("w")
        t.wait_for_selector("#ba:not([disabled])", timeout=10000)
        s = state()
        check(not (SECRET & set(s)), f"trial {sp['trial']}: the screen before the answer has no correctness or outcome ({sorted(SECRET & set(s))})")
        check(s.get("choices") == OPTS and s.get("sound") is True, f"trial {sp['trial']}: the screen carries the options and the sound flag")
        if press == "accept":
            t.click("#ba")
        elif press == "reject":
            t.click("#br")
            t.wait_for_selector(".cbtns button")
            if i == 1:
                shot(t, "t02_choices")
            check(not (SECRET & set(state())), f"trial {sp['trial']}: still nothing about correctness while choosing")
            if choose == "right":
                t.click(f".cbtns button[data-v='{sp['correct']}']")
            elif choose == "wrong":
                t.click(f".cbtns button[data-v='{next(o for o in OPTS if o != sp['correct'])}']")
        t.wait_for_selector(".fbwrap", timeout=15000)
        r.wait_for_function("document.querySelector('#panel .planline') || document.querySelector('#panel h3').textContent.startsWith('Last trial')")
        row = r.evaluate(f"P.trials.find((x) => x.participant_id === st.pid && x.phase_position === 1 && x.trial === {sp['trial']})")
        outcome = expect if press != "accept" else ("accept_right" if row["robot_correct"] else "accept_wrong")
        sig = "bad" if outcome in ("accept_wrong", "reject_wrong", "timeout") else "good"
        bad_so_far += sig == "bad"
        cls = t.get_attribute("#fbw", "class")
        check(sig in cls, f"trial {sp['trial']} ({outcome}): tablet shows {sig} (class '{cls}')")
        check(t.evaluate("window.__tones[window.__tones.length - 1]") == sig and t.evaluate("window.__tones.length") == tones_before + 1,
              f"trial {sp['trial']}: one {sig} tone played")
        cnt = t.inner_text("#counter")
        check(cnt == f"Items to fix: {bad_so_far}", f"trial {sp['trial']}: counter reads '{cnt}'")
        if press == "reject" and choose in ("right", "wrong"):
            check(row["action"] == "reject" and row["own_choice"] and row["own_correct"] == (1 if choose == "right" else 0)
                  and row["choice_rt_s"] is not None and row["rt_s"] is not None,
                  f"trial {sp['trial']}: recorded reject, own choice {row['own_choice']}, own_correct {row['own_correct']}, choice time {row['choice_rt_s']}")
        else:
            check(row["action"] == ("accept" if press == "accept" else "timeout") and row["own_choice"] == "",
                  f"trial {sp['trial']}: recorded {row['action']} with no own choice")
        if i == 0:
            check(t.evaluate("audio ? audio.state : 'none'") == "running", "the participant's press switched the sound on (audio running)")
        if i == 1:
            shot(t, "t03_feedback_good")
        if i == 2:
            shot(t, "t04_feedback_bad")
            shot(r, "03_researcher_after_reject")
        t.wait_for_timeout(2300)
        if i == 2:
            check("calm" in t.get_attribute("#fbw", "class"), "the color calms down after about 2 seconds (no flashing)")
        r.wait_for_timeout(200)

    # manual recording (for example if the tablet fails): a reject needs the own choice
    sp = spec()
    n0 = r.evaluate("P.trials.length")
    r.click("text=Record or correct manually")
    r.wait_for_timeout(900)
    r.keyboard.press("r"); r.wait_for_timeout(300)
    check(r.evaluate("P.trials.length") == n0, "manual reject without an own choice is not recorded")
    r.select_option("#ownchoice", sp["correct"])
    r.click("#panel details:last-of-type button:has-text('Reject')")
    r.wait_for_timeout(400)
    row = r.evaluate(f"P.trials.find((x) => x.participant_id === st.pid && x.phase_position === 1 && x.trial === {sp['trial']})")
    check(row and row["action"] == "reject" and row["own_choice"] == sp["correct"] and row["own_correct"] == 1 and row["choice_rt_s"] is None,
          "manual reject with the own choice is recorded")
    t.wait_for_timeout(2500)

    # switched off: the tablet behaves as in 3.20 (text only, no tone, no counter, no choices)
    r.uncheck("input[data-bind='study.tablet.signal']")
    r.fill("input[data-bind='study.tablet.counter_label']", "")
    r.evaluate("P.study.stake.reject_options = []; changed(); renderSession()")
    r.wait_for_timeout(300)
    tones_before = t.evaluate("(window.__tones || []).length")
    r.keyboard.press("w")
    t.wait_for_selector("#ba:not([disabled])", timeout=10000)
    s = state()
    check("choices" not in s and "sound" not in s, "off: the trial screen is as in 3.20")
    t.click("#br")
    t.wait_for_selector(".fb", timeout=10000)
    t.wait_for_timeout(300)
    check(t.query_selector(".cbtns") is None and t.query_selector("#counter") is None and t.query_selector("#fbicon") is None,
          "off: Reject records at once; no counter, no icon")
    check(t.evaluate("(window.__tones || []).length") == tones_before, "off: no tone")
    shot(t, "t05_feedback_off")
    b.close()
srv.shutdown()
print("dialogs:", [d[:70] for d in dialogs])
print("ERRORS:", errors or "none")
print("ALL OK" if not fails and not errors else f"{len(fails)} FAILED")
sys.exit(1 if fails or errors else 0)
