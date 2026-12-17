import pathlib
lines = pathlib.Path("app.py").read_text(encoding="utf-8", errors="ignore").splitlines()
for idx, line in enumerate(lines, 1):
    if idx != 10 and ("PSX_ALL_UNIVERSE" in line or "KMI30_UNIVERSE" in line):
        start = max(0, idx - 2)
        end = min(len(lines), idx + 3)
        for j in range(start, end):
            print(f"{j+1}: {lines[j]}")
        print("-" * 40)