import re
import requests
from bs4 import BeautifulSoup
from core.fetcher import HEADERS, fetch_psx_company_html


def fetch_psx_market_news(limit: int = 12) -> list[str]:
    items = []
    urls = ["https://dps.psx.com.pk/announcements", "https://dps.psx.com.pk/"]
    keywords = [
        "dividend", "bonus", "right", "board meeting", "financial results",
        "sales", "monthly", "quarterly", "upgrade", "upgradation", "expansion",
        "contract", "eps", "payout", "interim", "notice"
    ]
    seen = set()
    for url in urls:
        try:
            resp = requests.get(url, headers=HEADERS, timeout=12)
            if resp.status_code != 200:
                continue
            soup = BeautifulSoup(resp.text, "html.parser")
            lines = [re.sub(r"\s+", " ", ln.strip()) for ln in soup.get_text("\n").splitlines() if ln.strip()]
            for ln in lines:
                low = ln.lower()
                if 20 <= len(ln) <= 220 and any(k in low for k in keywords) and ln not in seen:
                    seen.add(ln)
                    items.append(ln)
                    if len(items) >= limit:
                        return items
        except Exception:
            continue
    return items


def parse_psx_company_intel(symbol: str) -> dict:
    sym = symbol.upper().strip()
    result = {
        "symbol": sym,
        "sector": "N/A",
        "pe_ratio": "N/A",
        "market_cap": "N/A",
        "announcements": [],
        "catalyst_flags": [],
        "financial_report_cue": "Check Latest Quarterly/Annual Financial Report & Announcements",
    }

    try:
        html = fetch_psx_company_html(sym)
    except Exception:
        return result

    soup = BeautifulSoup(html, "html.parser")
    text_lines = [re.sub(r"\s+", " ", line.strip()) for line in soup.get_text("\n").splitlines() if line.strip()]

    for idx, line in enumerate(text_lines):
        low = line.lower()
        if low in ("sector", "sector:") and idx + 1 < len(text_lines):
            result["sector"] = text_lines[idx + 1]
        elif "p/e" in low and idx + 1 < len(text_lines) and result["pe_ratio"] == "N/A":
            result["pe_ratio"] = text_lines[idx + 1]
        elif "market cap" in low and idx + 1 < len(text_lines) and result["market_cap"] == "N/A":
            result["market_cap"] = text_lines[idx + 1]

    keywords = [
        "dividend", "bonus", "right", "board meeting", "financial results",
        "sales", "monthly", "quarterly", "upgrade", "upgradation", "expansion",
        "eps", "payout", "interim", "mutual fund", "insurance", "bank"
    ]
    seen = set()
    for line in text_lines:
        low = line.lower()
        if 18 <= len(line) <= 220 and any(k in low for k in keywords) and line not in seen:
            seen.add(line)
            result["announcements"].append(line)
            if any(w in low for w in ("sales", "monthly", "quarterly", "financial results", "board meeting", "eps")):
                result["financial_report_cue"] = "Active Financial / Sales / Board Filing Detected"
                if "Financial & Sales Report" not in result["catalyst_flags"]:
                    result["catalyst_flags"].append("Financial & Sales Report")
            if any(w in low for w in ("upgrade", "upgradation", "expansion", "contract")):
                if "Upgradation / Expansion" not in result["catalyst_flags"]:
                    result["catalyst_flags"].append("Upgradation / Expansion")
            if any(w in low for w in ("dividend", "bonus", "payout")):
                if "Dividend / Bonus" not in result["catalyst_flags"]:
                    result["catalyst_flags"].append("Dividend / Bonus")

    result["announcements"] = result["announcements"][:6]
    return result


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
