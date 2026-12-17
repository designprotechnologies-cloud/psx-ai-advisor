import sqlite3
from pathlib import Path

db_path = Path("data/psx_market.db")
if db_path.exists():
    conn = sqlite3.connect(db_path)
    cur = conn.cursor()
    tables = [r[0] for r in cur.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()]
    print("psx_market.db tables:", tables)
    for t in tables[:6]:
        try:
            cnt = cur.execute(f"SELECT COUNT(*) FROM [{t}]").fetchone()[0]
            cols = [c[1] for c in cur.execute(f"PRAGMA table_info([{t}])").fetchall()]
            sample = cur.execute(f"SELECT * FROM [{t}] LIMIT 2").fetchall()
            print(f"  Table [{t}]: rows={cnt}, cols={cols}")
            print(f"    sample={sample}")
        except Exception as e:
            print(f"  Table [{t}] error: {e}")
    conn.close()

fetcher_path = Path("core/fetcher.py")
if fetcher_path.exists():
    txt = fetcher_path.read_text(encoding="utf-8", errors="ignore")
    idx = txt.find("def load_symbol_df")
    print("\n--- load_symbol_df in core/fetcher.py ---")
    print(txt[idx:idx+1800] if idx != -1 else "load_symbol_df not found")
