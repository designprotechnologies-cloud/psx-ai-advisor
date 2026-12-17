import ast
from pathlib import Path

app_path = Path("app.py")
txt = app_path.read_text(encoding="utf-8")

old_tabs = '''tab1, tab2, tab3, tab4, tab5 = st.tabs([
    "Amount Based Smart Picks",
    "Buying/Selling Report & AI Tip",
    "PSX AI Expert Chat",
    "Financial Report & News",
    "Packages & Overview"
])'''

new_tabs = '''tab1, tab2, tab3, tab4, tab5, tab6 = st.tabs([
    "Amount Based Smart Picks",
    "Buying/Selling Report & AI Tip",
    "PSX AI Expert Chat",
    "Financial Report & News",
    "Packages & Overview",
    "AI Calls & Target Tracker"
])'''

if old_tabs not in txt:
    raise RuntimeError("Could not find exact st.tabs block in app.py")

helper_code = '''
def _ensure_ai_rec_table(conn):
    conn.execute("""
        CREATE TABLE IF NOT EXISTS ai_recommendations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            symbol TEXT NOT NULL,
            action TEXT NOT NULL,
            entry_price REAL NOT NULL,
            target_price REAL NOT NULL,
            stop_loss REAL DEFAULT 0,
            status TEXT DEFAULT 'ACTIVE',
            notes TEXT DEFAULT '',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            achieved_at TEXT
        )
    """)
    conn.commit()

def _get_latest_sym_price(conn, sym: str):
    row = conn.execute(
        "SELECT close, trade_date FROM daily_prices WHERE UPPER(symbol) = UPPER(?) ORDER BY trade_date DESC LIMIT 1",
        (sym.strip(),),
    ).fetchone()
    if row and row[0] is not None:
        return float(row[0]), str(row[1] or "")
    return None, ""

def _sync_and_load_recommendations():
    import sqlite3
    from datetime import datetime
    from pathlib import Path

    db_file = Path("data/psx_market.db")
    if not db_file.exists():
        return [], "data/psx_market.db nahi mili."

    conn = sqlite3.connect(str(db_file))
    try:
        _ensure_ai_rec_table(conn)
        recs = conn.execute(
            "SELECT id, symbol, action, entry_price, target_price, stop_loss, status, notes, created_at, achieved_at FROM ai_recommendations ORDER BY id DESC"
        ).fetchall()

        updated_rows = []
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        changed = False

        for r in recs:
            rec_id, sym, action, entry_px, target_px, sl_px, status, notes, created_at, achieved_at = r
            latest_px, trade_dt = _get_latest_sym_price(conn, sym)
            curr_px = latest_px if latest_px is not None else float(entry_px)
            act_upper = str(action).upper().strip()
            new_status = str(status or "ACTIVE").upper().strip()

            if new_status != "TARGET_ACHIEVED" and latest_px is not None:
                if act_upper == "BUY" and latest_px >= float(target_px):
                    new_status = "TARGET_ACHIEVED"
                    achieved_at = achieved_at or now_str
                    changed = True
                elif act_upper == "SELL" and latest_px <= float(target_px):
                    new_status = "TARGET_ACHIEVED"
                    achieved_at = achieved_at or now_str
                    changed = True

            if changed:
                conn.execute(
                    "UPDATE ai_recommendations SET status = ?, achieved_at = ? WHERE id = ?",
                    (new_status, achieved_at, rec_id),
                )

            entry_val = float(entry_px)
            target_val = float(target_px)
            if act_upper == "BUY":
                pnl_pct = ((curr_px - entry_val) / entry_val * 100.0) if entry_val > 0 else 0.0
                prog_pct = ((curr_px - entry_val) / (target_val - entry_val) * 100.0) if target_val != entry_val else 0.0
            else:
                pnl_pct = ((entry_val - curr_px) / entry_val * 100.0) if entry_val > 0 else 0.0
                prog_pct = ((entry_val - curr_px) / (entry_val - target_val) * 100.0) if entry_val != target_val else 0.0

            updated_rows.append({
                "id": rec_id,
                "symbol": str(sym).upper().strip(),
                "action": act_upper,
                "entry_price": entry_val,
                "target_price": target_val,
                "stop_loss": float(sl_px or 0.0),
                "curr_price": curr_px,
                "trade_date": trade_dt,
                "status": new_status,
                "pnl_pct": pnl_pct,
                "prog_pct": prog_pct,
                "notes": notes or "",
                "created_at": created_at or "",
                "achieved_at": achieved_at or "",
            })

        if changed:
            conn.commit()
        return updated_rows, ""
    finally:
        conn.close()

def _add_recommendation(symbol: str, action: str, entry_price: float, target_price: float, stop_loss: float, notes: str):
    import sqlite3
    from pathlib import Path
    db_file = Path("data/psx_market.db")
    db_file.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_file))
    try:
        _ensure_ai_rec_table(conn)
        conn.execute(
            "INSERT INTO ai_recommendations (symbol, action, entry_price, target_price, stop_loss, status, notes) VALUES (?, ?, ?, ?, ?, 'ACTIVE', ?)",
            (symbol.upper().strip(), action.upper().strip(), float(entry_price), float(target_price), float(stop_loss), notes.strip()),
        )
        conn.commit()
    finally:
        conn.close()
'''

tab6_block = '''
with tab6:
    st.subheader("AI Buy/Sell Calls & Target Achievement Tracker")
    st.caption("Jo shares apna target achieve kar lete hain, woh green highlight aur 'TARGET ACHIEVED' badge ke sath upar show hotay hain.")

    col_act1, col_act2 = st.columns([1, 3])
    with col_act1:
        if st.button("Recheck Targets Now", type="primary", key="btn_recheck_targets"):
            st.rerun()

    with st.expander("+ Add New Buy / Sell Recommendation", expanded=False):
        with st.form("add_ai_rec_form"):
            c1, c2, c3 = st.columns(3)
            r_sym = c1.text_input("Symbol (e.g. PSO, OGDC, PRL)").upper().strip()
            r_act = c2.selectbox("Recommendation", ["BUY", "SELL"])
            r_entry = c3.number_input("Entry Price (PKR)", min_value=0.01, value=100.0, step=0.5)

            c4, c5 = st.columns(2)
            r_target = c4.number_input("Target Price (PKR)", min_value=0.01, value=110.0, step=0.5)
            r_sl = c5.number_input("Stop Loss (PKR, optional)", min_value=0.0, value=0.0, step=0.5)
            r_notes = st.text_input("Reason / AI Note", placeholder="Volume breakout, institutional flow, support bounce...")
            r_sub = st.form_submit_button("Save Recommendation")
            if r_sub and r_sym:
                _add_recommendation(r_sym, r_act, r_entry, r_target, r_sl, r_notes)
                st.success(f"{r_sym} ({r_act}) recommendation save ho gayi!")
                st.rerun()

    recs_data, err_msg = _sync_and_load_recommendations()
    if err_msg:
        st.warning(err_msg)
    elif not recs_data:
        st.info("Abhi koi Buy/Sell recommendation save nahi hai. Upar '+ Add New Buy / Sell Recommendation' se add karein.")
    else:
        achieved_list = [x for x in recs_data if x["status"] == "TARGET_ACHIEVED"]
        active_list = [x for x in recs_data if x["status"] != "TARGET_ACHIEVED"]

        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Total Calls", len(recs_data))
        m2.metric("Targets Achieved", len(achieved_list))
        m3.metric("Active Calls", len(active_list))
        win_rate = (len(achieved_list) / len(recs_data) * 100.0) if recs_data else 0.0
        m4.metric("Target Hit Rate", f"{win_rate:.1f}%")

        if achieved_list:
            st.markdown("### Target Achieved Shares (Highlighted)")
            for item in achieved_list:
                st.markdown(
                    f"""
                    <div style="background: linear-gradient(90deg, rgba(22,163,74,0.22), rgba(21,128,61,0.12));
                                border: 2px solid #22c55e;
                                border-left: 8px solid #16a34a;
                                border-radius: 10px;
                                padding: 12px 16px;
                                margin-bottom: 10px;">
                        <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap;">
                            <span style="font-size:1.1rem; font-weight:700; color:#4ade80;">
                                {item['symbol']} &mdash; {item['action']}
                            </span>
                            <span style="background:#16a34a; color:#ffffff; padding:3px 10px; border-radius:999px; font-size:0.78rem; font-weight:700;">
                                TARGET ACHIEVED
                            </span>
                        </div>
                        <div style="margin-top:6px; font-size:0.92rem;">
                            <b>Entry:</b> Rs. {item['entry_price']:.2f} &nbsp;|&nbsp;
                            <b>Target:</b> Rs. {item['target_price']:.2f} &nbsp;|&nbsp;
                            <b>Current Price:</b> Rs. {item['curr_price']:.2f} &nbsp;|&nbsp;
                            <b>Return:</b> {item['pnl_pct']:+.2f}%
                        </div>
                        <div style="margin-top:4px; font-size:0.82rem; opacity:0.9;">
                            {item['notes']} {('&bull; Achieved: ' + item['achieved_at']) if item['achieved_at'] else ''}
                        </div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )

        st.markdown("### All Recommendations & Active Tracking")
        ordered_all = achieved_list + active_list
        table_rows = []
        for x in ordered_all:
            badge = "TARGET ACHIEVED" if x["status"] == "TARGET_ACHIEVED" else "ACTIVE"
            table_rows.append({
                "Status": badge,
                "Symbol": x["symbol"],
                "Call": x["action"],
                "Entry (PKR)": round(x["entry_price"], 2),
                "Target (PKR)": round(x["target_price"], 2),
                "Current (PKR)": round(x["curr_price"], 2),
                "Return %": round(x["pnl_pct"], 2),
                "Target Progress %": round(x["prog_pct"], 1),
                "Note": x["notes"],
            })
        st.dataframe(table_rows, width="stretch")
'''

# Inject helper functions before main tabs creation
anchor_tabs = txt.find(old_tabs)
prefix = txt[:anchor_tabs]
last_def = prefix.rfind("\ndef ")
if last_def != -1:
    # place helpers right before st.tabs block at module/app level
    txt_with_tabs = txt[:anchor_tabs] + helper_code + "\n" + new_tabs + txt[anchor_tabs + len(old_tabs):]
else:
    txt_with_tabs = txt[:anchor_tabs] + helper_code + "\n" + new_tabs + txt[anchor_tabs + len(old_tabs):]

# Append tab6_block at end of file
final_txt = txt_with_tabs.rstrip() + "\n" + tab6_block + "\n"
ast.parse(final_txt)
app_path.write_text(final_txt, encoding="utf-8")
print("TAB 6 (AI Calls & Target Tracker) ADDED & SYNTAX OK!")
