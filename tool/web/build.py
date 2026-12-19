"""Assemble the single-file browser tool from src/: python3 build.py -> ../hri_protocol_tool.html"""
import json
import pathlib

here = pathlib.Path(__file__).parent
src = here / "src"
ex = json.loads((here.parent / "example_project.json").read_text(encoding="utf-8"))
helptexts = json.loads((here.parent / "help_texts.json").read_text(encoding="utf-8"))
example = "const HELP = " + json.dumps(helptexts, ensure_ascii=False) + ";\nconst EXAMPLE_MATERIALS = " + json.dumps({"items": ex["items"], "probes": ex["probes"]}, ensure_ascii=False) + ";"
html = (src / "shell.html").read_text(encoding="utf-8")
for tag, text in [("MATHLIB", (src / "mathlib.js").read_text(encoding="utf-8")),
                  ("CORE", (src / "core.js").read_text(encoding="utf-8")),
                  ("EXAMPLE", example),
                  ("UI", (src / "ui.js").read_text(encoding="utf-8"))]:
    assert "</script" not in text.lower(), tag
    html = html.replace(f"/*{tag}*/", text, 1)
out = here.parent / "hri_protocol_tool.html"
out.write_text(html, encoding="utf-8")
print(out, round(len(html) / 1024), "KB")
