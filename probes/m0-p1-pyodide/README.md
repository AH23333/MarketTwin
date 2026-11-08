# probes/m0-p1-pyodide · M0-P1 Pyodide 包可用性探针（G001 / E014）

**目的（规范）：** 目标浏览器实测 Pyodide 加载 numpy / pandas / scipy / scikit-learn / statsmodels / arch，
记每包「可用/不可用 + 内存 + 训练耗时」→ 回填 [work/07 E014](../../work/07-数据源证据册.md)
+ [work/01 §11 实测读数区](../../work/01-产品技术文档.md)。变异臂 = 加载 ⛔ 已知不支持的包（torch）⇒ 必须报不可用，⛔ 假装支持。
判据见 [work/05 G001](../../work/05-验收名册.md)；纪律见 [work/08 §3](../../work/08-测试策略.md)。

---

## 一、当前状态（2026-11-08 实测收口）

| 项 | 状态 |
|---|---|
| 探针仪表 `probe.html` | ✅ 已建（自包含，无本地依赖；载入即跑） |
| Pyodide 版本 | 钉 **v0.27.7**（CDN 200 已核：jsdelivr `/pyodide/v0.27.7/full/pyodide.js`） |
| 锁清单 `pyodide-lock.json` | ✅ 已下（v0.27.7，112 KB，**现读**内置包表的证据） |
| **目标浏览器实跑（内存/耗时读数）** | ✅ **已跑**（2026-11-08，Playwright Chromium/Edg 154，20.1s）⇒ 读数 [`result.json`](result.json)；E014 实测、G001 绿、T2 边界 D18 |

> ⚠ **锁清单 ≠ G001 读数。** 锁清单只证明「哪些包 Pyodide 官方内置」；
> G001 要的是**真机浏览器 loadPackage/import 成功 + wasm 堆内存 + 训练耗时**。⛔ 拿锁清单当绿。

---

## 二、锁清单现读（v0.27.7，351 内置包，`pyodide-lock.json`）

| 包 | 内置？ | 版本 | micropip 兜底预期 |
|---|---|---|---|
| numpy | 内置 | 2.0.2 | — |
| pandas | 内置 | 2.2.3 | — |
| scipy | 内置 | 1.14.1 | — |
| scikit-learn | 内置 | 1.6.1 | — |
| statsmodels | 内置 | 0.14.4 | — |
| micropip | 内置 | 0.9.0 | — |
| **arch** | **非内置** | — | ⚠ 需 wasm32 轮子；arch 含 Cython 扩展 ⇒ 预期 **不可用**（待浏览器实证） |
| torch（变异臂） | 非内置 | — | ⚠ CUDA/多扩展 ⇒ 预期 **不可用**（这是「报不可用」正例） |

**预期（待实测确认）：** T2 浏览器档支持到 sklearn/statsmodels；**MS-GARCH（arch）在 T2 不可用**
⇒ 合成盘 MS-GARCH 走**服务端**（T2 ⛔ 跑 arch 预览）；这条边界由下面的浏览器实跑坐实。

> **实测确认（2026-11-08）：** 上述预期全部兑现——sklearn 1.6.1 / statsmodels 0.14.4 可用；arch 经 micropip **不可用**（变异臂 torch 亦报不可用）。T2 边界以 [D18](../../work/06-决策日志.md) 定死；读数全量在 `result.json`。

---

## 三、怎么跑（交给下一个代理）

1. 本地起静态服务（仓根目录）：
   ```bash
   cd "D:/Visual Studio Code/Something/MarketTwin"
   python -m http.server 8765
   ```
2. 用**目标浏览器**（Qoder in-app browser / Chrome）打开
   `http://localhost:8765/probes/m0-p1-pyodide/probe.html`。
3. 页面自上而下打印进度；**等待 `DONE — status=done`**（Pyodide 首载 + 约 80 MB 轮子，可能 1–4 分钟，⛔ 提前判失败）。
4. 取结果：页面底部 `<pre id="json">` 即完整 JSON；或控制台 `JSON.stringify(window.__PYODIDE_PROBE__, null, 2)`。
   - 也可用 MCP browser 工具：`navigate_page` 到该 URL → `wait_for` 文本 `status=done` 或 `evaluate_script` 读 `window.__PYODIDE_PROBE__`。
5. **落盘读数**：把 JSON 存为同目录 `result.json`（`git add` 它）。

### 读数要覆盖（E014 / G001）
- 每包：`available` / `version` / `load_ms` / `import_ms` / `memory_after.wasm_heap_bytes`。
- `benchmark`：`lr_fit_ms` / `rf50_fit_ms` / `np_matmul_1000_ms` / `pandas_rolling_ms`（训练耗时）。
- `memory_initial` vs `memory_final`（wasm 堆增长 ⇒ 内存上限证据）。
- **变异臂核验：** `packages.torch.available` 必为 `false` 且带 `error`；若报 `true` ⇒ 探针说谎，进 [work/03 坑表](../../work/03-踩坑记录.md)。

---

## 四、跑完后（收口动作）

- 现读 JSON ⇒ 回填 [E014 实测读数](../../work/07-数据源证据册.md)（三态 `待实测`→`实测`）+ [work/01 §11](../../work/01-产品技术文档.md)。
- [G001 状态](../../work/05-验收名册.md) 由**那一跑现读输出**改（未跑→绿/红）；⛔「我觉得过了」。
- 据「arch 是否可用」钉 **T2 边界**：若 arch 不可用 ⇒ 在 [docs/07 §1](../../docs/07-建模工作台与防过拟合.md) 写明 MS-GARCH 仅服务端；Pyodide 预览只用积木 + sklearn/statsmodels。
- 与 [D05/D15](../../work/06-决策日志.md) 一致：⛔ 服务端裸跑用户代码；T2 = 浏览器 Pyodide，本批实测其包射程。
