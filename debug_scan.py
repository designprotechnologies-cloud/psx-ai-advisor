from pathlib import Path

p = Path("app.py")
lines = p.read_text(encoding="utf-8").splitlines()
start_t1 = next((i for i, ln in enumerate(lines) if ln.startswith("with tab1:")), -1)
start_t3 = next((i for i, ln in enumerate(lines) if ln.startswith("with tab3:")), len(lines))

print(f"Tab1 start: {start_t1 + 1}, Tab3 start: {start_t3 + 1}")
for idx in range(max(0, start_t1), min(len(lines), start_t3)):
    ln = lines[idx]
    if any(k in ln for k in ("def ", "st.button", "st.number_input", "PSX_ALL_UNIVERSE", "load_symbol_df", "score_setup", "parse_psx_company_intel", "scan_news_risk_and_catalysts")):
        print(f"{idx + 1}: {ln}")
