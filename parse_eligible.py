import urllib.request, re

req = urllib.request.Request(
    "https://dps.psx.com.pk/eligible-scrips",
    headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
)
html = urllib.request.urlopen(req, timeout=15).read().decode("utf-8", errors="ignore")

# Extract text inside table cells or links if present
td_syms = sorted(set(re.findall(r"<td[^>]*>\s*([A-Z0-9\-]{2,12})\s*</td>", html)))
link_syms = sorted(set(re.findall(r"/company/([A-Z0-9\-]{2,12})", html)))
all_upper = sorted(set(re.findall(r"\b[A-Z0-9\-]{2,10}\b", re.sub(r"<[^>]+>", " ", html))))

print("TD syms:", len(td_syms), td_syms[:20])
print("Link syms:", len(link_syms), link_syms[:20])
print("All upper sample:", all_upper[:30])