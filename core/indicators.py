import pandas as pd
import numpy as np


def compute_indicators(df: pd.DataFrame) -> dict:
    if df is None or df.empty or len(df) < 35:
        return {"error": "Insufficient price history (need at least 35 trading days)."}

    d = df.copy().sort_values("trade_date").reset_index(drop=True)
    for col in ["open", "high", "low", "close", "volume"]:
        d[col] = pd.to_numeric(d[col], errors="coerce")
    d = d.dropna(subset=["close"]).reset_index(drop=True)
    if len(d) < 35:
        return {"error": "Insufficient clean OHLCV rows."}

    close = d["close"]
    high = d["high"].fillna(close)
    low = d["low"].fillna(close)
    vol = d["volume"].fillna(0)

    ema20_s = close.ewm(span=20, adjust=False).mean()
    ema50_s = close.ewm(span=min(50, len(d)), adjust=False).mean()

    delta = close.diff()
    gain = delta.clip(lower=0).rolling(14).mean()
    loss = (-delta.clip(upper=0)).rolling(14).mean()
    rs = gain / loss.replace(0, np.nan)
    rsi14_s = (100 - (100 / (1 + rs))).fillna(50.0)

    ema12 = close.ewm(span=12, adjust=False).mean()
    ema26 = close.ewm(span=26, adjust=False).mean()
    macd_s = ema12 - ema26
    macd_sig_s = macd_s.ewm(span=9, adjust=False).mean()

    prev_close = close.shift(1).fillna(close)
    tr = pd.concat([
        high - low,
        (high - prev_close).abs(),
        (low - prev_close).abs()
    ], axis=1).max(axis=1)
    atr14_s = tr.rolling(14).mean().bfill()

    avg_vol_20 = float(vol.tail(20).mean())
    last_vol = float(vol.iloc[-1])
    vol_ratio = round(last_vol / avg_vol_20, 2) if avg_vol_20 > 0 else 0.0

    o_val = float(d["open"].iloc[-1]) if pd.notna(d["open"].iloc[-1]) else float(close.iloc[-1])
    c_val = float(close.iloc[-1])
    h_val = float(high.iloc[-1])
    l_val = float(low.iloc[-1])
    rng = max(h_val - l_val, 0.01)
    buy_pct = round(max(15.0, min(85.0, ((c_val - l_val) / rng) * 70.0 + (12.0 if c_val >= o_val else -8.0))), 1)
    sell_pct = round(100.0 - buy_pct, 1)

    est_buy_vol = int(last_vol * (buy_pct / 100.0))
    est_sell_vol = int(max(0, last_vol - est_buy_vol))

    last_close = float(close.iloc[-1])
    atr_val = float(atr14_s.iloc[-1]) if not np.isnan(atr14_s.iloc[-1]) else round(last_close * 0.025, 2)
    atr_pct = round((atr_val / last_close) * 100, 2) if last_close > 0 else 0.0

    support_20d = float(low.tail(20).min())
    resistance_20d = float(high.tail(20).max())

    return {
        "trade_date": str(d["trade_date"].iloc[-1]),
        "close": round(last_close, 2),
        "ema20": round(float(ema20_s.iloc[-1]), 2),
        "ema50": round(float(ema50_s.iloc[-1]), 2),
        "rsi14": round(float(rsi14_s.iloc[-1]), 2),
        "macd": round(float(macd_s.iloc[-1]), 4),
        "macd_signal": round(float(macd_sig_s.iloc[-1]), 4),
        "atr14": round(atr_val, 2),
        "atr_pct": atr_pct,
        "avg_vol_20": round(avg_vol_20, 0),
        "last_vol": int(last_vol),
        "buy_pct": buy_pct,
        "sell_pct": sell_pct,
        "est_buy_vol": est_buy_vol,
        "est_sell_vol": est_sell_vol,
        "vol_ratio": vol_ratio,
        "support_20d": round(support_20d, 2),
        "resistance_20d": round(resistance_20d, 2),
    }
