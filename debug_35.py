import app

syms = list(dict.fromkeys(list(getattr(app, "PSX_ALL_UNIVERSE", []))[:5]))
print("Testing symbols:", syms)

for s in syms:
    try:
        df = app.load_symbol_df(s, limit=60)
        print(f"=== {s} === df_type={type(df)} empty={getattr(df, 'empty', None)} len={len(df) if hasattr(df, '__len__') else 'NA'}")
        if df is not None and not getattr(df, "empty", True):
            print("  cols:", list(df.columns))
            ind = app.compute_indicators(df)
            print("  ind:", ind if isinstance(ind, dict) else type(ind))
            flow = app.summarize_flow_for_symbol(s)
            print("  flow:", flow)
            setup = app.score_setup(ind, flow, False)
            print("  setup:", setup)
    except Exception as e:
        print(f"  EXCEPTION on {s}: {type(e).__name__}: {e}")
