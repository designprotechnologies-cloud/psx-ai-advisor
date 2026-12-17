import re
import requests
import pandas as pd
from datetime import datetime, timezone
from concurrent.futures import ThreadPoolExecutor, as_completed
from core.db import get_conn

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/124.0.0.0",
    "Accept": "application/json,text/html,*/*;q=0.8",
}

KMI30_UNIVERSE = [
    "HUBC", "OGDC", "MARI", "SYS", "MEBL", "LUCK", "FFC", "EFERT",
    "ENGRO", "PSO", "PPL", "MLCF", "DGKC", "FCCL", "CHCC", "PIOC",
    "ISL", "INIL", "SEARL", "HALEON", "ATRL", "PRL", "CNERGY", "SNGP",
    "SSGC", "KEL", "KAPCO", "TRG", "NETSOL", "PAEL"
]

PSX_ALL_UNIVERSE = sorted(list(dict.fromkeys(KMI30_UNIVERSE + [
    "BAFL", "HBL", "UBL", "MCB", "AKBL", "NBP", "FABL", "FFBL",
    "EPCL", "LOTCHEM", "GLAXO", "AIRLINK", "AVN", "HUMNL", "TELE",
    "NCPL", "NPL", "CPPL", "APL", "MUGHAL", "ASTL", "PACE", "WTL",
    "TREET", "TPL", "ASL", "DFML", "GGL", "BGL", "QUICE", "POWER",
    "JSML", "NESTLE", "ASHT", "IDEAL", "UCAPM", "BPL", "LEUL", "AHTM", "EWIC"
])))


def _clean_num(val) -> float:
    if val is None:
        return 0.0
    s = re.sub(r"[^\d.\-]", "", str(val))
    try:
        return float(s) if s not in ("", ".", "-") else 0.0
    except ValueError:
        return 0.0


def fetch_psx_company_html(symbol: str) -> str:
    sym = symbol.upper().strip()
    url = f"https://dps.psx.com.pk/company/{sym}"
    resp = requests.get(url, headers=HEADERS, timeout=15)
    resp.raise_for_status()
    return resp.text


def fetch_psx_live_quote(symbol: str, html: str | None = None) -> dict:
    sym = symbol.upper().strip()
    try:
        if html is None:
            html = fetch_psx_company_html(sym)

        patterns = [
            r'class="quote__price"[^>]*>.*?Rs\.?\s*([\d,\.]+)',
            r'class="quote__close"[^>]*>\s*Rs\.?\s*([\d,\.]+)',
            r'"lastTradePrice"\s*:\s*"?([\d,\.]+)"?',
            r'"price"\s*:\s*"?([\d,\.]+)"?',
        ]
        close_val = 0.0
        for pat in patterns:
            m = re.search(pat, html, re.S | re.I)
            if m:
                v = _clean_num(m.group(1))
                if v > 0:
                    close_val = round(v, 2)
                    break

        if close_val <= 0:
            return {}

        open_m = re.search(r"Open\s*</[^>]+>\s*<[^>]+>([\d,\.]+)", html, re.I)
        high_m = re.search(r"High\s*</[^>]+>\s*<[^>]+>([\d,\.]+)", html, re.I)
        low_m = re.search(r"Low\s*</[^>]+>\s*<[^>]+>([\d,\.]+)", html, re.I)
        vol_m = re.search(r"Volume\s*</[^>]+>\s*<[^>]+>([\d,\.]+)", html, re.I)

        o_val = _clean_num(open_m.group(1)) if open_m else close_val
        h_val = _clean_num(high_m.group(1)) if high_m else close_val
        l_val = _clean_num(low_m.group(1)) if low_m else close_val
        v_val = int(_clean_num(vol_m.group(1))) if vol_m else 0

        return {
            "open": round(o_val or close_val, 2),
            "high": round(h_val or close_val, 2),
            "low": round(l_val or close_val, 2),
            "close": close_val,
            "volume": max(0, v_val),
        }
    except Exception:
        return {}


def _fetch_yahoo_chart(sym: str) -> pd.DataFrame:
    hosts = ["query1.finance.yahoo.com", "query2.finance.yahoo.com"]
    for host in hosts:
        url = f"https://{host}/v8/finance/chart/{sym}.KA?range=1y&interval=1d"
        try:
            resp = requests.get(url, headers=HEADERS, timeout=15)
            if resp.status_code != 200:
                continue
            payload = resp.json()
            result = payload.get("chart", {}).get("result")
            if not result:
                continue

            timestamps = result[0].get("timestamp", [])
            quote = result[0].get("indicators", {}).get("quote", [{}])[0]
            opens = quote.get("open", [])
            highs = quote.get("high", [])
            lows = quote.get("low", [])
            closes = quote.get("close", [])
            volumes = quote.get("volume", [])

            rows = []
            for i, ts in enumerate(timestamps):
                if i >= len(closes) or closes[i] is None:
                    continue
                dt_str = datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%d")
                c_p = round(float(closes[i]), 2)
                o_p = round(float(opens[i]), 2) if i < len(opens) and opens[i] is not None else c_p
                h_p = round(float(highs[i]), 2) if i < len(highs) and highs[i] is not None else max(o_p, c_p)
                l_p = round(float(lows[i]), 2) if i < len(lows) and lows[i] is not None else min(o_p, c_p)
                vol = int(volumes[i]) if i < len(volumes) and volumes[i] is not None else 0
                rows.append((sym, dt_str, o_p, h_p, l_p, c_p, vol))

            if rows:
                return pd.DataFrame(rows, columns=["symbol", "trade_date", "open", "high", "low", "close", "volume"])
        except Exception:
            continue
    return pd.DataFrame()


def load_symbol_df(symbol: str, limit: int = 250) -> pd.DataFrame:
    with get_conn() as conn:
        df = pd.read_sql_query(
            "SELECT * FROM daily_prices WHERE UPPER(symbol) = ? ORDER BY trade_date DESC LIMIT ?",
            conn,
            params=(symbol.upper(), limit)
        )
    if df.empty:
        return df
    return df.sort_values("trade_date").reset_index(drop=True)


def fetch_symbol_history(symbol: str) -> pd.DataFrame:
    sym = symbol.upper().strip()
    yf_df = _fetch_yahoo_chart(sym)
    existing_df = load_symbol_df(sym, limit=300)
    combined = pd.concat([existing_df, yf_df], ignore_index=True)

    html = ""
    try:
        html = fetch_psx_company_html(sym)
    except Exception:
        html = ""

    live = fetch_psx_live_quote(sym, html=html if html else None)
    if live and live.get("close", 0) > 0:
        today_str = datetime.now().strftime("%Y-%m-%d")
        live_row = pd.DataFrame([{
            "symbol": sym,
            "trade_date": today_str,
            "open": live["open"] or live["close"],
            "high": live["high"] or live["close"],
            "low": live["low"] or live["close"],
            "close": live["close"],
            "volume": live["volume"]
        }])
        combined = pd.concat([combined, live_row], ignore_index=True)

    if combined.empty:
        return pd.DataFrame()

    combined["symbol"] = sym
    combined = combined.drop_duplicates(subset=["trade_date"], keep="last").sort_values("trade_date")

    with get_conn() as conn:
        conn.executemany("""
            INSERT OR REPLACE INTO daily_prices (symbol, trade_date, open, high, low, close, volume)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, combined[["symbol", "trade_date", "open", "high", "low", "close", "volume"]].itertuples(index=False, name=None))

    return combined.reset_index(drop=True)



def fetch_eligible_psx_symbols() -> list[str]:
    try:
        resp = requests.get("https://dps.psx.com.pk/eligible-scrips", headers=HEADERS, timeout=20)
        resp.raise_for_status()
        found = re.findall(r"/company/([A-Z0-9\-]{2,12})", resp.text)
        return sorted(set(s.upper().strip() for s in found if s))
    except Exception:
        return []


def get_all_psx_symbols(extra_symbols: list[str] | None = None) -> list[str]:
    syms = set(s.upper().strip() for s in PSX_ALL_UNIVERSE if s)
    syms.update(fetch_eligible_psx_symbols())
    if extra_symbols:
        syms.update(s.upper().strip() for s in extra_symbols if s)

    with get_conn() as conn:
        rows = conn.execute("SELECT DISTINCT UPPER(symbol) FROM daily_prices").fetchall()
        for (s,) in rows:
            if s:
                syms.add(str(s).strip().upper())

    return sorted(syms)


def sync_all_universe(symbols: list[str] | None = None, max_workers: int = 10) -> dict:
    target = symbols or get_all_psx_symbols()
    synced = []
    failed = []

    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        future_map = {pool.submit(fetch_symbol_history, sym): sym for sym in target}
        for fut in as_completed(future_map):
            sym = future_map[fut]
            try:
                df = fut.result()
                if df is not None and not df.empty:
                    synced.append(sym)
                else:
                    failed.append(sym)
            except Exception:
                failed.append(sym)

    return {"total": len(target), "synced_count": len(synced), "synced": sorted(synced), "failed": sorted(failed)}