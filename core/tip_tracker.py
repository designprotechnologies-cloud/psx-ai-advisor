import json
import sqlite3
from datetime import datetime
from pathlib import Path
from core.fetcher import load_symbol_df

ALERTS_FILE = Path("data/tip_alerts.json")
DB_FILE = Path("data/psx_market.db")


def _load_alerts() -> list[dict]:
    if not ALERTS_FILE.exists():
        return []
    try:
        data = json.loads(ALERTS_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except Exception:
        return []


def _save_alerts(alerts: list[dict]) -> None:
    ALERTS_FILE.parent.mkdir(parents=True, exist_ok=True)
    ALERTS_FILE.write_text(json.dumps(alerts, indent=2, ensure_ascii=False), encoding="utf-8")


def _get_market_benchmark_pct() -> float | None:
    if not DB_FILE.exists():
        return None
    try:
        conn = sqlite3.connect(str(DB_FILE))
        try:
            for idx_sym in ("KSE100", "KSE-100", "KSE_100", "PSX100"):
                rows = conn.execute(
                    "SELECT close FROM daily_prices WHERE UPPER(symbol) = ? AND close > 0 ORDER BY trade_date DESC LIMIT 2",
                    (idx_sym,),
                ).fetchall()
                if len(rows) >= 2 and rows[1][0] > 0:
                    return round(((float(rows[0][0]) - float(rows[1][0])) / float(rows[1][0])) * 100.0, 2)

            rows = conn.execute(
                """
                SELECT symbol, close,
                       LAG(close) OVER (PARTITION BY symbol ORDER BY trade_date ASC) AS prev_close,
                       ROW_NUMBER() OVER (PARTITION BY symbol ORDER BY trade_date DESC) AS rn
                FROM daily_prices
                WHERE close > 0
                """
            ).fetchall()
            latest_pcts = [
                ((float(cl) - float(prev)) / float(prev)) * 100.0
                for _, cl, prev, rn in rows
                if rn == 1 and prev and float(prev) > 0
            ]
            if not latest_pcts:
                return None
            latest_pcts.sort()
            mid = len(latest_pcts) // 2
            return round(latest_pcts[mid], 2)
        finally:
            conn.close()
    except Exception:
        return None


def record_news_tip(
    symbol: str,
    direction: str,
    ref_price: float,
    reason: str,
    confidence: str = "HIGH",
) -> dict | None:
    sym = (symbol or "").upper().strip()
    dir_clean = (direction or "").upper().strip()
    if not sym or dir_clean not in ("UP", "DOWN") or ref_price <= 0:
        return None
    if confidence.upper() != "HIGH" or not reason.strip():
        return None

    alerts = _load_alerts()
    for item in alerts:
        if (
            item.get("symbol") == sym
            and item.get("direction") == dir_clean
            and item.get("status") == "PENDING"
            and item.get("reason") == reason.strip()
        ):
            return item

    entry = {
        "id": f"{sym}_{dir_clean}_{datetime.now().strftime('%Y%m%d%H%M%S')}",
        "symbol": sym,
        "direction": dir_clean,
        "ref_price": round(float(ref_price), 2),
        "current_price": round(float(ref_price), 2),
        "pct_change": 0.0,
        "reason": reason.strip(),
        "confidence": confidence.upper(),
        "status": "PENDING",
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "verified_at": None,
    }
    alerts.insert(0, entry)
    _save_alerts(alerts[:150])
    return entry


def evaluate_tips_against_market(threshold_pct: float = 2.5) -> list[dict]:
    alerts = _load_alerts()
    updated = False
    mkt_pct = _get_market_benchmark_pct()

    for item in alerts:
        sym = item.get("symbol")
        ref_price = float(item.get("ref_price") or 0)
        direction = item.get("direction")
        if not sym or ref_price <= 0 or direction not in ("UP", "DOWN"):
            continue

        try:
            df = load_symbol_df(sym, limit=5)
            if df is None or df.empty:
                continue
            latest_close = float(df["Close"].iloc[-1])
        except Exception:
            continue

        pct = ((latest_close - ref_price) / ref_price) * 100.0
        item["current_price"] = round(latest_close, 2)
        item["pct_change"] = round(pct, 2)
        item["market_pct"] = mkt_pct

        if item.get("status") == "PENDING":
            if direction == "UP":
                if pct >= threshold_pct:
                    item["status"] = "VERIFIED"
                    item["verified_at"] = datetime.now().strftime("%Y-%m-%d %H:%M")
                    updated = True
                elif pct <= -threshold_pct:
                    item["status"] = "INVALIDATED"
                    item["verified_at"] = datetime.now().strftime("%Y-%m-%d %H:%M")
                    updated = True
            elif direction == "DOWN":
                if pct <= -threshold_pct:
                    item["status"] = "VERIFIED"
                    item["verified_at"] = datetime.now().strftime("%Y-%m-%d %H:%M")
                    updated = True
                elif pct >= threshold_pct:
                    item["status"] = "INVALIDATED"
                    item["verified_at"] = datetime.now().strftime("%Y-%m-%d %H:%M")
                    updated = True

    if updated:
        _save_alerts(alerts)
    return alerts
