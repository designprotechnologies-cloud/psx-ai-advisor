import ast
from pathlib import Path

app_path = Path("app.py")
lines = app_path.read_text(encoding="utf-8").splitlines()

start_t1 = next(i for i, ln in enumerate(lines) if ln.startswith("with tab1:"))
start_t3 = next(i for i, ln in enumerate(lines) if ln.startswith("with tab3:"))

new_block = """with tab1:
    st.subheader("Top High-Conviction Upside Picks (Amount Based)")
    st.caption("Apni amount likhein aur scan chalayein — sirf top upside shares aur unki wajah nazar aayegi.")

    picks_amt = st.number_input(
        "Kitni Amount Invest Karni Hai? (PKR)",
        min_value=100.0,
        value=float(st.session_state.get("investment_pkr", 50000.0)),
        step=500.0,
        key="tab1_invest_amount",
    )
    st.session_state["investment_pkr"] = picks_amt

    def _scan_psx_market_direct(max_n=80):
        import sqlite3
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
            results = []
            for sym in symbols:
                rows = conn.execute(
                    "SELECT trade_date, open, high, low, close, volume FROM daily_prices WHERE symbol = ? ORDER BY trade_date DESC LIMIT 30",
                    (sym,),
                ).fetchall()
                if len(rows) < 2:
                    continue
                rows = list(reversed(rows))
                closes = [float(r[4]) for r in rows if r[4] is not None]
                vols = [float(r[5] or 0.0) for r in rows]
                if len(closes) < 2:
                    continue

                px = closes[-1]
                prev_px = closes[-2] if closes[-2] > 0 else px
                pct_1d = ((px - prev_px) / prev_px * 100.0) if prev_px > 0 else 0.0
                base_px = closes[-5] if len(closes) >= 5 and closes[-5] > 0 else prev_px
                pct_5d = ((px - base_px) / base_px * 100.0) if base_px > 0 else pct_1d

                avg_vol = (sum(vols[:-1]) / max(1, len(vols) - 1)) if len(vols) > 1 else (vols[-1] if vols else 1.0)
                vol_ratio = (vols[-1] / avg_vol) if avg_vol and avg_vol > 0 else 1.0

                pos_kw, neg_kw = [], []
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
            return results, f"DB Symbols Found: {len(symbols)}"
        finally:
            conn.close()

    if st.button("Find Top Upside Shares", type="primary", key="btn_top_upside"):
        with st.spinner("PSX market database scan ho rahi hai..."):
            all_rows, status_msg = _scan_psx_market_direct(max_n=80)
            upside_pool = []
            for info in all_rows:
                reasons = []
                if info["pos_kw"]:
                    reasons.append("News/Catalyst: " + ", ".join(info["pos_kw"][:2]))
                if info["pct_5d"] > 0:
                    reasons.append(f"5D Trend +{info['pct_5d']:.1f}%")
                if info["pct_1d"] > 0:
                    reasons.append(f"Last Session +{info['pct_1d']:.1f}%")
                if info["vol_ratio"] >= 1.1:
                    reasons.append(f"Volume {info['vol_ratio']:.2f}x")
                if not reasons:
                    reasons.append(f"Momentum Score {info['score']:.0f}")

                upside_pool.append({
                    "symbol": info["symbol"],
                    "price": info["price"],
                    "score": info["score"],
                    "reason": " | ".join(reasons),
                })

            upside_pool.sort(key=lambda x: x["score"], reverse=True)
            st.session_state["tab1_last_picks"] = {
                "status": status_msg,
                "items": upside_pool[:5],
            }

    saved_t1 = st.session_state.get("tab1_last_picks")
    if saved_t1:
        items = saved_t1["items"]
        if not items:
            st.warning(f"Koi pick nahi mila ({saved_t1['status']}).")
        else:
            show_scan_notifications(
                [f"{it['symbol']} (PKR {it['price']:.2f}) - {it['reason']}" for it in items],
                [],
            )
            st.success(f"Top {len(items)} Upar Jane Walay Shares ({saved_t1['status']} | Budget: PKR {picks_amt:,.0f}):")
            for it in items:
                px = it["price"]
                qty = int(picks_amt // px) if px > 0 else 0
                st.markdown(
                    f"- **{it['symbol']}** — Rate: **PKR {px:.2f}** | Est. Qty: **{qty}** (~PKR {qty * px:,.0f})\\n"
                    f"  *Wajah:* {it['reason']}"
                )

with tab2:
    st.subheader("Market-Wide Flow + Financial Report/News + Volume Scan")
    st.caption("Kisi share ka naam likhne ki zaroorat nahi — button dabayein aur upar ya neeche jane walay shares ki reason dekhein.")

    if st.button("Analyze Flow + Financial Report/News + Volume & Give AI Tip", type="primary"):
        with st.spinner("Flow, news/financials aur volume scan ho raha hai..."):
            all_rows, status_msg = _scan_psx_market_direct(max_n=80)
            up_candidates = []
            down_candidates = []

            for info in all_rows:
                sym = info["symbol"]
                px = info["price"]

                u_reasons = []
                if info["pos_kw"]:
                    u_reasons.append("Catalyst/News: " + ", ".join(info["pos_kw"][:2]))
                if info["pct_5d"] > 0:
                    u_reasons.append(f"5D +{info['pct_5d']:.1f}%")
                if info["pct_1d"] > 0:
                    u_reasons.append(f"1D +{info['pct_1d']:.1f}%")
                if info["vol_ratio"] >= 1.1:
                    u_reasons.append(f"Vol {info['vol_ratio']:.2f}x")
                if not u_reasons:
                    u_reasons.append(f"Score {info['score']:.0f}")

                d_reasons = []
                if info["neg_kw"]:
                    d_reasons.append("Risk/News: " + ", ".join(info["neg_kw"][:2]))
                if info["pct_5d"] < 0:
                    d_reasons.append(f"5D {info['pct_5d']:.1f}%")
                if info["pct_1d"] < 0:
                    d_reasons.append(f"1D {info['pct_1d']:.1f}%")
                if info["vol_ratio"] >= 1.1 and info["pct_1d"] < 0:
                    d_reasons.append(f"High Sell Vol {info['vol_ratio']:.2f}x")
                if not d_reasons:
                    d_reasons.append(f"Weak Score ({info['score']:.0f})")

                up_candidates.append((info["score"], f"**{sym}** (PKR {px:.2f}) — " + " | ".join(u_reasons)))
                down_candidates.append((100.0 - info["score"], f"**{sym}** (PKR {px:.2f}) — " + " | ".join(d_reasons)))

            up_candidates.sort(key=lambda x: x[0], reverse=True)
            down_candidates.sort(key=lambda x: x[0], reverse=True)

            st.session_state["tab2_last_scan"] = {
                "status": status_msg,
                "up": [txt_item for _, txt_item in up_candidates[:6]],
                "down": [txt_item for _, txt_item in down_candidates[:6]],
            }

    saved_t2 = st.session_state.get("tab2_last_scan")
    if saved_t2:
        up_final = saved_t2["up"]
        down_final = saved_t2["down"]
        st.caption(saved_t2["status"])
        show_scan_notifications(up_final[:5], down_final[:5])

        col_up, col_down = st.columns(2)
        with col_up:
            st.markdown("### Upar Jane Walay Shares (Bullish / Upside)")
            if not up_final:
                st.info("Koi upside share nahi mila.")
            else:
                for line_txt in up_final:
                    st.markdown(f"- {line_txt}")

        with col_down:
            st.markdown("### Neeche Jane Walay Shares (Bearish / Risk)")
            if not down_final:
                st.info("Koi downside risk share nahi mila.")
            else:
                for line_txt in down_final:
                    st.markdown(f"- {line_txt}")

"""

updated = "\n".join(lines[:start_t1] + new_block.splitlines() + lines[start_t3:]) + "\n"
ast.parse(updated)
app_path.write_text(updated, encoding="utf-8")
print("DIRECT SQLITE SCAN APPLIED & SYNTAX OK!")
