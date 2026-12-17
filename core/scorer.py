from datetime import datetime, timedelta


def score_setup(ind: dict, flow_summary: dict | None = None, has_catalysts: bool = False) -> dict:
    if "error" in ind:
        return {"score": 0, "valid": False, "action": "WAIT", "reason": ind["error"]}

    score = 0
    reasons = []
    entry = round(float(ind["close"]), 2)
    atr = max(float(ind.get("atr14", entry * 0.03)), entry * 0.015)

    if entry > ind["ema20"] > ind["ema50"]:
        score += 25
        reasons.append("Strong Uptrend (Close > EMA20 > EMA50)")
    elif entry >= ind["ema20"] * 0.98:
        score += 18
        reasons.append("Near EMA20 Support")

    rsi = ind["rsi14"]
    if 48 <= rsi <= 70:
        score += 18
        reasons.append(f"Healthy Momentum RSI ({rsi})")
    elif 36 <= rsi < 48:
        score += 14
        reasons.append(f"Accumulation RSI ({rsi})")
    elif rsi > 75:
        score -= 10
        reasons.append(f"Overbought Caution RSI ({rsi})")

    if ind["macd"] > ind["macd_signal"]:
        score += 15
        reasons.append("MACD Bullish")

    vol_ratio = ind.get("vol_ratio", 0.0)
    buy_pct = ind.get("buy_pct", 50.0)
    sell_pct = ind.get("sell_pct", 50.0)
    if vol_ratio >= 1.2 and buy_pct >= sell_pct:
        score += 18
        reasons.append(f"Volume Surge ({vol_ratio}x) & Buyer Edge ({buy_pct}%)")
    elif buy_pct >= sell_pct:
        score += 10
        reasons.append(f"Buyer Edge ({buy_pct}% Buy)")

    if has_catalysts:
        score += 12
        reasons.append("Financial Report / News Catalyst Active")

    net_qty = (flow_summary or {}).get("net_qty", 0)
    if net_qty > 0:
        score += 12
        reasons.append(f"Net Institutional/Investor Buying (+{net_qty:,} Qty)")
    elif net_qty < 0:
        score -= 10
        reasons.append(f"Net Institutional/Investor Selling ({net_qty:,} Qty)")

    raw_sl = min(entry - (1.5 * atr), ind["support_20d"] * 0.99)
    stop_loss = round(max(raw_sl, entry * 0.90), 2)
    if stop_loss >= entry:
        stop_loss = round(entry * 0.94, 2)

    risk = max(entry - stop_loss, 0.01)
    t1 = round(max(entry + (1.8 * risk), entry * 1.15, ind["resistance_20d"]), 2)
    if t1 <= entry:
        t1 = round(entry * 1.15, 2)
    t2 = round(max(t1 + (1.5 * risk), entry * 1.32), 2)
    upside_t2_pct = round(((t2 - entry) / max(entry, 0.01)) * 100, 1)

    rr = round((t1 - entry) / risk, 2)
    score = max(0, min(100, score))
    valid = score >= 58 and rr >= 1.4

    now = datetime.now()
    buy_by_date = (now + timedelta(days=2)).strftime("%d %b %Y")
    sell_target_date = (now + timedelta(days=14)).strftime("%d %b %Y")

    action = "BUY TIP (HIGH CONVICTION)" if valid else "WATCH / WAIT"

    return {
        "score": score,
        "valid": valid,
        "action": action,
        "entry": entry,
        "stop_loss": stop_loss,
        "target_1": t1,
        "target_2": t2,
        "upside_t2_pct": upside_t2_pct,
        "rr_ratio": rr,
        "buy_by_date": buy_by_date,
        "sell_target_date": sell_target_date,
        "buy_pct": buy_pct,
        "sell_pct": sell_pct,
        "reasons": reasons
    }
