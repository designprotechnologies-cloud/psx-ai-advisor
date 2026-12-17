import re
import sqlite3
from datetime import datetime
import urllib.request
import json

DB_PATH = "data/psx_market.db"
conn = sqlite3.connect(DB_PATH)
cols = [r[1] for r in conn.execute("PRAGMA table_info(daily_prices)").fetchall()]
print("daily_prices columns:", cols)

# 1. Fetch official PSX symbols list
req_sym = urllib.request.Request(
    "https://dps.psx.com.pk/symbols",
    headers={"User-Agent": "Mozilla/5.0"}
)
with urllib.request.urlopen(req_sym, timeout=30) as resp:
    symbols_data = json.loads(resp.read().decode("utf-8", errors="ignore"))

print("Total PSX symbols fetched from dps.psx.com.pk:", len(symbols_data))

# 2. Fetch live/latest market-watch HTML table for OHLCV
req_mw = urllib.request.Request(
    "https://dps.psx.com.pk/market-watch",
    headers={"User-Agent": "Mozilla/5.0"}
)
with urllib.request.urlopen(req_mw, timeout=30) as resp:
    html = resp.read().decode("utf-8", errors="ignore")

rows_html = re.findall(r"<tr[^>]*>(.*?)</tr>", html, flags=re.S | re.I)
parsed = {}
for tr in rows_html:
    tds = [re.sub(r"<[^>]+>", "", td).strip().replace(",", "") for td in re.findall(r"<td[^>]*>(.*?)</td>", tr, flags=re.S | re.I)]
    if len(tds) >= 8:
        sym = re.sub(r"[^A-Z0-9\-]", "", tds[0].upper())
        if not sym or sym in ("SYMBOL", "SCRIP"):
            continue
        nums = []
        for cell in tds[1:]:
            try:
                nums.append(float(cell))
            except ValueError:
                pass
        if len(nums) >= 5:
            # Typical PSX market-watch numeric order: LDCP, OPEN, HIGH, LOW, CURRENT, CHANGE, VOLUME
            ldcp, opn, high, low, close = nums[0], nums[1], nums[2], nums[3], nums[4]
            vol = int(nums[-1]) if nums[-1] >= 0 else 0
            if close > 0:
                parsed[sym] = (opn or close, high or close, low or close, close, vol)

print("Parsed active market-watch rows:", len(parsed))

today_str = datetime.now().strftime("%Y-%m-%d")
inserted = 0

for item in symbols_data:
    sym = str(item.get("symbol", "")).strip().upper()
    if not sym:
        continue
    opn, high, low, close, vol = parsed.get(sym, (0.0, 0.0, 0.0, 0.0, 0))
    if close <= 0:
        continue

    if set(["symbol", "trade_date", "open", "high", "low", "close", "volume"]).issubset(set(cols)):
        conn.execute("DELETE FROM daily_prices WHERE UPPER(symbol)=? AND trade_date=?", (sym, today_str))
        conn.execute(
            "INSERT INTO daily_prices (symbol, trade_date, open, high, low, close, volume) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (sym, today_str, opn, high, low, close, vol),
        )
        inserted += 1

conn.commit()
total_distinct = conn.execute("SELECT COUNT(DISTINCT UPPER(symbol)) FROM daily_prices").fetchone()[0]
conn.close()
print(f"Synced {inserted} PSX symbols for {today_str} | Total distinct symbols in DB now: {total_distinct}")
