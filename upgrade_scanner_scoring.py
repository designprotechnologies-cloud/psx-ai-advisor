import pathlib, re

p = pathlib.Path("app.py")
src = p.read_text(encoding="utf-8", errors="ignore")

# 1. Increase live verify pool from 12 to 25
src = src.replace("def _scan_psx_market_direct(max_n=600, live_verify_top=12):", "def _scan_psx_market_direct(max_n=600, live_verify_top=25):")

# 2. Replace raw_score calculation in prelim with capped volume & 20D breakout factor
old_prelim = '''                avg_vol = (sum(vols[:-1]) / max(1, len(vols) - 1)) if len(vols) > 1 else (vols[-1] if vols else 1.0)
                vol_ratio = (vols[-1] / avg_vol) if avg_vol and avg_vol > 0 else 1.0
                raw_score = 50.0 + (pct_1d * 2.5) + (pct_5d * 1.2) + ((vol_ratio - 1.0) * 8.0)'''

new_prelim = '''                last_vol = vols[-1] if vols else 0.0
                avg_vol = (sum(vols[:-1]) / max(1, len(vols) - 1)) if len(vols) > 1 else (last_vol or 1.0)
                vol_ratio = (last_vol / avg_vol) if avg_vol and avg_vol > 0 else 1.0
                capped_vr = min(vol_ratio, 5.0)
                hi_20 = max(closes[-20:]) if len(closes) >= 5 else px
                near_high_bonus = 6.0 if (hi_20 > 0 and px >= hi_20 * 0.97) else 0.0
                liq_penalty = -35.0 if last_vol < 10000 else 0.0
                raw_score = 45.0 + (pct_1d * 2.2) + (pct_5d * 1.1) + ((capped_vr - 1.0) * 6.5) + near_high_bonus + liq_penalty'''

assert old_prelim in src, "old_prelim not found"
src = src.replace(old_prelim, new_prelim, 1)

# 3. Replace final score calculation & sort results properly
old_final = '''                avg_vol = (sum(vols[:-1]) / max(1, len(vols) - 1)) if len(vols) > 1 else (vols[-1] if vols else 1.0)
                vol_ratio = (vols[-1] / avg_vol) if avg_vol and avg_vol > 0 else 1.0

                pos_kw, neg_kw = [], []
                if sym in verify_set:
                    try:
                        intel = parse_psx_company_intel(sym) or {}
                        news_scan = scan_news_risk_and_catalysts(str(intel)) or {}
                        pos_kw = list(news_scan.get("positive_keywords") or [])
                        neg_kw = list(news_scan.get("negative_keywords") or [])
                    except Exception:
                        pass

                score = 50.0 + (pct_1d * 2.5) + (pct_5d * 1.2) + ((vol_ratio - 1.0) * 8.0)
                if pos_kw:
                    score += 12.0
                if neg_kw:
                    score -= 15.0
                score = max(1.0, min(99.0, score))

                results.append({
                    "symbol": sym,
                    "price": px,
                    "pct_1d": pct_1d,
                    "pct_5d": pct_5d,
                    "vol_ratio": vol_ratio,
                    "score": score,
                    "pos_kw": pos_kw,
                    "neg_kw": neg_kw,
                })'''

new_final = '''                last_vol = vols[-1] if vols else 0.0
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
                })'''

assert old_final in src, "old_final not found"
src = src.replace(old_final, new_final, 1)

# 4. Sort results before returning & filter upside_pool for positive momentum + liquidity, show top 10
src = src.replace(
    '            conn.commit()\n            return results, f"DB Symbols: {len(symbols)} | Live PSX Verified: {live_updated} (Fast Parallel)"',
    '            conn.commit()\n            results.sort(key=lambda x: (x["score"], x["pct_1d"], x["vol_ratio"]), reverse=True)\n            return results, f"DB Symbols: {len(symbols)} | Live PSX Verified: {live_updated} (Balanced Multi-Factor)"',
    1
)

old_t1 = '''            upside_pool = []
            for info in all_rows:
                reasons = []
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
                    "score": info["score"],
                    "reason": " | ".join(reasons),
                })

            upside_pool.sort(key=lambda x: x["score"], reverse=True)
            top_t1 = upside_pool[:5]'''

new_t1 = '''            upside_pool = []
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
            top_t1 = upside_pool[:10]'''

assert old_t1 in src, "old_t1 not found"
src = src.replace(old_t1, new_t1, 1)

p.write_text(src, encoding="utf-8")
print("Upgraded scanner scoring, liquidity filter, breakout bonus & Top 10 picks.")