# B007-P5 深交所 2026 交易规则取证：下载官方 PDF + 抽取关键条文
# 一手：https://docs.static.szse.cn/www/lawrules/rule/trade/current/W020260424690713155663.pdf
import re
import requests
import pymupdf

UA = {"User-Agent": "Mozilla/5.0"}
URL = "https://docs.static.szse.cn/www/lawrules/rule/trade/current/W020260424690713155663.pdf"
r = requests.get(URL, headers=UA, timeout=90)
print("HTTP", r.status_code, "bytes", len(r.content), "magic", r.content[:5])
assert r.status_code == 200 and r.content[:5] == b"%PDF-"
open("szse2026.pdf", "wb").write(r.content)

doc = pymupdf.open("szse2026.pdf")
full = "\n".join((p.get_text() or "") for p in doc)
open("szse2026_text.txt", "w", encoding="utf-8").write(full)
print("pages", len(doc), "chars", len(full))

lines = full.split("\n")
def show(needle, n=1, span=8):
    c = 0
    for i, l in enumerate(lines):
        if needle in l:
            print("==== %s @%d ====" % (needle, i))
            print("\n".join(lines[i:i+span]))
            c += 1
            if c >= n:
                break
    if c == 0:
        print("NOT FOUND:", needle)

show("3.3.13", 1, 12)          # 涨跌幅
show("申报数量应当为100股", 1, 4)
show("风险警示", 3, 5)
show("创业板交易特别规定", 1, 6)
show("200股", 2, 4)
