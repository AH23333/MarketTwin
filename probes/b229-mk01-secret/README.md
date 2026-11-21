# probes/b229-mk01-secret —— B229 MK-01 收口证据（zcode 卷 03 S1：BLIND secret 硬编码进 git）

## 缺陷（MK-01 · S1 · I6 防线失效）

`pipelines/blind_snapshot.py:30` `SECRET = "demo-server-secret-B028"` 硬编码进 git——任一持有 repo
者对 CN 代码空间做 HMAC 暴举即可全量复原盲盘快照 rand_id → 真实 symbol（「盲」属性整体失效）。

## 修法（三件 + 棘轮）

1. **secret 协议换源** `packages/blind/obfuscate.py`：`load_or_make_blind_secret()`——
   env `MARKETTWIN_BLIND_SECRET` 优先 → `secrets/local_blind_secret.txt`（gitignore ⛔ 入库）→
   均缺则生成 `"mt-blind-" + token_hex(16)` 落盘（D55 `scripts/serve.py` load_or_make_secret 同源协议）。
   盲盘钥与服务端鉴权钥（`MARKETTWIN_SERVER_SECRET`）分轴——轮换互不牵连。
2. **暴举检测闸** `packages/blind/obfuscate.py` `brute_force_guard(blind_bars, original_symbols,
   season_id, compromised_secrets)` → `{secret: hits}`；`pipelines/blind_snapshot.py` leak_scan 后
   接 guard 闸步（命中 raise ⛔ 落盘）+ 模块级 `COMPROMISED = ("demo-server-secret-B028",)`
   已泄露名册（git 史公共知识——作检测向量）+ audit 加 `brute_force_guard_clean`。
3. **旋转工具** `scripts/rekey_blind_snapshots.py`：已发布快照**原窗重钥**（仅 rand_id 重派生 +
   sentiment_signals 连坐重映射；bars/rel_idx/reveal_schedule/审计计数原样——content 零漂移。
   ⛔ 全管道重产：那会引入数据漂移 + 当前季 S2026Q4 mid-flight 变更）。口径：旧 secret 暴举
   100% 复原才继续（碰撞/半钥 abort）→ 重派生 → 自检正反双证（旧 = 0 复原 + 新 = 100% 复原）→
   audit `mk01_rekey` 连坐（season_id 同源闸）。
4. **G131 五臂棘轮** `tests/blind/test_g131_mk01_blind_secret.py`：env 优先 / 文件复用+生成 /
   空文件重生成 / guard 三面（正用检出/错钥 0/空名册）/ 管道源码棘轮（⛔ `^SECRET = "` 赋值
   回潮 + loader/guard 接线 + demo 字面量恰存 COMPROMISED 行）。

## 证据清单

| 文件 | 内容 |
|---|---|
| `pre_audit.txt` | **修复前**暴举审计（demo secret × 候选空间 12357 HMAC）：六在库快照全量 demo 可复原——b028 517/517、b036 517、b061 517、b085-eval 571、b085-with-signal 571、b224 901（100%——MK-01 确证实证） |
| `post_audit.txt` | **重钥后**同款审计：六快照 DEMO hits 全 **0** |
| `rekey_run.txt` | **终验复跑**（七目标：六在库快照 + `apps/web/snapshot.json` gitignore 本地副本）：全部幂等跳过 + 密码学复验——旧钥 0 复原 + 新钥 100% 复原（517/571/901 各满格）。注：本档为复验跑输出，非首次旋转输出（首次旋转当场完成自检闸） |
| `rekey_report.json` | 机读报告（7 records——path/season/rids/old_after/new_after/status） |

## 候选空间（暴举口径）

12357 = 911 库内 LIVE CN（`data/market.duckdb`）∪ 12 前缀 × 1000 枚举
（600/601/603/605/000/001/002/003/300/301/688/689）——超集无害：多算候选只降假阴性 ⛔ 降检出。

## 重钥后每快照自检（正反双证）

- 旧 secret（demo）复原 = **0**（pre_audit 对照：原 100%）
- 新 secret 复原 = **100%**（517/571/901 各满格——rids 一枚不丢）
- content 零漂移：bars/rel_idx/reveal_schedule 原窗原样（仅 `symbol_id` rand_id 重派生）
- audit `mk01_rekey` 连坐记录（六在库快照全落；`apps/web/snapshot.json` 无同源审计——密码学判定覆盖）

## 审计坑留档（B229 调试实录）

`apps/web/audit.json` = B041 教学自评**本地残留**（untracked/ignored、无 season_id）——早期版本
旋转工具按「同名 audit.json 即连坐」误写入 `mk01_rekey`；修法三连：① season_id 同源闸（不符 ⛔ 写）
+ 污染剥离；② 幂等判定改**密码学**（旧钥 0 + 新钥 100%——强于审计启发，gitignore 副本无同源审计
也可判）；③ 主循环 skip 记录 ⛔ 再打 `[rekey]` 假标签（原化妆瑕疵随批修正）。

## 工具用法

```
python scripts/rekey_blind_snapshots.py [snapshot.json ...]
```

缺省 = `probes/*/snapshot.json` 全扫；显式路径可含 `apps/web/snapshot.json`。幂等可复跑——
已旋快照即跳过并密码学复验；未来 secret 轮换运维件（换 `OLD_SECRET`/`COMPROMISED` 名册即可复用）。
