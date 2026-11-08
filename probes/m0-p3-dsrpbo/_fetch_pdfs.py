# B006/M0-P3 取证第一步：下载 DSR/PBO 一手 PDF 并抽取文本（⛔ 二手转述）
# 用法：python _fetch_pdfs.py   （工作目录无要求，输出到脚本所在目录）
import io, os, sys, json

HERE = os.path.dirname(os.path.abspath(__file__))
CANDIDATES = {
    "dsr": ["https://www.davidhbailey.com/dhbpapers/deflated-sharpe.pdf"],
    "pbo": [
        "https://www.davidhbailey.com/dhbpapers/backtest-prob.pdf",
        "https://www.davidhbailey.com/dhbpapers/pbo.pdf",
        "https://papers.ssrn.com/sol3/Delivery.cfm?abstractid=2326253",
    ],
}
import requests
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}

for tag, urls in CANDIDATES.items():
    got = False
    for u in urls:
        try:
            r = requests.get(u, headers=UA, timeout=45)
            magic = r.content[:5]
            print(f"[{tag}] {u} -> HTTP {r.status_code}, bytes={len(r.content)}, magic={magic!r}")
            if r.status_code == 200 and magic == b"%PDF-":
                p = os.path.join(HERE, f"{tag}.pdf")
                with open(p, "wb") as f:
                    f.write(r.content)
                print(f"  saved: {p}")
                got = True
                break
        except Exception as e:
            print(f"[{tag}] {u} -> ERROR {e}")
    if not got:
        print(f"  !! {tag} 全候选失败")

# 抽取文本
try:
    from pypdf import PdfReader
except ImportError:
    print("pypdf missing"); sys.exit(1)
for tag in ("dsr", "pbo"):
    p = os.path.join(HERE, f"{tag}.pdf")
    if not os.path.exists(p):
        continue
    try:
        rd = PdfReader(p)
        texts = []
        for i, pg in enumerate(rd.pages):
            try:
                t = pg.extract_text() or ""
            except Exception as ex:
                t = f"[extract error p{i}: {ex}]"
            texts.append(f"===== PAGE {i + 1} =====\n{t}")
        out = os.path.join(HERE, f"{tag}-text.txt")
        with open(out, "w", encoding="utf-8") as f:
            f.write("\n".join(texts))
        print(f"[{tag}] pages={len(rd.pages)} -> {out} bytes={os.path.getsize(out)}")
    except Exception as e:
        print(f"[{tag}] read fail: {e}")
