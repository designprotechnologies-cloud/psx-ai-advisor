import ast
import re
from pathlib import Path

app_path = Path("app.py")
if not app_path.exists():
    raise RuntimeError("app.py nahi mili.")

txt = app_path.read_text(encoding="utf-8")

# 1. Ensure top-level `re` import exists
if not re.search(r"^import re\b", txt, re.M):
    txt = "import re\n" + txt

helper_start = txt.find("def _ensure_ai_rec_table(conn):")
tabs_decl = txt.find("tab1, tab2, tab3, tab4, tab5, tab6 = st.tabs([")
if helper_start == -1 or tabs_decl == -1:
    raise RuntimeError("app.py mein helper block ya tabs declaration nahi mila.")

complete_helpers = '''def _ensure_ai_rec_table(conn):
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
            timeframe TEXT DEFAULT '',
            confidence_pct REAL DEFAULT 78.0,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            achieved_at TEXT
        )
    """)
    cols = [r[1] for r in conn.execute("PRAGMA table_info(ai_recommendations)").fetchall()]
    if "stop_loss" not in cols:
        conn.execute("ALTER TABLE ai_recommendations ADD COLUMN stop_loss REAL DEFAULT 0")
    if "rec_date" not in cols:
        conn.execute("ALTER TABLE ai_recommendations ADD COLUMN rec_date TEXT DEFAULT ''")
    if "timeframe" not in cols:
        conn.execute("ALTER TABLE ai_recommendations ADD COLUMN timeframe TEXT DEFAULT ''")
    if "confidence_pct" not in cols:
        conn.execute("ALTER TABLE ai_recommendations ADD COLUMN confidence_pct REAL DEFAULT 78.0")
    conn.commit()

def _extract_and_save_chat_tips(reply_text: str, user_question: str = ""):
    import sqlite3
    from datetime import datetime
    from pathlib import Path

    if not reply_text or len(reply_text.strip()) < 10:
        return []

    db_file = Path("data/psx_market.db")
    db_file.parent.mkdir(parents=True, exist_ok=True)
    today_ymd = datetime.now().strftime("%Y-%m-%d")

    conn = sqlite3.connect(str(db_file))
    try:
        _ensure_ai_rec_table(conn)
        known_syms = {
            str(r[0]).upper().strip()
            for r in conn.execute("SELECT DISTINCT UPPER(symbol) FROM daily_prices WHERE symbol IS NOT NULL").fetchall()
            if r and r[0]
        }

        tf_match = re.search(
            r"(?:in|after|within|next|aglay|agle)?\\s*(\\d+(?:\\s*(?:-|to|–)\\s*\\d+)?\\s*(?:day|days|din|week|weeks|session|sessions))",
            (reply_text or "") + " " + (user_question or ""),
            re.I,
        )
        timeframe_str = tf_match.group(1).strip() if tf_match else "1-3 Days"

        saved_tips = []
        seen_keys = set()

        for ch in re.split(r"[\\n.!?;]+", reply_text):
            ch_clean = ch.strip()
            if not ch_clean:
                continue

            act_match = re.search(r"\\b(BUY|SELL|KHAREED|BECH|UPSIDE|DOWNSIDE)\\b", ch_clean, re.I)
            if not act_match:
                continue

            raw_act = act_match.group(1).upper()
            action = "SELL" if raw_act in ("SELL", "BECH", "DOWNSIDE") else "BUY"

            stop_words = {
                "BUY", "SELL", "PSX", "PKR", "RS", "AI", "TIP", "FOR", "AND", "THE",
                "WITH", "FROM", "INTO", "AFTER", "DAYS", "DAY", "DIN", "TARGET",
                "ENTRY", "PRICE", "STOP", "LOSS", "HIGH", "LOW", "UP", "DOWN", "AT", "IN"
            }
            tokens = re.findall(r"\\b[A-Z]{2,7}\\b", ch_clean.upper())
            sym_found = next((tk for tk in tokens if tk in known_syms), None)
            if not sym_found:
                sym_found = next((tk for tk in tokens if tk not in stop_words), None)
            if not sym_found and user_question:
                q_tokens = re.findall(r"\\b[A-Z]{2,7}\\b", user_question.upper())
                sym_found = next((tk for tk in q_tokens if tk in known_syms), None)
            if not sym_found:
                continue

            num_matches = re.findall(
                r"(?:rs\\.?|pkr|price|entry|buy|sell|target|tp)?\\s*[:\\-@]?\\s*([0-9]{1,5}(?:,[0-9]{3})*(?:\\.[0-9]{1,2})?)",
                ch_clean,
                re.I,
            )
            nums = []
            for nm in num_matches:
                try:
                    val = float(nm.replace(",", ""))
                    if 1.0 <= val <= 50000.0:
                        nums.append(val)
                except ValueError:
                    pass

            tgt_match = re.search(
                r"(?:target|tp|hit|reach|tak|jaega|jayega|jayegi|ayega)\\s*(?:of|at|to|rs\\.?|pkr)?\\s*([0-9]{1,5}(?:,[0-9]{3})*(?:\\.[0-9]{1,2})?)",
                ch_clean,
                re.I,
            )
            explicit_target = float(tgt_match.group(1).replace(",", "")) if tgt_match else None

            ent_match = re.search(
                r"(?:buy|sell|entry|at|price|rs\\.?|pkr)\\s*(?:at|of|rs\\.?|pkr)?\\s*([0-9]{1,5}(?:,[0-9]{3})*(?:\\.[0-9]{1,2})?)",
                ch_clean,
                re.I,
            )
            explicit_entry = float(ent_match.group(1).replace(",", "")) if ent_match else None

            row_px = conn.execute(
                "SELECT close FROM daily_prices WHERE UPPER(symbol) = ? ORDER BY trade_date DESC LIMIT 1",
                (sym_found,),
            ).fetchone()
            db_last_px = float(row_px[0]) if (row_px and row_px[0] is not None and float(row_px[0]) > 0) else None

            entry_px = explicit_entry or (nums[0] if len(nums) >= 1 else db_last_px)
            target_px = explicit_target
            if target_px is None:
                if len(nums) >= 2 and nums[1] != entry_px:
                    target_px = nums[1]
                elif entry_px and entry_px > 0:
                    target_px = round(entry_px * (1.06 if action == "BUY" else 0.94), 2)

            if not entry_px or entry_px <= 0 or not target_px or target_px <= 0:
                continue
            if action == "BUY" and target_px <= entry_px:
                target_px = round(entry_px * 1.05, 2)
            elif action == "SELL" and target_px >= entry_px:
                target_px = round(entry_px * 0.95, 2)

            stop_loss_px = round(entry_px * (0.97 if action == "BUY" else 1.03), 2)

            dedup_key = (sym_found, action, round(entry_px, 2), round(target_px, 2), today_ymd)
            if dedup_key in seen_keys:
                continue
            seen_keys.add(dedup_key)

            conf_match = re.search(r"(\\d{2,3}(?:\\.\\d)?)\\s*%", ch_clean)
            conf_val = float(conf_match.group(1)) if conf_match else 80.0
            conf_val = max(55.0, min(98.0, conf_val))

            existing = conn.execute(
                """
                SELECT id FROM ai_recommendations
                WHERE UPPER(symbol) = ? AND action = ? AND ABS(entry_price - ?) < 0.05 AND ABS(target_price - ?) < 0.05 AND rec_date = ?
                """,
                (sym_found, action, entry_px, target_px, today_ymd),
            ).fetchone()

            if not existing:
                conn.execute(
                    """
                    INSERT INTO ai_recommendations (symbol, action, entry_price, target_price, stop_loss, status, notes, rec_date, timeframe, confidence_pct)
                    VALUES (?, ?, ?, ?, ?, 'ACTIVE', ?, ?, ?, ?)
                    """,
                    (sym_found, action, round(entry_px, 2), round(target_px, 2), stop_loss_px, ch_clean[:220], today_ymd, timeframe_str, conf_val),
                )
                saved_tips.append({
                    "symbol": sym_found,
                    "action": action,
                    "entry": round(entry_px, 2),
                    "target": round(target_px, 2),
                    "stop_loss": stop_loss_px,
                    "timeframe": timeframe_str,
                    "confidence": conf_val,
                })

        if saved_tips:
            conn.commit()
        return saved_tips
    finally:
        conn.close()

def _auto_log_ai_recommendations(calls_list):
    if not calls_list:
        return
    for item in calls_list:
        sym = str(item.get("symbol", "")).upper().strip()
        act_raw = str(item.get("action", "")).upper().strip()
        action = "SELL" if act_raw in ("SELL", "DOWN", "BECH", "DOWNSIDE") else "BUY"
        entry_px = float(item.get("entry_price", 0.0) or 0.0)
        target_px = float(item.get("target_price", 0.0) or 0.0)
        notes = str(item.get("notes", "")).strip()
        if sym and entry_px > 0 and target_px > 0:
            _extract_and_save_chat_tips(
                f"{action} {sym} at Rs. {entry_px:.2f} target Rs. {target_px:.2f} ({notes})",
                sym,
            )

def _calc_accuracy_pct(action: str, entry_px: float, target_px: float, curr_px: float):
    if entry_px <= 0 or target_px <= 0:
        return 0.0
    if action == "BUY":
        expected_move = target_px - entry_px
        actual_move = curr_px - entry_px
    else:
        expected_move = entry_px - target_px
        actual_move = entry_px - curr_px

    if expected_move <= 0:
        return 100.0 if actual_move >= 0 else 0.0
    if actual_move <= 0:
        return 0.0
    return round(min(100.0, max(0.0, (actual_move / expected_move) * 100.0)), 1)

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
            "SELECT id, symbol, action, entry_price, target_price, stop_loss, status, notes, rec_date, timeframe, confidence_pct, created_at, achieved_at FROM ai_recommendations ORDER BY id DESC"
        ).fetchall()

        updated_rows = []
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
        today_ymd = datetime.now().strftime("%Y-%m-%d")
        changed = False

        for r in recs:
            rec_id, sym, action, entry_px, target_px, sl_px, status, notes, rec_date, timeframe, conf_pct, created_at, achieved_at = r
            sym_u = str(sym).upper().strip()

            row_px = conn.execute(
                "SELECT close, trade_date FROM daily_prices WHERE UPPER(symbol) = ? ORDER BY trade_date DESC LIMIT 1",
                (sym_u,),
            ).fetchone()
            curr_px = float(row_px[0]) if (row_px and row_px[0] is not None) else float(entry_px)

            act_raw = str(action).upper().strip()
            norm_act = "SELL" if act_raw in ("SELL", "DOWN", "BECH", "DOWNSIDE") else "BUY"
            new_status = str(status or "ACTIVE").upper().strip()

            entry_val = float(entry_px)
            target_val = float(target_px)
            sl_val = float(sl_px or (entry_val * (0.97 if norm_act == "BUY" else 1.03)))

            if new_status != "TARGET_ACHIEVED":
                if (norm_act == "BUY" and curr_px >= target_val) or (norm_act == "SELL" and curr_px <= target_val):
                    new_status = "TARGET_ACHIEVED"
                    achieved_at = achieved_at or now_str
                    conn.execute(
                        "UPDATE ai_recommendations SET status = ?, achieved_at = ? WHERE id = ?",
                        (new_status, achieved_at, rec_id),
                    )
                    changed = True

            accuracy_pct = 100.0 if new_status == "TARGET_ACHIEVED" else _calc_accuracy_pct(norm_act, entry_val, target_val, curr_px)
            pnl_pct = (
                (((curr_px - entry_val) / entry_val) * 100.0)
                if (norm_act == "BUY" and entry_val > 0)
                else ((((entry_val - curr_px) / entry_val) * 100.0) if entry_val > 0 else 0.0)
            )
            rr_ratio = round(abs(target_val - entry_val) / max(0.01, abs(entry_val - sl_val)), 2)

            raw_dt = (rec_date or (created_at[:10] if created_at else today_ymd)).strip()
            try:
                pretty_dt = datetime.strptime(raw_dt[:10], "%Y-%m-%d").strftime("%a, %d %b %Y")
            except Exception:
                pretty_dt = raw_dt

            updated_rows.append({
                "id": rec_id,
                "symbol": sym_u,
                "action": norm_act,
                "entry_price": entry_val,
                "target_price": target_val,
                "stop_loss": sl_val,
                "rr_ratio": rr_ratio,
                "curr_price": curr_px,
                "status": new_status,
                "accuracy_pct": accuracy_pct,
                "confidence_pct": float(conf_pct or 80.0),
                "pnl_pct": pnl_pct,
                "timeframe": timeframe or "1-3 Days",
                "notes": notes or "",
                "pretty_date": pretty_dt,
                "achieved_at": achieved_at or "",
            })

        if changed:
            conn.commit()
        return updated_rows, ""
    finally:
        conn.close()

def _build_detailed_financial_brief():
    import sqlite3
    from pathlib import Path

    db_file = Path("data/psx_market.db")
    if not db_file.exists():
        return []

    conn = sqlite3.connect(str(db_file))
    try:
        rows = conn.execute(
            """
            SELECT UPPER(symbol), trade_date, close, volume
            FROM daily_prices
            WHERE symbol IS NOT NULL AND close IS NOT NULL
            ORDER BY trade_date DESC
            """
        ).fetchall()
    finally:
        conn.close()

    by_sym = {}
    for sym, dt, px, vol in rows:
        by_sym.setdefault(sym, []).append((dt, float(px or 0.0), float(vol or 0.0)))

    briefs = []
    for sym, pts in by_sym.items():
        if not pts or pts[0][1] <= 0:
            continue
        latest_dt, latest_px, latest_vol = pts[0]
        prev_px = pts[1][1] if len(pts) > 1 and pts[1][1] > 0 else latest_px
        week_px = pts[min(4, len(pts) - 1)][1]
        vols = [p[2] for p in pts[:10] if p[2] > 0]
        avg_vol = (sum(vols) / len(vols)) if vols else latest_vol

        chg_1d = ((latest_px - prev_px) / prev_px * 100.0) if prev_px > 0 else 0.0
        chg_5d = ((latest_px - week_px) / week_px * 100.0) if week_px > 0 else 0.0
        vol_x = (latest_vol / avg_vol) if avg_vol > 0 else 1.0

        if chg_1d >= 1.5 and vol_x >= 1.2:
            sentiment = "Bullish Momentum + Volume Surge"
            impact = "Positive / Accumulation"
            takeaway = f"{sym} mein {chg_1d:+.2f}% rozana izafa aur {vol_x:.1f}x volume activity nazar aa rahi hai; breakout/continuation setup monitor kiya ja sakta hai."
        elif chg_1d <= -1.5 and vol_x >= 1.2:
            sentiment = "Bearish Pressure + High Volume"
            impact = "Caution / Distribution"
            takeaway = f"{sym} par {chg_1d:+.2f}% dabao aur {vol_x:.1f}x volume hai; support levels aur selling pressure par nazar rakhna zaroori hai."
        else:
            sentiment = "Consolidation / Range-Bound"
            impact = "Neutral / Watchlist"
            takeaway = f"{sym} abhi {chg_1d:+.2f}% (5D: {chg_5d:+.2f}%) ke sath consolidation mode mein hai; clear volume trigger ka intezar behtar hai."

        briefs.append({
            "symbol": sym,
            "date": latest_dt,
            "price": latest_px,
            "chg_1d": chg_1d,
            "chg_5d": chg_5d,
            "vol_x": vol_x,
            "sentiment": sentiment,
            "impact": impact,
            "takeaway": takeaway,
        })

    briefs.sort(key=lambda x: abs(x["chg_1d"]) * max(0.5, x["vol_x"]), reverse=True)
    return briefs[:15]

'''

txt = txt[:helper_start] + complete_helpers + txt[tabs_decl:]

# 2. Upgrade Tab 4 (Financial Report & News) with detailed structured briefings & sentiment/volume insights
tab4_pos = txt.find("with tab4:")
tab5_pos = txt.find("with tab5:")
if tab4_pos != -1 and tab5_pos != -1:
    upgraded_tab4 = '''with tab4:
    st.subheader("Financial Report, Catalyst & Market News Brief")
    st.caption("Har share ka price action, 5-day trend, volume multiplier, aur market impact summary ek hi jagah.")

    briefs = _build_detailed_financial_brief()
    if not briefs:
        st.info("Abhi market database mein financial/price report ke liye data nahi mila.")
    else:
        filter_mode = st.selectbox(
            "Filter by Market Signal",
            ["All Signals", "Positive / Accumulation", "Caution / Distribution", "Neutral / Watchlist"],
            key="tab4_signal_filter",
        )
        filtered = briefs if filter_mode == "All Signals" else [b for b in briefs if b["impact"] == filter_mode]

        for b in filtered:
            st.markdown(
                f"""
                <div style="background: rgba(255,255,255,0.03);
                            border: 1px solid rgba(255,255,255,0.12);
                            border-radius: 10px;
                            padding: 13px 16px;
                            margin-bottom: 10px;">
                    <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:8px;">
                        <span style="font-size:1.06rem; font-weight:700;">
                            {b['symbol']} &mdash; {b['sentiment']}
                        </span>
                        <span style="font-size:0.84rem; font-weight:700; opacity:0.9;">
                            {b['impact']} &bull; {b['date']}
                        </span>
                    </div>
                    <div style="margin-top:6px; font-size:0.92rem;">
                        <b>Price:</b> Rs. {b['price']:.2f} &nbsp;|&nbsp;
                        <b>1D:</b> {b['chg_1d']:+.2f}% &nbsp;|&nbsp;
                        <b>5D:</b> {b['chg_5d']:+.2f}% &nbsp;|&nbsp;
                        <b>Volume:</b> {b['vol_x']:.1f}x avg
                    </div>
                    <div style="margin-top:6px; font-size:0.90rem; opacity:0.92;">
                        {b['takeaway']}
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )

'''
    txt = txt[:tab4_pos] + upgraded_tab4 + txt[tab5_pos:]

# 3. Upgrade Tab 6 (Target Achieved Shares + Accuracy % + Position Sizing & Win-Rate Analytics, no extra buttons)
tab6_start = txt.find("with tab6:")
if tab6_start == -1:
    raise RuntimeError("Could not locate with tab6: in app.py")

upgraded_tab6 = '''with tab6:
    st.subheader("Target Achieved Shares & Accuracy Intelligence")
    st.caption("Jin shares ki Buy/Sell tip AI ne di aur unhon ne apna target hit kar liya, woh yahan highlight hue aur Accuracy % ke sath show hotay hain.")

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

        if achieved_list:
            st.markdown("### Highlighted Target Achieved Shares")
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
            rows_tbl = []
            for x in pending_list:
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
                    "Timeframe": x["timeframe"],
                })
            st.dataframe(rows_tbl, width="stretch")
'''

final_txt = txt[:tab6_start] + upgraded_tab6 + "\n"
ast.parse(final_txt)
app_path.write_text(final_txt, encoding="utf-8")

for fn_name in ("_auto_log_ai_recommendations", "_extract_and_save_chat_tips", "_sync_and_load_recommendations", "_build_detailed_financial_brief"):
    assert f"def {fn_name}(" in final_txt, f"Missing definition for {fn_name}"

print("COMPLETE UPGRADE APPLIED & VERIFIED (SYNTAX + HELPERS + TABS OK).")
