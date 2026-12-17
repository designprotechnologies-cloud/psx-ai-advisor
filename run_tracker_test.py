import ast
import sqlite3
from pathlib import Path
from core.tip_tracker import evaluate_tips_against_market, _get_market_benchmark_pct

# 1. Syntax check for app.py and tip_tracker.py
for f in ("app.py", "core/tip_tracker.py"):
    ast.parse(Path(f).read_text(encoding="utf-8", errors="ignore"), filename=f)
print("1. Syntax OK: app.py & core/tip_tracker.py")

# 2. Check no symbol has conflicting BUY and SELL on the same rec_date
conn = sqlite3.connect("data/psx_market.db")
conflicts = conn.execute("""
    SELECT symbol, rec_date, GROUP_CONCAT(DISTINCT action) AS actions
    FROM ai_recommendations
    GROUP BY symbol, rec_date
    HAVING COUNT(DISTINCT action) > 1
""").fetchall()
conn.close()
print("2. Same-date BUY+SELL conflicts:", conflicts if conflicts else "NONE")

# 3. Check tip tracker evaluation & market benchmark
mkt = _get_market_benchmark_pct()
alerts = evaluate_tips_against_market(threshold_pct=2.5)
print("3. Market benchmark %:", mkt, "| Tip alerts count:", len(alerts))
