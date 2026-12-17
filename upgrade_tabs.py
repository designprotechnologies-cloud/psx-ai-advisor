import ast
from pathlib import Path

app_path = Path("app.py")
lines = app_path.read_text(encoding="utf-8").splitlines()

start_t1 = next(i for i, ln in enumerate(lines) if ln.startswith("with tab1:"))
start_t2 = next(i for i, ln in enumerate(lines) if ln.startswith("with tab2:"))
start_t3 = next(i for i, ln in enumerate(lines) if ln.startswith("with tab3:"))

new_tab1 = """with tab1:
    st.subheader("Top High-Conviction Upside Picks (Amount Based)")
    st.caption("Sirf wohi चुनिंदा (top max 5) shares jin mein buying flow, news/financials aur volume strong upside dikhate hain.")
    picks_amt = st.number_input(
        "Kitni Amount Invest Karni Hai? (PKR)",
        min_value=100.0,
        value=float(st.session_state.get("investment_pkr", 50000.0)),
        step=500.0,
        key="tab1_invest_amount",
    )
    st.session_state["investment_pkr"] = picks_amt

    if st.button("Find Top Upside Shares", type="primary", key="btn_top_upside"):
        top_upside = []
        scan_list = list(dict.fromkeys(list(PSX_ALL_UNIVERSE)[:60]))
        for sym in scan_list:
            try:
                df = load_symbol_df(sym, limit=60)
                if df is None or df.empty or len(df) < 35:
                    continue
                ind = compute_indicators(df)
                if "error" in ind:
                    continue
                flow = summarize_flow_for_symbol(sym)
                setup = score_setup(ind, flow, False)
                intel = parse_psx_company_intel(sym) or {}
                news_scan = scan_news_risk_and_catalysts(str(intel))

                if news_scan.get("bias") == "DOWN":
                    continue

                vol_r = float(ind.get("vol_ratio") or 1.0)
                buy_p = float(ind.get("buy_pct") or 50.0)
                score = float(setup.get("score") or 0.0)
                has_pos_news = bool(news_scan.get("positive_keywords"))

                if score >= 62 and (vol_r >= 1.15 or buy_p >= 52 or has_pos_news):
                    px = float(ind.get("close") or 0.0)
                    qty = int(picks_amt // px) if px > 0 else 0
                    reasons = []
                    if has_pos_news:
                        reasons.append("Catalyst: " + ", ".join(news_scan["positive_keywords"][:2]))
                    if buy_p >= 52:
                        reasons.append(f"Buy Pressure {buy_p:.0f}%")
                    if vol_r >= 1.15:
                        reasons.append(f"Volume {vol_r:.2f}x")
                    if not reasons:
                        reasons.append(f"Setup Score {score:.0f} & Momentum")

                    top_upside.append({
                        "symbol": sym,
                        "score": score,
                        "price": px,
                        "qty": qty,
                        "est_cost": round(qty * px, 2),
                        "reason": " | ".join(reasons),
                    })
            except Exception:
                continue

        top_upside.sort(key=lambda x: x["score"], reverse=True)
        top_5 = top_upside[:5]

        if not top_5:
            st.warning("Abhi strict criteria ke mutabiq koi high-conviction upside share nahi mila.")
        else:
            st.success(f"Top {len(top_5)} Upar Jane Walay Shares (PKR {picks_amt:,.0f} ke hisab se):")
            for item in top_5:
                st.markdown(
                    f"- **{item['symbol']}** — Rate: **PKR {item['price']:.2f}** | Est. Qty: **{item['qty']}** (~PKR {item['est_cost']:,.0f}) | Score: **{item['score']:.0f}**\\n"
                    f"  *Wajah:* {item['reason']}"
                )
"""

new_tab2 = """with tab2:
    st.subheader("Market-Wide Flow + Financial Report/News + Volume Scan")
    st.caption("Kisi share ka naam likhne ki zaroorat nahi — button dabayein aur upar ya neeche jane walay shares ki reason dekhein.")

    if st.button("Analyze Flow + Financial Report/News + Volume & Give AI Tip", type="primary"):
        up_list = []
        down_list = []
        scan_list = list(dict.fromkeys(list(PSX_ALL_UNIVERSE)[:60]))

        for sym in scan_list:
            try:
                df = load_symbol_df(sym, limit=60)
                if df is None or df.empty or len(df) < 35:
                    continue
                ind = compute_indicators(df)
                if "error" in ind:
                    continue
                flow = summarize_flow_for_symbol(sym)
                setup = score_setup(ind, flow, False)
                intel = parse_psx_company_intel(sym) or {}
                news_scan = scan_news_risk_and_catalysts(str(intel))

                vol_r = float(ind.get("vol_ratio") or 1.0)
                buy_p = float(ind.get("buy_pct") or 50.0)
                sell_p = float(ind.get("sell_pct") or 50.0)
                score = float(setup.get("score") or 50.0)
                px = float(ind.get("close") or 0.0)

                neg_kw = news_scan.get("negative_keywords") or []
                pos_kw = news_scan.get("positive_keywords") or []

                if neg_kw or sell_p >= 58 or score <= 38:
                    d_reasons = []
                    if neg_kw:
                        d_reasons.append("Risk/News: " + ", ".join(neg_kw[:2]))
                    if sell_p >= 58:
                        d_reasons.append(f"Sell Pressure {sell_p:.0f}%")
                    if score <= 38:
                        d_reasons.append(f"Weak Setup ({score:.0f})")
                    if vol_r >= 1.2:
                        d_reasons.append(f"Volume {vol_r:.2f}x")
                    down_list.append((score, f"**{sym}** (PKR {px:.2f}) — " + " | ".join(d_reasons)))
                elif pos_kw or (score >= 60 and buy_p >= 52):
                    u_reasons = []
                    if pos_kw:
                        u_reasons.append("Catalyst/News: " + ", ".join(pos_kw[:2]))
                    if buy_p >= 52:
                        u_reasons.append(f"Buy Pressure {buy_p:.0f}%")
                    if vol_r >= 1.15:
                        u_reasons.append(f"Volume {vol_r:.2f}x")
                    if score >= 60:
                        u_reasons.append(f"Setup ({score:.0f})")
                    up_list.append((score, f"**{sym}** (PKR {px:.2f}) — " + " | ".join(u_reasons)))
            except Exception:
                continue

        up_list.sort(key=lambda x: x[0], reverse=True)
        down_list.sort(key=lambda x: x[0])

        col_up, col_down = st.columns(2)
        with col_up:
            st.markdown("### Upar Jane Walay Shares (Bullish / Upside)")
            if not up_list:
                st.info("Abhi clear bullish catalyst wale shares kam hain.")
            else:
                for _, text_line in up_list[:8]:
                    st.markdown(f"- {text_line}")

        with col_down:
            st.markdown("### Neeche Jane Walay Shares (Bearish / Risk)")
            if not down_list:
                st.info("Abhi heavy downside risk wale shares kam hain.")
            else:
                for _, text_line in down_list[:8]:
                    st.markdown(f"- {text_line}")
"""

updated_lines = (
    lines[:start_t1]
    + new_tab1.splitlines()
    + new_tab2.splitlines()
    + lines[start_t3:]
)
updated_txt = "\n".join(updated_lines) + "\n"
ast.parse(updated_txt)
app_path.write_text(updated_txt, encoding="utf-8")
print("TAB 1 & TAB 2 UPGRADED & SYNTAX OK!")
