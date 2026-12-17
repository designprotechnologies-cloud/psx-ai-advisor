import pathlib
lines = pathlib.Path("app.py").read_text(encoding="utf-8", errors="ignore").splitlines()
keys = ("universe", "symbol", "scrip", "screener", "watchlist", "selectbox", "multiselect", "scan")
for idx, line in enumerate(lines, 1):
    low = line.lower()
    if any(k in low for k in keys):
        print(f"{idx}: {line}")