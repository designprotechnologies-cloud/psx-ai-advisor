import pathlib
lines = pathlib.Path("app.py").read_text(encoding="utf-8", errors="ignore").splitlines()
for idx in range(1009, min(len(lines), 1175)):
    line = lines[idx]
    if any(k in line for k in ("all_rows", "results", "sort", "score", "session_state", "top", "upside", "items")):
        print(f"{idx+1}: {line}")