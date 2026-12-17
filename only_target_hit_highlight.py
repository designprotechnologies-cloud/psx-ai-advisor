import ast
from pathlib import Path

app_path = Path("app.py")
txt = app_path.read_text(encoding="utf-8")

tab6_start = txt.find("with tab6:")
if tab6_start == -1:
    raise RuntimeError("Could not find with tab6: in app.py")

updated_tab6 = '''with tab6:
    st.subheader("AI Tips — Target Achieved Shares")
    st.caption("Jin shares ki Buy/Sell tip AI ne khud di aur un shares ne apna target hit kar liya, woh yahan highlight hue show hotay hain.")

    c_btn1, c_btn2 = st.columns([1.3, 2.7])
    with c_btn1:
        live_sync_clicked = st.button("Live PSX Prices Check Karein", type="primary", key="btn_live_target_check")

    recs_data, err_msg = _sync_and_load_recommendations(check_live=live_sync_clicked)
    if err_msg:
        st.warning(err_msg)
    elif not recs_data:
        st.info("Abhi tak AI ne koi Buy/Sell tip nahi di. 'PSX AI Expert Chat' mein kisi share ke Buy/Sell aur target ke baray mein poochein.")
    else:
        achieved_list = [x for x in recs_data if x["status"] == "TARGET_ACHIEVED"]
        pending_list = [x for x in recs_data if x["status"] != "TARGET_ACHIEVED"]

        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Total AI Tips", len(recs_data))
        m2.metric("Target Achieved", len(achieved_list))
        m3.metric("Pending Targets", len(pending_list))
        achieved_acc = (sum(x["accuracy_pct"] for x in achieved_list) / len(achieved_list)) if achieved_list else 0.0
        m4.metric("Achieved Accuracy", f"{achieved_acc:.1f}%" if achieved_list else "0.0%")

        if achieved_list:
            st.markdown("### Target Hit Karne Walay Shares")
            for item in achieved_list:
                tip_dir = "BUY CALL" if item["action"] == "BUY" else "SELL CALL"
                st.markdown(
                    f"""
                    <div style="background: linear-gradient(90deg, rgba(22,163,74,0.32), rgba(21,128,61,0.16));
                                border: 2px solid #22c55e;
                                border-left: 9px solid #16a34a;
                                border-radius: 12px;
                                padding: 14px 18px;
                                margin-bottom: 12px;
                                box-shadow: 0 0 14px rgba(34,197,94,0.22);">
                        <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:8px;">
                            <span style="font-size:1.15rem; font-weight:800; color:#4ade80;">
                                {item['symbol']} &mdash; {tip_dir} (TARGET ACHIEVED)
                            </span>
                            <span style="background:#16a34a; color:#ffffff; padding:4px 12px; border-radius:999px; font-size:0.84rem; font-weight:800;">
                                ACCURACY: {item['accuracy_pct']:.1f}%
                            </span>
                        </div>
                        <div style="margin-top:8px; font-size:0.95rem;">
                            <b>Tip Date:</b> {item['pretty_date']} ({item['timeframe']}) &nbsp;|&nbsp;
                            <b>Call Price:</b> Rs. {item['entry_price']:.2f} &nbsp;|&nbsp;
                            <b>Target:</b> Rs. {item['target_price']:.2f} &nbsp;|&nbsp;
                            <b>Current / Hit Price:</b> Rs. {item['curr_price']:.2f} ({item['pnl_pct']:+.2f}%)
                        </div>
                        <div style="margin-top:5px; font-size:0.84rem; opacity:0.92;">
                            {item['notes']} {('&bull; Achieved: ' + item['achieved_at']) if item['achieved_at'] else ''}
                        </div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
        else:
            st.info("Abhi kisi share ne apna target achieve nahi kiya. 'Live PSX Prices Check Karein' dabayein ya market movement ke baad dobara check karein.")

        if pending_list:
            with st.expander(f"Active / Pending AI Tips ({len(pending_list)})", expanded=False):
                pending_rows = []
                for x in pending_list:
                    pending_rows.append({
                        "Tip Date": x["pretty_date"],
                        "Timeframe": x["timeframe"],
                        "Symbol": x["symbol"],
                        "Tip": x["action"],
                        "Call Price (PKR)": round(x["entry_price"], 2),
                        "Target (PKR)": round(x["target_price"], 2),
                        "Current (PKR)": round(x["curr_price"], 2),
                        "Accuracy %": f"{x['accuracy_pct']:.1f}%",
                        "Move %": f"{x['pnl_pct']:+.2f}%",
                    })
                st.dataframe(pending_rows, width="stretch")
'''

final_txt = txt[:tab6_start] + updated_tab6 + "\n"
ast.parse(final_txt)
app_path.write_text(final_txt, encoding="utf-8")
print("TARGET ACHIEVED HIGHLIGHT TAB UPDATED & SYNTAX OK!")
