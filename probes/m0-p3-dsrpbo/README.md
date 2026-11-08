# probes/m0-p3-dsrpbo · M0-P3 DSR/PBO 逐字转录 + 参考实现校核（G003 / E015）

**目的（规范）：** 从一手 PDF 逐字转录 Deflated Sharpe Ratio 与 PBO/CSCV 公式与系数，
参考实现与论文算例对拍（[work/05 G003](../../work/05-验收名册.md)，判据=逐位一致 + 变异臂）。
用户 2026-11-08 令「完成 M0 全部剩余批次」⇒ 本批无 key 依赖，直接开跑。

## 文件清单（皆留档资产）

| 文件 | 角色 |
|---|---|
| `dsr.pdf` / `pbo.pdf` | 一手下载（davidhbailey.com 作者官网；`_fetch_pdfs.py` 记录 URL+HTTP+magic） |
| `dsr-text.txt` / `pbo-text.txt` | pypdf 全文抽取（公式 MathType 对象在文本层缺失，见 [K007](../../work/03-踩坑记录.md)） |
| `pageimgs/*.png` + `*_fitz.txt` | pymupdf 3× 页级渲染 + fitz 文本层（**算例数字/typo 定罪靠图像终审**） |
| `_dsr_check.py` | 参考实现：DSR 全例 4 点 + A.2 断言复现（固定种子 20261108）+ CSCV 计数 |
| `results.json` | 本批读数（⛔ 凭记忆进文档） |
| `_fetch_pdfs.py` / `_render_pages.py` | 取证脚本（重跑可复现证据链） |

## 读数结论（2026-11-08 实跑）

- **DSR 全例逐位一致 4/4**：SR̂₀=0.1132、DSR(N=100)=0.9004、DSR(N=46)=0.9505、Normal(N=88)=0.9505
  （例参数 N=100, V=1/2, T=1250, γ̂₃=−3, γ̂₄=10, ŝR=2.5 年化, 250obs/yr——文本层丢失，页图读回）
- **公式定形**：γ=0.5772156649（Snippet 1 逐字）；分母 √(1−γ̂₃ŝ+((γ̂₄−1)/4)ŝ²)，**γ̂₄=总峰度**（Normal=(0,3) 正文明写）
- **PBO CSCV**：C(S,S/2) 计数式逐字；S=4⇒6 ✓；**论文 p.11 印刷 12,780 = 自身 typo**（C(16,8)=12,870；页图坐实"12, 780"印字）⇒ 实现按公式
- **A.2 断言**：small-N err<0.05 ✅；N=1000 本探针 4 点网格 0.0097–0.016（论文"as small as 0.006"为 201×100 全域网格最小值，方向一致，⛔ 宣称复现精确值）
- **变异臂**：γ→0.50 ⇒ DSR 0.9064≠0.9004 ✅；V→0.4 ⇒ 0.9479≠0.9004 ✅（闸门咬住系数扰动）

## 跑法

```
D:\Python\python.exe _fetch_pdfs.py      # 重下载+抽文本（需联网）
D:\Python\python.exe _render_pages.py    # 页级渲染+fitz 层（需 pymupdf）
D:\Python\python.exe _dsr_check.py       # 参考实现校核（需 scipy/numpy）
```
（⚠ 本机 pip 与 Loomy python-runtime 是两个运行时：装库用 `pip`，跑脚本用 `D:\Python\python.exe` 才含 pymupdf/scipy 全家——见账本 B006 现读发现。）

## 未竟（诚实记录，进 B008 开放项）

- PBO 论文 Figure 2/3 为真实策略图形例，无可提取数值参数 ⇒ PBO 数值级对拍 ⛔ 做（计数式已对拍）；M1 落 `packages/experiment` 时以 CSCV 自实现 + property-based 测试补强（G037）。
- 论文 0.006 精确最小值未复现（网格密度差），不影响公式定形结论。
