from pathlib import Path

# 1. Clean BOM if any and ensure target-hit gives 100% accuracy in tip_tracker.py
tp = Path("core/tip_tracker.py")
if tp.exists():
    raw = tp.read_bytes()
    if raw.startswith(b"\xef\xbb\xbf"):
        raw = raw[3:]
    txt = raw.decode("utf-8", errors="ignore")
    # Replace any capped accuracy formula like min(100.0, ...) or clamp if needed
    old_block = """        if action == "BUY":
            move_pct = ((curr_px - entry_px) / entry_px) * 100.0
            tgt_pct = ((target_px - entry_px) / entry_px) * 100.0 if target_px > entry_px else 5.0
            hit_target = curr_px >= target_px if target_px > 0 else False
        else:
            move_pct = ((entry_px - curr_px) / entry_px) * 100.0
            tgt_pct = ((entry_px - target_px) / entry_px) * 100.0 if entry_px > target_px > 0 else 5.0
            hit_target = curr_px <= target_px if target_px > 0 else False"""
    if old_block in txt:
        add_acc = old_block + """
        if hit_target:
            acc_pct = 100.0
        elif tgt_pct > 0:
            acc_pct = round(max(0.0, min(100.0, (move_pct / tgt_pct) * 100.0)), 1)
        else:
            acc_pct = 0.0"""
        txt = txt.replace(old_block, add_acc, 1)
    tp.write_bytes(txt.encode("utf-8"))

# 2. Ensure app.py shows 100% when target is achieved for both BUY and SELL
ap = Path("app.py")
araw = ap.read_bytes()
if araw.startswith(b"\xef\xbb\xbf"):
    araw = araw[3:]
atxt = araw.decode("utf-8", errors="ignore")

old_acc = """                if target_px and target_px != entry_px:
                    if action == "BUY":
                        raw_acc = ((curr_px - entry_px) / (target_px - entry_px)) * 100.0
                    else:
                        raw_acc = ((entry_px - curr_px) / (entry_px - target_px)) * 100.0
                    acc_pct = round(max(0.0, min(100.0, raw_acc)), 1)"""

new_acc = """                if target_px and target_px != entry_px:
                    if action == "BUY":
                        if curr_px >= target_px:
                            acc_pct = 100.0
                        else:
                            raw_acc = ((curr_px - entry_px) / (target_px - entry_px)) * 100.0
                            acc_pct = round(max(0.0, min(100.0, raw_acc)), 1)
                    else:
                        if curr_px <= target_px:
                            acc_pct = 100.0
                        else:
                            raw_acc = ((entry_px - curr_px) / (entry_px - target_px)) * 100.0
                            acc_pct = round(max(0.0, min(100.0, raw_acc)), 1)"""

if old_acc in atxt:
    atxt = atxt.replace(old_acc, new_acc, 1)
    print("Updated Accuracy % formula in app.py")
else:
    print("Checked app.py accuracy block")

ap.write_bytes(atxt.encode("utf-8"))
