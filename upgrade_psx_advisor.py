import ast
import re
from pathlib import Path

app_path = Path("app.py")
txt = app_path.read_text(encoding="utf-8")

# 1. Ensure top-level `re` import exists
if not re.search(r"^import re\b", txt, re.M):
    txt = "import re\n" + txt

# 2. Replace helper block cleanly while keeping existing structure intact
helper_start = txt.find("def _ensure_ai_rec_table(conn):")
tabs_decl = txt.find("tab1, tab2, tab3, tab4, tab5, tab6 = st.tabs([")
if helper_start == -1 or tabs_decl == -1:
    raise RuntimeError("Could not locate helper block or tabs declaration in app.py")

upgraded_helpers = '''def _ensure_ai_rec_table(conn):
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
            confidence_pct REAL DEFAULT 75.0,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            achieved_at TEXT
        )
    """)
    cols = [r[1] for r in conn.execute("PRAGMA table_info(ai_recommendations)").fetchall()]
    if "rec_date" not in cols:
        conn.execute("ALTER TABLE ai_recommendations ADD COLUMN rec_date TEXT DEFAULT ''")
    if "timeframe" not in cols:
        conn.execute("ALTER TABLE ai_recommendations ADD COLUMN timeframe TEXT DEFAULT ''")
    if "confidence_pct" not in cols:
        conn.execute("ALTER TABLE ai_recommendations ADD COLUMN confidence_pct REAL DEFAULT 75.0")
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

            dedup_key = (sym_found, action, round(entry_px, 2), round(target_px, 2), today_ymd)
            if dedup_key in seen_keys:
                continue
            seen_keys.add(dedup_key)

            conf_match = re.search(r"(\\d{2,3}(?:\\.\\d)?)\\s*%", ch_clean)
            conf_val = float(conf_match.group(1)) if conf_match else 78.0
            conf_val = max(50.0, min(99.0, conf_val))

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
                    INSERT INTO ai_recommendations (symbol, action, entry_price, target_price, status, notes, rec_date, timeframe, confidence_pct)
                    VALUES (?, ?, ?, ?, 'ACTIVE', ?, ?, ?, ?)
                    """,
                    (sym_found, action, round(entry_px, 2), round(target_px, 2), ch_clean[:220], today_ymd, timeframe_str, conf_val),
                )
                saved_tips.append({
                    "symbol": sym_found,
                    "action": action,
                    "entry": round(entry_px, 2),
                    "target": round(target_px, 2),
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
            "SELECT id, symbol, action, entry_price, target_price, status, notes, rec_date, timeframe, confidence_pct, created_at, achieved_at FROM ai_recommendations ORDER BY id DESC"
        ).fetchall()

        updated_rows = []
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
        today_ymd = datetime.now().strftime("%Y-%m-%d")
        changed = False

        for r in recs:
            rec_id, sym, action, entry_px, target_px, status, notes, rec_date, timeframe, conf_pct, created_at, achieved_at = r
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
                "curr_price": curr_px,
                "status": new_status,
                "accuracy_pct": accuracy_pct,
                "confidence_pct": float(conf_pct or 78.0),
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

'''

txt = txt[:helper_start] + upgraded_helpers + txt[tabs_decl:]

# 3. Clean Tab 6 UI (highlighted target-hit shares + accuracy % + active setup progress, no extra buttons)
tab6_start = txt.find("with tab6:")
if tab6_start == -1:
    raise RuntimeError("Could not locate with tab6: in app.py")

upgraded_tab6 = '''with tab6:
    st.subheader("Target Achieved Shares & High-Conviction Tip Tracker")
    st.caption("AI ne jin shares ki Buy/Sell tip di aur unhon ne apna target hit kar liya, woh yahan highlight hue aur Accuracy % ke sath show hotay hain.")

    recs_data, err_msg = _sync_and_load_recommendations(check_live=False)
    if err_msg:
        st.warning(err_msg)
    else:
        achieved_list = [x for x in recs_data if x["status"] == "TARGET_ACHIEVED"]
        pending_list = [x for x in recs_data if x["status"] != "TARGET_ACHIEVED"]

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
                                {item['symbol']} &mdash; {tip_dir} (TARGET ACHIEVED)
                            </span>
                            <span style="background:#16a34a; color:#ffffff; padding:4px 14px; border-radius:999px; font-size:0.86rem; font-weight:800;">
                                Accuracy: {item['accuracy_pct']:.1f}% &bull; Conviction: {item['confidence_pct']:.0f}%
                            </span>
                        </div>
                        <div style="margin-top:8px; font-size:0.96rem;">
                            <b>Tip Date:</b> {item['pretty_date']} ({item['timeframe']}) &nbsp;|&nbsp;
                            <b>Call Price:</b> Rs. {item['entry_price']:.2f} &nbsp;|&nbsp;
                            <b>Target Price:</b> Rs. {item['target_price']:.2f} &nbsp;|&nbsp;
                            <b>Current Price:</b> Rs. {item['curr_price']:.2f} ({item['pnl_pct']:+.2f}%)
                        </div>
                        <div style="margin-top:5px; font-size:0.84rem; opacity:0.92;">
                            {item['notes']}
                        </div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
        elif pending_list:
            st.info("Abhi kisi share ne apna target hit nahi kiya — jo tips track ho rahi hain unki current Accuracy % neeche dekh sakte hain.")
            for item in pending_list[:10]:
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
                                {item['symbol']} &mdash; {tip_dir}
                            </span>
                            <span style="background:rgba(234,179,8,0.2); color:#facc15; padding:3px 11px; border-radius:999px; font-size:0.82rem; font-weight:700;">
                                Accuracy: {item['accuracy_pct']:.1f}% &bull; Conviction: {item['confidence_pct']:.0f}%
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
            st.info("Abhi tak koi AI tip record nahi hui.")
'''

final_txt = txt[:tab6_start] + upgraded_tab6 + "\n"
ast.parse(final_txt)
app_path.write_text(final_txt, encoding="utf-8")

for fn_name in ("_auto_log_ai_recommendations", "_extract_and_save_chat_tips", "_sync_and_load_recommendations"):
    assert f"def {fn_name}(" in final_txt, f"Missing definition for {fn_name}"

print("UPGRADED & VERIFIED: SYNTAX OK, ALL HELPERS PRESENT.")
