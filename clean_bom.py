from pathlib import Path

for fname in ("core/tip_tracker.py", "app.py"):
    p = Path(fname)
    raw = p.read_bytes()
    if raw.startswith(b"\xef\xbb\xbf"):
        p.write_bytes(raw[3:])
        print("Removed BOM from:", fname)
    else:
        print("Clean UTF-8 (no BOM):", fname)
