import re
from pathlib import Path

ROOT = Path.cwd()

announcements_patch = '''
NEGATIVE_NEWS_KEYWORDS = (
    "sanction", "ofac", "penalty", "fine", "default", "delist",
    "delisting", "investigation", "show cause", "suspension", "suspended",
    "probe", "freeze", "frozen", "restriction", "litigation", "fraud"
)

POSITIVE_NEWS_KEYWORDS = (
    "upper cap", "circuit", "contract", "order", "banknote", "currency",
    "coin", "tender", "dividend", "bonus", "right issue", "expansion",
    "joint venture", "mou", "agreement", "approval", "licence", "license"
)


def scan_news_risk_and_catalysts(text: str) -> dict:
    low = (text or "").lower()
    neg_hits = [k for k in NEGATIVE_NEWS_KEYWORDS if k in low]
    pos_hits = [k for k in POSITIVE_NEWS_KEYWORDS if k in low]
    if neg_hits and not pos_hits:
        bias = "DOWN"
    elif pos_hits and not neg_hits:
        bias = "UP"
    elif neg_hits and pos_hits:
        bias = "MIXED"
    else:
        bias = "NEUTRAL"
    return {
        "bias": bias,
        "negative_keywords": neg_hits,
        "positive_keywords": pos_hits,
    }
'''

tip_tracker_code = '''import json
from datetime import datetime
from pathlib import Path
from core.fetcher import load_symbol_df

ALERTS_FILE = Path("data/tip_alerts.json")


def _load_alerts() -> list[dict]:
    if not ALERTS_FILE.exists():
        return []
    try:
        data = json.loads(ALERTS_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except Exception:
        return []


def _save_alerts(alerts: list[dict]) -> None:
    ALERTS_FILE.parent.mkdir(parents=True, exist_ok=True)
    ALERTS_FILE.write_text(json.dumps(alerts, indent=2, ensure_ascii=False), encoding="utf-8")


def record_news_tip(
    symbol: str,
    direction: str,
    ref_price: float,
    reason: str,
    confidence: str = "HIGH",
) -> dict | None:
    sym = (symbol or "").upper().strip()
    dir_clean = (direction or "").upper().strip()
    if not sym or dir_clean not in ("UP", "DOWN") or ref_price <= 0:
        return None
    if confidence.upper() != "HIGH" or not reason.strip():
        return None

    alerts = _load_alerts()
    for item in alerts:
        if (
            item.get("symbol") == sym
            and item.get("direction") == dir_clean
            and item.get("status") == "PENDING"
            and item.get("reason") == reason.strip()
        ):
            return item

    entry = {
        "id": f"{sym}_{dir_clean}_{datetime.now().strftime('%Y%m%d%H%M%S')}",
        "symbol": sym,
        "direction": dir_clean,
        "ref_price": round(float(ref_price), 2),
        "current_price": round(float(ref_price), 2),
        "pct_change": 0.0,
        "reason": reason.strip(),
        "confidence": confidence.upper(),
        "status": "PENDING",
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "verified_at": None,
    }
    alerts.insert(0, entry)
    _save_alerts(alerts[:100])
    return entry


def evaluate_tips_against_market(threshold_pct: float = 2.5) -> list[dict]:
    alerts = _load_alerts()
    updated = False

    for item in alerts:
        sym = item.get("symbol")
        ref_price = float(item.get("ref_price") or 0)
        direction = item.get("direction")
        if not sym or ref_price <= 0 or direction not in ("UP", "DOWN"):
            continue

        try:
            df = load_symbol_df(sym, limit=5)
            if df is None or df.empty:
                continue
            latest_close = float(df["Close"].iloc[-1])
        except Exception:
            continue

        pct = ((latest_close - ref_price) / ref_price) * 100.0
        item["current_price"] = round(latest_close, 2)
        item["pct_change"] = round(pct, 2)

        if item.get("status") == "PENDING":
            if direction == "UP":
                if pct >= threshold_pct:
                    item["status"] = "VERIFIED"
                    item["verified_at"] = datetime.now().strftime("%Y-%m-%d %H:%M")
                    updated = True
                elif pct <= -threshold_pct:
                    item["status"] = "INVALIDATED"
                    item["verified_at"] = datetime.now().strftime("%Y-%m-%d %H:%M")
                    updated = True
            elif direction == "DOWN":
                if pct <= -threshold_pct:
                    item["status"] = "VERIFIED"
                    item["verified_at"] = datetime.now().strftime("%Y-%m-%d %H:%M")
                    updated = True
                elif pct >= threshold_pct:
                    item["status"] = "INVALIDATED"
                    item["verified_at"] = datetime.now().strftime("%Y-%m-%d %H:%M")
                    updated = True

    if updated:
        _save_alerts(alerts)
    return alerts
'''

ai_analyst_code = '''import json
import re
from openai import OpenAI
from core.fetcher import PSX_ALL_UNIVERSE, load_symbol_df
from core.indicators import compute_indicators
from core.scorer import score_setup
from core.flow_report import summarize_flow_for_symbol
from core.announcements import parse_psx_company_intel, fetch_psx_market_news, scan_news_risk_and_catalysts
from core.tip_tracker import record_news_tip

PSX_STRICT_SYSTEM_PROMPT = """You are a disciplined, high-accuracy PSX Research Analyst.
Evaluate technical momentum, volume pressure, institutional flow, and news/regulatory catalysts.
Never guess or guarantee 100% or 200% profit.
If there is a sanction, penalty, default, delisting, or regulatory risk, give a clear AVOID / DOWNSIDE RISK warning.
If there is a confirmed positive catalyst with volume/momentum, give a clear BUY TIP / WATCH with Entry, Target 1, Target 2, Stop-Loss, Buy-By Date, Target Sell Date, and Key Risks.
Keep answers sharp, accurate, and concise."""

COMMON_STOPWORDS = {
    "PSX", "KSE", "KMI", "BUY", "SELL", "HOLD", "TARGET", "PRICE", "SHARE",
    "STOCK", "TODAY", "BEST", "GOOD", "FOR", "THE", "AND", "WHAT", "HOW",
    "PKR", "RSI", "EMA", "MACD", "STOP", "LOSS", "EXIT", "ENTRY", "HIGH", "LOW",
    "YR", "BHE", "KIA", "KAISE", "KAB", "NEWS", "ALERT", "TIP"
}


def _build_client(provider: str, api_key: str, base_url: str) -> OpenAI:
    if provider == "ollama":
        return OpenAI(base_url=base_url, api_key="ollama", timeout=45.0)
    if not api_key:
        raise ValueError("Cloud provider ke liye Sidebar mein API Key enter karein.")
    return OpenAI(base_url=base_url, api_key=api_key, timeout=45.0)


def _extract_news_snippets(sym: str) -> list[str]:
    snippets = []
    try:
        intel = parse_psx_company_intel(sym)
        if isinstance(intel, dict):
            for k in ("announcements", "notices", "financials", "summary"):
                val = intel.get(k)
                if isinstance(val, list):
                    snippets.extend([str(x) for x in val[:4]])
                elif isinstance(val, str) and val.strip():
                    snippets.append(val.strip())
    except Exception:
        pass

    try:
        m_news = fetch_psx_market_news()
        if isinstance(m_news, list):
            for item in m_news:
                txt = str(item)
                if sym in txt.upper():
                    snippets.append(txt)
    except Exception:
        pass

    return snippets[:5]


def extract_fast_psx_context(user_text: str) -> dict:
    tokens = [
        t for t in re.findall(r"\\b[A-Z]{2,8}\\b", user_text.upper())
        if t not in COMMON_STOPWORDS and t in PSX_ALL_UNIVERSE
    ]
    matched = list(dict.fromkeys(tokens))[:2]
    context_map = {}

    for sym in matched:
        try:
            df = load_symbol_df(sym, limit=60)
            if df.empty or len(df) < 35:
                continue
            ind = compute_indicators(df)
            if "error" in ind:
                continue
            flow = summarize_flow_for_symbol(sym)
            setup = score_setup(ind, flow, False)
            news_lines = _extract_news_snippets(sym)
            combined_news = " | ".join(news_lines)
            news_scan = scan_news_risk_and_catalysts(combined_news)

            vol_ratio = float(ind.get("vol_ratio") or 1.0)
            if news_scan["bias"] == "DOWN" and (news_scan["negative_keywords"] or vol_ratio >= 1.3):
                record_news_tip(
                    symbol=sym,
                    direction="DOWN",
                    ref_price=float(ind["close"]),
                    reason=f"Negative/Risk News ({', '.join(news_scan['negative_keywords']) or 'Risk Alert'})",
                    confidence="HIGH",
                )
            elif news_scan["bias"] == "UP" and vol_ratio >= 1.4 and float(ind.get("buy_pct") or 0) >= 52:
                record_news_tip(
                    symbol=sym,
                    direction="UP",
                    ref_price=float(ind["close"]),
                    reason=f"Catalyst + Volume ({', '.join(news_scan['positive_keywords']) or 'Momentum'})",
                    confidence="HIGH",
                )

            context_map[sym] = {
                "close": ind["close"],
                "rsi14": ind["rsi14"],
                "vol_ratio": ind["vol_ratio"],
                "buy_pct": ind["buy_pct"],
                "sell_pct": ind["sell_pct"],
                "entry": setup["entry"],
                "t1": setup["target_1"],
                "t2": setup["target_2"],
                "sl": setup["stop_loss"],
                "action": setup["action"],
                "news_bias": news_scan["bias"],
                "neg_kw": news_scan["negative_keywords"],
                "pos_kw": news_scan["positive_keywords"],
                "news_samples": news_lines[:2],
            }
        except Exception:
            continue
    return context_map


def stream_psx_ai_expert(
    question: str,
    chat_history: list[dict],
    investment_pkr: float = 10000.0,
    provider: str = "ollama",
    model: str = "llama3.2:3b",
    api_key: str = "",
    base_url: str = "http://localhost:11434/v1",
):
    client = _build_client(provider, api_key, base_url)
    live_context = extract_fast_psx_context(question)

    messages = [{"role": "system", "content": PSX_STRICT_SYSTEM_PROMPT}]
    for msg in chat_history[-2:]:
        if msg.get("role") in ("user", "assistant"):
            messages.append({"role": msg["role"], "content": msg["content"][:220]})

    nl = chr(10)
    enriched_user_prompt = question.strip()
    if live_context:
        enriched_user_prompt += (
            nl
            + f"[Budget: PKR {investment_pkr:,.0f} | Data: "
            + json.dumps(live_context, separators=(",", ":"))
            + "]"
        )
    else:
        enriched_user_prompt += f"{nl}[Budget: PKR {investment_pkr:,.0f}]"

    messages.append({"role": "user", "content": enriched_user_prompt})

    kwargs = {
        "model": model,
        "temperature": 0.15,
        "max_tokens": 260,
        "stream": True,
        "messages": messages,
    }
    if provider == "ollama":
        kwargs["extra_body"] = {
            "keep_alive": "30m",
            "options": {"num_ctx": 2048, "num_predict": 260},
        }

    stream = client.chat.completions.create(**kwargs)
    for chunk in stream:
        delta = chunk.choices[0].delta.content if chunk.choices and chunk.choices[0].delta else None
        if delta:
            yield delta


def analyze_with_llm(
    symbol: str,
    indicators: dict,
    setup: dict,
    intel: dict | None = None,
    flow_summary: dict | None = None,
    allocation: dict | None = None,
    provider: str = "ollama",
    model: str = "llama3.2:3b",
    api_key: str = "",
    base_url: str = "http://localhost:11434/v1"
) -> str:
    client = _build_client(provider, api_key, base_url)
    news_text = json.dumps(intel or {}, separators=(",", ":"))
    scan = scan_news_risk_and_catalysts(news_text)
    vol_ratio = float(indicators.get("vol_ratio") or 1.0)
    close_px = float(indicators.get("close") or 0)

    if close_px > 0:
        if scan["bias"] == "DOWN" and (scan["negative_keywords"] or vol_ratio >= 1.3):
            record_news_tip(
                symbol=symbol,
                direction="DOWN",
                ref_price=close_px,
                reason=f"Negative/Risk News ({', '.join(scan['negative_keywords']) or 'Risk Alert'})",
                confidence="HIGH",
            )
        elif scan["bias"] == "UP" and vol_ratio >= 1.4 and float(indicators.get("buy_pct") or 0) >= 52:
            record_news_tip(
                symbol=symbol,
                direction="UP",
                ref_price=close_px,
                reason=f"Catalyst + Volume ({', '.join(scan['positive_keywords']) or 'Momentum'})",
                confidence="HIGH",
            )

    compact = {
        "symbol": symbol.upper(),
        "close": indicators.get("close"),
        "rsi14": indicators.get("rsi14"),
        "vol_ratio": indicators.get("vol_ratio"),
        "buy_pct": indicators.get("buy_pct"),
        "sell_pct": indicators.get("sell_pct"),
        "setup": setup,
        "news_scan": scan,
    }
    prompt_text = "Give accurate BUY TIP / WATCH / AVOID breakdown:" + chr(10) + json.dumps(compact, separators=(",", ":"))

    kwargs = {
        "model": model,
        "temperature": 0.15,
        "max_tokens": 260,
        "messages": [
            {"role": "system", "content": PSX_STRICT_SYSTEM_PROMPT},
            {"role": "user", "content": prompt_text}
        ],
    }
    if provider == "ollama":
        kwargs["extra_body"] = {
            "keep_alive": "30m",
            "options": {"num_ctx": 2048, "num_predict": 260},
        }

    resp = client.chat.completions.create(**kwargs)
    return resp.choices[0].message.content.strip()
'''

alert_ui_snippet = '''
from core.tip_tracker import evaluate_tips_against_market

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
'''

(ROOT / "core" / "tip_tracker.py").write_text(tip_tracker_code, encoding="utf-8")

ann_path = ROOT / "core" / "announcements.py"
if ann_path.exists():
    ann_txt = ann_path.read_text(encoding="utf-8")
    if "scan_news_risk_and_catalysts" not in ann_txt:
        ann_path.write_text(ann_txt + chr(10) + announcements_patch, encoding="utf-8")

(ROOT / "core" / "ai_analyst.py").write_text(ai_analyst_code, encoding="utf-8")

app_path = ROOT / "app.py"
app_text = app_path.read_text(encoding="utf-8")
app_text = app_text.replace("ask_psx_ai_expert", "stream_psx_ai_expert")
app_text = app_text.replace('value="llama3:latest"', 'value="llama3.2:3b"')
app_text = app_text.replace('value="llama3.2"', 'value="llama3.2:3b"')
app_text = app_text.replace("use_container_width=True", 'width="stretch"')
app_text = app_text.replace("use_container_width=False", 'width="content"')

app_text = re.sub(
    r"reply\s*=\s*(?:st\.write_stream\()?stream_psx_ai_expert\((.*?)\n(\s*)\)",
    lambda m: f"reply = st.write_stream(stream_psx_ai_expert({m.group(1)}\n{m.group(2)}))",
    app_text,
    flags=re.S,
)
app_text = re.sub(r"^\s*st\.markdown\(reply\)\s*\n", "", app_text, flags=re.M)

if "render_highlighted_tip_alerts" not in app_text:
    marker = "st.set_page_config"
    idx = app_text.find(marker)
    if idx != -1:
        end_line = app_text.find(chr(10), idx)
        next_block = app_text.find(chr(10) + chr(10), end_line)
        if next_block == -1:
            next_block = end_line
        app_text = app_text[:next_block] + chr(10) + alert_ui_snippet + app_text[next_block:]

    title_match = re.search(r"^\s*st\.title\(.*\)\s*$", app_text, flags=re.M)
    if title_match:
        pos = title_match.end()
        app_text = app_text[:pos] + chr(10) + "render_highlighted_tip_alerts()" + app_text[pos:]

app_path.write_text(app_text, encoding="utf-8")
print("ACCURATE NEWS SCANNER + TIP VERIFIER + COLOR ALERTS ADDED!")