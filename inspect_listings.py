import urllib.request, re

req = urllib.request.Request(
    "https://dps.psx.com.pk/listings",
    headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
)
html = urllib.request.urlopen(req, timeout=10).read().decode("utf-8", errors="ignore")

scripts = re.findall(r'<script[^>]*src=["\x27]([^"\x27]+)["\x27]', html, re.I)
urls = re.findall(r'https?://[^\s"\x27<>]+|/[a-zA-Z0-9_\-./]{3,}', html)
clean_txt = re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', html)).strip()

print("Scripts:", scripts)
print("Sample URLs:", urls[:25])
print("Text preview:", clean_txt[:500])