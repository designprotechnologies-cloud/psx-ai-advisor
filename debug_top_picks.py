import pathlib
lines = pathlib.Path("app.py").read_text(encoding="utf-8", errors="ignore").splitlines()
print("--- LINES 1013-1036 ---")
for idx in range(1012, 1036):
    print(f"{idx+1}: {lines[idx]}")