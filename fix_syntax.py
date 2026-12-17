import ast
from pathlib import Path

p = Path("app.py")
lines = p.read_text(encoding="utf-8").splitlines()
fixed = []

for ln in lines:
    cur = ln.replace(")))", "))")
    if "catalyst_flags" in cur and "score_setup" in cur:
        open_c = cur.count("(")
        close_c = cur.count(")")
        if close_c < open_c:
            cur = cur + (")" * (open_c - close_c))
        elif close_c > open_c:
            cur = cur.replace("))))", ")))").replace("))))", ")))")
    fixed.append(cur)

txt = "\n".join(fixed) + "\n"
ast.parse(txt)
p.write_text(txt, encoding="utf-8")
print("FIXED & SYNTAX OK!")
