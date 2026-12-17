import ast

with open("app.py", "r", encoding="utf-8") as f:
    txt = f.read()

txt = txt.replace(
    'db_file = Path("data/psx_market.db")',
    'from pathlib import Path\n        db_file = Path("data/psx_market.db")'
)

ast.parse(txt)
with open("app.py", "w", encoding="utf-8") as f:
    f.write(txt)
print("FIXED Path IMPORT & SYNTAX OK!")
