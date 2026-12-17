import re
import sqlite3
import urllib.request
from datetime import datetime

DB_PATH = "data/psx_market.db"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
}

req = urllib.request.Request("https://dps.psx.com.pk/market-watch", headers=HEADERS)
with urllib.request.urlopen(req, timeout=30) as r:
    html = r.read().decode("utf-8", errors="ignore")

mw_rows = []
for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", html, flags=re.S | re.I):
    tds = re.findall(r"<td[^>]*>(.*?)</td>", tr, flags=re.S | re.I)
    if len(tds) < 7:
        continue
    sym_parts = re.sub(r"<[^>]+>", " ", tds[0]).strip().split()
    if not sym_parts:
        continue
    sym = re.sub(r"[^A-Z0-9\-]", "", sym_parts[0].upper())
    if not sym or sym in ("SYMBOL", "SCRIP", "TOTAL"):
        continue

    nums = []
    for cell in tds[1:]:
        clean = re.sub(r"<[^>]+>", "", cell).strip().replace(",", "")
        try:
            nums.append(float(clean))
        except ValueError:
            pass

    # PSX market-watch columns: [LDCP, OPEN, HIGH, LOW, CURRENT, CHANGE, VOLUME]
    if len(nums) >= 5 and nums[4] > 0:
        close = nums[4]
        opn = nums[1] if nums[1] > 0 else close
        high = nums[2] if nums[2] > 0 else close
        low = nums[3] if nums[3] > 0 else close
        vol = int(max(0, nums[-1]))
        mw_rows.append((sym, opn, high, low, close, vol))

today_str = datetime.now().strftime("%Y-%m-%d")
conn = sqlite3.connect(DB_PATH)
for sym, o, h, l, c, v in mw_rows:
    conn.execute("DELETE FROM daily_prices WHERE UPPER(symbol)=? AND trade_date=?", (sym, today_str))
    conn.execute(
        "INSERT INTO daily_prices (symbol, trade_date, open, high, low, close, volume) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (sym, today_str, o, h, l, c, v),
    )
conn.commit()
distinct_cnt = conn.execute("SELECT COUNT(DISTINCT UPPER(symbol)) FROM daily_prices").fetchone()[0]
conn.close()
print(f"Saved {len(mw_rows)} symbols for {today_str} | Total distinct symbols in DB: {distinct_cnt}")
