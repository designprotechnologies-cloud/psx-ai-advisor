import sqlite3

syms = ["JSML","NESTLE","KSTMNC","ASHT","IDEAL","UCAPM","FILNC","FSWLNC","BPL","LEUL","AHTM","EWIC"]
conn = sqlite3.connect("data/psx_market.db")
for s in syms:
    rows = conn.execute(
        "SELECT trade_date, open, high, low, close, volume FROM daily_prices WHERE UPPER(symbol)=? ORDER BY trade_date DESC LIMIT 2",
        (s.upper(),)
    ).fetchall()
    print(s, "->", rows if rows else "NO DATA IN DB")
conn.close()
