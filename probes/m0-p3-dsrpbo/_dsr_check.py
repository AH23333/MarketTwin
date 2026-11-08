# B006/M0-P3 参考实现校核（G003）——DSR 全例直算 + PBO CSCV 计数
# 转录来源（一手）：
#   dsr.pdf p.9 底（页图复核，fitz 渲染，文本层不可提取处经图像逐字读回）：
#     例参数 N=100, V[{SR_n}]=1/2, T=1250, γ̂₃=−3, γ̂₄=10；SR̂=2.5 年化（特例），250 obs/yr
#   dsr.pdf p.10（页图）：SR̂₀=√(1/(2·250))·((1−γ)Z⁻¹[1−1/100]+γZ⁻¹[1−(100·e)⁻¹]) ≈ 0.1132
#     DSR≈Z[((2.5/√250−0.1132)·√1249)/√(1−(−3)(2.5/√250)+((10−1)/4)(2.5/√250)²)]=0.9004<0.95
#     散文锚：N=46 ⇒ DSR=0.9505；Normal(γ̂₃=0,γ̂₄=3) ⇒ N=88 时 DSR=0.9505
#   Eq.(5)(6)/Snippet1：γ=emc=0.5772156649（文本层逐字）
#   PBO CSCV Alg 2.3（pbo-text.txt 逐字）：#(C_S)=C(S,S/2)；S=4 ⇒ "six combinations"；S=16 ⇒ 文本层 "12, 780"
import json
import numpy as np
import scipy.stats as ss
from scipy.special import comb

EMC = 0.5772156649  # Snippet 1 逐字

def max_z(N):
    return (1 - EMC) * ss.norm.ppf(1 - 1.0 / N) + EMC * ss.norm.ppf(1 - 1.0 / (N * np.e))

def sr_star(V, N, obs_per_year=250.0):
    # p.10 逐字形：SR̂₀ = sqrt(V / (2·250))... 通用：sqrt(V/obs)·maxZ(N)
    return np.sqrt(V / obs_per_year) * max_z(N)

def dsr(sr_ann, V, N, T, g3, g4, obs=250.0):
    sr = sr_ann / np.sqrt(obs)
    s0 = sr_star(V, N, obs)
    denom = np.sqrt(1.0 - g3 * sr + ((g4 - 1.0) / 4.0) * sr ** 2)
    return float(ss.norm.cdf((sr - s0) * np.sqrt(T - 1) / denom)), float(s0), float(sr)

res = {}
# --- DSR 全例三点 ---
d_main, s0_100, sr = dsr(2.5, 0.5, 100, 1250, -3.0, 10.0)
d_46, s0_46, _ = dsr(2.5, 0.5, 46, 1250, -3.0, 10.0)
d_88, s0_88, _ = dsr(2.5, 0.5, 88, 1250, 0.0, 3.0)
res["dsr_example"] = {
    "SR0_N100_computed": round(s0_100, 4), "SR0_N100_paper_print": 0.1132,
    "DSR_N100_computed": round(d_main, 4), "DSR_N100_paper_print": 0.9004,
    "DSR_N46_computed": round(d_46, 4), "DSR_N46_paper_print": 0.9505,
    "DSR_N88_normal_computed": round(d_88, 4), "DSR_N88_normal_paper_print": 0.9505,
    "sr_daily": round(sr, 6),
}
# --- 附录 A.2 断言复现（固定种子）---
rng = np.random.default_rng(20261108)
rows = []
for mu, sigma, N in [(0, 1, 10), (0, 1, 46), (0, 1, 1000), (50, 1, 1000), (95, 1, 1000),
                     (100, 1, 1000), (0, 2, 10), (0, 2, 1000)]:
    a = mu + sigma * max_z(N)
    m = rng.normal(mu, sigma, size=(10000, N)).max(axis=1).mean()
    rows.append({"mu": mu, "sigma": sigma, "N": N, "err": round(float(a - m), 5)})
res["A2_rows"] = rows
res["A2_assert"] = {
    "smallN_var1_lt_0.05": all(abs(r["err"]) < 0.05 for r in rows if r["sigma"] == 1 and r["N"] < 50),
    "N1000_var1_min_over_mu_grid": min(abs(r["err"]) for r in rows if r["N"] == 1000 and r["sigma"] == 1),
    "paper_claim_as_small_as": 0.006,
    "var4_scale_direction": [r["err"] for r in rows if r["sigma"] == 2 and r["N"] == 10],
}
# --- PBO CSCV 计数 ---
res["pbo_counts"] = {
    "S4_C": int(comb(4, 2)), "S4_paper": 6,
    "S16_C": int(comb(16, 8)), "S16_text_layer": 12780,
    "note": "S=4 逐位一致；S=16 文本层读数 12,780 vs 组合数 12,870 ⇒ 页图终审（见 render 结果）",
}
print(json.dumps(res, indent=2, ensure_ascii=False))
