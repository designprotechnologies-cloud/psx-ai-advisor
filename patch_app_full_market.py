import pathlib

p = pathlib.Path("app.py")
src = p.read_text(encoding="utf-8", errors="ignore")

src = src.replace(
    "from core.fetcher import PSX_ALL_UNIVERSE, KMI30_UNIVERSE, fetch_symbol_history, load_symbol_df",
    "from core.fetcher import get_all_psx_symbols, fetch_symbol_history, load_symbol_df",
    1
)
src = src.replace("def _scan_psx_market_direct(max_n=80, live_verify_top=8):", "def _scan_psx_market_direct(max_n=600, live_verify_top=12):")
src = src.replace("_scan_psx_market_direct(max_n=80)", "_scan_psx_market_direct(max_n=600)")

p.write_text(src, encoding="utf-8")
print("Updated app.py to scan full 575+ PSX universe.")