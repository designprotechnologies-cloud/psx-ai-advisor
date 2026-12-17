import time
from core.fetcher import get_all_psx_symbols, fetch_symbol_history
from core.db import get_conn

t0 = time.time()
all_syms = get_all_psx_symbols()

with get_conn() as conn:
    done_syms = {r[0] for r in conn.execute("SELECT DISTINCT UPPER(symbol) FROM daily_prices WHERE trade_date >= date('now', '-5 days')").fetchall()}

target = [s for s in all_syms if s not in done_syms]
print(f"Total: {len(all_syms)} | Already fresh: {len(done_syms)} | Remaining: {len(target)}", flush=True)

synced, failed = [], []
for idx, sym in enumerate(target, 1):
    try:
        df = fetch_symbol_history(sym)
        if df is not None and not df.empty:
            synced.append(sym)
        else:
            failed.append(sym)
    except Exception:
        failed.append(sym)

    if idx % 10 == 0 or idx == len(target):
        print(f"[{idx}/{len(target)}] +{len(synced)} synced | {len(failed)} failed | {time.time()-t0:.1f}s (last={sym})", flush=True)

with get_conn() as conn:
    total_db = conn.execute("SELECT COUNT(DISTINCT UPPER(symbol)) FROM daily_prices").fetchone()[0]

print(f"DONE | Total DB symbols: {total_db} | Failed: {len(failed)}", flush=True)
print("Sample failed:", failed[:20], flush=True)