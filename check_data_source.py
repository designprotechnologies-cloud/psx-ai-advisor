from pathlib import Path
import inspect
import app

print("PSX_ALL_UNIVERSE count:", len(getattr(app, "PSX_ALL_UNIVERSE", [])))
sample = list(getattr(app, "PSX_ALL_UNIVERSE", []))[:5]
print("Sample symbols:", sample)

for sym in sample:
    try:
        df = app.load_symbol_df(sym, limit=60)
        rows = 0 if df is None or getattr(df, "empty", True) else len(df)
        ind = app.compute_indicators(df) if rows else {"error": "empty df"}
        print(f"{sym}: rows={rows}, ind_keys={list(ind.keys()) if isinstance(ind, dict) else type(ind)}")
    except Exception as e:
        print(f"{sym}: ERROR -> {e}")
