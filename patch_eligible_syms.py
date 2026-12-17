import pathlib, re

p = pathlib.Path("core/fetcher.py")
src = p.read_text(encoding="utf-8", errors="ignore")

helper_code = '''
def fetch_eligible_psx_symbols() -> list[str]:
    try:
        resp = requests.get("https://dps.psx.com.pk/eligible-scrips", headers=HEADERS, timeout=20)
        resp.raise_for_status()
        found = re.findall(r"/company/([A-Z0-9\\-]{2,12})", resp.text)
        return sorted(set(s.upper().strip() for s in found if s))
    except Exception:
        return []
'''

if "def fetch_eligible_psx_symbols(" not in src:
    src = src.replace("def get_all_psx_symbols(", helper_code + "\n\ndef get_all_psx_symbols(", 1)

old_block = '''def get_all_psx_symbols(extra_symbols: list[str] | None = None) -> list[str]:
    syms = set(s.upper().strip() for s in PSX_ALL_UNIVERSE if s)
    if extra_symbols:
        syms.update(s.upper().strip() for s in extra_symbols if s)'''

new_block = '''def get_all_psx_symbols(extra_symbols: list[str] | None = None) -> list[str]:
    syms = set(s.upper().strip() for s in PSX_ALL_UNIVERSE if s)
    syms.update(fetch_eligible_psx_symbols())
    if extra_symbols:
        syms.update(s.upper().strip() for s in extra_symbols if s)'''

if old_block in src:
    src = src.replace(old_block, new_block, 1)

p.write_text(src, encoding="utf-8")
print("Patched core/fetcher.py successfully.")