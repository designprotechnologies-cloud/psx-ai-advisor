import ast
import re
from pathlib import Path

app_path = Path("app.py")
txt = app_path.read_text(encoding="utf-8")

# 1. Replace helper functions with automatic AI logging + live/DB target verification
helper_start = txt.find("def _ensure_ai_rec_table(conn):")
tabs_decl = txt.find("tab1, tab2, tab3, tab4, tab5, tab6 = st.tabs([")
if helper_start == -1 or tabs_decl == -1:
    raise RuntimeError("Could not find helper block or tabs declaration in app.py")

new_helpers = '''def _ensure_ai_rec_table(conn):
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
            rec_date TEXT DEFAULT '',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            achieved_at TEXT
        )
    """)
    cols = [r[1] for r in conn.execute("PRAGMA table_info(ai_recommendations)").fetchall()]
    if "rec_date" not in cols:
        conn.execute("ALTER TABLE ai_recommendations ADD COLUMN rec_date TEXT DEFAULT ''")
    conn.commit()

def _auto_log_ai_recommendations(calls_list):
    import sqlite3
    from datetime import datetime
    from pathlib import Path

    if not calls_list:
        return
    db_file = Path("data/psx_market.db")
    db_file.parent.mkdir(parents=True, exist_ok=True)
    today_ymd = datetime.now().strftime("%Y-%m-%d")

    conn = sqlite3.connect(str(db_file))
    try:
        _ensure_ai_rec_table(conn)
        for item in calls_list:
            sym = str(item.get("symbol", "")).upper().strip()
            action = str(item.get("action", "")).upper().strip()
            entry_px = float(item.get("entry_price", 0.0))
            target_px = float(item.get("target_price", 0.0))
            notes = str(item.get("notes", "")).strip()
            if not sym or entry_px <= 0 or target_px <= 0 or action not in ("UP", "DOWN", "BUY", "SELL"):
                continue

            norm_action = "UP" if action in ("UP", "BUY") else "DOWN"
            existing = conn.execute(
                "SELECT id FROM ai_recommendations WHERE UPPER(symbol) = ? AND action = ? AND (rec_date = ? OR DATE(created_at) = ?)",
                (sym, norm_action, today_ymd, today_ymd),
            ).fetchone()

            if not existing:
                conn.execute(
                    """
                    INSERT INTO ai_recommendations (symbol, action, entry_price, target_price, status, notes, rec_date)
                    VALUES (?, ?, ?, ?, 'ACTIVE', ?, ?)
                    """,
                    (sym, norm_action, entry_px, target_px, notes, today_ymd),
                )
        conn.commit()
    finally:
        conn.close()

def _fetch_live_px_quick(sym: str):
    import urllib.request
    url = f"https://dps.psx.com.pk/company/{sym}"
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"},
    )
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            html = resp.read().decode("utf-8", errors="ignore")
        m_price = re.search(r'class="quote__close"[^>]*>\\s*Rs\\.\\s*([0-9,]+(?:\\.[0-9]+)?)', html, re.I)
        if not m_price:
            m_price = re.search(r'Rs\\.\\s*([0-9,]+\\.[0-9]{2})', html)
        if m_price:
            return float(m_price.group(1).replace(",", ""))
    except Exception:
        pass
    return None

def _sync_and_load_recommendations(check_live: bool = False):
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
            "SELECT id, symbol, action, entry_price, target_price, status, notes, rec_date, created_at, achieved_at FROM ai_recommendations ORDER BY id DESC"
        ).fetchall()

        updated_rows = []
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
        today_ymd = datetime.now().strftime("%Y-%m-%d")
        changed = False
        live_cache = {}

        for r in recs:
            rec_id, sym, action, entry_px, target_px, status, notes, rec_date, created_at, achieved_at = r
            sym_u = str(sym).upper().strip()

            row_px = conn.execute(
                "SELECT close, trade_date FROM daily_prices WHERE UPPER(symbol) = ? ORDER BY trade_date DESC LIMIT 1",
                (sym_u,),
            ).fetchone()
            db_px = float(row_px[0]) if (row_px and row_px[0] is not None) else None
            trade_dt = str(row_px[1]) if (row_px and row_px[1]) else ""

            curr_px = db_px
            if check_live:
                if sym_u not in live_cache:
                    live_cache[sym_u] = _fetch_live_px_quick(sym_u)
                if live_cache[sym_u] is not None and live_cache[sym_u] > 0:
                    curr_px = live_cache[sym_u]
                    try:
                        conn.execute(
                            "INSERT OR REPLACE INTO daily_prices (symbol, trade_date, open, high, low, close, volume) VALUES (?, ?, ?, ?, ?, ?, COALESCE((SELECT volume FROM daily_prices WHERE symbol=? AND trade_date=?), 0))",
                            (sym_u, today_ymd, curr_px, curr_px, curr_px, curr_px, sym_u, today_ymd),
                        )
                        changed = True
                    except Exception:
                        pass

            if curr_px is None:
                curr_px = float(entry_px)

            act_raw = str(action).upper().strip()
            norm_act = "UP" if act_raw in ("UP", "BUY") else "DOWN"
            new_status = str(status or "ACTIVE").upper().strip()

            if new_status != "TARGET_ACHIEVED":
                if norm_act == "UP" and curr_px >= float(target_px):
                    new_status = "TARGET_ACHIEVED"
                    achieved_at = achieved_at or now_str
                    changed = True
                elif norm_act == "DOWN" and curr_px <= float(target_px):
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
            if norm_act == "UP":
                move_pct = ((curr_px - entry_val) / entry_val * 100.0) if entry_val > 0 else 0.0
                target_pct = ((target_val - entry_val) / entry_val * 100.0) if entry_val > 0 else 0.0
                prog_pct = ((curr_px - entry_val) / (target_val - entry_val) * 100.0) if target_val != entry_val else 0.0
            else:
                move_pct = ((entry_val - curr_px) / entry_val * 100.0) if entry_val > 0 else 0.0
                target_pct = ((entry_val - target_val) / entry_val * 100.0) if entry_val > 0 else 0.0
                prog_pct = ((entry_val - curr_px) / (entry_val - target_val) * 100.0) if entry_val != target_val else 0.0

            raw_dt = (rec_date or (created_at[:10] if created_at else today_ymd)).strip()
            try:
                dt_obj = datetime.strptime(raw_dt[:10], "%Y-%m-%d")
                pretty_dt = dt_obj.strftime("%a, %d %b %Y")
            except Exception:
                pretty_dt = raw_dt

            updated_rows.append({
                "id": rec_id,
                "symbol": sym_u,
                "action": norm_act,
                "entry_price": entry_val,
                "target_price": target_val,
                "curr_price": curr_px,
                "trade_date": trade_dt,
                "status": new_status,
                "move_pct": move_pct,
                "target_pct": target_pct,
                "prog_pct": prog_pct,
                "notes": notes or "",
                "rec_date": raw_dt,
                "pretty_date": pretty_dt,
                "achieved_at": achieved_at or "",
            })

        if changed:
            conn.commit()
        return updated_rows, ""
    finally:
        conn.close()

'''

txt = txt[:helper_start] + new_helpers + txt[tabs_decl:]

# 2. Hook Tab 1 scan to automatically save AI Upside Picks + targets
old_t1_save = '''            upside_pool.sort(key=lambda x: x["score"], reverse=True)
            st.session_state["tab1_last_picks"] = {
                "status": status_msg,
                "items": upside_pool[:5],
            }'''

new_t1_save = '''            upside_pool.sort(key=lambda x: x["score"], reverse=True)
            top_t1 = upside_pool[:5]
            auto_t1_calls = []
            for p in top_t1:
                sc = float(p["score"])
                up_pct = min(0.08, max(0.04, (sc - 45.0) / 800.0))
                t_px = round(float(p["price"]) * (1.0 + up_pct), 2)
                auto_t1_calls.append({
                    "symbol": p["symbol"],
                    "action": "UP",
                    "entry_price": float(p["price"]),
                    "target_price": t_px,
                    "notes": f"Smart Pick (+{up_pct*100:.1f}% Target) | {p['reason']}",
                })
            _auto_log_ai_recommendations(auto_t1_calls)
            st.session_state["tab1_last_picks"] = {
                "status": status_msg,
                "items": top_t1,
            }'''

if old_t1_save not in txt:
    raise RuntimeError("Could not find Tab 1 save block")
txt = txt.replace(old_t1_save, new_t1_save, 1)

# 3. Hook Tab 2 scan to automatically save AI UP & DOWN recommendations + targets
old_t2_save = '''            up_candidates.sort(key=lambda x: x[0], reverse=True)
            down_candidates.sort(key=lambda x: x[0], reverse=True)

            st.session_state["tab2_last_scan"] = {
                "status": status_msg,
                "up": [txt_item for _, txt_item in up_candidates[:6]],
                "down": [txt_item for _, txt_item in down_candidates[:6]],
            }'''

new_t2_save = '''            up_candidates.sort(key=lambda x: x[0], reverse=True)
            down_candidates.sort(key=lambda x: x[0], reverse=True)

            auto_t2_calls = []
            for sc_u, line_u in up_candidates[:5]:
                m_u = re.match(r"\\*\\*([A-Z0-9]+)\\*\\*\\s*\\(PKR\\s*([0-9.]+)\\)\\s*(?:—|â€”|-)\\s*(.*)", line_u)
                if m_u:
                    sym_u, px_u, rsn_u = m_u.group(1), float(m_u.group(2)), m_u.group(3)
                    up_pct = min(0.08, max(0.04, (float(sc_u) - 45.0) / 800.0))
                    auto_t2_calls.append({
                        "symbol": sym_u,
                        "action": "UP",
                        "entry_price": px_u,
                        "target_price": round(px_u * (1.0 + up_pct), 2),
                        "notes": f"AI Bullish Call (+{up_pct*100:.1f}%) | {rsn_u}",
                    })

            for sc_d, line_d in down_candidates[:5]:
                m_d = re.match(r"\\*\\*([A-Z0-9]+)\\*\\*\\s*\\(PKR\\s*([0-9.]+)\\)\\s*(?:—|â€”|-)\\s*(.*)", line_d)
                if m_d:
                    sym_d, px_d, rsn_d = m_d.group(1), float(m_d.group(2)), m_d.group(3)
                    dn_pct = min(0.08, max(0.04, (float(sc_d) - 45.0) / 800.0))
                    auto_t2_calls.append({
                        "symbol": sym_d,
                        "action": "DOWN",
                        "entry_price": px_d,
                        "target_price": round(px_d * (1.0 - dn_pct), 2),
                        "notes": f"AI Bearish Call (-{dn_pct*100:.1f}%) | {rsn_d}",
                    })

            _auto_log_ai_recommendations(auto_t2_calls)

            st.session_state["tab2_last_scan"] = {
                "status": status_msg,
                "up": [txt_item for _, txt_item in up_candidates[:6]],
                "down": [txt_item for _, txt_item in down_candidates[:6]],
            }'''

if old_t2_save not in txt:
    raise RuntimeError("Could not find Tab 2 save block")
txt = txt.replace(old_t2_save, new_t2_save, 1)

# 4. Replace Tab 6 UI (NO manual form — 100% automatic AI calls + highlighted target hits)
tab6_start = txt.find("with tab6:")
if tab6_start == -1:
    raise RuntimeError("Could not find with tab6:")

new_tab6 = '''with tab6:
    st.subheader("AI Recommendations & Target Hit Tracker")
    st.caption("Jab bhi AI kisi share ke upar ya neeche jane ki recommendation deta hai, woh yahan date ke sath auto-save hoti hai — aur target hit hone par green highlight ho jati hai.")

    c_btn1, c_btn2 = st.columns([1.2, 2.8])
    with c_btn1:
        live_sync_clicked = st.button("Live PSX Prices Check Karein", type="primary", key="btn_live_target_check")

    recs_data, err_msg = _sync_and_load_recommendations(check_live=live_sync_clicked)
    if err_msg:
        st.warning(err_msg)
    elif not recs_data:
        st.info("Abhi tak AI ne koi recommendation log nahi ki. Pehle 'Amount Based Smart Picks' ya 'Buying/Selling Report & AI Tip' mein scan chalayein — AI ke calls yahan automatically aa jayenge.")
    else:
        achieved_list = [x for x in recs_data if x["status"] == "TARGET_ACHIEVED"]
        active_list = [x for x in recs_data if x["status"] != "TARGET_ACHIEVED"]

        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Total AI Calls", len(recs_data))
        m2.metric("Target Hit (Highlighted)", len(achieved_list))
        m3.metric("Still Tracking", len(active_list))
        win_rate = (len(achieved_list) / len(recs_data) * 100.0) if recs_data else 0.0
        m4.metric("AI Accuracy", f"{win_rate:.1f}%")

        if achieved_list:
            st.markdown("### Target Hit Karne Walay Shares (Highlighted)")
            for item in achieved_list:
                dir_label = "UPAR JANE KI CALL (BULLISH)" if item["action"] == "UP" else "NEECHE JANE KI CALL (BEARISH)"
                arrow_txt = "Upar Gaya" if item["action"] == "UP" else "Neeche Gaya"
                st.markdown(
                    f"""
                    <div style="background: linear-gradient(90deg, rgba(22,163,74,0.28), rgba(21,128,61,0.14));
                                border: 2px solid #22c55e;
                                border-left: 8px solid #16a34a;
                                border-radius: 10px;
                                padding: 13px 16px;
                                margin-bottom: 10px;">
                        <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:8px;">
                            <span style="font-size:1.08rem; font-weight:700; color:#4ade80;">
                                {item['symbol']} &mdash; {dir_label}
                            </span>
                            <span style="background:#16a34a; color:#ffffff; padding:3px 11px; border-radius:999px; font-size:0.78rem; font-weight:700;">
                                TARGET HIT ({item['pretty_date']})
                            </span>
                        </div>
                        <div style="margin-top:6px; font-size:0.93rem;">
                            <b>AI Call Date:</b> {item['pretty_date']} &nbsp;|&nbsp;
                            <b>Call Price:</b> Rs. {item['entry_price']:.2f} &nbsp;|&nbsp;
                            <b>AI Target:</b> Rs. {item['target_price']:.2f} &nbsp;|&nbsp;
                            <b>Market Price:</b> Rs. {item['curr_price']:.2f} ({arrow_txt}: {item['move_pct']:+.2f}%)
                        </div>
                        <div style="margin-top:4px; font-size:0.82rem; opacity:0.9;">
                            {item['notes']} {('&bull; Hit Time: ' + item['achieved_at']) if item['achieved_at'] else ''}
                        </div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
        else:
            st.info("Abhi kisi active AI call ne apna target hit nahi kiya. 'Live PSX Prices Check Karein' dabayein ya agle session ke baad check karein.")

        st.markdown("### Tamam AI Recommendations (Date-Wise History)")
        ordered_all = achieved_list + active_list
        table_rows = []
        for x in ordered_all:
            status_lbl = "TARGET HIT" if x["status"] == "TARGET_ACHIEVED" else "ACTIVE"
            call_lbl = "UPAR (BUY)" if x["action"] == "UP" else "NEECHE (SELL)"
            table_rows.append({
                "Status": status_lbl,
                "AI Call Date": x["pretty_date"],
                "Symbol": x["symbol"],
                "Direction": call_lbl,
                "Call Price (PKR)": round(x["entry_price"], 2),
                "AI Target (PKR)": round(x["target_price"], 2),
                "Current (PKR)": round(x["curr_price"], 2),
                "Move %": round(x["move_pct"], 2),
                "AI Reason": x["notes"],
            })
        st.dataframe(table_rows, width="stretch")
'''

final_txt = txt[:tab6_start] + new_tab6 + "\n"
ast.parse(final_txt)
app_path.write_text(final_txt, encoding="utf-8")
print("AUTO AI CALL TRACKER APPLIED & SYNTAX OK!")
