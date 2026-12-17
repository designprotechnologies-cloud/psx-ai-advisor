import ast
from pathlib import Path

app_path = Path("app.py")
lines = app_path.read_text(encoding="utf-8").splitlines()

start_t1 = next(i for i, ln in enumerate(lines) if ln.startswith("with tab1:"))
start_t3 = next(i for i, ln in enumerate(lines) if ln.startswith("with tab3:"))

replacement = """with tab1:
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
    st.info(f"Selected Investment Amount: **PKR {picks_amt:,.0f}** — Button dabayein aur top upside picks dekhein.")

    if st.button("Find Top Upside Shares", type="primary", key="btn_top_upside"):
        candidates = []
        fallback_items = []
        checked = 0
        scan_list = list(dict.fromkeys(list(PSX_ALL_UNIVERSE)[:35]))

        with st.spinner("PSX market scan ho rahi hai..."):
            for sym in scan_list:
                checked += 1
                try:
                    df = load_symbol_df(sym, limit=60)
                    if df is None or df.empty:
                        continue
                    ind = compute_indicators(df)
                    if not isinstance(ind, dict) or "error" in ind:
                        continue
                    flow = summarize_flow_for_symbol(sym)
                    setup = score_setup(ind, flow, False)
                    try:
                        intel = parse_psx_company_intel(sym) or {}
                    except Exception:
                        intel = {}
                    news_scan = scan_news_risk_and_catalysts(str(intel))

                    if news_scan.get("bias") == "DOWN":
                        continue

                    vol_r = float(ind.get("vol_ratio") or 1.0)
                    buy_p = float(ind.get("buy_pct") or 50.0)
                    score = float(setup.get("score") or 50.0)
                    px = float(ind.get("close") or 0.0)
                    qty = int(picks_amt // px) if px > 0 else 0

                    reasons = []
                    if news_scan.get("positive_keywords"):
                        reasons.append("News/Catalyst: " + ", ".join(news_scan["positive_keywords"][:2]))
                    if buy_p >= 51:
                        reasons.append(f"Buy Flow {buy_p:.0f}%")
                    if vol_r >= 1.1:
                        reasons.append(f"Volume {vol_r:.2f}x")
                    reasons.append(f"Score {score:.0f}")

                    row = {
                        "symbol": sym,
                        "score": score,
                        "price": px,
                        "qty": qty,
                        "est_cost": round(qty * px, 2),
                        "reason": " | ".join(reasons),
                    }
                    fallback_items.append(row)
                    if score >= 55 or news_scan.get("positive_keywords") or buy_p >= 53:
                        candidates.append(row)
                except Exception:
                    continue

        candidates.sort(key=lambda x: x["score"], reverse=True)
        fallback_items.sort(key=lambda x: x["score"], reverse=True)
        final_picks = (candidates or fallback_items)[:5]
        st.session_state["tab1_last_picks"] = {
            "amt": picks_amt,
            "checked": checked,
            "items": final_picks,
        }

    saved_t1 = st.session_state.get("tab1_last_picks")
    if saved_t1:
        items = saved_t1["items"]
        amt_used = saved_t1["amt"]
        if not items:
            st.warning(f"{saved_t1['checked']} stocks check hue, lekin abhi data/filter ke mutabiq koi pick nahi mila.")
        else:
            show_scan_notifications(
                [f"{it['symbol']} (PKR {it['price']:.2f}) - {it['reason']}" for it in items],
                [],
            )
            st.success(f"Top {len(items)} Upside Shares (Checked: {saved_t1['checked']} | Budget: PKR {amt_used:,.0f}):")
            for it in items:
                live_qty = int(picks_amt // it["price"]) if it["price"] > 0 else 0
                st.markdown(
                    f"- **{it['symbol']}** — Rate: **PKR {it['price']:.2f}** | Qty: **{live_qty}** (~PKR {live_qty * it['price']:,.0f})\\n"
                    f"  *Wajah:* {it['reason']}"
                )

with tab2:
    st.subheader("Market-Wide Flow + Financial Report/News + Volume Scan")
    st.caption("Kisi share ka naam likhne ki zaroorat nahi — button dabayein aur upar ya neeche jane walay shares ki reason dekhein.")

    if st.button("Analyze Flow + Financial Report/News + Volume & Give AI Tip", type="primary"):
        up_rows = []
        down_rows = []
        neutral_rows = []
        checked2 = 0
        scan_list = list(dict.fromkeys(list(PSX_ALL_UNIVERSE)[:35]))

        with st.spinner("Flow, news/financials aur volume scan ho raha hai..."):
            for sym in scan_list:
                checked2 += 1
                try:
                    df = load_symbol_df(sym, limit=60)
                    if df is None or df.empty:
                        continue
                    ind = compute_indicators(df)
                    if not isinstance(ind, dict) or "error" in ind:
                        continue
                    flow = summarize_flow_for_symbol(sym)
                    setup = score_setup(ind, flow, False)
                    try:
                        intel = parse_psx_company_intel(sym) or {}
                    except Exception:
                        intel = {}
                    news_scan = scan_news_risk_and_catalysts(str(intel))

                    vol_r = float(ind.get("vol_ratio") or 1.0)
                    buy_p = float(ind.get("buy_pct") or 50.0)
                    sell_p = float(ind.get("sell_pct") or 50.0)
                    score = float(setup.get("score") or 50.0)
                    px = float(ind.get("close") or 0.0)
                    neg_kw = news_scan.get("negative_keywords") or []
                    pos_kw = news_scan.get("positive_keywords") or []

                    if neg_kw or sell_p >= 54 or score <= 45:
                        reasons = []
                        if neg_kw:
                            reasons.append("Risk/News: " + ", ".join(neg_kw[:2]))
                        if sell_p >= 54:
                            reasons.append(f"Sell Flow {sell_p:.0f}%")
                        if score <= 45:
                            reasons.append(f"Score {score:.0f}")
                        if vol_r >= 1.1:
                            reasons.append(f"Vol {vol_r:.2f}x")
                        down_rows.append((score, f"**{sym}** (PKR {px:.2f}) — " + " | ".join(reasons)))
                    elif pos_kw or buy_p >= 52 or score >= 55:
                        reasons = []
                        if pos_kw:
                            reasons.append("Catalyst/News: " + ", ".join(pos_kw[:2]))
                        if buy_p >= 52:
                            reasons.append(f"Buy Flow {buy_p:.0f}%")
                        if vol_r >= 1.1:
                            reasons.append(f"Vol {vol_r:.2f}x")
                        reasons.append(f"Score {score:.0f}")
                        up_rows.append((score, f"**{sym}** (PKR {px:.2f}) — " + " | ".join(reasons)))
                    else:
                        neutral_rows.append((score, f"**{sym}** (PKR {px:.2f}) — Score {score:.0f} | Buy {buy_p:.0f}% / Sell {sell_p:.0f}%"))
                except Exception:
                    continue

        up_rows.sort(key=lambda x: x[0], reverse=True)
        down_rows.sort(key=lambda x: x[0])
        neutral_rows.sort(key=lambda x: x[0], reverse=True)

        if not up_rows and neutral_rows:
            up_rows = neutral_rows[:4]
        if not down_rows and neutral_rows:
            down_rows = list(reversed(neutral_rows[-4:]))

        st.session_state["tab2_last_scan"] = {
            "checked": checked2,
            "up": [t for _, t in up_rows[:8]],
            "down": [t for _, t in down_rows[:8]],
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

updated = "\n".join(lines[:start_t1] + replacement.splitlines() + lines[start_t3:]) + "\n"
ast.parse(updated)
app_path.write_text(updated, encoding="utf-8")
print("FIXED TAB 1 & TAB 2 WITH SESSION STATE & FALLBACK!")
