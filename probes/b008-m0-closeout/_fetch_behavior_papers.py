# B008 取证：行为基准学术原文下载抽读（Barber & Odean 2000 换手率；Odean 1998 处置效应）
# 一手 URL：faculty.haas.berkeley.edu（作者所在 Berkeley Haas 官方站）
import io, re, traceback
import requests
import pymupdf

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
CANDS = {
    "bo2000": [
        "https://faculty.haas.berkeley.edu/odean/papers/returns/individual_investor_performance_final.pdf",
    ],
    "odean1998": [
        "https://faculty.haas.berkeley.edu/odean/papers%20current%20versions/areinvestorsreluctant.pdf",
    ],
}
for tag, urls in CANDS.items():
    got = False
    for u in urls:
        try:
            r = requests.get(u, headers=UA, timeout=45)
            ok = r.status_code == 200 and r.content[:5] == b"%PDF-"
            print(f"[{tag}] {u} -> {r.status_code} magic={r.content[:5]!r} bytes={len(r.content)}")
            if ok:
                fn = f"b008_{tag}.pdf"
                open(fn, "wb").write(r.content)
                doc = pymupdf.open(fn)
                txt = "\n".join((pg.get_text() or "") for pg in doc)
                open(f"b008_{tag}_text.txt", "w", encoding="utf-8").write(txt)
                print(f"  saved {fn}, pages={len(doc)}, chars={len(txt)}")
                # 抽关键句：turnover / PGR / PLR / disposition
                flat = re.sub(r"\s+", " ", txt)
                for kw in ["turnover", "PGR", "PLR", "disposition effect", "75%", "2.5%", "winners", "losers"]:
                    m = re.search(r"[^.]{0,160}" + re.escape(kw) + r"[^.]{0,200}\.", flat, re.I)
                    if m:
                        print("  KW[" + kw + "]: " + m.group(0)[:330])
                got = True
                break
        except Exception as e:
            print(f"[{tag}] {u} -> ERR {e}")
            traceback.print_exc()
    if not got:
        print(f"  !! {tag} 全候选不可得（记录 ⛔ 未测，行为阈值维持产品假设口径）")
