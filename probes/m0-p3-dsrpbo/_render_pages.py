# B006 页级复核：pymupdf 渲染公式页为 PNG + fitz 文本层提取（对照 pypdf 缺失）
import os
import pymupdf

HERE = os.path.dirname(os.path.abspath(__file__))
IMGS = os.path.join(HERE, "pageimgs")
os.makedirs(IMGS, exist_ok=True)

jobs = [
    ("dsr.pdf", [7, 8, 9], "dsr"),      # 0-based：p.8 定义 Eq(1) 区 / p.9 例参数 / p.10 计算与锚
    ("pbo.pdf", [10, 11, 12], "pbo"),   # p.11-13：Algorithm 2.3（含 S=16 计数句）
    ("dsr.pdf", [11, 12], "dsr"),       # 附录 A.1/A.2（Eq5-6 Snippet1 常数区）
]
done = set()
for pdf, pages, tag in jobs:
    doc = pymupdf.open(os.path.join(HERE, pdf))
    for p in pages:
        key = (tag, p)
        if key in done:
            continue
        done.add(key)
        page = doc[p]
        zoom = 3.0
        pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom))
        out_png = os.path.join(IMGS, f"{tag}_p{p+1}.png")
        pix.save(out_png)
        txt = page.get_text("text")
        out_t = os.path.join(IMGS, f"{tag}_p{p+1}_fitz.txt")
        with open(out_t, "w", encoding="utf-8") as f:
            f.write(txt)
        print(f"{tag} p{p+1}: png={os.path.getsize(out_png)}B fitz_txt={len(txt)}ch")

# fitz 层直接搜数值锚
for tag in ("dsr", "pbo"):
    for fn in os.listdir(IMGS):
        if fn.startswith(tag) and fn.endswith("_fitz.txt"):
            s = open(os.path.join(IMGS, fn), encoding="utf-8").read()
            for pat in ("12,780", "12, 780", "12870", "=1000", "=1,000", "0.15", "=46", "=88",
                        "1250", "1,250", "N =", "N=", "skew", "kurt", "2.5", "−0", "-0"):
                if pat in s:
                    print(f"{fn}: FOUND {pat!r}")
