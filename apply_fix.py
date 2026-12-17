from pathlib import Path

p = Path("app.py")
txt = p.read_text(encoding="utf-8", errors="ignore")

# 1. Prevent opposite action duplicate on the same symbol & rec_date when auto-logging
old_exist = '''            existing = conn.execute(
                """
                SELECT id FROM ai_recommendations
                WHERE UPPER(symbol) = ? AND action = ? AND ABS(entry_price - ?) < 0.05 AND ABS(target_price - ?) < 0.05 AND rec_date = ?
                """,
                (sym_found, action, entry_px, target_px, today_ymd),
            ).fetchone()'''

new_exist = '''            existing = conn.execute(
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
                continue'''

changed = False
if old_exist in txt:
    txt = txt.replace(old_exist, new_exist, 1)
    changed = True

# 2. Make tab2 mutually exclusive per symbol (no share appears in both UP and DOWN at once)
old_tab2_loop = '''            for info in all_rows:
                sym = info["symbol"]
                px = info["price"]

                u_reasons = []
                if info["pos_kw"]:
                    u_reasons.append("Catalyst/News: " + ", ".join(info["pos_kw"][:2]))
                if info["pct_5d"] > 0:
                    u_reasons.append(f"5D +{info['pct_5d']:.1f}%")
                if info["pct_1d"] > 0:
                    u_reasons.append(f"1D +{info['pct_1d']:.1f}%")
                if info["vol_ratio"] >= 1.1:
                    u_reasons.append(f"Vol {info['vol_ratio']:.2f}x")
                if not u_reasons:
                    u_reasons.append(f"Score {info['score']:.0f}")

                d_reasons = []
                if info["neg_kw"]:
                    d_reasons.append("Risk/News: " + ", ".join(info["neg_kw"][:2]))
                if info["pct_5d"] < 0:
                    d_reasons.append(f"5D {info['pct_5d']:.1f}%")
                if info["pct_1d"] < 0:
                    d_reasons.append(f"1D {info['pct_1d']:.1f}%")
                if info["vol_ratio"] >= 1.1 and info["pct_1d"] < 0:
                    d_reasons.append(f"High Sell Vol {info['vol_ratio']:.2f}x")
                if not d_reasons:
                    d_reasons.append(f"Weak Score ({info['score']:.0f})")

                up_candidates.append((info["score"], f"**{sym}** (PKR {px:.2f}) — " + " | ".join(u_reasons)))
                down_candidates.append((100.0 - info["score"], f"**{sym}** (PKR {px:.2f}) — " + " | ".join(d_reasons)))'''

new_tab2_loop = '''            for info in all_rows:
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
                    down_candidates.append((bear_pts - bull_pts, f"**{sym}** (PKR {px:.2f}) — " + " | ".join(d_reasons)))'''

if old_tab2_loop in txt:
    txt = txt.replace(old_tab2_loop, new_tab2_loop, 1)
    changed = True

p.write_text(txt, encoding="utf-8")
print("Updated app.py:", changed)
