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

    def _get_db_symbols(max_n=45):
        db_syms = []
        try:
            with get_conn() as conn:
                rows = conn.execute(
                    "SELECT symbol, COUNT(*) as cnt FROM daily_prices GROUP BY symbol HAVING cnt >= 5 ORDER BY cnt DESC"
                ).fetchall()
                db_syms = [str(r[0]).upper().strip() for r in rows if r and r[0]]
        except Exception:
            db_syms = []
        uni = [str(s).upper().strip() for s in globals().get("PSX_ALL_UNIVERSE", []) if s]
        ordered = []
        for s in uni + db_syms:
            if s and s not in ordered:
                ordered.append(s)
        return ordered[:max_n]

    def _analyze_psx_symbol(sym: str):
        df = load_symbol_df(sym, limit=60)
        if df is None or getattr(df, "empty", True) or len(df) < 2:
            return None
        df = df.copy()
        df.columns = [str(c).lower().strip() for c in df.columns]
        closes = df["close"].astype(float).tolist()
        vols = df["volume"].astype(float).tolist() if "volume" in df.columns else [0.0] * len(closes)

        px = closes[-1]
        prev_px = closes[-2] if len(closes) >= 2 and closes[-2] > 0 else px
        pct_1d = ((px - prev_px) / prev_px * 100.0) if prev_px > 0 else 0.0
        base_px = closes[-5] if len(closes) >= 5 and closes[-5] > 0 else prev_px
        pct_5d = ((px - base_px) / base_px * 100.0) if base_px > 0 else pct_1d

        avg_vol = (sum(vols[:-1]) / max(1, len(vols) - 1)) if len(vols) > 1 else (vols[-1] if vols else 1.0)
        vol_ratio = (vols[-1] / avg_vol) if avg_vol and avg_vol > 0 else 1.0

        buy_pct = 50.0
        sell_pct = 50.0
        setup_score = 50.0 + (pct_1d * 2.2) + (pct_5d * 1.1) + ((vol_ratio - 1.0) * 8.0)
        try:
            ind = compute_indicators(df)
            if isinstance(ind, dict) and "error" not in ind:
                buy_pct = float(ind.get("buy_pct") or buy_pct)
                sell_pct = float(ind.get("sell_pct") or sell_pct)
                flow = summarize_flow_for_symbol(sym)
                setup = score_setup(ind, flow, False)
                if isinstance(setup, dict) and setup.get("score") is not None:
                    setup_score = float(setup["score"])
        except Exception:
            pass

        pos_kw = []
        neg_kw = []
        try:
            intel = parse_psx_company_intel(sym) or {}
            news_scan = scan_news_risk_and_catalysts(str(intel)) or {}
            pos_kw = list(news_scan.get("positive_keywords") or [])
            neg_kw = list(news_scan.get("negative_keywords") or [])
        except Exception:
            pass

        setup_score = max(5.0, min(99.0, setup_score))
        return {
            "symbol": sym,
            "price": px,
            "pct_1d": pct_1d,
            "pct_5d": pct_5d,
            "vol_ratio": vol_ratio,
            "buy_pct": buy_pct,
            "sell_pct": sell_pct,
            "score": setup_score,
            "pos_kw": pos_kw,
            "neg_kw": neg_kw,
        }

    if st.button("Find Top Upside Shares", type="primary", key="btn_top_upside"):
        scan_list = _get_db_symbols(max_n=45)
        upside_pool = []
        checked = 0
        for sym in scan_list:
            checked += 1
            info = _analyze_psx_symbol(sym)
            if not info:
                continue
            reasons = []
            if info["pos_kw"]:
                reasons.append("News/Catalyst: " + ", ".join(info["pos_kw"][:2]))
            if info["pct_5d"] > 0:
                reasons.append(f"5D Trend +{info['pct_5d']:.1f}%")
            if info["pct_1d"] > 0:
                reasons.append(f"Last Session +{info['pct_1d']:.1f}%")
            if info["vol_ratio"] >= 1.1:
                reasons.append(f"Volume {info['vol_ratio']:.2f}x")
            if info["buy_pct"] > 50.5:
                reasons.append(f"Buy Flow {info['buy_pct']:.0f}%")
            if not reasons:
                reasons.append(f"Momentum Score {info['score']:.0f}")

            upside_pool.append({
                "symbol": info["symbol"],
                "price": info["price"],
                "score": info["score"] + (10.0 if info["pos_kw"] else 0.0) - (15.0 if info["neg_kw"] else 0.0),
                "reason": " | ".join(reasons),
            })

        upside_pool.sort(key=lambda x: x["score"], reverse=True)
        st.session_state["tab1_last_picks"] = {
            "amt": picks_amt,
            "checked": checked,
            "items": upside_pool[:5],
        }

    saved_t1 = st.session_state.get("tab1_last_picks")
    if saved_t1:
        items = saved_t1["items"]
        if not items:
            st.warning(f"{saved_t1['checked']} stocks check hue, lekin daily_prices mein active data nahi mila.")
        else:
            show_scan_notifications(
                [f"{it['symbol']} (PKR {it['price']:.2f}) - {it['reason']}" for it in items],
                [],
            )
            st.success(f"Top {len(items)} Upar Jane Walay Shares (Checked: {saved_t1['checked']} | Budget: PKR {picks_amt:,.0f}):")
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
        scan_list = _get_db_symbols(max_n=45)
        up_candidates = []
        down_candidates = []
        checked2 = 0

        for sym in scan_list:
            checked2 += 1
            info = _analyze_psx_symbol(sym)
            if not info:
                continue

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
            if info["buy_pct"] > 50.5:
                u_reasons.append(f"Buy {info['buy_pct']:.0f}%")
            if not u_reasons:
                u_reasons.append(f"Score {info['score']:.0f}")

            d_reasons = []
            if info["neg_kw"]:
                d_reasons.append("Risk/News: " + ", ".join(info["neg_kw"][:2]))
            if info["pct_5d"] < 0:
                d_reasons.append(f"5D {info['pct_5d']:.1f}%")
            if info["pct_1d"] < 0:
                d_reasons.append(f"1D {info['pct_1d']:.1f}%")
            if info["sell_pct"] > 50.5:
                d_reasons.append(f"Sell {info['sell_pct']:.0f}%")
            if not d_reasons:
                d_reasons.append(f"Weak Momentum ({info['score']:.0f})")

            up_score = info["score"] + (12.0 if info["pos_kw"] else 0.0)
            down_score = (100.0 - info["score"]) + (12.0 if info["neg_kw"] else 0.0)

            up_candidates.append((up_score, f"**{sym}** (PKR {px:.2f}) — " + " | ".join(u_reasons)))
            down_candidates.append((down_score, f"**{sym}** (PKR {px:.2f}) — " + " | ".join(d_reasons)))

        up_candidates.sort(key=lambda x: x[0], reverse=True)
        down_candidates.sort(key=lambda x: x[0], reverse=True)

        st.session_state["tab2_last_scan"] = {
            "checked": checked2,
            "up": [txt_item for _, txt_item in up_candidates[:6]],
            "down": [txt_item for _, txt_item in down_candidates[:6]],
        }

    saved_t2 = st.session_state.get("tab2_last_scan")
    if saved_t2:
        up_final = saved_t2["up"]
        down_final = saved_t2["down"]
        st.caption(f"Scanned stocks: {saved_t2['checked']}")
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
print("APPLIED REAL DB SCAN TO TAB 1 & TAB 2 + SYNTAX OK!")
