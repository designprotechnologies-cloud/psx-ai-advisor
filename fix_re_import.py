import ast
from pathlib import Path

app_path = Path("app.py")
txt = app_path.read_text(encoding="utf-8")

target = '            for sc_u, line_u in up_candidates[:5]:\n                m_u = re.match('
replacement = '            import re\n            for sc_u, line_u in up_candidates[:5]:\n                m_u = re.match('

if target not in txt:
    raise RuntimeError("Could not find target line around line 1044 in app.py")

fixed = txt.replace(target, replacement, 1)
ast.parse(fixed)
app_path.write_text(fixed, encoding="utf-8")
print("FIXED NameError ('import re' added) & SYNTAX OK!")
