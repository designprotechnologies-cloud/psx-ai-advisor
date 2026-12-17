import urllib.request, re

hdrs = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
js = urllib.request.urlopen(urllib.request.Request("https://dps.psx.com.pk/static/script.js?v=1.83", headers=hdrs), timeout=10).read().decode("utf-8", errors="ignore")
routes = sorted(set(re.findall(r'["\x27](/[a-zA-Z0-9_\-./?=&]+)["\x27]', js)))
interesting = [r for r in routes if any(k in r.lower() for k in ("sym", "list", "company", "market", "screener", "scrip", "summary", "quote", "ajax", "api"))]
print("JS interesting routes:", interesting[:40])

html = urllib.request.urlopen(urllib.request.Request("https://dps.psx.com.pk/listings", headers=hdrs), timeout=10).read().decode("utf-8", errors="ignore")
print("Tables in /listings:", len(re.findall(r"<table", html, re.I)), "TRs:", len(re.findall(r"<tr", html, re.I)))