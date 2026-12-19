# Evaluation Protocol for Trust and Robot Explanations in Human-Robot Collaboration

Manual, printable forms, and study tool that accompany the paper

> J. Ringstrom, A. S. Varde, and J. Heredia. *What Does a Trust Measure Show? Requirements and an Evaluation Protocol for Trust and Robot Explanations in Human-Robot Collaboration.* University of Southern Denmark. Under review; the full citation will be added here once the paper is published.

The paper derives six requirements (R1 to R6) that a study must meet to support claims about trust, reliance, and robot explanations, and specifies a protocol that meets all six. This repository turns that protocol into steps: a manual, forms for every step done on paper, and a study tool that plans the study, runs the sessions, and computes every measure.

The protocol has not yet been run by its authors. All example data in this repository are synthetic.

## Contents

| File | What it is for |
|---|---|
| `manual.pdf` | The manual (40 pages). Part A is all you need to run a study; Part B is the reference; Part C has the traceability tables, the points where the manual interprets the paper, and the data format. |
| `manual.tex` | Source of the manual. |
| `forms.pdf`, `forms.tex` | Printable forms (10 pages): session script, trust rating forms A and B, end-of-phase and end-of-session questionnaires, log-match codebook, and trial sheet. Edit `forms.tex` to insert the wording of your study. |
| `tool/hri_protocol_tool.html` | The study tool as one web page. It runs offline in a current browser (Chrome, Edge, Firefox, Safari) and sends nothing over the internet. |
| `tool/python/app.py` | The same tool as a desktop program. It opens the same project files. |
| `tool/participant_server.py` | Optional: shows the participant's screen on a tablet (manual, Section B5.3). |
| `tool/example_project.json` | A complete synthetic study with 90 invented participants, to try every tab. |
| `tool/example_project_uncoded.json` | The same study with no explanation coded yet, to try tab 5 from the start. |
| `tool/help_texts.json` | The help texts shown by both versions of the tool. |
| `tool/web/` | Source of the browser version. `python3 build.py` (run in `tool/web/`) rebuilds `hri_protocol_tool.html`. |
| `tool/dev/` | Tests, and the scripts that build the example project and the reference data for the tests. |

## Quick start

**To see how the protocol works without running a study**, read Part A of the manual (Sections A1 to A5), the worked example (Section B9), and the points where the manual interprets or extends the paper (Section C2).

**To try the tool**, open `tool/hri_protocol_tool.html` in a browser, press *Open project file*, and choose `tool/example_project.json`. Tab 6 shows the results report.

**To use the desktop version**, install Python 3.9 or later with numpy and scipy, then run it from the `tool/python/` folder:

```
pip install numpy scipy
python app.py
```

The participant tablet server (`tool/participant_server.py`) needs Python 3.9 or later and nothing else.

## Tests

Run from the `tool/` folder:

| Command | What it checks | Needs |
|---|---|---|
| `python dev/test_core.py` | The Python core (planning, schedule, analysis, project file) | numpy, scipy |
| `python dev/test_stats.py` | Power simulation and pilot estimate against known statistical answers (takes several minutes) | numpy, scipy |
| `python dev/test_three_phases.py` | A three-phase study end to end | numpy, scipy |
| `node dev/test_parity.js` | The browser core gives the same results as the Python core | Node.js |
| `python dev/test_web.py`, `python dev/test_tablet*.py` | The browser tool and the participant tablet in headless Chrome | Playwright with Chromium |
| `xvfb-run python dev/test_ui_*.py` | The desktop interface, driven like a user | Tkinter, Xvfb (Linux) |

## Version

Manual version 3.23, forms version 3.6. This is the first public release. Compared with the version submitted for review, it names the authors, addresses all readers instead of reviewers, uses US spelling throughout, and fixes the layout of the manual's file table.

## How to cite

Until the paper is published, please cite this repository. GitHub's *Cite this repository* button uses the information in `CITATION.cff`.

## License

A license has not yet been chosen. Until one is added, you may read and cite these materials; any other reuse needs permission from the authors.

## Contact

Jon Ringstrom, University of Southern Denmark, jonr@mmmi.sdu.dk
