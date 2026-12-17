import ast
import sqlite3
from pathlib import Path

p = Path("app.py")
txt = p.read_text(encoding="utf-8", errors="ignore")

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

                if bull_pts - bear_pts >= 8.0 and u_reasons:
                    up_candidates.append((bull_pts - bear_pts, f"**{sym}** (PKR {px:.2f}) — " + " | ".join(u_reasons)))
                elif bear_pts - bull_pts >= 8.0 and d_reasons:
                    down_candidates.append((bear_pts - bull_pts, f"**{sym}** (PKR {px:.2f}) — " + " | ".join(d_reasons)))'''

patched = False
if old_exist in txt:
    txt = txt.replace(old_exist, new_exist, 1)
    patched = True
if old_tab2_loop in txt:
    txt = txt.replace(old_tab2_loop, new_tab2_loop, 1)
    patched = True

p.write_bytes(txt.encode("utf-8"))

for fname in ("core/tip_tracker.py", "app.py"):
    fp = Path(fname)
    raw = fp.read_bytes()
    if raw.startswith(b"\xef\xbb\xbf"):
        fp.write_bytes(raw[3:])
    ast.parse(fp.read_text(encoding="utf-8", errors="ignore"), filename=fname)

from core.tip_tracker import evaluate_tips_against_market, _get_market_benchmark_pct
conn = sqlite3.connect("data/psx_market.db")
conflicts = conn.execute("""
    SELECT symbol, rec_date, GROUP_CONCAT(DISTINCT action)
    FROM ai_recommendations
    GROUP BY symbol, rec_date
    HAVING COUNT(DISTINCT action) > 1
""").fetchall()
conn.close()

print("Patched:", patched)
print("Syntax: OK")
print("Conflicts:", conflicts if conflicts else "NONE")
print("Market %:", _get_market_benchmark_pct(), "| Alerts:", len(evaluate_tips_against_market(threshold_pct=2.5)))
