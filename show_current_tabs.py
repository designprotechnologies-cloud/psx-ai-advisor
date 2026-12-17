from pathlib import Path

lines = Path("app.py").read_text(encoding="utf-8").splitlines()
start = next((i for i, l in enumerate(lines) if "with tab1:" in l), 0)
end = next((i for i, l in enumerate(lines) if "with tab3:" in l), len(lines))
for idx in range(max(0, start - 3), min(len(lines), end + 3)):
    print(f"{idx + 1}: {lines[idx]}")
