import ast
import re
from pathlib import Path

app_path = Path("app.py")
txt = app_path.read_text(encoding="utf-8")

# 1. Hook Tab 1 AI picks so they also auto-save into ai_recommendations
old_t1 = '''            upside_pool.sort(key=lambda x: x["score"], reverse=True)
            st.session_state["tab1_last_picks"] = {
                "status": status_msg,
                "items": upside_pool[:5],
            }'''

new_t1 = '''            upside_pool.sort(key=lambda x: x["score"], reverse=True)
            top_t1_items = upside_pool[:5]
            for p_item in top_t1_items:
                sc_val = float(p_item["score"])
                up_pct = min(0.08, max(0.04, (sc_val - 45.0) / 800.0))
                t_px = round(float(p_item["price"]) * (1.0 + up_pct), 2)
                _extract_and_save_chat_tips(
                    f"BUY {p_item['symbol']} at Rs. {p_item['price']:.2f} target Rs. {t_px:.2f} in 1-3 days ({p_item['reason']})",
                    p_item["symbol"],
                )
            st.session_state["tab1_last_picks"] = {
                "status": status_msg,
                "items": top_t1_items,
            }'''

if old_t1 in txt:
    txt = txt.replace(old_t1, new_t1, 1)

# 2. Hook Tab 2 AI Up/Down tips so they also auto-save into ai_recommendations
old_t2 = '''            up_candidates.sort(key=lambda x: x[0], reverse=True)
            down_candidates.sort(key=lambda x: x[0], reverse=True)

            st.session_state["tab2_last_scan"] = {
                "status": status_msg,
                "up": [txt_item for _, txt_item in up_candidates[:6]],
                "down": [txt_item for _, txt_item in down_candidates[:6]],
            }'''

new_t2 = '''            up_candidates.sort(key=lambda x: x[0], reverse=True)
            down_candidates.sort(key=lambda x: x[0], reverse=True)

            for sc_u, line_u in up_candidates[:5]:
                m_u = re.match(r"\\*\\*([A-Z0-9]+)\\*\\*\\s*\\(PKR\\s*([0-9.]+)\\)\\s*(?:—|â€”|-)\\s*(.*)", line_u)
                if m_u:
                    sym_u, px_u, rsn_u = m_u.group(1), float(m_u.group(2)), m_u.group(3)
                    up_pct = min(0.08, max(0.04, (float(sc_u) - 45.0) / 800.0))
                    t_u = round(px_u * (1.0 + up_pct), 2)
                    _extract_and_save_chat_tips(
                        f"BUY {sym_u} at Rs. {px_u:.2f} target Rs. {t_u:.2f} in 1-3 days ({rsn_u})",
                        sym_u,
                    )

            for sc_d, line_d in down_candidates[:5]:
                m_d = re.match(r"\\*\\*([A-Z0-9]+)\\*\\*\\s*\\(PKR\\s*([0-9.]+)\\)\\s*(?:—|â€”|-)\\s*(.*)", line_d)
                if m_d:
                    sym_d, px_d, rsn_d = m_d.group(1), float(m_d.group(2)), m_d.group(3)
                    dn_pct = min(0.08, max(0.04, (float(sc_d) - 45.0) / 800.0))
                    t_d = round(px_d * (1.0 - dn_pct), 2)
                    _extract_and_save_chat_tips(
                        f"SELL {sym_d} at Rs. {px_d:.2f} target Rs. {t_d:.2f} in 1-3 days ({rsn_d})",
                        sym_d,
                    )

            st.session_state["tab2_last_scan"] = {
                "status": status_msg,
                "up": [txt_item for _, txt_item in up_candidates[:6]],
                "down": [txt_item for _, txt_item in down_candidates[:6]],
            }'''

if old_t2 in txt:
    txt = txt.replace(old_t2, new_t2, 1)

# 3. Clean Tab 6: NO buttons, NO manual forms — automatic check + highlighted target-hit shares with Accuracy %
tab6_start = txt.find("with tab6:")
if tab6_start == -1:
    raise RuntimeError("Could not find with tab6: in app.py")

clean_tab6 = '''with tab6:
    st.subheader("Target Achieved Shares (AI Tips)")
    st.caption("AI ne jin shares ko buy ya sell karne ki tip di aur unhon ne apna target hit kar liya, woh yahan highlight hue show hotay hain.")

    recs_data, err_msg = _sync_and_load_recommendations(check_live=False)
    if err_msg:
        st.warning(err_msg)
    else:
        achieved_list = [x for x in recs_data if x["status"] == "TARGET_ACHIEVED"]
        near_or_active = [x for x in recs_data if x["status"] != "TARGET_ACHIEVED"]

        if achieved_list:
            for item in achieved_list:
                tip_dir = "BUY TIP" if item["action"] == "BUY" else "SELL TIP"
                st.markdown(
                    f"""
                    <div style="background: linear-gradient(90deg, rgba(22,163,74,0.34), rgba(21,128,61,0.18));
                                border: 2px solid #22c55e;
                                border-left: 10px solid #16a34a;
                                border-radius: 12px;
                                padding: 15px 18px;
                                margin-bottom: 12px;
                                box-shadow: 0 0 16px rgba(34,197,94,0.25);">
                        <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:8px;">
                            <span style="font-size:1.18rem; font-weight:800; color:#4ade80;">
                                {item['symbol']} &mdash; {tip_dir} (TARGET HIT)
                            </span>
                            <span style="background:#16a34a; color:#ffffff; padding:4px 14px; border-radius:999px; font-size:0.86rem; font-weight:800;">
                                Accuracy: {item['accuracy_pct']:.1f}%
                            </span>
                        </div>
                        <div style="margin-top:8px; font-size:0.96rem;">
                            <b>Tip Date:</b> {item['pretty_date']} ({item['timeframe']}) &nbsp;|&nbsp;
                            <b>Call Price:</b> Rs. {item['entry_price']:.2f} &nbsp;|&nbsp;
                            <b>Target Price:</b> Rs. {item['target_price']:.2f} &nbsp;|&nbsp;
                            <b>Hit / Current Price:</b> Rs. {item['curr_price']:.2f} ({item['pnl_pct']:+.2f}%)
                        </div>
                        <div style="margin-top:5px; font-size:0.84rem; opacity:0.92;">
                            {item['notes']}
                        </div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
        elif near_or_active:
            st.info("Abhi AI ki di hui active tips target ki taraf ja rahi hain — jaise hi koi share target hit karega, woh yahan green highlight ke sath show hoga.")
            for item in near_or_active[:10]:
                tip_dir = "BUY TIP" if item["action"] == "BUY" else "SELL TIP"
                st.markdown(
                    f"""
                    <div style="background: rgba(255,255,255,0.04);
                                border: 1px solid rgba(255,255,255,0.14);
                                border-left: 6px solid #eab308;
                                border-radius: 10px;
                                padding: 12px 16px;
                                margin-bottom: 10px;">
                        <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:8px;">
                            <span style="font-size:1.05rem; font-weight:700;">
                                {item['symbol']} &mdash; {tip_dir} (Tracking)
                            </span>
                            <span style="background:rgba(234,179,8,0.2); color:#facc15; padding:3px 11px; border-radius:999px; font-size:0.82rem; font-weight:700;">
                                Accuracy: {item['accuracy_pct']:.1f}%
                            </span>
                        </div>
                        <div style="margin-top:6px; font-size:0.92rem;">
                            <b>Tip Date:</b> {item['pretty_date']} ({item['timeframe']}) &nbsp;|&nbsp;
                            <b>Call Price:</b> Rs. {item['entry_price']:.2f} &nbsp;|&nbsp;
                            <b>Target Price:</b> Rs. {item['target_price']:.2f} &nbsp;|&nbsp;
                            <b>Current Price:</b> Rs. {item['curr_price']:.2f} ({item['pnl_pct']:+.2f}%)
                        </div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
        else:
            st.info("Abhi tak koi AI tip record nahi hui. Jaise hi AI Smart Picks, Buying/Selling Report, ya Expert Chat mein koi tip dega, woh yahan automatically track hogi.")
'''

final_txt = txt[:tab6_start] + clean_tab6 + "\n"
ast.parse(final_txt)
app_path.write_text(final_txt, encoding="utf-8")
print("CLEAN AUTO TRACKER APPLIED (NO EXTRA BUTTONS) & SYNTAX OK!")
