# vrp 项目分析报告：MarketTwin（2026-11-10）

> 分析工具：[vibe-restruct-pipe](../vibe-restruct-pipe/README.md)（vrp）全链管道。
> 分析工件（.vrp/、.code-atlas/）已在提取结论后清理，本文为留存产物。

## 一、数据概览

| 指标 | 值 | 说明 |
|---|---|---|
| 符号 / 边 | 2737 / 6841 | 磁盘 9595 文件中仅 190 被索引（其余为数据/产物文件） |
| CA↔CBM 一致性 | agreement 76.3% | ca_calls 717 vs cbm_calls 1080 |
| similar_to / 死代码 | **0 / 0** | 生产代码零重复、零孤立——全系列分析项目中最干净 |
| 模块分布 | probes 1378（占 50%）/ tests 407 / packages 398 / work 259 / docs 172 | packages/ 为生产核心 |

**总体评价：生产代码（packages/）质量极高**——data/synth/store/levels/profiles/kernel 六个模块职责分明、零重复、零死代码、热点全部是正当核心（`QuotaLedger`、`IngestPipeline`、`Store`、`facts_report`）。唯一的问题是 **`probes/` 实验产物目录占据了仓库与索引的一半**。

## 二、核心发现与建议（按优先级）

### A. `probes/` 实验产物入库并主导索引（最高优先级）

- 81 个文件被 git 跟踪（占全仓 204 个跟踪文件的 **40%**），磁盘上更多（pyodide-lock.json、report_full_*.json 系列分片、b008_bo2000.pdf、szse2026.pdf 等）；
- 索引侧 probes/ 贡献 **1378 个符号（全库 50%）**——单个 `pyodide-lock.json` 就 368 符号；b011 的五个 report_full_* 分片 JSON 每份 34 符号，是同一实验的切片产物；
- 这些是编号式探针实验（b008/b011/b015/m0-p1…）的原始输出，属于**研究过程记录**而非代码资产。

**建议**（按保留意愿三选一）：
1. **只要结论**：probes/ 产物移出 git（结论摘进 work/ 或 docs/ 的实验记录 markdown），`.gitignore` 加 `probes/`；
2. **要原始数据**：probes/ 移到 git 外的独立数据目录或对象存储，仓库只留索引清单；
3. **必须留仓**：至少把 `.json`/`.pdf` 大产物列入常驻代码智能工具的排除配置——当前任何工具都会把一半预算花在实验 JSON 上。

### B. `work/` 与 `docs/` 的中文工作文档（低优先级）

`work/02-交接文档.md`（119 符号）、`04-进度账本.md` 等工作文档与 docs/ 共约 430 符号被索引。文档纪律好是优点（编号交接文档+进度账本是可持续的 AI 协作模式），无需改动；工具侧排除 `work/**`、`docs/**` 即可。

### C. 分片式实验报告的命名（提醒）

`report_full_0_300.json`、`report_full_30_100.json`、`report_full_100_160.json`…按区间切片的同类产物容易无限增殖。若后续实验仍产此类报告，建议在实验脚本里加自动汇总（单一 summary 文件+分片放临时目录），而不是每片落一个命名文件。

## 三、值得肯定的结构

- **零 findings、零死代码、零相似对**——vrp 分析过的项目中唯一一个全零生产代码仓库；
- **模块边界清晰**：`packages/data`（摄取/配额/宇宙分层）、`packages/synth`（合成/校验）、`packages/store`（存储）、`packages/levels`、`packages/kernel`、`packages/profiles`，配合 `tests/` 按域分目录（tests/synth 等）；
- **测试基建认真**：`tests/synth/conftest.py` 的 `_garch_anchor`(fan-in 10) 显示有共享的统计锚点测试设施。

## 四、方法说明

- 数据来自 vrp facts.db；probes/ 占比经 `git ls-files` 与符号分布双向核实；
- 分析工件已清理（.vrp/、.code-atlas/）；复现：`python -m vrp run <repo>`。
