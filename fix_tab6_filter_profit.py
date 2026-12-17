import ast
from pathlib import Path

app_path = Path("app.py")
if not app_path.exists():
    raise RuntimeError("app.py nahi mili.")

txt = app_path.read_text(encoding="utf-8")
tab6_start = txt.find("with tab6:")
if tab6_start == -1:
    raise RuntimeError("Could not locate with tab6: in app.py")

updated_tab6 = '''with tab6:
    st.subheader("Target Achieved Shares, Position Planner & Accuracy Engine")
    st.caption("AI ne jin shares ki Buy/Sell tip di aur unhon ne target hit kiya, woh yahan highlight + Accuracy % ke sath show hotay hain — sath mein Position Sizing calculator bhi maujood hai.")

    recs_data, err_msg = _sync_and_load_recommendations(check_live=False)
    if err_msg:
        st.warning(err_msg)
    else:
        achieved_list = [x for x in recs_data if x["status"] == "TARGET_ACHIEVED"]
        pending_list = [x for x in recs_data if x["status"] != "TARGET_ACHIEVED"]

        avg_acc = (sum(x["accuracy_pct"] for x in recs_data) / len(recs_data)) if recs_data else 0.0
        win_rate = (len(achieved_list) / len(recs_data) * 100.0) if recs_data else 0.0

        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Total AI Calls", len(recs_data))
        m2.metric("Target Hit Shares", len(achieved_list))
        m3.metric("Win Rate", f"{win_rate:.1f}%")
        m4.metric("Avg Accuracy", f"{avg_acc:.1f}%")

        with st.expander("Smart Position Sizing & Risk/Reward Calculator", expanded=True):
            c_cap, c_sym = st.columns([1.2, 1.8])
            with c_cap:
                calc_capital = st.number_input(
                    "Investment Amount (PKR)",
                    min_value=1000.0,
                    value=100000.0,
                    step=5000.0,
                    key="tab6_calc_capital",
                )
            pool_for_calc = achieved_list + pending_list
            if pool_for_calc:
                labels = [f"{x['symbol']} ({x['action']} @ Rs.{x['entry_price']:.2f} -> Target Rs.{x['target_price']:.2f})" for x in pool_for_calc]
                with c_sym:
                    sel_idx = st.selectbox("Select AI Setup", list(range(len(labels))), format_func=lambda i: labels[i], key="tab6_sel_setup")
                chosen = pool_for_calc[sel_idx]
                plan = _calc_position_plan(calc_capital, chosen["entry_price"], chosen["target_price"], chosen["stop_loss"], chosen["action"])
                move_pct = (
                    ((chosen["target_price"] - chosen["entry_price"]) / chosen["entry_price"]) * 100.0
                    if chosen["action"] == "BUY" and chosen["entry_price"] > 0
                    else (((chosen["entry_price"] - chosen["target_price"]) / chosen["entry_price"]) * 100.0 if chosen["entry_price"] > 0 else 0.0)
                )
                k1, k2, k3, k4 = st.columns(4)
                k1.metric("Suggested Shares", f"{plan['shares']:,}")
                k2.metric("Capital Used", f"Rs. {plan['used_amt']:,.0f}")
                k3.metric("Est. Target Profit", f"Rs. {plan['est_reward']:+,.0f} ({move_pct:+.2f}%)")
                k4.metric("Risk : Reward", f"1 : {plan['rr']:.2f}")
            else:
                st.caption("Position calculation ke liye pehle koi AI tip generate karein.")

        if achieved_list:
            st.markdown("### Highlighted Target Achieved Shares")
            for item in achieved_list:
                tip_dir = "BUY TIP" if item["action"] == "BUY" else "SELL TIP"
                st.markdown(
                    f"""
                    <div style="background: linear-gradient(90deg, rgba(22,163,74,0.36), rgba(21,128,61,0.20));
                                border: 2px solid #22c55e;
                                border-left: 10px solid #16a34a;
                                border-radius: 12px;
                                padding: 15px 18px;
                                margin-bottom: 12px;
                                box-shadow: 0 0 18px rgba(34,197,94,0.28);">
                        <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:8px;">
                            <span style="font-size:1.18rem; font-weight:800; color:#4ade80;">
                                {item['symbol']} &mdash; {tip_dir} (TARGET ACHIEVED)
                            </span>
                            <span style="background:#16a34a; color:#ffffff; padding:4px 14px; border-radius:999px; font-size:0.86rem; font-weight:800;">
                                Accuracy: {item['accuracy_pct']:.1f}% &bull; Conviction: {item['confidence_pct']:.0f}%
                            </span>
                        </div>
                        <div style="margin-top:8px; font-size:0.96rem;">
                            <b>Tip Date:</b> {item['pretty_date']} ({item['timeframe']}) &nbsp;|&nbsp;
                            <b>Entry:</b> Rs. {item['entry_price']:.2f} &nbsp;|&nbsp;
                            <b>Target:</b> Rs. {item['target_price']:.2f} &nbsp;|&nbsp;
                            <b>Stop-Loss:</b> Rs. {item['stop_loss']:.2f} &nbsp;|&nbsp;
                            <b>R:R:</b> 1:{item['rr_ratio']:.2f}
                        </div>
                        <div style="margin-top:5px; font-size:0.92rem;">
                            <b>Current / Hit Price:</b> Rs. {item['curr_price']:.2f} ({item['pnl_pct']:+.2f}%)
                        </div>
                        <div style="margin-top:5px; font-size:0.84rem; opacity:0.92;">
                            {item['notes']}
                        </div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
        else:
            st.info("Abhi kisi share ne apna target hit nahi kiya — jaise hi koi share target touch karega, woh yahan green highlight aur Accuracy % ke sath show hoga.")

        if pending_list:
            st.markdown("### Active Tracking & Risk/Target Setup")
            action_filter = st.radio(
                "Show Calls",
                ["All Calls", "BUY Only (Upside)", "SELL Only (Downside)"],
                horizontal=True,
                key="tab6_action_filter",
            )
            if action_filter == "BUY Only (Upside)":
                filtered_pending = [x for x in pending_list if x["action"] == "BUY"]
            elif action_filter == "SELL Only (Downside)":
                filtered_pending = [x for x in pending_list if x["action"] == "SELL"]
            else:
                filtered_pending = pending_list

            if filtered_pending:
                rows_tbl = []
                for x in filtered_pending:
                    rows_tbl.append({
                        "Date": x["pretty_date"],
                        "Symbol": x["symbol"],
                        "Action": x["action"],
                        "Entry (PKR)": round(x["entry_price"], 2),
                        "Target (PKR)": round(x["target_price"], 2),
                        "Stop-Loss (PKR)": round(x["stop_loss"], 2),
                        "Current (PKR)": round(x["curr_price"], 2),
                        "Accuracy %": f"{x['accuracy_pct']:.1f}%",
                        "Conviction %": f"{x['confidence_pct']:.0f}%",
                        "R:R": f"1:{x['rr_ratio']:.2f}",
                        "Timeframe": x["timeframe"],
                    })
                st.dataframe(rows_tbl, width="stretch")
            else:
                st.info("Is filter ke mutabiq koi active call maujood nahi hai.")
'''

final_txt = txt[:tab6_start] + updated_tab6 + "\n"
ast.parse(final_txt)
app_path.write_text(final_txt, encoding="utf-8")
print("TAB6 FILTER & PROFIT BREAKDOWN APPLIED & VERIFIED.")
