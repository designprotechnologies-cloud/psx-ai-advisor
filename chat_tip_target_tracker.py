import ast
from pathlib import Path

app_path = Path("app.py")
txt = app_path.read_text(encoding="utf-8")

# 1. Replace helper block with chat-tip parser + accuracy % calculation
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
            timeframe TEXT DEFAULT '',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            achieved_at TEXT
        )
    """)
    cols = [r[1] for r in conn.execute("PRAGMA table_info(ai_recommendations)").fetchall()]
    if "rec_date" not in cols:
        conn.execute("ALTER TABLE ai_recommendations ADD COLUMN rec_date TEXT DEFAULT ''")
    if "timeframe" not in cols:
        conn.execute("ALTER TABLE ai_recommendations ADD COLUMN timeframe TEXT DEFAULT ''")
    conn.commit()

def _extract_and_save_chat_tips(reply_text: str, user_question: str = ""):
    import re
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

        # Extract timeframe if mentioned (e.g. "in 1-3 days", "after 2 day", "within 1 week")
        tf_match = re.search(
            r"(?:in|after|within|next|aglay|agle)?\\s*(\\d+(?:\\s*(?:-|to|–)\\s*\\d+)?\\s*(?:day|days|din|week|weeks|session|sessions))",
            reply_text + " " + user_question,
            re.I,
        )
        timeframe_str = tf_match.group(1).strip() if tf_match else "Short Term"

        saved_tips = []
        seen_keys = set()

        # Split into sentences/lines to parse Buy/Sell tips with entry & target prices
        chunks = re.split(r"[\\n.!?;]+", reply_text)
        for ch in chunks:
            ch_clean = ch.strip()
            if not ch_clean:
                continue

            act_match = re.search(r"\\b(BUY|SELL|KHAREED|BECH|UPSIDE|DOWNSIDE)\\b", ch_clean, re.I)
            if not act_match:
                continue

            raw_act = act_match.group(1).upper()
            action = "SELL" if raw_act in ("SELL", "BECH", "DOWNSIDE") else "BUY"

            # Find candidate symbols (known DB tickers or uppercase 2-6 letter tokens excluding common words)
            stop_words = {
                "BUY", "SELL", "PSX", "PKR", "RS", "AI", "TIP", "FOR", "AND", "THE",
                "WITH", "FROM", "INTO", "AFTER", "DAYS", "DAY", "DIN", "TARGET",
                "ENTRY", "PRICE", "STOP", "LOSS", "HIGH", "LOW", "UP", "DOWN", "AT", "IN"
            }
            tokens = re.findall(r"\\b[A-Z]{2,7}\\b", ch_clean.upper())
            sym_found = None
            for tk in tokens:
                if tk in known_syms:
                    sym_found = tk
                    break
            if not sym_found:
                for tk in tokens:
                    if tk not in stop_words:
                        sym_found = tk
                        break

            # Fallback: check user question if symbol not repeated in tip sentence
            if not sym_found and user_question:
                q_tokens = re.findall(r"\\b[A-Z]{2,7}\\b", user_question.upper())
                for tk in q_tokens:
                    if tk in known_syms:
                        sym_found = tk
                        break

            if not sym_found:
                continue

            # Extract numbers (prices like 324, 400, Rs. 324.50)
            num_matches = re.findall(r"(?:rs\\.?|pkr|price|entry|buy|sell|target|tp)?\\s*[:\\-@]?\\s*([0-9]{1,5}(?:,[0-9]{3})*(?:\\.[0-9]{1,2})?)", ch_clean, re.I)
            nums = []
            for nm in num_matches:
                try:
                    val = float(nm.replace(",", ""))
                    if 1.0 <= val <= 50000.0:
                        nums.append(val)
                except ValueError:
                    pass

            # Look for explicit target number if present
            tgt_match = re.search(r"(?:target|tp|hit|reach|tak|jaega|jayega|jayegi|ayega)\\s*(?:of|at|to|rs\\.?|pkr)?\\s*([0-9]{1,5}(?:,[0-9]{3})*(?:\\.[0-9]{1,2})?)", ch_clean, re.I)
            explicit_target = float(tgt_match.group(1).replace(",", "")) if tgt_match else None

            # Look for explicit entry/buy/sell price if present
            ent_match = re.search(r"(?:buy|sell|entry|at|price|rs\\.?|pkr)\\s*(?:at|of|rs\\.?|pkr)?\\s*([0-9]{1,5}(?:,[0-9]{3})*(?:\\.[0-9]{1,2})?)", ch_clean, re.I)
            explicit_entry = float(ent_match.group(1).replace(",", "")) if ent_match else None

            # Latest DB price as fallback entry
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
                    INSERT INTO ai_recommendations (symbol, action, entry_price, target_price, status, notes, rec_date, timeframe)
                    VALUES (?, ?, ?, ?, 'ACTIVE', ?, ?, ?)
                    """,
                    (sym_found, action, round(entry_px, 2), round(target_px, 2), ch_clean[:220], today_ymd, timeframe_str),
                )
                saved_tips.append({
                    "symbol": sym_found,
                    "action": action,
                    "entry": round(entry_px, 2),
                    "target": round(target_px, 2),
                    "timeframe": timeframe_str,
                })

        if saved_tips:
            conn.commit()
        return saved_tips
    finally:
        conn.close()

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
    acc = (actual_move / expected_move) * 100.0
    return round(min(100.0, max(0.0, acc)), 1)

def _fetch_live_px_quick(sym: str):
    import re
    import urllib.request
    url = f"https://dps.psx.com.pk/company/{sym}"
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"},
    )
    try:
        with urllib.request.urlopen(req, timeout=4) as resp:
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
            "SELECT id, symbol, action, entry_price, target_price, status, notes, rec_date, timeframe, created_at, achieved_at FROM ai_recommendations ORDER BY id DESC"
        ).fetchall()

        updated_rows = []
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
        today_ymd = datetime.now().strftime("%Y-%m-%d")
        changed = False
        live_cache = {}

        for r in recs:
            rec_id, sym, action, entry_px, target_px, status, notes, rec_date, timeframe, created_at, achieved_at = r
            sym_u = str(sym).upper().strip()

            row_px = conn.execute(
                "SELECT close, trade_date FROM daily_prices WHERE UPPER(symbol) = ? ORDER BY trade_date DESC LIMIT 1",
                (sym_u,),
            ).fetchone()
            db_px = float(row_px[0]) if (row_px and row_px[0] is not None) else None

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
            norm_act = "SELL" if act_raw in ("SELL", "DOWN", "BECH", "DOWNSIDE") else "BUY"
            new_status = str(status or "ACTIVE").upper().strip()

            entry_val = float(entry_px)
            target_val = float(target_px)

            if new_status != "TARGET_ACHIEVED":
                if norm_act == "BUY" and curr_px >= target_val:
                    new_status = "TARGET_ACHIEVED"
                    achieved_at = achieved_at or now_str
                    changed = True
                elif norm_act == "SELL" and curr_px <= target_val:
                    new_status = "TARGET_ACHIEVED"
                    achieved_at = achieved_at or now_str
                    changed = True

            if changed:
                conn.execute(
                    "UPDATE ai_recommendations SET status = ?, achieved_at = ? WHERE id = ?",
                    (new_status, achieved_at, rec_id),
                )

            accuracy_pct = _calc_accuracy_pct(norm_act, entry_val, target_val, curr_px)
            if new_status == "TARGET_ACHIEVED":
                accuracy_pct = 100.0

            pnl_pct = (((curr_px - entry_val) / entry_val) * 100.0) if (norm_act == "BUY" and entry_val > 0) else ((((entry_val - curr_px) / entry_val) * 100.0) if entry_val > 0 else 0.0)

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
                "status": new_status,
                "accuracy_pct": accuracy_pct,
                "pnl_pct": pnl_pct,
                "timeframe": timeframe or "Short Term",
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

txt = txt[:helper_start] + new_helpers + txt[tabs_decl:]

# 2. Hook PSX AI Expert Chat reply to automatically save Buy/Sell tips & targets
old_chat_append = '                st.session_state["psx_chat_history"].append({"role": "assistant", "content": reply})'
new_chat_append = '''                st.session_state["psx_chat_history"].append({"role": "assistant", "content": reply})
                captured_tips = _extract_and_save_chat_tips(reply, user_q)
                if captured_tips:
                    tip_summary = ", ".join(
                        [f"{t['symbol']} ({t['action']} Entry Rs.{t['entry']:.2f} -> Target Rs.{t['target']:.2f}, {t['timeframe']})" for t in captured_tips]
                    )
                    st.caption(f"Auto-Saved to AI Target Tracker: {tip_summary}")'''

if old_chat_append not in txt:
    raise RuntimeError("Could not find psx_chat_history append block")
txt = txt.replace(old_chat_append, new_chat_append, 1)

# 3. Replace Tab 6 UI to highlight achieved targets + show Accuracy %
tab6_start = txt.find("with tab6:")
if tab6_start == -1:
    raise RuntimeError("Could not find with tab6:")

new_tab6 = '''with tab6:
    st.subheader("AI Buy/Sell Tips — Target Hit & Accuracy Tracker")
    st.caption("Jab AI chat kisi share ki Buy ya Sell tip (entry, target price aur timeframe) deta hai, to woh yahan track hoti hai — target hit hone par green highlight aur Accuracy % ke sath show hoti hai.")

    c_btn1, c_btn2 = st.columns([1.3, 2.7])
    with c_btn1:
        live_sync_clicked = st.button("Live PSX Prices Check Karein", type="primary", key="btn_live_target_check")

    recs_data, err_msg = _sync_and_load_recommendations(check_live=live_sync_clicked)
    if err_msg:
        st.warning(err_msg)
    elif not recs_data:
        st.info("Abhi koi Buy/Sell tip capture nahi hui. 'PSX AI Expert Chat' mein kisi share ke Buy/Sell aur target price ke baray mein poochein — AI ki tip yahan automatically save ho jayegi.")
    else:
        achieved_list = [x for x in recs_data if x["status"] == "TARGET_ACHIEVED"]
        active_list = [x for x in recs_data if x["status"] != "TARGET_ACHIEVED"]

        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Total AI Tips", len(recs_data))
        m2.metric("Target Achieved", len(achieved_list))
        m3.metric("Active Tips", len(active_list))
        avg_acc = (sum(x["accuracy_pct"] for x in recs_data) / len(recs_data)) if recs_data else 0.0
        m4.metric("Avg Accuracy %", f"{avg_acc:.1f}%")

        if achieved_list:
            st.markdown("### Target Achieved Shares (Highlighted)")
            for item in achieved_list:
                tip_label = "BUY TIP (TARGET HIT)" if item["action"] == "BUY" else "SELL TIP (TARGET HIT)"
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
                                {item['symbol']} &mdash; {tip_label}
                            </span>
                            <span style="background:#16a34a; color:#ffffff; padding:3px 12px; border-radius:999px; font-size:0.82rem; font-weight:700;">
                                ACCURACY: {item['accuracy_pct']:.1f}%
                            </span>
                        </div>
                        <div style="margin-top:6px; font-size:0.93rem;">
                            <b>Tip Date:</b> {item['pretty_date']} ({item['timeframe']}) &nbsp;|&nbsp;
                            <b>Buy/Entry:</b> Rs. {item['entry_price']:.2f} &nbsp;|&nbsp;
                            <b>Target:</b> Rs. {item['target_price']:.2f} &nbsp;|&nbsp;
                            <b>Current Price:</b> Rs. {item['curr_price']:.2f} ({item['pnl_pct']:+.2f}%)
                        </div>
                        <div style="margin-top:4px; font-size:0.82rem; opacity:0.9;">
                            {item['notes']} {('&bull; Achieved: ' + item['achieved_at']) if item['achieved_at'] else ''}
                        </div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
        else:
            st.info("Abhi kisi share ne apna target hit nahi kiya. 'Live PSX Prices Check Karein' dabayein ya neeche active tips ki Accuracy % dekhein.")

        st.markdown("### All AI Buy/Sell Tips & Accuracy Progress")
        ordered_all = achieved_list + active_list
        table_rows = []
        for x in ordered_all:
            status_lbl = "TARGET ACHIEVED" if x["status"] == "TARGET_ACHIEVED" else "ACTIVE"
            table_rows.append({
                "Status": status_lbl,
                "Tip Date": x["pretty_date"],
                "Timeframe": x["timeframe"],
                "Symbol": x["symbol"],
                "Tip": x["action"],
                "Entry (PKR)": round(x["entry_price"], 2),
                "Target (PKR)": round(x["target_price"], 2),
                "Current (PKR)": round(x["curr_price"], 2),
                "Accuracy %": f"{x['accuracy_pct']:.1f}%",
                "Move %": f"{x['pnl_pct']:+.2f}%",
                "Tip Detail": x["notes"],
            })
        st.dataframe(table_rows, width="stretch")
'''

final_txt = txt[:tab6_start] + new_tab6 + "\n"
ast.parse(final_txt)
app_path.write_text(final_txt, encoding="utf-8")
print("CHAT TIP & ACCURACY TRACKER APPLIED & SYNTAX OK!")
