import pathlib
lines = pathlib.Path("app.py").read_text(encoding="utf-8", errors="ignore").splitlines()
for idx in range(880, min(len(lines), 1010)):
    print(f"{idx+1}: {lines[idx]}")