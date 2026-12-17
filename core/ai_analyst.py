import json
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
        t for t in re.findall(r"\b[A-Z]{2,8}\b", user_text.upper())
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
