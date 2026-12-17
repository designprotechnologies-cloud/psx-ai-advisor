import re
import sqlite3
import urllib.request
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor

DB_PATH = "data/psx_market.db"
TARGET_SYMS = [
    "JSML", "NESTLE", "KSTMNC", "ASHT", "IDEAL", "UCAPM",
    "FILNC", "FSWLNC", "BPL", "LEUL", "AHTM", "EWIC",
    "HUBC", "OGDC", "MARI", "SYS", "MEBL", "LUCK", "FFC", "EFERT",
    "ENGRO", "PSO", "PPL", "MLCF", "DGKC", "FCCL", "CHCC", "PIOC",
    "ISL", "INIL", "SEARL", "HALEON", "ATRL", "PRL", "CNERGY", "SNGP",
    "SSGC", "KEL", "TRG", "NETSOL", "PAEL", "BAFL", "HBL", "UBL", "MCB"
]

def fetch_company(sym):
    url = f"https://dps.psx.com.pk/company/{sym}"
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"},
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            html = resp.read().decode("utf-8", errors="ignore")

        m_price = re.search(r'class="quote__close"[^>]*>\s*Rs\.\s*([0-9,]+(?:\.[0-9]+)?)', html, re.I)
        if not m_price:
            m_price = re.search(r'Rs\.\s*([0-9,]+\.[0-9]{2})', html)
        if not m_price:
            return sym, None
        close_px = float(m_price.group(1).replace(",", ""))

        m_ldcp = re.search(r'LDCP</div>\s*<div[^>]*>\s*([0-9,]+(?:\.[0-9]+)?)', html, re.I)
        ldcp_px = float(m_ldcp.group(1).replace(",", "")) if m_ldcp else close_px

        m_vol = re.search(r'VOLUME</div>\s*<div[^>]*>\s*([0-9,]+)', html, re.I)
        vol = int(float(m_vol.group(1).replace(",", ""))) if m_vol else 0

        m_date = re.search(r'As of\s+([A-Za-z]+,\s+[A-Za-z]+\s+\d+,\s+\d{4})', html)
        dt_str = datetime.now().strftime("%Y-%m-%d")
        if m_date:
            try:
                dt_str = datetime.strptime(m_date.group(1), "%a, %b %d, %Y").strftime("%Y-%m-%d")
            except Exception:
                pass

        return sym, (dt_str, ldcp_px, close_px, vol)
    except Exception:
        return sym, None

conn = sqlite3.connect(DB_PATH)
found_cnt = 0
missing_syms = []

with ThreadPoolExecutor(max_workers=12) as ex:
    for sym, info in ex.map(fetch_company, TARGET_SYMS):
        if not info:
            missing_syms.append(sym)
            continue
        dt_str, ldcp_px, close_px, vol = info
        conn.execute("DELETE FROM daily_prices WHERE UPPER(symbol)=? AND trade_date=?", (sym, dt_str))
        conn.execute(
            "INSERT INTO daily_prices (symbol, trade_date, open, high, low, close, volume) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (sym, dt_str, ldcp_px, max(ldcp_px, close_px), min(ldcp_px, close_px), close_px, vol),
        )
        found_cnt += 1

conn.commit()
conn.close()
print(f"Synced {found_cnt}/{len(TARGET_SYMS)} symbols | Not found/no quote: {missing_syms}")
