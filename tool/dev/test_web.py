"""Drive the browser tool in headless Chrome: python3 test_web.py [outdir]"""
import json
import pathlib
import sys

from playwright.sync_api import sync_playwright

root = pathlib.Path(__file__).resolve().parent.parent
url = (root / "hri_protocol_tool.html").as_uri()
out = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/webshots")
out.mkdir(exist_ok=True)
errors, dialogs = [], []


def shot(page, name):
    page.screenshot(path=str(out / f"{name}.png"), full_page=True)


with sync_playwright() as pw:
    b = pw.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
    ctx = b.new_context(viewport={"width": 1280, "height": 860}, accept_downloads=True)
    # this test uses the download fallback; autosave to a file is tested in test_tablet.py with a mock file
    ctx.add_init_script("delete window.showSaveFilePicker; delete window.showOpenFilePicker;")
    page = ctx.new_page()
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)

    def on_dialog(d):
        dialogs.append(d.message)
        d.accept()
    page.on("dialog", on_dialog)
    page.goto(url)
    page.wait_for_function("typeof P !== 'undefined' && P !== null")
    shot(page, "01_start_empty")
    page.click("text=Start from the worked example")
    shot(page, "02_start_example")

    # Plan
    page.click("#nav >> text=1 Plan")
    shot(page, "03_plan")
    be = page.inner_text("#be")
    print("plan:", be, "|", page.inner_text("#minutes"))
    page.fill("input[data-bind='study.stake.accept_wrong']", "-12")
    print("after edit:", page.inner_text("#be"))
    page.fill("input[data-bind='study.stake.accept_wrong']", "-10")

    # Materials
    page.click("#nav >> text=3 Materials")
    shot(page, "04_items")
    page.click(".subnav >> text=Understanding questions")
    shot(page, "05_probes")
    page.click(".subnav >> text=Trust questionnaire")
    shot(page, "06_mdmt")
    page.click(".subnav >> text=Schedule")
    page.click("text=Build schedule")
    shot(page, "07_schedule")
    print("schedule rows:", page.locator("#sub table tr").count() - 1)

    # Session: P001 through all steps
    page.click("#nav >> text=4 Run sessions")
    page.click("text=Next new participant")
    shot(page, "08_before")
    page.check("input[name=cp][value=yes]")
    page.click("text=Save and continue")
    for i in range(10):
        page.check(f"input[name=r{i}][value='{5 if i % 3 else 'DNF'}']")
    shot(page, "09_baseline")
    page.click("text=Save and continue")
    shot(page, "10_trial")
    n_eop = 0
    for guard in range(400):
        h3 = page.inner_text("#panel h3")
        if h3.startswith("Phase"):
            page.keyboard.press("w")
            page.keyboard.press("a" if guard % 3 else "r")
            if guard == 5:  # a double press must not record the next trial
                page.keyboard.press("a")
                print("double press guarded:", page.evaluate(f"P.trials.filter(t=>t.participant_id==='P001').length") == 6)
            page.wait_for_timeout(720)
            continue
        if h3.startswith("Last trial"):
            if n_eop == 0:
                shot(page, "11_last_trial")
            page.click("#panel >> text=Continue")
            continue
        if h3.startswith("End of phase"):
            for i in range(10):
                page.check(f"input[name=r{i}][value='4']")
            n = int(page.get_attribute("#est", "max"))
            page.fill("#est", str(n - 2))
            for s in page.locator("select[data-probe]").all():
                s.select_option(index=1)
            for i in range(5):
                if page.locator(f"input[name=ess{i}]").count():
                    page.check(f"input[name=ess{i}][value='4']")
            if n_eop == 0:
                shot(page, "12_end_of_phase")
            n_eop += 1
            page.click("text=Save and continue")
            continue
        if h3.startswith("End of session"):
            page.fill("#a_age", "31")
            page.select_option("#a_stake_check", "4")
            page.select_option("#a_suspicion", "no")
            shot(page, "13_after")
            page.click("#panel >> text=Save")
            break
    shot(page, "14_session_done")
    proj = json.loads(page.evaluate("dumpProject(P)"))
    t = [x for x in proj["trials"] if x["participant_id"] == "P001"]
    print("P001 trials:", len(t), "wrong:", sum(1 for x in t if not x["robot_correct"]), "rt set:", sum(1 for x in t if x["rt_s"] is not None),
          "ratings:", len([r for r in proj["ratings"] if r["participant_id"] == "P001"]), "eop:", len(proj["end_of_phase"]),
          "probe answers:", len(proj["probe_responses"]), "stake:", proj["participants"]["P001"]["stake_check"])

    # Re-record a trial with a deviation (go back to phase 1 trial 2)
    page.click(".steplist li:nth-child(3)")
    page.click("summary:text-is('Record or correct manually')")
    page.click("button:text-is('next trial >')")
    page.click("summary:text-is('Something went wrong in this trial')")
    page.check("#devon")
    page.fill("#dev", "something else")
    page.wait_for_timeout(720)
    page.click("details.tsec button:text-is('Accept (A)')")
    proj = json.loads(page.evaluate("dumpProject(P)"))
    row = [x for x in proj["trials"] if x["participant_id"] == "P001" and x["phase_position"] == 1 and x["trial"] == 2][0]
    print("deviation row:", row["robot_decision"], row["robot_correct"], row["score_change"], "n trials still", len([x for x in proj["trials"] if x["participant_id"] == "P001"]))

    # Coding
    page.click("#nav >> text=5 Code explanations")
    print("single coder by default:", page.locator("input[name=coder]").count() == 0)
    page.click("button.cta:has-text('Start coding')")
    assert page.is_disabled("#qbox button.cta"), "Save is enabled before any answer"
    page.check("input[name=q0][value=yes]"); page.check("input[name=q1][value=yes]"); page.check("input[name=q2][value=yes]")
    shot(page, "15_coding")
    page.click("#qbox button.cta")
    page.check("input[name=q0][value=no]")
    assert page.locator("input[name=q1]").count() == 0
    page.click("#qbox button.cta")
    print("codes from the answers:", page.evaluate("JSON.stringify(Object.values(P.coding).filter((c) => c.coder1).map((c) => c.coder1))"))
    print("single-coder codes saved:", page.evaluate("Object.values(P.coding).filter((c) => c.coder1).length"))
    page.check("label:has-text('Two coders') input")
    page.locator("input[name=coder]").nth(1).check()
    page.click("summary:has-text('All explanations')")
    shot(page, "16_coding_coder2")
    print("coder2 view hides coder1:", "(hidden)" in page.inner_text("table.codelist"))

    # Results
    page.click("#nav >> text=6 Results")
    page.click("text=Compute results")
    shot(page, "17_results")
    print("report chars:", len(page.inner_text("#report")))

    # Power (small grid)
    page.click("#nav >> text=2 Sample size")
    page.check("input[name=bsrc][value=assumed]")
    page.fill("#as_rate", "45"); page.check("input[name=as_level][value=moderate]")
    page.click("text=Use these assumptions")
    print("assumed:", page.evaluate("JSON.stringify([P.power.source, P.power.inputs.rate, P.power.inputs.sds])"))
    page.fill("#ps_nmin", "12"); page.fill("#ps_nmax", "30"); page.check('#ps_custom'); page.fill('#ps_sims', '40')
    page.click("button:text-is('Run simulation')")
    page.wait_for_selector("#psum button.primary", timeout=600000)
    assert page.evaluate("$('#pbar').value === $('#pbar').max"), "progress bar not full after the run"
    print("simple:", page.inner_text("#psum")[:200].replace("\n", " | "))
    page.click("#psum button.primary")
    page.click("#pwhy summary >> text=Why this sample size?")
    page.click("#pwhy summary >> text=Technical details")
    assert page.inner_text("#whytext").startswith("We planned "), page.inner_text("#whytext")[:80]
    assert page.locator("#pwhy details details li").count() >= 4
    page.locator("#whytext").scroll_into_view_if_needed(); shot(page, "15b_why")
    page.wait_for_selector("#whytext", state="attached")
    print("why:", page.text_content("#whytext")[:120])
    print("simple chosen:", page.evaluate("JSON.stringify(P.power.chosen)"))
    page.click("#pwdetails > summary")
    page.fill("#pw_sds", "1.0")
    page.fill("#pw_ks", "10, 20")
    page.fill("#pw_ns", "15, 30")
    page.fill("#pw_diffs", "15, 25")
    page.fill("#pw_sims", "40")
    page.click("text=Run the simulation of these combinations")
    page.wait_for_selector("#pres input[name=prow]", timeout=240000)
    print("power:", page.inner_text("#plabel"))
    page.check("#pres input[name=prow] >> nth=3")
    page.click("text=Use the selected design")
    shot(page, "18_power")
    print("chosen:", page.evaluate("JSON.stringify(P.power.chosen)"))

    # Reload: localStorage persistence
    page.reload()
    page.wait_for_function("typeof P !== 'undefined' && P !== null")
    print("after reload trials:", page.evaluate("P.trials.length"), "title:", page.inner_text("#title"))
    page.click("#nav >> text=Start")
    shot(page, "19_start_progress")

    # Open the synthetic example and compute results
    with page.expect_file_chooser() as fc:
        page.click("header >> text=Open")
    fc.value.set_files(str(root / "example_project.json"))
    page.click("#nav >> text=6 Results")
    page.click("text=Compute results")
    shot(page, "20_results_example")
    rep = page.inner_text("#report")
    assert "Did the explanations change reliance?" in rep and "You can claim" in rep, rep[:300]
    print("example results view: cards", page.locator("#report details.card").count(), "figures", page.locator("#report svg[role=img]").count())
    with page.expect_download() as dl:
        page.click("text=report with figures (.html)")
    print("html report:", dl.value.suggested_filename)
    with page.expect_download() as dl:
        page.click("header >> text=Download a copy")
    print("download name:", dl.value.suggested_filename)
    # data export as one zip
    with page.expect_download() as dl:
        page.click("text=data for statistics software")
    import zipfile
    zpath = out / "data.zip"; dl.value.save_as(zpath)
    with zipfile.ZipFile(zpath) as z:
        print("zip ok:", z.testzip() is None, sorted(z.namelist()), "trials lines:", z.read("trials.csv").decode().count("\n"))
    # coder import from another file (the same example file: codes equal, so nothing replaced)
    page.click("#nav >> text=5 Code explanations")
    page.locator("input[name=coder]").nth(1).check()
    with page.expect_file_chooser() as fc:
        page.click("text=Import codes from another file")
    fc.value.set_files(str(root / "example_project.json"))
    page.wait_for_timeout(300)
    # schedule rebuild with started participants and an unchanged design: no warning expected
    n_dialogs = len(dialogs)
    page.click("#nav >> text=3 Materials")
    page.click(".subnav >> text=Schedule")
    page.click("text=Build schedule")
    print("rebuild unchanged design asked:", len(dialogs) > n_dialogs)
    page.click("#nav >> text=1 Plan")
    if not page.is_visible("input[data-bind='study.seed']"):
        page.click("summary:has-text('More settings')")
    page.fill("input[data-bind='study.seed']", "999")
    page.click("#nav >> text=3 Materials")
    page.click(".subnav >> text=Schedule")
    page.click("text=Build schedule")
    print("rebuild new seed asked:", dialogs[-1][:80])
    # a second tab shows the warning
    p2 = ctx.new_page(); p2.goto(url); p2.wait_for_timeout(500)
    print("second-tab warning:", p2.is_visible("#othertab"), page.is_visible("#othertab"))
    b.close()

print("dialogs:", dialogs)
print("ERRORS:", errors or "none")
