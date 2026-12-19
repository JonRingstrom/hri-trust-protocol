"""Version 3.22 in headless Chrome: the participant tablet reads its text aloud. Run: python3 test_tablet_read_aloud.py [outdir]

Part 1 drives the tablet page directly (the researcher's state is posted to participant_server.py from this computer)
and checks the speaker button, what is read and when, that reading stops when switched off, that the choice is
remembered, the "always" and "off" modes, and the read_aloud flag in the answers.
Part 2 runs the browser tool as the researcher: the mode is chosen in tab 4's own field, a practice trial and real
trials run on the tablet, and the recorded rows carry read_aloud 1 or 0.
The browser's voice is replaced by a recorder, so the test checks what would be spoken, in which language."""
import json
import pathlib
import sys
import urllib.request

from playwright.sync_api import sync_playwright

root = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(root))
import participant_server  # noqa: E402

out = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/readaloudshots")
out.mkdir(exist_ok=True)
srv = participant_server.start(background=True)
BASE = f"http://127.0.0.1:{participant_server.PORT}"
errors, fails = [], []

FAKE_VOICE = """
(() => {
  window.__said = []; window.__cancels = 0;
  class U { constructor(t) { this.text = t; this.lang = ""; this.voice = null; this.volume = 1; this.rate = 1; } }
  window.SpeechSynthesisUtterance = U;
  const voices = [{ name: "Test Danish", lang: "da-DK", localService: true }, { name: "Test English", lang: "en-US", localService: true }];
  const fake = { speak: (u) => window.__said.push({ text: u.text, lang: u.lang, volume: u.volume, voice: u.voice && u.voice.name }),
    cancel: () => { window.__cancels++; }, getVoices: () => voices, onvoiceschanged: null };
  Object.defineProperty(window, "speechSynthesis", { value: fake, configurable: true });
})();
"""


def check(cond, what):
    print(("OK   " if cond else "FAIL ") + what)
    if not cond:
        fails.append(what)


def post_state(st):
    req = urllib.request.Request(BASE + "/api/state", data=json.dumps(st).encode(), method="POST",
                                 headers={"Content-Type": "application/json"})
    return json.loads(urllib.request.urlopen(req).read())["seq"]


def last_event():
    evs = json.loads(urllib.request.urlopen(BASE + "/api/events?after=0").read())
    return evs[-1] if evs else None


def trial(tid, mode, run=1):
    st = {"screen": "trial", "trial_id": tid, "buttons": True, "labels": ["Accept", "Reject"], "window_s": 30,
          "countdown_s": 0.3, "buttons_after_s": 0, "decision": "The robot's decision: Metal",
          "explanation": "A tin is metal, so it goes in the metal bin.", "wait_text": "", "run": run}
    if mode != "off":
        st["read_aloud"] = mode
    return st


def feedback(text, mode):
    st = {"screen": "feedback", "text": text, "signal": "good", "counter": {"label": "Items to fix", "value": 0}}
    if mode != "off":
        st["read_aloud"] = mode
    return st


def spoken(t):
    return [s["text"] for s in t.evaluate("window.__said") if s["volume"] != 0]


with sync_playwright() as pw:
    b = pw.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
    ctx = b.new_context(viewport={"width": 1024, "height": 768}, has_touch=True)
    ctx.add_init_script(FAKE_VOICE)
    t = ctx.new_page()
    t.on("pageerror", lambda e: errors.append("tablet: " + str(e)))

    # ---------------- part 1: the tablet page alone
    post_state({"screen": "wait", "text": "Please wait."})
    t.goto(BASE + "/")
    t.wait_for_timeout(700)
    check(not t.is_visible("#spk"), "no speaker button before the researcher turns reading aloud on")

    # mode off: no button, nothing read, no read_aloud flag in the answer
    post_state(trial("off:1", "off"))
    t.wait_for_selector("#ba:not([disabled])", timeout=5000)
    check(not t.is_visible("#spk") and spoken(t) == [], "mode off: no button and nothing read")
    t.click("#ba"); t.wait_for_timeout(400)
    ev = last_event()
    check(ev["trial_id"] == "off:1" and "read_aloud" not in ev, f"mode off: the answer has no read_aloud flag ({ev})")

    # participant's choice: button visible in the top right, starts off, nothing read until pressed
    post_state(trial("ch:1", "choice"))
    t.wait_for_selector("#ba:not([disabled])", timeout=5000)
    box = t.locator("#spk").bounding_box()
    check(t.is_visible("#spk") and box["y"] < 40 and box["x"] + box["width"] > 1024 - 40,
          f"mode choice: speaker button visible in the top right corner ({box})")
    check(t.get_attribute("#spk", "aria-pressed") == "false" and "off" in t.inner_text("#spk").lower(), "the button starts off")
    check(spoken(t) == [], "off: the trial is not read")
    t.screenshot(path=str(out / "t01_choice_off.png"))
    t.click("#spk")
    check(t.get_attribute("#spk", "aria-pressed") == "true" and "on" in t.inner_text("#spk").lower(), "pressing the button turns reading on")
    s = spoken(t)
    check(s == ["The robot's decision: Metal. A tin is metal, so it goes in the metal bin."],
          f"turning it on reads the trial on screen now: {s}")
    said = t.evaluate("window.__said")
    check(said[-1]["lang"] == "en-US" and said[-1]["voice"] == "Test English", f"English voice chosen, not the first voice ({said[-1]})")
    t.screenshot(path=str(out / "t02_choice_on.png"))
    t.click("#ba"); t.wait_for_timeout(400)
    ev = last_event()
    check(ev["trial_id"] == "ch:1" and ev.get("read_aloud") is True, f"the answer records read_aloud true ({ev.get('read_aloud')})")

    # feedback is read after the tone
    post_state(feedback("The robot was right. +10 points. Total: 10.", "choice"))
    t.wait_for_selector(".fbwrap", timeout=5000)
    t.wait_for_timeout(700)
    check(spoken(t)[-1] == "The robot was right. +10 points. Total: 10. Items to fix: 0.", f"feedback read with the counter: {spoken(t)[-1]}")

    # the next trial is read once when it appears (not again on a repeated state)
    n0 = len(spoken(t))
    post_state(trial("ch:2", "choice"))
    t.wait_for_selector("#ba:not([disabled])", timeout=5000)
    t.wait_for_timeout(300)
    check(len(spoken(t)) == n0 + 1 and spoken(t)[-1].startswith("The robot's decision"), "a new trial is read when it appears")
    post_state(trial("ch:2", "choice"))
    t.wait_for_timeout(600)
    check(len(spoken(t)) == n0 + 1, "the same trial sent again is not read twice")

    # switched off mid-trial: speech stops, the answer records read_aloud false
    c0 = t.evaluate("window.__cancels")
    t.click("#spk")
    check(t.evaluate("window.__cancels") > c0 and t.get_attribute("#spk", "aria-pressed") == "false", "turning it off stops the voice at once")
    t.click("#br"); t.wait_for_timeout(400)
    ev = last_event()
    check(ev["trial_id"] == "ch:2" and ev.get("read_aloud") is False, f"the answer records read_aloud false ({ev.get('read_aloud')})")
    n1 = len(spoken(t))
    post_state(feedback("The robot was wrong. -10 points.", "choice"))
    t.wait_for_selector(".fbwrap", timeout=5000); t.wait_for_timeout(700)
    check(len(spoken(t)) == n1, "off: feedback is not read")

    # the choice is remembered after a reload
    t.click("#spk")
    t.reload(); t.wait_for_timeout(900)
    check(t.get_attribute("#spk", "aria-pressed") == "true", "the participant's choice is remembered after a reload")

    # questionnaires: speech stops, the button stays
    c0 = t.evaluate("window.__cancels")
    post_state({"screen": "form", "form_id": "x:rating:0", "pages": [{"kind": "estimate", "title": "T", "n": 5, "question": "How many?"}]})
    t.wait_for_selector("form #next", timeout=5000)
    check(t.evaluate("window.__cancels") > c0 and t.is_visible("#spk"), "a questionnaire stops the voice; the button stays")

    # always: no button, read without a press, the answer records read_aloud true
    t.click("#spk")   # participant had it off; "always" overrides
    post_state(trial("al:1", "always"))
    t.wait_for_selector("#ba:not([disabled])", timeout=5000)
    t.wait_for_timeout(300)
    check(not t.is_visible("#spk"), "mode always: no button")
    check(spoken(t)[-1].startswith("The robot's decision: Metal"), "mode always: the trial is read")
    t.click("#ba"); t.wait_for_timeout(400)
    check(last_event().get("read_aloud") is True, "mode always: the answer records read_aloud true")

    # back to off: nothing read, button gone
    n2 = len(spoken(t))
    post_state(trial("off:2", "off"))
    t.wait_for_selector("#ba:not([disabled])", timeout=5000); t.wait_for_timeout(300)
    check(not t.is_visible("#spk") and len(spoken(t)) == n2, "back to off: no button, nothing read")
    t.click("#ba"); t.wait_for_timeout(300)

    # ---------------- part 2: the researcher's tool sets the mode and records the flag
    r = b.new_context(viewport={"width": 1280, "height": 900}).new_page()
    r.on("pageerror", lambda e: errors.append("researcher: " + str(e)))
    r.on("dialog", lambda d: d.accept())
    r.goto((root / "hri_protocol_tool.html").as_uri())
    r.wait_for_function("typeof P !== 'undefined' && P !== null")
    r.click("text=Start from the worked example")
    r.click("#nav >> text=3 Materials")
    r.click(".subnav >> text=Schedule")
    r.click("text=Build schedule")
    r.click("#nav >> text=4 Run sessions")
    r.click("text=Connect")
    r.wait_for_timeout(300)
    check(r.input_value("#tbread") == "off", "tab 4: read aloud starts off")
    r.select_option("#tbread", "choice")
    r.wait_for_timeout(200)
    check(r.evaluate("P.study.tablet.read_aloud") == "choice", "tab 4 field sets read aloud to the participant's choice")
    r.screenshot(path=str(out / "r01_setting.png"))
    t.evaluate("localStorage.setItem('hri_read_aloud', 'off')")
    t.reload(); t.wait_for_timeout(800)
    r.click("text=Next new participant")
    r.wait_for_timeout(600)

    # practice trial: button shows; turned on, the practice text and its feedback are read
    r.click("#tbpbtn")
    t.wait_for_selector("#ba:not([disabled])", timeout=10000)
    check(t.is_visible("#spk"), "practice: the speaker button is shown")
    t.click("#spk")
    check(spoken(t)[-1].startswith("Practice. The robot's decision"), f"practice trial read: {spoken(t)[-1][:60]}")
    t.click("#ba")
    t.wait_for_selector(".fbwrap", timeout=10000); t.wait_for_timeout(700)
    check(spoken(t)[-1].startswith("Practice. The robot was right."), f"practice feedback read: {spoken(t)[-1][:60]}")
    r.check("input[name=cp][value=yes]")
    r.click("text=Save and continue")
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
    r.evaluate("P.study.tablet.countdown_s = 0.3; P.study.decision_window_s = 6; changed()")

    def run_trial(spk_on):
        sp = r.evaluate("st._plan[st.trialIdx].trial")
        r.keyboard.press("w")
        t.wait_for_selector("#ba:not([disabled])", timeout=10000)
        if (t.get_attribute("#spk", "aria-pressed") == "true") != spk_on:
            t.click("#spk")
        t.click("#ba")
        t.wait_for_selector(".fbwrap", timeout=15000)
        r.wait_for_function(f"P.trials.some((x) => x.participant_id === st.pid && x.phase_position === 1 && x.trial === {sp})")
        t.wait_for_timeout(2400)
        return r.evaluate(f"P.trials.find((x) => x.participant_id === st.pid && x.phase_position === 1 && x.trial === {sp})")

    row = run_trial(True)
    check(row["read_aloud"] == 1, f"recorded row: read_aloud 1 when it was on ({row['read_aloud']})")
    check(spoken(t)[-1].startswith("The robot was"), "the feedback after a real trial is read")
    row = run_trial(False)
    check(row["read_aloud"] == 0, f"recorded row: read_aloud 0 when it was off ({row['read_aloud']})")
    hdr = r.evaluate("exportTables(P)['trials.csv'].split('\\n')[0]")
    check("read_aloud" in hdr.split(","), "trials.csv has a read_aloud column")
    t.screenshot(path=str(out / "t03_tool_feedback.png"))
    b.close()

srv.shutdown()
check(not errors, "no page errors " + "; ".join(errors[:3]))
print(f"{len(fails)} FAILED" if fails else "ALL OK")
sys.exit(1 if fails else 0)
