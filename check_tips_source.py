import pathlib
lines = pathlib.Path("app.py").read_text(encoding="utf-8", errors="ignore").splitlines()
for idx in range(790, min(len(lines), 1270)):
    line = lines[idx]
    if any(k in line for k in ("def ", "st.tabs", "st.header", "st.subheader", "scan_high_upside", "_scan_psx", "ai_recommendations", "prompt", "ollama", "openrouter")):
        print(f"{idx+1}: {line}")