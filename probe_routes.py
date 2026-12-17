import urllib.request, re

hdrs = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
routes = [
    "https://dps.psx.com.pk/listings-table/",
    "https://dps.psx.com.pk/listings-table/main",
    "https://dps.psx.com.pk/eligible-scrips",
    "https://dps.psx.com.pk/sector-summary/sectorwise",
    "https://dps.psx.com.pk/daily-market-analysis",
    "https://dps.psx.com.pk/symbols",
]

for u in routes:
    try:
        r = urllib.request.urlopen(urllib.request.Request(u, headers=hdrs), timeout=10)
        body = r.read().decode("utf-8", errors="ignore")
        syms = sorted(set(re.findall(r"\b[A-Z]{2,8}\b", body)))
        print(f"OK {r.status} | {u} | len={len(body)} | caps={len(syms)} | sample={syms[:12]}")
    except Exception as e:
        print(f"ERR | {u} -> {e}")