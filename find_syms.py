import urllib.request, re
req = urllib.request.Request("https://dps.psx.com.pk/company/OGDC", headers={"User-Agent": "Mozilla/5.0"})
html = urllib.request.urlopen(req, timeout=10).read().decode("utf-8", errors="ignore")
print("HTML len:", len(html))
print("Options:", len(re.findall(r"<option[^>]*>", html, re.I)))
print("Sample opts:", re.findall(r"<option[^>]*value=[\"']?([A-Z0-9\-]{2,10})", html, re.I)[:15])
print("Refs:", re.findall(r"[\"'](/[^\"']*(?:symbol|company|market|quote|sector)[^\"']*)[\"']", html)[:15])