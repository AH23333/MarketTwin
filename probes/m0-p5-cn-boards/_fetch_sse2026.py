# B007-P5 取证：下载上交所 2026 修订交易规则 docx 附件并抽取关键条文
# 一手来源页：https://www.sse.com.cn/lawandrules/sselawsrules2025/fund/trading/c/c_20260424_10817739.shtml
# （上证发〔2026〕41号，2026-07-06 施行，现行有效；2023 版同时废止）
import io, json, re, zipfile
import requests

BASE = "https://www.sse.com.cn/lawandrules/sselawsrules2025/fund/trading/c/10817739/files/"
FILES = {
    "rules.docx": "7ffa42ba08bf4605a9e680bd38d452b4.docx",   # 交易规则(2026修订)正文
    "draft-note.docx": "a49178e03dbd4609a0c93b2563f906a1.docx",  # 起草说明
    "deferred.docx": "6b7d569ee87145298a6b135146bcf793.docx",    # 暂缓实施条文
}
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}

def docx_text(path_or_bytes):
    z = zipfile.ZipFile(io.BytesIO(path_or_bytes) if isinstance(path_or_bytes, bytes) else path_or_bytes)
    xml = z.read("word/document.xml").decode("utf-8", "ignore")
    xml = re.sub(r"</w:p>", "\n", xml)
    xml = re.sub(r"<[^>]+>", "", xml)
    return xml

out = {}
for name, fn in FILES.items():
    r = requests.get(BASE + fn, headers=UA, timeout=60)
    print(name, r.status_code, len(r.content))
    if r.status_code != 200:
        continue
    txt = docx_text(r.content)
    with open("sse2026_" + name.replace(".docx", ".txt"), "w", encoding="utf-8") as f:
        f.write(txt)
    out[name] = len(txt)

# 关键条文检索（正文）
full = open("sse2026_rules.txt", encoding="utf-8").read() if "rules.docx" in out else ""
pats = ["涨跌幅", "风险警示", "10%", "20%", "5%", "100股", "200股", "科创板", "前5个交易日", "不设", "一次性申报卖出", "盘后固定价格"]
lines = full.split("\n")
hits = {}
for p in pats:
    idxs = [i for i, l in enumerate(lines) if p in l]
    hits[p] = idxs[:6]
print(json.dumps(hits, ensure_ascii=False))

# 打印涨跌幅核心条文上下文
def show(needle, before=1, after=3):
    for i, l in enumerate(lines):
        if needle in l:
            print("----", needle, "@", i)
            print("\n".join(lines[max(0, i - before):i + after]))
            break

for n in ["3.3.13", "价格涨跌幅限制", "风险警示股票", "200股"]:
    show(n)
