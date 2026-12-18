import re
import hashlib
import os
import smtplib
import urllib.parse
from email.message import EmailMessage
import streamlit as st
import pandas as pd
from core.db import init_db, get_conn
from core.fetcher import get_all_psx_symbols, fetch_symbol_history, load_symbol_df
from core.indicators import compute_indicators
from core.scorer import score_setup
from core.announcements import parse_psx_company_intel, fetch_psx_market_news
from core.flow_report import add_flow_entry, load_flow_report, summarize_flow_for_symbol
from core.ai_analyst import analyze_with_llm, stream_psx_ai_expert

TARGET_INQUIRY_EMAIL = "LAFOLAFOLLETTE@GMAIL.COM"

st.set_page_config(page_title="PSX AI Financial Advisor", layout="wide")
init_db()

from core.tip_tracker import evaluate_tips_against_market


def show_scan_notifications(up_items: list[str], down_items: list[str]):
    if up_items:
        st.toast(f"UP Alert: {', '.join(up_items[:3])}", icon="📈")
        st.markdown(
            "<div style='background:rgba(22,163,74,0.16);border-left:5px solid #22c55e;padding:10px 14px;border-radius:8px;margin:8px 0;'>"
            "<strong>NEW UPSIDE SCAN ALERT</strong><br/>"
            + "<br/>".join(f"• {x}" for x in up_items[:5])
            + "</div>",
            unsafe_allow_html=True,
        )
    if down_items:
        st.toast(f"DOWN Risk Alert: {', '.join(down_items[:3])}", icon="📉")
        st.markdown(
            "<div style='background:rgba(220,38,38,0.16);border-left:5px solid #ef4444;padding:10px 14px;border-radius:8px;margin:8px 0;'>"
            "<strong>NEW DOWNSIDE RISK ALERT</strong><br/>"
            + "<br/>".join(f"• {x}" for x in down_items[:5])
            + "</div>",
            unsafe_allow_html=True,
        )

def render_highlighted_tip_alerts():
    alerts = evaluate_tips_against_market(threshold_pct=2.5)
    actionable = [a for a in alerts if a.get("status") in ("VERIFIED", "INVALIDATED", "PENDING")][:6]
    if not actionable:
        return
    st.markdown("### News & Tip Impact Alerts")
    for a in actionable:
        status = a.get("status")
        sym = a.get("symbol")
        direction = a.get("direction")
        ref_p = a.get("ref_price")
        cur_p = a.get("current_price")
        pct = a.get("pct_change", 0.0)
        reason = a.get("reason", "")

        if status == "VERIFIED":
            bg = "rgba(22, 163, 74, 0.18)"
            border = "#22c55e"
            badge = "VERIFIED HIT - AESA HEE HUA"
        elif status == "INVALIDATED":
            bg = "rgba(220, 38, 38, 0.18)"
            border = "#ef4444"
            badge = "OPPOSITE MOVE - ALERT"
        else:
            bg = "rgba(234, 179, 8, 0.14)"
            border = "#eab308"
            badge = "TRACKING LIVE"

        st.markdown(
            f"""
            <div style="background:{bg};border-left:5px solid {border};padding:10px 14px;border-radius:8px;margin-bottom:8px;">
                <strong>[{badge}] {sym} ({direction})</strong> — Ref: <b>PKR {ref_p}</b> → Now: <b>PKR {cur_p}</b> ({pct:+.2f}%)<br/>
                <span style="font-size:0.9em;opacity:0.92;">Wajah / News: {reason}</span>
            </div>
            """,
            unsafe_allow_html=True,
        )


st.markdown("""
<style>
.stApp {
    background: radial-gradient(circle at top left, #10192d 0%, #090d16 65%);
    color: #f3f6fc;
    position: relative;
    overflow-x: hidden;
}
.stApp::before {
    content: "Muhammad Mussab Bin SAIF";
    position: fixed;
    top: 52%;
    left: 50%;
    transform: translate(-50%, -50%) rotate(-18deg);
    font-size: clamp(42px, 7.5vw, 118px);
    font-weight: 900;
    letter-spacing: 6px;
    color: rgba(148, 163, 184, 0.035);
    -webkit-text-stroke: 1.5px rgba(148, 163, 184, 0.14);
    text-shadow: 0 8px 30px rgba(0, 0, 0, 0.45);
    white-space: nowrap;
    pointer-events: none;
    user-select: none;
    z-index: 0;
}
.stApp > div {
    position: relative;
    z-index: 1;
}
.marquee-box {
    background: linear-gradient(90deg, #13223d, #1b3158, #13223d);
    border: 1px solid #2b4c85;
    border-radius: 10px;
    padding: 8px 0;
    overflow: hidden;
    white-space: nowrap;
    margin-bottom: 14px;
    position: relative;
}
.marquee-track {
    display: inline-flex;
    width: max-content;
    animation: continuousSlowMarquee 65s linear infinite;
}
.marquee-track:hover {
    animation-play-state: paused;
}
.marquee-item {
    display: inline-block;
    padding-right: 60px;
    font-weight: 600;
    color: #93c5fd;
    font-size: 14px;
}
@keyframes continuousSlowMarquee {
    0% { transform: translateX(0%); }
    100% { transform: translateX(-50%); }
}
.hover-card {
    background: rgba(20, 31, 53, 0.88);
    border: 1px solid rgba(148, 163, 184, 0.22);
    border-radius: 14px;
    padding: 18px;
    transition: transform 0.22s ease, border-color 0.22s ease, box-shadow 0.22s ease;
    margin-bottom: 12px;
}
.hover-card:hover {
    transform: translateY(-4px);
    border-color: #38bdf8;
    box-shadow: 0 10px 26px rgba(14, 165, 233, 0.22);
}
</style>
<div class="marquee-box">
  <div class="marquee-track">
    <span class="marquee-item">This psx AI financial advisior has been developed and manage by Muhammad Mussab Bin Saif</span>
    <span class="marquee-item">This psx AI financial advisior has been developed and manage by Muhammad Mussab Bin Saif</span>
  </div>
</div>
""", unsafe_allow_html=True)


def hash_pw(pw: str) -> str:
    return hashlib.sha256(pw.encode("utf-8")).hexdigest()


def login_user(username: str, password: str):
    u = username.strip().lower()
    if not u or not password:
        return None
    with get_conn() as conn:
        row = conn.execute(
            "SELECT id, username, plan, investment_pkr FROM users WHERE username = ? AND password_hash = ?",
            (u, hash_pw(password))
        ).fetchone()
    return dict(row) if row else None


def signup_user(username: str, password: str, investment_pkr: float) -> tuple[bool, str]:
    u = username.strip().lower()
    if len(u) < 3 or len(password) < 4:
        return False, "Username kam az kam 3 characters aur password 4 characters ka ho."
    try:
        with get_conn() as conn:
            conn.execute(
                "INSERT INTO users (username, password_hash, plan, investment_pkr) VALUES (?, ?, ?, ?)",
                (u, hash_pw(password), "Trader Pro", float(investment_pkr))
            )
        return True, "Account ban gaya! Ab Login tab se correct details daal kar login karein."
    except Exception:
        return False, "Yeh username pehle se maujood hai."


def save_and_send_inquiry(package_name: str, name: str, email: str, whatsapp: str, note: str) -> tuple[bool, str, str]:
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO package_inquiries (package_name, customer_name, customer_email, whatsapp_number, note)
            VALUES (?, ?, ?, ?, ?)
            """,
            (package_name, name.strip(), email.strip(), whatsapp.strip(), note.strip())
        )

    body = (
        f"New Package Inquiry - PSX AI Financial Advisor\n"
        f"Package: {package_name}\n"
        f"Name: {name.strip()}\n"
        f"Email: {email.strip()}\n"
        f"WhatsApp: {whatsapp.strip()}\n"
        f"Message / Note: {note.strip() or 'N/A'}"
    )
    subject = f"PSX Advisor Package Inquiry: {package_name} - {name.strip()}"
    mailto_url = (
        f"mailto:{TARGET_INQUIRY_EMAIL}"
        f"?subject={urllib.parse.quote(subject)}"
        f"&body={urllib.parse.quote(body)}"
    )

    smtp_host = os.getenv("SMTP_HOST", "").strip()
    smtp_port = int(os.getenv("SMTP_PORT", "587"))
    smtp_user = os.getenv("SMTP_USER", "").strip()
    smtp_pass = os.getenv("SMTP_PASS", "").strip()

    if smtp_host and smtp_user and smtp_pass:
        try:
            msg = EmailMessage()
            msg["Subject"] = subject
            msg["From"] = smtp_user
            msg["To"] = TARGET_INQUIRY_EMAIL
            msg.set_content(body)
            with smtplib.SMTP(smtp_host, smtp_port, timeout=15) as server:
                server.starttls()
                server.login(smtp_user, smtp_pass)
                server.send_message(msg)
            return True, f"Inquiry save ho gayi aur {TARGET_INQUIRY_EMAIL} par email bhi send ho gayi!", mailto_url
        except Exception as e:
            return True, f"Inquiry save ho gayi, lekin direct SMTP send nahi ho saka ({e}). Neeche mail link se send karein:", mailto_url

    return True, f"Inquiry save ho gayi! {TARGET_INQUIRY_EMAIL} par email bhejne ke liye neeche link click karein:", mailto_url


if "user" not in st.session_state:
    st.session_state["user"] = None
if "selected_package" not in st.session_state:
    st.session_state["selected_package"] = None
if "psx_chat_history" not in st.session_state:
    st.session_state["psx_chat_history"] = [
        {
            "role": "assistant",
            "content": "Assalam-o-Alaikum! Main sirf **Pakistan Stock Exchange (PSX)** ka dedicated AI Financial Advisor hoon. Kisi bhi PSX share (maslan `HUBC`, `OGDC`, `MEBL`, `LUCK`, `SYS`, `KEL`) ki flow report, financial report/news, aur volume ke mutabiq BUY tip poochein."
        }
    ]

if st.session_state["user"] is None:
    st.markdown("## PSX AI Financial Advisor — Member Login")
    st.warning("Dashboard access karne ke liye pehle apni correct Username aur Password ke saath Login karein (ya naya account Sign Up karein).")

    _, center_col, _ = st.columns([1, 1.4, 1])
    with center_col:
        login_tab, signup_tab = st.tabs(["Login", "Sign Up"])
        with login_tab:
            with st.form("strict_login_form"):
                l_user = st.text_input("Username")
                l_pass = st.text_input("Password", type="password")
                l_submit = st.form_submit_button("Login To Dashboard", type="primary", width="stretch")
                if l_submit:
                    usr = login_user(l_user, l_pass)
                    if usr:
                        st.session_state["user"] = usr
                        st.rerun()
                    else:
                        st.error("Ghalat username ya password! Dobara correct details enter karein.")

        with signup_tab:
            with st.form("strict_signup_form"):
                s_user = st.text_input("Choose Username (min 3 chars)")
                s_pass = st.text_input("Choose Password (min 4 chars)", type="password")
                s_inv = st.number_input("Initial Investment Amount (PKR)", min_value=100, value=10000, step=100)
                s_submit = st.form_submit_button("Create Account", type="primary", width="stretch")
                if s_submit:
                    ok, msg = signup_user(s_user, s_pass, s_inv)
                    if ok:
                        st.success(msg)
                    else:
                        st.error(msg)
    st.stop()

u_obj = st.session_state["user"]
with st.sidebar:
    st.markdown("### Verified Member")
    if isinstance(u_obj, dict):
        st.success(f"Logged in: **{u_obj.get('username', 'User')}** ({u_obj.get('plan', 'Standard')})")
    if st.button("Logout", width="stretch"):
        st.session_state["user"] = None
        st.session_state.pop("latest_picks", None)
        st.rerun()

    st.divider()
    st.markdown("### PSX AI Engine Settings")
    enable_ai = st.checkbox("Enable AI Combined Buy Tip", value=True)
    provider = st.selectbox("AI Provider", ["ollama", "openrouter"])
    if provider == "ollama":
        base_url = st.text_input("Ollama Base URL", value="http://localhost:11434/v1")
        model = st.text_input("Ollama Model", value="llama3.2:3b")
        api_key = ""
    else:
        base_url = st.text_input("API Base URL", value="https://openrouter.ai/api/v1")
        model = st.text_input("Model ID", value="openai/gpt-4o-mini")
        api_key = st.text_input("API Key", type="password")


def scan_high_upside_picks(symbols: list[str], total_amount: float) -> list[dict]:
    candidates = []
    progress = st.progress(0)
    status = st.empty()
    for i, sym in enumerate(symbols):
        status.text(f"Scanning PSX volume, flow & upside for {sym} ({i + 1}/{len(symbols)})...")
        try:
            fetch_symbol_history(sym)
            df = load_symbol_df(sym)
            if df.empty:
                continue
            ind = compute_indicators(df)
            if "error" not in ind:
                flow = summarize_flow_for_symbol(sym)
                intel = parse_psx_company_intel(sym)
                setup = score_setup(ind, flow, bool(intel.get("catalyst_flags")))
                buy_p = max(float(setup["entry"]), 0.01)
                if buy_p <= total_amount:
                    candidates.append({
                        "Symbol": sym,
                        "Action": setup["action"],
                        "Score": setup["score"],
                        "Buy Price": setup["entry"],
                        "Target 1": setup["target_1"],
                        "Target 2": setup["target_2"],
                        "Est. Upside T2 %": setup["upside_t2_pct"],
                        "Stop Loss": setup["stop_loss"],
                        "Buy By Date": setup["buy_by_date"],
                        "Sell Target Date": setup["sell_target_date"],
                        "Buyer %": setup["buy_pct"],
                        "Seller %": setup["sell_pct"],
                        "Net Flow Qty": flow["net_qty"],
                        "Reasons": ", ".join(setup["reasons"])
                    })
        except Exception:
            pass
        progress.progress((i + 1) / len(symbols))
    status.empty()

    candidates.sort(key=lambda x: (x["Score"], x["Est. Upside T2 %"], x["Net Flow Qty"]), reverse=True)
    selected = candidates[:10]
    if not selected:
        return []

    remaining_budget = float(total_amount)
    final_rows = []
    for idx, c in enumerate(selected):
        buy_p = max(float(c["Buy Price"]), 0.01)
        if remaining_budget < buy_p:
            continue
        slots_left = max(1, len(selected) - idx)
        slot_budget = remaining_budget / slots_left
        qty = int(slot_budget // buy_p)
        if qty < 1:
            qty = 1
        actual_spend = round(qty * buy_p, 2)
        if actual_spend > remaining_budget:
            continue
        remaining_budget = round(remaining_budget - actual_spend, 2)
        t1_gain = round(qty * (c["Target 1"] - buy_p), 2)
        t2_gain = round(qty * (c["Target 2"] - buy_p), 2)
        final_rows.append({
            **c,
            "Shares To Buy": qty,
            "Actual Spend (PKR)": actual_spend,
            "Est. Profit T1 (PKR)": t1_gain,
            "Est. Profit T2 (PKR)": t2_gain,
        })
    return final_rows


st.markdown("## PSX AI Financial Advisor")
st.caption("Note: Koi bhi share 100% ya 200% guarantee nahi deta — yeh system flow report, financial report/news, aur market volume ko mila kar decision support deta hai.")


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

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "data" / "psx_market.db"


    if not reply_text or len(reply_text.strip()) < 10:
        return []

    db_file = DB_PATH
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
            r"(?:in|after|within|next|aglay|agle)?\s*(\d+(?:\s*(?:-|to|–)\s*\d+)?\s*(?:day|days|din|week|weeks|session|sessions))",
            (reply_text or "") + " " + (user_question or ""),
            re.I,
        )
        timeframe_str = tf_match.group(1).strip() if tf_match else "1-3 Days"

        saved_tips = []
        seen_keys = set()

        for ch in re.split(r"[\n.!?;]+", reply_text):
            ch_clean = ch.strip()
            if not ch_clean:
                continue

            act_match = re.search(r"\b(BUY|SELL|KHAREED|BECH|UPSIDE|DOWNSIDE)\b", ch_clean, re.I)
            if not act_match:
                continue

            raw_act = act_match.group(1).upper()
            action = "SELL" if raw_act in ("SELL", "BECH", "DOWNSIDE") else "BUY"

            stop_words = {
                "BUY", "SELL", "PSX", "PKR", "RS", "AI", "TIP", "FOR", "AND", "THE",
                "WITH", "FROM", "INTO", "AFTER", "DAYS", "DAY", "DIN", "TARGET",
                "ENTRY", "PRICE", "STOP", "LOSS", "HIGH", "LOW", "UP", "DOWN", "AT", "IN"
            }
            tokens = re.findall(r"\b[A-Z]{2,7}\b", ch_clean.upper())
            sym_found = next((tk for tk in tokens if tk in known_syms), None)
            if not sym_found:
                sym_found = next((tk for tk in tokens if tk not in stop_words), None)
            if not sym_found and user_question:
                q_tokens = re.findall(r"\b[A-Z]{2,7}\b", user_question.upper())
                sym_found = next((tk for tk in q_tokens if tk in known_syms), None)
            if not sym_found:
                continue

            num_matches = re.findall(
                r"(?:rs\.?|pkr|price|entry|buy|sell|target|tp)?\s*[:\-@]?\s*([0-9]{1,5}(?:,[0-9]{3})*(?:\.[0-9]{1,2})?)",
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
                r"(?:target|tp|hit|reach|tak|jaega|jayega|jayegi|ayega)\s*(?:of|at|to|rs\.?|pkr)?\s*([0-9]{1,5}(?:,[0-9]{3})*(?:\.[0-9]{1,2})?)",
                ch_clean,
                re.I,
            )
            explicit_target = float(tgt_match.group(1).replace(",", "")) if tgt_match else None

            ent_match = re.search(
                r"(?:buy|sell|entry|at|price|rs\.?|pkr)\s*(?:at|of|rs\.?|pkr)?\s*([0-9]{1,5}(?:,[0-9]{3})*(?:\.[0-9]{1,2})?)",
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

            conf_match = re.search(r"(\d{2,3}(?:\.\d)?)\s*%", ch_clean)
            conf_val = float(conf_match.group(1)) if conf_match else 80.0
            conf_val = max(55.0, min(98.0, conf_val))

            existing = conn.execute(
                """
                SELECT id FROM ai_recommendations
                WHERE UPPER(symbol) = ? AND action = ? AND rec_date = ?
                """,
                (sym_found, action, today_ymd),
            ).fetchone()
            opposite = conn.execute(
                """
                SELECT id FROM ai_recommendations
                WHERE UPPER(symbol) = ? AND action != ? AND rec_date = ?
                """,
                (sym_found, action, today_ymd),
            ).fetchone()
            if opposite:
                continue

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

    db_file = DB_PATH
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
            curr_px = float(row_px[0]) if (row_px and row_px[0] is not None and float(row_px[0]) > 0) else float(entry_px)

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

def _calc_position_plan(capital_pkr: float, entry_px: float, target_px: float, sl_px: float, action: str = "BUY"):
    cap = max(0.0, float(capital_pkr or 0.0))
    ent = max(0.01, float(entry_px or 0.01))
    tgt = float(target_px or ent)
    sl = float(sl_px or ent)
    shares = int(cap // ent) if ent > 0 else 0
    used_amt = round(shares * ent, 2)
    per_share_gain = (tgt - ent) if str(action).upper() != "SELL" else (ent - tgt)
    per_share_risk = abs(ent - sl)
    est_reward = round(shares * per_share_gain, 2)
    est_risk = round(shares * per_share_risk, 2)
    rr = round(abs(per_share_gain) / max(0.01, per_share_risk), 2)
    return {
        "shares": shares,
        "used_amt": used_amt,
        "est_reward": est_reward,
        "est_risk": est_risk,
        "rr": rr,
    }

def _build_detailed_financial_brief():
    import sqlite3
    from pathlib import Path

    db_file = DB_PATH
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

tab1, tab2, tab3, tab4, tab5, tab6 = st.tabs([
    "Amount Based Smart Picks",
    "Buying/Selling Report & AI Tip",
    "PSX AI Expert Chat",
    "Financial Report & News",
    "Packages & Overview",
    "AI Calls & Target Tracker"
])

with tab1:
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

    def _fetch_live_psx_portal(sym: str):
        import re
        import urllib.request
        url = f"https://dps.psx.com.pk/company/{sym}"
        req = urllib.request.Request(
            url,
            headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"},
        )
        try:
            with urllib.request.urlopen(req, timeout=3.5) as resp:
                html = resp.read().decode("utf-8", errors="ignore")
            m_price = re.search(r'class="quote__close"[^>]*>\s*Rs\.\s*([0-9,]+(?:\.[0-9]+)?)', html, re.I)
            if not m_price:
                m_price = re.search(r'Rs\.\s*([0-9,]+\.[0-9]{2})', html)
            if not m_price:
                return None
            live_px = float(m_price.group(1).replace(",", ""))

            m_ldcp = re.search(r'LDCP</div>\s*<div[^>]*>\s*([0-9,]+(?:\.[0-9]+)?)', html, re.I)
            ldcp_px = float(m_ldcp.group(1).replace(",", "")) if m_ldcp else None

            m_vol = re.search(r'VOLUME</div>\s*<div[^>]*>\s*([0-9,]+)', html, re.I)
            live_vol = float(m_vol.group(1).replace(",", "")) if m_vol else None

            m_date = re.search(r'As of\s+([A-Za-z]+,\s+[A-Za-z]+\s+\d+,\s+\d{4})', html)
            trade_dt = None
            if m_date:
                from datetime import datetime
                try:
                    trade_dt = datetime.strptime(m_date.group(1), "%a, %b %d, %Y").strftime("%Y-%m-%d")
                except Exception:
                    trade_dt = None
            return {"close": live_px, "ldcp": ldcp_px, "volume": live_vol, "trade_date": trade_dt}
        except Exception:
            return None

    @st.cache_data(ttl=180, show_spinner=False)
    def _scan_psx_market_direct(max_n=600, live_verify_top=25):
        import sqlite3
        from pathlib import Path
        from datetime import datetime
        from concurrent.futures import ThreadPoolExecutor

        db_file = DB_PATH
        if not db_file.exists():
            return [], "data/psx_market.db file nahi mili."

        conn = sqlite3.connect(str(db_file))
        try:
            sym_rows = conn.execute(
                "SELECT symbol, COUNT(*) as cnt FROM daily_prices GROUP BY symbol HAVING cnt >= 2 ORDER BY cnt DESC LIMIT ?",
                (max_n,),
            ).fetchall()
            symbols = [str(r[0]).upper().strip() for r in sym_rows if r and r[0]]
            if not symbols:
                return [], "Database mein symbols nahi mile."

            placeholders = ",".join(["?"] * len(symbols))
            all_db_rows = conn.execute(
                f"""
                SELECT symbol, trade_date, close, volume
                FROM (
                    SELECT symbol, trade_date, close, volume,
                           ROW_NUMBER() OVER (PARTITION BY symbol ORDER BY trade_date DESC) AS rn
                    FROM daily_prices
                    WHERE symbol IN ({placeholders})
                )
                WHERE rn <= 20
                ORDER BY symbol, trade_date ASC
                """,
                symbols,
            ).fetchall()

            grouped = {}
            for sym_r, td_r, cl_r, vol_r in all_db_rows:
                if cl_r is None:
                    continue
                s_key = str(sym_r).upper().strip()
                grouped.setdefault(s_key, []).append((td_r, float(cl_r), float(vol_r or 0.0)))

            prelim = []
            for sym in symbols:
                rows = grouped.get(sym, [])
                if len(rows) < 2:
                    continue
                closes = [r[1] for r in rows]
                vols = [r[2] for r in rows]

                px = closes[-1]
                prev_px = closes[-2] if closes[-2] > 0 else px
                pct_1d = ((px - prev_px) / prev_px * 100.0) if prev_px > 0 else 0.0
                base_px = closes[-5] if len(closes) >= 5 and closes[-5] > 0 else prev_px
                pct_5d = ((px - base_px) / base_px * 100.0) if base_px > 0 else pct_1d
                last_vol = vols[-1] if vols else 0.0
                avg_vol = (sum(vols[:-1]) / max(1, len(vols) - 1)) if len(vols) > 1 else (last_vol or 1.0)
                vol_ratio = (last_vol / avg_vol) if avg_vol and avg_vol > 0 else 1.0
                capped_vr = min(vol_ratio, 5.0)
                hi_20 = max(closes[-20:]) if len(closes) >= 5 else px
                near_high_bonus = 6.0 if (hi_20 > 0 and px >= hi_20 * 0.97) else 0.0
                liq_penalty = -35.0 if last_vol < 10000 else 0.0
                raw_score = 45.0 + (pct_1d * 2.2) + (pct_5d * 1.1) + ((capped_vr - 1.0) * 6.5) + near_high_bonus + liq_penalty

                prelim.append({
                    "symbol": sym,
                    "closes": closes,
                    "vols": vols,
                    "last_date": rows[-1][0],
                    "raw_score": raw_score,
                })

            prelim.sort(key=lambda x: x["raw_score"], reverse=True)
            verify_list = list(dict.fromkeys(
                [x["symbol"] for x in prelim[:live_verify_top]] + [x["symbol"] for x in prelim[-live_verify_top:]]
            ))
            verify_set = set(verify_list)

            # Parallel live portal fetch (10 workers simultaneously instead of one-by-one)
            live_map = {}
            if verify_list:
                with ThreadPoolExecutor(max_workers=10) as pool:
                    futures = {sym: pool.submit(_fetch_live_psx_portal, sym) for sym in verify_list}
                    for sym, fut in futures.items():
                        try:
                            res = fut.result(timeout=4.0)
                            if res and res.get("close", 0) > 0:
                                live_map[sym] = res
                        except Exception:
                            pass

            results = []
            live_updated = 0
            today_str = datetime.now().strftime("%Y-%m-%d")

            for item in prelim:
                sym = item["symbol"]
                closes = list(item["closes"])
                vols = list(item["vols"])

                live = live_map.get(sym)
                if live:
                    live_px = live["close"]
                    ldcp_px = live.get("ldcp")
                    live_vol = live.get("volume") if live.get("volume") is not None else vols[-1]
                    td = live.get("trade_date") or today_str

                    if ldcp_px and ldcp_px > 0:
                        if abs(closes[-1] - ldcp_px) < 0.05:
                            closes.append(live_px)
                            vols.append(live_vol)
                        else:
                            closes[-1] = live_px
                            if len(closes) >= 2:
                                closes[-2] = ldcp_px
                            vols[-1] = live_vol
                    else:
                        closes[-1] = live_px
                        vols[-1] = live_vol

                    try:
                        conn.execute(
                            "INSERT OR REPLACE INTO daily_prices (symbol, trade_date, open, high, low, close, volume) VALUES (?, ?, ?, ?, ?, ?, ?)",
                            (sym, td, live_px, live_px, live_px, live_px, live_vol),
                        )
                        live_updated += 1
                    except Exception:
                        pass

                px = closes[-1]
                prev_px = closes[-2] if len(closes) >= 2 and closes[-2] > 0 else px
                pct_1d = ((px - prev_px) / prev_px * 100.0) if prev_px > 0 else 0.0
                base_px = closes[-5] if len(closes) >= 5 and closes[-5] > 0 else prev_px
                pct_5d = ((px - base_px) / base_px * 100.0) if base_px > 0 else pct_1d

                last_vol = vols[-1] if vols else 0.0
                avg_vol = (sum(vols[:-1]) / max(1, len(vols) - 1)) if len(vols) > 1 else (last_vol or 1.0)
                vol_ratio = (last_vol / avg_vol) if avg_vol and avg_vol > 0 else 1.0
                capped_vr = min(vol_ratio, 5.0)
                hi_20 = max(closes[-20:]) if len(closes) >= 5 else px
                near_high = (hi_20 > 0 and px >= hi_20 * 0.97)

                pos_kw, neg_kw = [], []
                if sym in verify_set:
                    try:
                        intel = parse_psx_company_intel(sym) or {}
                        news_scan = scan_news_risk_and_catalysts(str(intel)) or {}
                        pos_kw = list(news_scan.get("positive_keywords") or [])
                        neg_kw = list(news_scan.get("negative_keywords") or [])
                    except Exception:
                        pass

                score = 45.0 + (pct_1d * 2.2) + (pct_5d * 1.1) + ((capped_vr - 1.0) * 6.5)
                if near_high:
                    score += 6.0
                if pos_kw:
                    score += 10.0
                if neg_kw:
                    score -= 15.0
                if last_vol < 10000:
                    score -= 35.0
                score = round(max(1.0, min(98.5, score)), 2)

                results.append({
                    "symbol": sym,
                    "price": px,
                    "volume": last_vol,
                    "pct_1d": pct_1d,
                    "pct_5d": pct_5d,
                    "vol_ratio": vol_ratio,
                    "near_high": near_high,
                    "score": score,
                    "pos_kw": pos_kw,
                    "neg_kw": neg_kw,
                })

            conn.commit()
            results.sort(key=lambda x: (x["score"], x["pct_1d"], x["vol_ratio"]), reverse=True)
            return results, f"DB Symbols: {len(symbols)} | Live PSX Verified: {live_updated} (Balanced Multi-Factor)"
        finally:
            conn.close()

    if st.button("Find Top Upside Shares", type="primary", key="btn_top_upside"):
        with st.spinner("PSX market database scan ho rahi hai..."):
            all_rows, status_msg = _scan_psx_market_direct(max_n=600)
            upside_pool = []
            for info in all_rows:
                if info.get("volume", 0) < 10000:
                    continue
                if info["pct_1d"] <= 0 and info["pct_5d"] <= 0:
                    continue
                reasons = []
                if info.get("near_high"):
                    reasons.append("20D Breakout Zone")
                if info["pos_kw"]:
                    reasons.append("News/Catalyst: " + ", ".join(info["pos_kw"][:2]))
                if info["pct_5d"] > 0:
                    reasons.append(f"5D Trend +{info['pct_5d']:.1f}%")
                if info["pct_1d"] > 0:
                    reasons.append(f"Last Session +{info['pct_1d']:.1f}%")
                if info["vol_ratio"] >= 1.1:
                    reasons.append(f"Volume {info['vol_ratio']:.2f}x")
                if not reasons:
                    reasons.append(f"Momentum Score {info['score']:.0f}")

                upside_pool.append({
                    "symbol": info["symbol"],
                    "price": info["price"],
                    "pct_1d": info["pct_1d"],
                    "vol_ratio": info["vol_ratio"],
                    "score": info["score"],
                    "reason": " | ".join(reasons),
                })

            upside_pool.sort(key=lambda x: (x["score"], x["pct_1d"], x["vol_ratio"]), reverse=True)
            top_t1 = upside_pool[:10]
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
            }

    saved_t1 = st.session_state.get("tab1_last_picks")
    if saved_t1:
        items = saved_t1["items"]
        if not items:
            st.warning(f"Koi pick nahi mila ({saved_t1['status']}).")
        else:
            show_scan_notifications(
                [f"{it['symbol']} (PKR {it['price']:.2f}) - {it['reason']}" for it in items],
                [],
            )
            st.success(f"Top {len(items)} Upar Jane Walay Shares ({saved_t1['status']} | Budget: PKR {picks_amt:,.0f}):")
            for it in items:
                px = it["price"]
                qty = int(picks_amt // px) if px > 0 else 0
                st.markdown(
                    f"- **{it['symbol']}** — Rate: **PKR {px:.2f}** | Est. Qty: **{qty}** (~PKR {qty * px:,.0f})\n"
                    f"  *Wajah:* {it['reason']}"
                )

with tab2:
    st.subheader("Market-Wide Flow + Financial Report/News + Volume Scan")
    st.caption("Kisi share ka naam likhne ki zaroorat nahi — button dabayein aur upar ya neeche jane walay shares ki reason dekhein.")

    if st.button("Analyze Flow + Financial Report/News + Volume & Give AI Tip", type="primary"):
        with st.spinner("Flow, news/financials aur volume scan ho raha hai..."):
            all_rows, status_msg = _scan_psx_market_direct(max_n=600)
            up_candidates = []
            down_candidates = []

            for info in all_rows:
                sym = info["symbol"]
                px = info["price"]
                bull_pts = 0.0
                bear_pts = 0.0
                u_reasons = []
                d_reasons = []

                if info["pos_kw"]:
                    bull_pts += 15.0
                    u_reasons.append("Catalyst/News: " + ", ".join(info["pos_kw"][:2]))
                if info["pct_5d"] > 0.5:
                    bull_pts += min(25.0, info["pct_5d"] * 3.0)
                    u_reasons.append(f"5D +{info['pct_5d']:.1f}%")
                if info["pct_1d"] > 0.3:
                    bull_pts += min(25.0, info["pct_1d"] * 4.0)
                    u_reasons.append(f"1D +{info['pct_1d']:.1f}%")
                if info["vol_ratio"] >= 1.15 and info["pct_1d"] >= 0:
                    bull_pts += 12.0
                    u_reasons.append(f"Vol {info['vol_ratio']:.2f}x")

                if info["neg_kw"]:
                    bear_pts += 15.0
                    d_reasons.append("Risk/News: " + ", ".join(info["neg_kw"][:2]))
                if info["pct_5d"] < -0.5:
                    bear_pts += min(25.0, abs(info["pct_5d"]) * 3.0)
                    d_reasons.append(f"5D {info['pct_5d']:.1f}%")
                if info["pct_1d"] < -0.3:
                    bear_pts += min(25.0, abs(info["pct_1d"]) * 4.0)
                    d_reasons.append(f"1D {info['pct_1d']:.1f}%")
                if info["vol_ratio"] >= 1.15 and info["pct_1d"] < 0:
                    bear_pts += 14.0
                    d_reasons.append(f"High Sell Vol {info['vol_ratio']:.2f}x")

                # Strictly assign to ONLY ONE side based on net conviction gap
                if bull_pts - bear_pts >= 8.0 and u_reasons:
                    up_candidates.append((bull_pts - bear_pts, f"**{sym}** (PKR {px:.2f}) — " + " | ".join(u_reasons)))
                elif bear_pts - bull_pts >= 8.0 and d_reasons:
                    down_candidates.append((bear_pts - bull_pts, f"**{sym}** (PKR {px:.2f}) — " + " | ".join(d_reasons)))

            up_candidates.sort(key=lambda x: x[0], reverse=True)
            down_candidates.sort(key=lambda x: x[0], reverse=True)

            auto_t2_calls = []
            import re
            for sc_u, line_u in up_candidates[:5]:
                m_u = re.match(r"\*\*([A-Z0-9]+)\*\*\s*\(PKR\s*([0-9.]+)\)\s*(?:—|â€”|-)\s*(.*)", line_u)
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
                m_d = re.match(r"\*\*([A-Z0-9]+)\*\*\s*\(PKR\s*([0-9.]+)\)\s*(?:—|â€”|-)\s*(.*)", line_d)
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
            }

    saved_t2 = st.session_state.get("tab2_last_scan")
    if saved_t2:
        up_final = saved_t2["up"]
        down_final = saved_t2["down"]
        st.caption(saved_t2["status"])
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

with tab3:
    st.markdown("### Dedicated PSX AI Expert (100% PSX Focused)")
    st.caption("Yeh AI sirf PSX ke shares, flow reports, financial reports/news, aur market volume ke mutabiq jawab deta hai.")

    c_clr1, c_clr2 = st.columns([4, 1])
    with c_clr2:
        if st.button("Clear Chat", width="stretch"):
            st.session_state["psx_chat_history"] = [st.session_state["psx_chat_history"][0]]
            st.rerun()

    for msg in st.session_state["psx_chat_history"]:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])

    user_q = st.chat_input("PSX share ki buying/selling flow, financial report/news, aur volume ke mutabiq tip poochein...")
    if user_q:
        st.session_state["psx_chat_history"].append({"role": "user", "content": user_q})
        with st.chat_message("user"):
            st.markdown(user_q)

        with st.chat_message("assistant"):
            with st.spinner("PSX volume, news/financials, aur flow report check ho rahi hai..."):
                try:
                    reply = st.write_stream(stream_psx_ai_expert(
                        question=user_q,
                        chat_history=st.session_state["psx_chat_history"][:-1],
                        investment_pkr=float(st.session_state.get("latest_amount", u_obj["investment_pkr"])),
                        provider=provider,
                        model=model,
                        api_key=api_key,
                        base_url=base_url
                    ))
                except Exception as e:
                    reply = f"PSX AI Connection Error: {e}"
                
                st.session_state["psx_chat_history"].append({"role": "assistant", "content": reply})
                captured_tips = _extract_and_save_chat_tips(reply, user_q)
                if captured_tips:
                    tip_summary = ", ".join(
                        [f"{t['symbol']} ({t['action']} Entry Rs.{t['entry']:.2f} -> Target Rs.{t['target']:.2f}, {t['timeframe']})" for t in captured_tips]
                    )
                    st.caption(f"Auto-Saved to AI Target Tracker: {tip_summary}")

with tab4:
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

with tab5:
    st.markdown("### Advisor Packages")
    p1, p2, p3 = st.columns(3)
    with p1:
        st.markdown("""
        <div class="hover-card">
          <h4>Starter Free</h4>
          <p><strong>Rs. 0 / month</strong></p>
          <p>&bull; Amount Based Smart Picks<br/>&bull; Price &amp; Volume Charts<br/>&bull; Basic Buy/Sell Targets</p>
        </div>
        """, unsafe_allow_html=True)
        if st.button("Buy / Inquire — Starter Free", key="btn_pkg_free", width="stretch"):
            st.session_state["selected_package"] = "Starter Free (Rs. 0 / month)"

    with p2:
        st.markdown("""
        <div class="hover-card">
          <h4>Trader Pro</h4>
          <p><strong>Rs. 4,500 / month</strong></p>
          <p>&bull; Flow Report + News + Volume Tip<br/>&bull; Buy/Sell Dates &amp; Tiered Targets<br/>&bull; Dedicated PSX AI Expert</p>
        </div>
        """, unsafe_allow_html=True)
        if st.button("Buy / Inquire — Trader Pro", key="btn_pkg_pro", type="primary", width="stretch"):
            st.session_state["selected_package"] = "Trader Pro (Rs. 4,500 / month)"

    with p3:
        st.markdown("""
        <div class="hover-card">
          <h4>Institutional Desk</h4>
          <p><strong>Rs. 12,000 / month</strong></p>
          <p>&bull; Full Universe Scan &amp; AI Breakdown<br/>&bull; Custom Capital Allocation<br/>&bull; Priority VPS &amp; Subdomain Access</p>
        </div>
        """, unsafe_allow_html=True)
        if st.button("Buy / Inquire — Institutional Desk", key="btn_pkg_inst", width="stretch"):
            st.session_state["selected_package"] = "Institutional Desk (Rs. 12,000 / month)"

    active_pkg = st.session_state.get("selected_package")
    if active_pkg:
        st.divider()
        st.markdown(f"#### Package Inquiry Form — **{active_pkg}**")
        with st.form("package_inquiry_form"):
            f_name = st.text_input("Name")
            f_email = st.text_input("Email")
            f_whatsapp = st.text_input("WhatsApp Number")
            f_note = st.text_area("Message / Note")
            submitted = st.form_submit_button("Submit Package Inquiry", type="primary")

            if submitted:
                if not f_name.strip() or not f_email.strip() or not f_whatsapp.strip():
                    st.error("Please Name, Email, aur WhatsApp Number fill karein.")
                else:
                    ok, status_msg, mailto_link = save_and_send_inquiry(
                        active_pkg, f_name, f_email, f_whatsapp, f_note
                    )
                    if ok:
                        st.success(status_msg)
                        st.markdown(f"[Open Email to {TARGET_INQUIRY_EMAIL}]({mailto_link})")

with tab6:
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


import streamlit as st
st.markdown("""
<style>
button[data-baseweb="tab"] {
    color: #e5e7eb !important;
    opacity: 1 !important;
}
button[data-baseweb="tab"][aria-selected="true"] {
    color: #ffffff !important;
    font-weight: 600 !important;
}
[data-testid="stMain"] label,
[data-testid="stMain"] .stMarkdown p {
    color: #f3f4f6 !important;
}
[class*="watermark"] {
    pointer-events: none !important;
    opacity: 0.05 !important;
}
</style>
""", unsafe_allow_html=True)
