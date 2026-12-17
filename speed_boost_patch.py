import ast
from pathlib import Path

app_path = Path("app.py")
txt = app_path.read_text(encoding="utf-8")

start_idx = txt.find("    def _fetch_live_psx_portal(sym: str):")
end_idx = txt.find('    if st.button("Find Top Upside Shares", type="primary", key="btn_top_upside"):')

if start_idx == -1 or end_idx == -1:
    raise RuntimeError("Could not locate _fetch_live_psx_portal / _scan_psx_market_direct block in app.py")

fast_block = '''    def _fetch_live_psx_portal(sym: str):
        import re
        import urllib.request
        url = f"https://dps.psx.com.pk/company/{sym}"
        req = urllib.request.Request(
            url,
            headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"},
        )
        try:
            with urllib.request.urlopen(req, timeout=3.5) as resp:
                html = resp.read().decode("utf-8", errors="ignore")
            m_price = re.search(r'class="quote__close"[^>]*>\\s*Rs\\.\\s*([0-9,]+(?:\\.[0-9]+)?)', html, re.I)
            if not m_price:
                m_price = re.search(r'Rs\\.\\s*([0-9,]+\\.[0-9]{2})', html)
            if not m_price:
                return None
            live_px = float(m_price.group(1).replace(",", ""))

            m_ldcp = re.search(r'LDCP</div>\\s*<div[^>]*>\\s*([0-9,]+(?:\\.[0-9]+)?)', html, re.I)
            ldcp_px = float(m_ldcp.group(1).replace(",", "")) if m_ldcp else None

            m_vol = re.search(r'VOLUME</div>\\s*<div[^>]*>\\s*([0-9,]+)', html, re.I)
            live_vol = float(m_vol.group(1).replace(",", "")) if m_vol else None

            m_date = re.search(r'As of\\s+([A-Za-z]+,\\s+[A-Za-z]+\\s+\\d+,\\s+\\d{4})', html)
            trade_dt = None
            if m_date:
                from datetime import datetime
                try:
                    trade_dt = datetime.strptime(m_date.group(1), "%a, %b %d, %Y").strftime("%Y-%m-%d")
                except Exception:
                    trade_dt = None
            return {"close": live_px, "ldcp": ldcp_px, "volume": live_vol, "trade_date": trade_dt}
        except Exception:
            return None

    @st.cache_data(ttl=180, show_spinner=False)
    def _scan_psx_market_direct(max_n=80, live_verify_top=8):
        import sqlite3
        from pathlib import Path
        from datetime import datetime
        from concurrent.futures import ThreadPoolExecutor

        db_file = Path("data/psx_market.db")
        if not db_file.exists():
            return [], "data/psx_market.db file nahi mili."

        conn = sqlite3.connect(str(db_file))
        try:
            sym_rows = conn.execute(
                "SELECT symbol, COUNT(*) as cnt FROM daily_prices GROUP BY symbol HAVING cnt >= 2 ORDER BY cnt DESC LIMIT ?",
                (max_n,),
            ).fetchall()
            symbols = [str(r[0]).upper().strip() for r in sym_rows if r and r[0]]
            if not symbols:
                return [], "Database mein symbols nahi mile."

            placeholders = ",".join(["?"] * len(symbols))
            all_db_rows = conn.execute(
                f"""
                SELECT symbol, trade_date, close, volume
                FROM (
                    SELECT symbol, trade_date, close, volume,
                           ROW_NUMBER() OVER (PARTITION BY symbol ORDER BY trade_date DESC) AS rn
                    FROM daily_prices
                    WHERE symbol IN ({placeholders})
                )
                WHERE rn <= 20
                ORDER BY symbol, trade_date ASC
                """,
                symbols,
            ).fetchall()

            grouped = {}
            for sym_r, td_r, cl_r, vol_r in all_db_rows:
                if cl_r is None:
                    continue
                s_key = str(sym_r).upper().strip()
                grouped.setdefault(s_key, []).append((td_r, float(cl_r), float(vol_r or 0.0)))

            prelim = []
            for sym in symbols:
                rows = grouped.get(sym, [])
                if len(rows) < 2:
                    continue
                closes = [r[1] for r in rows]
                vols = [r[2] for r in rows]

                px = closes[-1]
                prev_px = closes[-2] if closes[-2] > 0 else px
                pct_1d = ((px - prev_px) / prev_px * 100.0) if prev_px > 0 else 0.0
                base_px = closes[-5] if len(closes) >= 5 and closes[-5] > 0 else prev_px
                pct_5d = ((px - base_px) / base_px * 100.0) if base_px > 0 else pct_1d
                avg_vol = (sum(vols[:-1]) / max(1, len(vols) - 1)) if len(vols) > 1 else (vols[-1] if vols else 1.0)
                vol_ratio = (vols[-1] / avg_vol) if avg_vol and avg_vol > 0 else 1.0
                raw_score = 50.0 + (pct_1d * 2.5) + (pct_5d * 1.2) + ((vol_ratio - 1.0) * 8.0)

                prelim.append({
                    "symbol": sym,
                    "closes": closes,
                    "vols": vols,
                    "last_date": rows[-1][0],
                    "raw_score": raw_score,
                })

            prelim.sort(key=lambda x: x["raw_score"], reverse=True)
            verify_list = list(dict.fromkeys(
                [x["symbol"] for x in prelim[:live_verify_top]] + [x["symbol"] for x in prelim[-live_verify_top:]]
            ))
            verify_set = set(verify_list)

            # Parallel live portal fetch (10 workers simultaneously instead of one-by-one)
            live_map = {}
            if verify_list:
                with ThreadPoolExecutor(max_workers=10) as pool:
                    futures = {sym: pool.submit(_fetch_live_psx_portal, sym) for sym in verify_list}
                    for sym, fut in futures.items():
                        try:
                            res = fut.result(timeout=4.0)
                            if res and res.get("close", 0) > 0:
                                live_map[sym] = res
                        except Exception:
                            pass

            results = []
            live_updated = 0
            today_str = datetime.now().strftime("%Y-%m-%d")

            for item in prelim:
                sym = item["symbol"]
                closes = list(item["closes"])
                vols = list(item["vols"])

                live = live_map.get(sym)
                if live:
                    live_px = live["close"]
                    ldcp_px = live.get("ldcp")
                    live_vol = live.get("volume") if live.get("volume") is not None else vols[-1]
                    td = live.get("trade_date") or today_str

                    if ldcp_px and ldcp_px > 0:
                        if abs(closes[-1] - ldcp_px) < 0.05:
                            closes.append(live_px)
                            vols.append(live_vol)
                        else:
                            closes[-1] = live_px
                            if len(closes) >= 2:
                                closes[-2] = ldcp_px
                            vols[-1] = live_vol
                    else:
                        closes[-1] = live_px
                        vols[-1] = live_vol

                    try:
                        conn.execute(
                            "INSERT OR REPLACE INTO daily_prices (symbol, trade_date, open, high, low, close, volume) VALUES (?, ?, ?, ?, ?, ?, ?)",
                            (sym, td, live_px, live_px, live_px, live_px, live_vol),
                        )
                        live_updated += 1
                    except Exception:
                        pass

                px = closes[-1]
                prev_px = closes[-2] if len(closes) >= 2 and closes[-2] > 0 else px
                pct_1d = ((px - prev_px) / prev_px * 100.0) if prev_px > 0 else 0.0
                base_px = closes[-5] if len(closes) >= 5 and closes[-5] > 0 else prev_px
                pct_5d = ((px - base_px) / base_px * 100.0) if base_px > 0 else pct_1d

                avg_vol = (sum(vols[:-1]) / max(1, len(vols) - 1)) if len(vols) > 1 else (vols[-1] if vols else 1.0)
                vol_ratio = (vols[-1] / avg_vol) if avg_vol and avg_vol > 0 else 1.0

                pos_kw, neg_kw = [], []
                if sym in verify_set:
                    try:
                        intel = parse_psx_company_intel(sym) or {}
                        news_scan = scan_news_risk_and_catalysts(str(intel)) or {}
                        pos_kw = list(news_scan.get("positive_keywords") or [])
                        neg_kw = list(news_scan.get("negative_keywords") or [])
                    except Exception:
                        pass

                score = 50.0 + (pct_1d * 2.5) + (pct_5d * 1.2) + ((vol_ratio - 1.0) * 8.0)
                if pos_kw:
                    score += 12.0
                if neg_kw:
                    score -= 15.0
                score = max(1.0, min(99.0, score))

                results.append({
                    "symbol": sym,
                    "price": px,
                    "pct_1d": pct_1d,
                    "pct_5d": pct_5d,
                    "vol_ratio": vol_ratio,
                    "score": score,
                    "pos_kw": pos_kw,
                    "neg_kw": neg_kw,
                })

            conn.commit()
            return results, f"DB Symbols: {len(symbols)} | Live PSX Verified: {live_updated} (Fast Parallel)"
        finally:
            conn.close()

'''

updated = txt[:start_idx] + fast_block + txt[end_idx:]
ast.parse(updated)
app_path.write_text(updated, encoding="utf-8")
print("SPEED BOOST APPLIED (PARALLEL LIVE FETCH + SINGLE SQL QUERY + CACHE)!")
