import pandas as pd
from core.fetcher import KMI30_UNIVERSE, fetch_symbol_history, load_symbol_df
from core.indicators import compute_indicators


def build_investor_group_table(group_flows: list[dict]) -> pd.DataFrame:
    rows = []
    for g in group_flows:
        buy_v = max(0.0, float(g.get("buy", 0.0)))
        sell_v = max(0.0, float(g.get("sell", 0.0)))
        turnover = buy_v + sell_v
        if turnover > 0:
            buy_pct = round((buy_v / turnover) * 100.0, 1)
            sell_pct = round((sell_v / turnover) * 100.0, 1)
        else:
            buy_pct = 0.0
            sell_pct = 0.0
        net_v = round(buy_v - sell_v, 2)
        if net_v > 0:
            side = "Net Buyer"
        elif net_v < 0:
            side = "Net Seller"
        else:
            side = "Balanced / Flat"
        rows.append({
            "Investor Group": g["group"],
            "Buy Value": round(buy_v, 2),
            "Sell Value": round(sell_v, 2),
            "Buy %": buy_pct,
            "Sell %": sell_pct,
            "Net Flow": net_v,
            "Activity": side,
        })
    return pd.DataFrame(rows)


def estimate_big_buyer_share(ind: dict) -> dict:
    vol_ratio = max(0.0, float(ind.get("vol_ratio", 1.0)))
    buy_pct = float(ind.get("buy_pct", 50.0))
    close_p = float(ind.get("close", 0.0))
    ema20 = float(ind.get("ema20", close_p))
    ema50 = float(ind.get("ema50", close_p))

    trend_bonus = 8.0 if close_p > ema20 > ema50 else (4.0 if close_p > ema20 else -4.0)
    vol_bonus = min(18.0, max(0.0, (vol_ratio - 1.0) * 10.0))
    raw_big_buyer_pct = (buy_pct * 0.55) + vol_bonus + trend_bonus
    est_big_buyer_pct = round(max(12.0, min(78.0, raw_big_buyer_pct)), 1)

    total_vol = int(ind.get("last_vol", 0))
    est_big_buyer_vol = int(total_vol * (est_big_buyer_pct / 100.0))

    if est_big_buyer_pct >= 52 and vol_ratio >= 1.2:
        signal = "Strong Institutional / Big Buyer Accumulation"
    elif est_big_buyer_pct >= 42:
        signal = "Moderate Bank / Big Investor Interest"
    else:
        signal = "Mixed / Retail Dominant Flow"

    return {
        "est_big_buyer_pct": est_big_buyer_pct,
        "est_big_buyer_vol": est_big_buyer_vol,
        "big_buyer_signal": signal,
    }


def scan_kmi30_big_buyers(symbols: list[str] | None = None) -> list[dict]:
    pool = symbols or KMI30_UNIVERSE
    rows = []
    st_progress = None
    st_status = None
    try:
        import streamlit as st
        st_progress = st.progress(0)
        st_status = st.empty()
    except Exception:
        pass

    for idx, sym in enumerate(pool):
        if st_status is not None:
            st_status.text(f"Scanning KMI-30 volume & big buyer activity for {sym} ({idx + 1}/{len(pool)})...")
        try:
            fetch_symbol_history(sym)
            df = load_symbol_df(sym)
            if df.empty:
                continue
            ind = compute_indicators(df)
            if "error" in ind:
                continue
            bb = estimate_big_buyer_share(ind)
            rows.append({
                "Symbol": sym,
                "Price (PKR)": ind["close"],
                "Volume": ind["last_vol"],
                "Vol Ratio (20d)": ind["vol_ratio"],
                "Est. Big Buyer %": bb["est_big_buyer_pct"],
                "Est. Big Buyer Vol": bb["est_big_buyer_vol"],
                "Buy Pressure %": ind["buy_pct"],
                "Sell Pressure %": ind["sell_pct"],
                "Institutional Signal": bb["big_buyer_signal"],
            })
        except Exception:
            pass
        if st_progress is not None:
            st_progress.progress((idx + 1) / len(pool))

    if st_status is not None:
        st_status.empty()

    rows.sort(key=lambda r: (r["Est. Big Buyer %"], r["Volume"]), reverse=True)
    return rows
