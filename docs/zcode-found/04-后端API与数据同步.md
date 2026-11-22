# 04 · 后端 API 与数据同步审查（AP 面 · 第二波）

> **审查日期：** 2026-11-20 · 发现基线 HEAD `393e499`（B215）亲读；2026-11-21 现读复核关键条目（HEAD `909da40` + B226 在途）
> **编号：** AP-01~AP-20（原编号 A-01~A-20——避让 loomy 卷 12/13 既有 A/单字前缀）
> **范围：** packages/api/server.py（2908 行全文）+ events.py + bots.py + teaching.py + ml_lab.py + scripts/serve.py，交叉 store/db.py、kernel/loan.py、experiment/ledger.py
> **口径：** S1=劝退/资损/安全；S2=体验/可靠性；S3=打磨
> **现读复核注记：** AP-01 **已修**（2026-11-21 B232/D238——per-(season,player) RLock 写锁注册表五面接线 + G134 五臂棘轮，见 AP-01 条 ✅ 已修留档）；AP-02 **已修**（2026-11-21 B233/D239——三层防线：parse_constant 门卫 16 位点 + limit/stop_price is_finite 值闸 + kernel loan is_finite 内核闸，见 AP-02 条 ✅ 已修留档）。

---

## 发现清单（20 条）

### [AP-01] 账户状态读-改-写跨线程竞态：last-writer-wins 静默吞交易
- 严重度: S1
- 类别: 并发
- 证据: `packages/api/server.py:2875` `srv = ThreadingHTTPServer((host, 0), handler)`；trade 分支 `server.py:2313-2326`：
  ```python
  st = _load_account(con, sid, pid)          # T1 线程读 cash=100万
  res = kernel_step(st, bar, (intent,), prof, segment, ...)
  _save_account(con, sid, res.new_state, pid)  # INSERT OR REPLACE 整行覆写
  ```
  `grep Lock|Semaphore` 于 server.py 零命中——DuckDB Store 有 RLock（db.py:29），但可变游戏状态在 SQLite（api_models.db），每请求独立连接、全程无应用级锁。
- 影响: 同一玩家并发两笔 trade/borrow/advance（双击、双标签页）都基于同一快照各自计算，后提交者整行覆写前者的成交/扣款/挂单——交易或还款静默丢失、现金凭空恢复；`_bots_turn`（server.py:313-374）与 settle 竞态同理。
- 建议方向: 引入 per-player（或全局写）互斥锁包住 load→mutate→save 全程，或改单写线程队列；SQLite 开 WAL + busy_timeout 作第二道防线。
- 置信: 确证（代码层竞态窗口客观存在；SQLite 默认 deferred 事务不串行化读-改-写）。
- **现读复核 2026-11-21: 存活**（ThreadingHTTPServer 在位、全文件无锁原语）。
- **✅ 已修留档（B232/D238/G134，2026-11-21）：** per-(season,player) `threading.RLock` 写锁注册表（`_PLAYER_LOCKS` + `_PLAYER_LOCKS_GUARD` + `_player_lock()`——guard 锁内 get-or-create，同键恒同锁对象）——**五面 RMW 段全程互斥**：trade（claim 闸起 → commit）、loan（joined 闸起 → commit）、advance（D172 闸起 → commit）、settle（批量循环 + 单结算调用侧包锁）、_bots_turn（per-bot 二级锁——两并发 advance 各跑 bot 回合的 bot 账户竞态面）；粒度 = 玩家级（异玩家并发 ⛔ 互阻）；RLock = 同线程重入容忍（pid == bot_id 退化面 ⛔ 自死锁）；锁序恒「主玩家锁 → bot 锁」无死锁（每线程至多持 pid + 一 bot 锁、settle 单锁即释 ⇒ 无环）；G134 五臂棘轮（同玩家并发异 oid 双买全持久化 DB 直读持仓 200 现金 997789.98 / 白锁注册表同键恒同对象 / per-player 粒度持异玩家锁 trade 照常 / 持 MVP 锁 trade 阻塞 release 后完成 / borrow 同锁面阻塞）+ 变异背书（`_player_lock` 绕注册表 ⇒ 白盒/持锁阻塞 trade/borrow 三确定性臂红）。残余如实留档：锁为进程内互斥（MVP 单进程——多进程部署需另收口）；join 初始资金发放「行存在即跳过」TOCTOU 未在本条证据面（zcode 自注幂等——如并发双发实证有损即后续批）。
- **收敛注记:** FE-02（卷 06——前端无 disabled 防抖）正是触发本竞态的第一现场；两卷合读 = 双击 → 双请求 → last-writer-wins 全链路。

### [AP-02] NaN 金额穿透鉴权与校验，持久化 NaN 现金——账本永久损坏
- 严重度: S1
- 类别: 一致性
- 证据: `packages/api/server.py:2170-2171` 直接透传：`(apply_borrow if parts[3] == "borrow" else apply_repay)(st, body["amount"])`；`packages/kernel/loan.py:20-25`：
  ```python
  amount = Decimal(str(amount))
  if amount <= 0: raise ...
  total = state.loan_principal + amount
  if total > BORROW_LIMIT: raise ...
  ```
  Python `json.loads` 默认接受裸 `NaN` 字面量；`Decimal("NaN") <= 0` 与 `> BORROW_LIMIT` 均 False → 双闸全过 → `cash + NaN = NaN` → `_save_account` 以 `"NaN"` 落库。trade 的 `limit_price`（server.py:2283-2289）同族：NaN 限价单进入 pending 永不成交但永久驻留。
- 影响: 一条手工构造的 POST（`{"amount": NaN}`）即可把演示账户现金/负债写成 NaN 并持久化，此后 nav/margin_ratio/成交判定全线失真，且无恢复端点。
- 建议方向: `apply_borrow/apply_repay` 与 limit_price/stop_price 解析处加 `.is_finite()` 校验，或 json.loads 用 `parse_constant` 拒 NaN/Inf。
- 置信: 确证。
- **现读复核 2026-11-21: 存活**（server.py/loan.py 无 parse_constant/is_finite 命中）。
- **⚠️ 实跑改判（2026-11-21，实跑全程见卷 09 第一部分）**：本条「双闸全过 → NaN 落库」的机理**经实跑证伪**——Python decimal 对 NaN 的有序比较**抛 `decimal.InvalidOperation`**（ArithmeticError 子类；float NaN 比较恒 False 的语义不适用于 Decimal），首闸即炸、`_save_account` 永不执行，**账本损坏路径不存在**。实害 = 未捕获异常 → do_POST 无 catch-all → **连接重置**（归并 AP-03 簇）；trade 侧 NaN 限价另被 `server.py:2327 except (ValueError, ArithmeticError)` 捕成 400（半防线——E3 实跑：400 + pending 空）。**残余真面**：字符串形 `"nan"`（`Decimal(str("nan"))` 可构造）是否绕过——在途 B233 的 parse_constant 门卫 + is_finite 值闸正是对症修法；NC-14（卷 10）注记其内核层闸当前被 `if False: # MUTATION-G135-2` 变异臂禁用（流程中间态），收口批必须恢复并加棘轮。**定级改判 S1 → S2（异常路径无 HTTP 响应 + 字符串形穿透面），以 B233 落账验收为准。**
- **✅ 已修留档（B233/D239/G135，2026-11-21）：** 三层防线（D239）——① **JSON 门卫**：`_reject_json_constant`（parse_constant 接线抛 ValueError）全 16 个 `json.loads(raw_body…)` 位点拒裸 `NaN`/`Infinity`/`-Infinity` 字面量（位点全 try/except 包裹 ⇒ 归一 400 ⛔ 断连）；② **价格值闸**：trade `limit_price`/`stop_price` `is_finite` 前置（NaN 形原由 except 半防线捕 400——回归棘轮防退化；**Infinity 形 = 本修真增量**：inf 有序可比较 → 原 ≤0 闸 False 放行 → `bar.low < inf` 恒 True = 无限价成交 ⇒ 现金 −∞ 落库——G135 变异③实锤）；③ **内核闸**：kernel/loan.py `apply_borrow`/`apply_repay` `is_finite` 前置归一 400（字符串形 `"nan"` 绕 JSON 门卫直达此层——NaN 有序比较抛 InvalidOperation 逃 `except ValueError` 即断连〔AP-03 簇〕——money 数学最终防线，**卷 10 NC-14 收口**：变异臂已恢复 + G135⑦⑧棘轮）。G135 八臂棘轮（门卫双位/借还字符串形/内核单元/限价 NaN/Infinity 无限价封死/STOP 族/源码三层接线计数）+ 变异 ×3 背书（拆门卫 ⇒ ①红；拆内核闸 ⇒ ②③⑦⑧红〔断连〕；拆价格闸 ⇒ ⑤⑧红〔④⑥ 由半防线保持绿——如实注记〕）→ revert 复绿；V-10 注释机理表述同步纠偏（代码注释 + G135 docstring 全改判版机理）。

### [AP-03] do_POST 无兜底异常处理：异常路径客户端收不到任何 HTTP 响应
- 严重度: S2
- 类别: HTTP
- 证据: do_GET 有归一 500（`server.py:1598-1599`）；do_POST 的 try 只包住 Content-Length 解析（1601-1607），其后 ~1250 行路由体裸奔。确证可触发的抛点：freeze 的 `int(body["experiment_N"])`（1753，传 `"abc"` → ValueError）；`_read_liq_config` 解析失败 raise（586）；SQLite `database is locked` OperationalError；positions JSON 反解失败（127）。
- 影响: 异常冒泡到 socketserver → 打栈到 stderr 后直接断连——客户端表现为连接重置而非 4xx/5xx，故障黑盒化。
- 建议方向: do_POST 末尾补与 do_GET 同构的 catch-all 500；freeze/loan 等 int()/Decimal() 转换补 400 归一。
- 置信: 确证。
- **✅ 已修留档（B235/D241/G137）：** 建议全兑——① **do_POST 兜底 catch-all**（路由体改 `_do_post_route` + 外层 wrapper：任一未捕获异常归一 500 `{"error": "internal"}`——do_GET 同构；AP-02 改判出口〔未捕获异常断连簇〕+ DS-03/MK-13 异常链出口同批收口——内错 500 / 外输 400 两分面）；② **freeze experiment_N 类型闸**（确证抛点①——`int("abc")` 原 ValueError 冒泡断连 ⇒ 输入面归一 400「非整数」+ models 表零行）。G137 六臂棘轮：① freeze "abc" 400 + DB 零行 ② monkeypatch `_season_status` raise ⇒ 500 internal（⛔ 断连——拆兜底变异 urlopen URLError 即红）③ wrapper 透明性（正常 trade/advance/account 全 200 + B234 同日 no-op 保持）④ 尾 404 面保持（兜底 ⛔ 吞 404）⑤ freeze 合法整数回归（幂等继承 G045 零漂移）⑥ 源码四锚。变异背书 ×2（同跑）：拆兜底（except re-raise）+ 拆类型闸 ⇒ ①②⑥红（3 红 3 绿——③④⑤恒绿）→ revert 复绿 6/6。全量 906/906。残余：路由内 con 泄漏（异常中途未 close——GC 兜底）+ do_GET/do_POST 500 无日志面（stderr 栈不可控）= 后续运维批。

### [AP-04] 定价读面无赛季窗口钳制：registered window 只被 rank 尊重，其余端点读穿「库内最新」
- 严重度: S2
- 类别: 数据同步
- 证据: rank 是唯一用注册窗的端点（`server.py:2841-2844` `live_store.read_bars("LIVE", s, scan["window"][0], scan["window"][1])`）；而 trade 成交（2242 `es.read_bars("LIVE", symbol_id, start, "2999-12-31")`）、结算强平变现（650-651 同款）、leaderboard 定价（739 同款）全部读到 DB 最新 bar。LIVE 盘 bars 无 season_id、PK 为 (board, symbol_id, ts)（schema.py:8-29），季窗只存在于 live_scan.json。
- 影响: 只要赛季概念窗早于数据入库末日在，排行/定版/强平就用「未来价」估值——与 rank 口径分裂，段位/奖牌/强平全失真。与 MK-02（trade_date 钳制）相邻但独立：即便 trade_date 被钳制，这三处仍无窗。
- 建议方向: 把 live_scan 注册窗（或 seasons 表新列）作为服务端统一 as-of 上界，trade/leaderboard/settle/liquidate 定价一律 `end=min(窗末, …)`。
- 置信: 确证（代码无钳制）；实际资损取决于运营窗口设定（推断）。

### [AP-05] 事件季定价口径分裂：/account 与 /data/quotes 不走 EventStore 覆写
- 严重度: S2
- 类别: 数据同步
- 证据: trade/advance/leaderboard/settle 四处均经 `_event_store(...)`（server.py:2240、2404、1340、2709）；但 GET `/season/{sid}/account`（1236-1257）直接 `_load_account` 后算 `margin_ratio(st)` / `st.nav()`，无 es；GET `/data/quotes`（1103）直接 `live_store.latest_quotes("LIVE")`；events.py:133-135 `__getattr__` 透传——`latest_quotes` 本就不在覆写面。
- 影响: events_enabled=1 的赛季里，黑天鹅当日：行情页显示原价、成交按事件跳空价执行、强平按事件价触发，而账户页 nav/margin_ratio 仍用未覆写价——强平仪表在事发当天显示「安全」，玩家被静默强平。
- 建议方向: account 端点的 nav/margin_ratio 计算与 latest_quotes 统一走 `_event_store`（quotes 若有意展示原价，需在响应里加事件因子可见键）。
- 置信: 确证。

### [AP-06] nav 三套定价口径：account/advance 用陈旧持久化价，leaderboard 现读刷新
- 严重度: S2
- 类别: 数据同步
- 证据: `last_price` 只在成交时更新所交易 symbol（kernel/matching.py:353 `st = st.with_price(bar.symbol_id, bar.close)`）；GET /account（server.py:1257）与 advance 响应（2492）的 `st.nav()` 用这份陈旧价（未交易过的持仓永远成本估）；leaderboard 则现读刷新（736-741 `st = st.with_price(...)`）。首笔盈利成就检测（2461）也用现读口径。
- 影响: 同一账户在 /account、advance 回执、leaderboard 三处显示三个不同 nav——「我的净值」与排行榜对不上；持仓浮盈在交易前完全不体现。
- 建议方向: 统一 nav 语义：要么 account/advance 响应也走 `_leaderboard_equity` 同款现读，要么把「nav = 成本估兜底」的标注义务真正落到前端。
- 置信: 确证。

### [AP-07] 贷款计提量与时间脱钩：每次 settle 调用固定 +1 天利息，单结算可无限重复
- 严重度: S2
- 类别: 一致性
- 证据: `kernel/loan.py:44-48` `accrue_interest(state)` 无 as_of/游标参数，无条件 `interest += principal × DAILY_RATE`；`server.py:2665-2668` 结算闸 = 状态须 RUNNING，而单玩家结算（body 带 player_id，2700-2777）有意不转移状态（注释「RUNNING 维持——其余玩家续结算」）→ 可反复调用，每次 `_settle_account`（627-630）再计一天息。
- 影响: 与 MK-04（计提频率）相邻且独立：本条是计提量——隔 30 天结算与隔 1 秒结算 30 次利息相同/多 30 倍，且单结算重复 N 次 = 白送 N 天利息（管理面闸内，非玩家可刷，但账本口径错）。
- 建议方向: `accrue_interest` 加 `as_of` + 游标列（同 `_accrue_short_fees` 的 `fee_last_date` 幂等模式），计提 = 自然日差 × 日息。
- 置信: 确证。

### [AP-08] advance 端点时间回溯：挂单可在早于下单日的 bar 成交，bot 回合可在任意过去日重演
- 严重度: S2
- 类别: 数据同步
- 证据: advance 解析 `adv_day` 后无任何单调性钳制（server.py:2374-2399）；挂单撮合直接读 adv_day 当日 bar（2412-2424）；OrderIntent 不携带下单时刻（types.py:76-87），`st.last_trade_date` 只被写不被校验。`_bots_turn` 幂等闸仅 `if last_act >= day_iso: continue`（313-315）——adv_day 早于 last_act 时整段跳过、晚于时可回填任意未行动日。
- 影响: 与 MK-02 同根但不同端点不同机制：玩家先在高价日挂 GTC 卖单、再 advance 到更早的低价日 → 挂单按过去价格成交（时间倒流套利）；advance 到过去日还会揭晓该日事件（2469-2471 纯函数可重算）。
- 建议方向: advance 加 per-player 时间游标（如 `last_advance_date` 列），钳制 `adv_day ≥ 游标`；或挂单携带创建日、撮合日不得早于创建日。
- 置信: 确证（代码路径允许；实际套利需与 MK-02 形成组合拳）。
- **收敛注记（卷 09 状态表）：** 部分修（随 B230——挂单回溯成交封死）；残余 V-01 同日重入 + V-02 前向跳日。
- **✅ 残余更新（B234）：** V-01 同日重入已随 MK-05 收口收口（advance 同日 no-op——D240/G136）；余 V-02 前向跳日「单程最优收割」（产品拍板项 ⛔ 代拍——读面 as-of 裁剪/禁跳日两路皆游戏设计变更）。
- **✅ 全收口（B257/D263/G159）：** V-02 前向跳日已修（用户 question 双拍板 修法② 禁跳日——trade/advance 双闸 + `_next_bar_day` 全市场相邻口径 + G159 七臂 + 变异 ×3 + 既有跳日测试走格化 ×9 + 全量 1031/1031——卷 09 V-02 ✅ 已修留档）；AP-08 部分修 → **已修**（三段全闭：B230 挂单回溯成交封死 + B234 V-01 同日 no-op + B257 V-02 前向跳日禁跳）。

### [AP-09] SQLite 连接零调优 + `_ensure_schema` 每请求全量执行：并发下 locked 500 与迁移竞态
- 严重度: S2
- 类别: 并发
- 证据: 全文件 `sqlite3.connect(str(db_path))` 均为默认参数（如 1649、1689、2138、2302）——无 WAL、无 busy_timeout 调整；`_ensure_schema`（483-558）在每个分支、甚至 GET 都执行 `executescript(_DDL)` + 多次 `PRAGMA table_info`（如 1056、1196、1237）。迁移段 `if cols and "last_trade_date" not in cols: ALTER ...`（518-532）为 check-then-act。
- 影响: 多线程并发写时偶发 `database is locked`（在 do_POST 即 AP-03 的连接重置）；首次迁移时两线程同时发现缺列 → 第二个 ALTER 报 duplicate column → 500（一次性窗口）；每请求 DDL+PRAGMA 样板纯浪费。
- 建议方向: 连接工厂统一 `connect(path, timeout=…)` + 启动时一次性 `PRAGMA journal_mode=WAL`；schema 就绪标志缓存到 handler 闭包；迁移加全局锁或启动时执行。
- 置信: locked 路径确证；迁移竞态为推断（需恰逢首次升级并发请求）。
- **收敛注记:** EN-16（卷 07）独立复证 `_ensure_schema` 热路径问题。

### [AP-10] I6 脏快照防线可被「缺 audit 文件」绕过
- 严重度: S2
- 类别: 安全
- 证据: `server.py:791-801`：
  ```python
  audit_p = d.parent / "audit.json"
  if audit_p.exists():
      ... if not clean: raise ValueError(...)
  return snap        # audit.json 不存在 ⇒ 不检查直接服务
  ```
- 影响: 手工投放/管道半途产生的 snapshot.json（无 audit.json）绕过 leak_clean 强制闸——BLIND 混淆面防线（I6「服务脏快照 ⛔」头注承诺）在缺件场景静默失效。
- 建议方向: audit 缺失应 raise（fail-closed），或至少在响应中带 `audit_checked: false` 可见键。
- 置信: 确证（代码 fail-open；是否真有缺件快照属运维面）。

### [AP-11] 非环回 TLS 绑定模式下「游客免鉴权」与公开读面被网络放大
- 严重度: S2
- 类别: 安全
- 证据: `_auth_write` 首分支无条件放行（server.py:1001-1002 `if pid == MVP_ACCOUNT_ID: return True`），注释前提「本地单机绑定 127.0.0.1」（996）；但 `make_server` 允许 `MARKETTWIN_BIND` 非 127.0.0.1 + TLS 正常起服（2876-2884 仅拒「非环回且无 TLS」）。
- 影响: 一旦按环境变量部署到局域网/公网（代码明确支持），任何人可免鉴权操作公共演示账户、读任意玩家持仓明细与挂单价——注释级安全假设与代码级放行能力不一致。
- 建议方向: 非环回绑定时把游客臂改为可配置（env 开关缺省关），或启动日志强提示。
- 置信: 推断（部署意图未知；代码放行路径确证）。

### [AP-12] 管理口令比较非常量时间
- 严重度: S3
- 类别: 安全
- 证据: `server.py:961-962` `return self.headers.get("X-Server-Secret", "") == secret`——与 login 密码的 `hmac.compare_digest`（1693-1694）纪律不一致。
- 影响: 理论计时侧信道逐字节猜 secret；本地场景风险极低，但同文件内两套标准是纪律漂移。
- 建议方向: 换 `hmac.compare_digest`。
- 置信: 确证。
- **收敛注记:** EN-17（卷 07）复证注册分支 `!=` 同族问题——同文件三处比较口径不一。

### [AP-13] 请求体无大小上限
- 严重度: S3
- 类别: HTTP
- 证据: `server.py:1603-1606` `n = int(self.headers.get("Content-Length", "0") or 0); raw_body = self.rfile.read(n) if n else b""`——无上限即读入内存；weights 上限 50000 行（ml_lab.py:23）在解析之后才生效。
- 影响: Content-Length 声明数十 GB 即可挂死一个 handler 线程并耗内存；本地演示降级为打磨项。
- 建议方向: 读前钳制（如 1 MiB），超限 413。
- 置信: 确证。

### [AP-14] 路由不剥离 query string：`?` 后缀一律 404
- 严重度: S3
- 类别: HTTP
- 证据: `server.py:1032` / `1607` `parts = [p for p in self.path.split("/") if p]`——self.path 含 query（如 `/health?x=1` → parts=["health?x=1"]），未 urlsplit、未 decode。
- 影响: 客户端加任何 cache-buster/查询参数即 404；`%2F` 等编码段按字面匹配（此处反而无害，但语义靠巧合）。
- 建议方向: 入口处 `urllib.parse.urlsplit(self.path).path`。
- 置信: 确证。

### [AP-15] equal_weight_index 聚合口径漂移：float AVG + 逐日成分浮动
- 严重度: S3
- 类别: 数据同步
- 证据: `packages/store/db.py:84-89` `SELECT ts, AVG(close) ... GROUP BY ts`——DuckDB 对 DECIMAL AVG 返回 DOUBLE，`str(r[1])` 直接输出浮点串（如 `12.333333333333334`），与 recent_bars/latest_quotes 的 Decimal-string 口径（151-164）不一致；且缺 bar 标的当日静默退出均值（成分逐日浮动，仅 `symbols` 计数可见）。
- 影响: 与 MK-06（无锁）相邻但独立：对照曲线日间跳变可能来自成分变化而非价格，且数值精度口径在 wire 层破 D39 纪律。
- 建议方向: 服务端 Decimal 化；成分浮动至少在响应注明口径（口径已注明「与盲盘全池聚均线同族」，但 LOCK 修复时勿顺手改成逐日全成分硬约束）。
- 置信: 确证（float AVG）；成分浮动影响为推断。

### [AP-16] ExperimentLedger 记账 N 非原子：并发回测返回重号 N
- 严重度: S3
- 类别: 一致性
- 证据: `packages/experiment/ledger.py:38-45` INSERT 后 `return self.count(account_id, season_id)`——两个并发 backtest/ml-experiment 请求各自 INSERT 后 count，同计对方行 → 双双返回同一 N。
- 影响: 试验序号承诺「N 服务端记账 ⛔ 重置」在并发下出现重号，账本可审计性轻微受损。
- 建议方向: 用 `last_insert_rowid`/AUTOINCREMENT id 作 N，或 INSERT 内子查询 `(SELECT COUNT(*))+1`。
- 置信: 确证（代码）；触发需并发回测，本地概率低。

### [AP-17] scripts/serve.py free_port TOCTOU 竞态
- 严重度: S3
- 类别: 其他
- 证据: `scripts/serve.py:67-72` `s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close()`——端口在 close 与子进程 bind 之间可被抢占。
- 影响: 偶发 web 子进程起服失败（`http.server` 报 address in use），启动脚本崩溃退出码 1 无提示。
- 建议方向: 让 web 子进程也绑 0 并从其输出解析端口，或 bind 失败重试。
- 置信: 确证（竞态窗口存在；触发概率低）。
- **收敛注记:** EN-11（卷 07）同点复证并追加「API 子进程死亡后脚本仍成功退出」新面。

### [AP-18] 路由 if-chain 巨石 + 鉴权/校验/连接样板 ×30 处复制
- 严重度: S3
- 类别: 架构
- 证据: do_GET 1031-1599、do_POST 1601-2860 各 ~570/1260 行顺序 if-chain；`SEASON_RE.fullmatch` + 「season_id ⛔ 格式」字面 400 在 12+ 处重复；`sqlite3.connect + _ensure_schema` 样板 ~20 处；body 解析 + 「body ⛔ JSON」×12 处（1615、1636、1681、1730、1769、1826、1942、2005、2057、2150、2197、2364、2515、2586、2654、2807）。
- 影响: AP-03/AP-09 的散漏（某分支漏 try、漏 close）正是这种复制结构的必然产物；新增端点成本线性上升。
- 建议方向: 最小重构——路由表 `(method, pattern) → handler` + 三个装饰器闸（`@guard(sid=True, body=True)` / `@secret` / `@sqlite_scope`），勿动 kernel 语义。
- 置信: 确证。

### [AP-19] 无 Host/Origin 校验（DNS rebinding 面）+ 全端点 `ACAO: *`
- 严重度: S3
- 类别: 安全
- 证据: server.py 全文无 Host 校验；`_json` 对一切响应发 `Access-Control-Allow-Origin: *`（946），OPTIONS 预检放行 `X-Server-Secret, X-Auth-Token`（956-957）。
- 影响: 恶意网页可将域名 rebind 到 127.0.0.1:port 后直接读取全部公开 JSON（含任意玩家账户明细、teaching/manual 面）；token 不在其 localStorage 故写面有限，但与 AP-11 叠加时放大。
- 建议方向: 校验 Host ∈ {127.0.0.1, localhost}（或显式白名单）；生产收紧 CORS。
- 置信: 确证（缺校验）；实际暴露依赖绑定模式。

### [AP-20] protocol_version 未设：HTTP/1.0 逐请求新建连接
- 严重度: S3
- 类别: HTTP
- 证据: Handler（936）未覆盖 `protocol_version`，BaseHTTPRequestHandler 默认 "HTTP/1.0"——每响应后关闭连接，浏览器每请求一次 TCP 握手。
- 影响: 功能正确（也顺带免疫未读 body 污染复用连接的问法），仅性能次优；未来改 1.1 时须同步处理 keep-alive 语义——现在没有这层认知债注记。
- 建议方向: 保持 1.0 但加一行注释钉住决策；或升 1.1 + `Connection: close` 显式化。
- 置信: 确证。

---

## 正面资产（修复时 ⛔ 建议保留/勿回退）

1. **DuckDB Store 单实例 RLock 全方法串行化**（db.py:21-29，D212 并发锤修复）——锁内 execute→fetchall 原子，pipelines 直用 con 不受影响；这是数据读面唯一正确的地方，修复 AP-01 时勿误删。
2. **全链确定性纯函数（I2/I4）**：事件掷点 seed=`(sid, day)`（events.py:49）、bot 策略 seed=`(sid,bot,day)`（bots.py:88）、封单配额 sha256 派生（matching.py:44-52）——无全局随机态、无后台线程、请求序无关；这使 AP-01 修复只需一把锁而无需操心重放。
3. **鉴权分层与密码学纪律**：管理面 `_check_secret` 独立闸、玩家写面 `_auth_write` owner_username 归属判定（server.py:989-1010）、PBKDF2-HMAC-SHA256 12 万轮 + per-user salt + `hmac.compare_digest`（766-786、1693-1694）、token `secrets.token_urlsafe(32)` 落库 7 天 TTL、token 走 header（CSRF 天然免疫）。
4. **错误面不泄内部**：do_GET catch-all 500 归一 "internal"（1598-1599）、`log_message` 静默（937）、secret 拒硬编码/拒进日志（756-762）、D67 非环回无 TLS 拒起（2881-2884）。
5. **金额精度纪律**：全链 Decimal、wire 层 str、`money()` HALF_UP 单源（types.py:13-15）；拆股时 `last_price` 同步 ÷ratio 保净值连续（actions.py:82-90）——修复 AP-06/AP-15 时勿改这套精度基线。
6. **事务原子性习惯**：每个 POST 分支单连接单 commit，中途异常未 commit 即整事务丢弃（无半提交）；初始资金发放以「行存在即跳过」幂等（join 2030-2037、spawn 2116-2122、reopen 1882-1888）；achievements `INSERT OR IGNORE` 复合 PK 幂等（405-408）。注意：这层正确性恰是被 AP-01 的跨请求竞态破坏的——加锁时保持单 commit 结构。
7. **输入白名单面扎实**：SEASON_RE/PLAYER_RE/symbol 正则/board 三值/strategy 白名单/trade_date 用严格 strptime（2211 有注释防 fromisoformat 宽松坑）；ml weights 域外走私拒 + `isfinite` + [0,1] 边界 + 单 ts 杠杆拒（ml_lab.py:104-128）——AP-02 修法照此模板补 `is_finite` 即可。

## 架构总评

后端是一个纪律性很强的「单文件 stdlib 网关」：kernel 纯函数层（I2 无 I/O）与 API 层职责切分清晰，确定性/精度/鉴权三大纪律在注释与代码里都有可追溯判据（D 编号），输入校验与幂等设计普遍到位。但 HTTP 层用一个 ~1900 行的 if-chain 承担 30+ 端点，鉴权、校验、连接、body 解析四处样板手工复制，散漏（do_POST 无 catch-all、freeze 未护 int()）正是结构产物；更根本的是可变状态面（SQLite account_states）没有任何并发控制层——ThreadingHTTPServer + 每请求独立连接 + 读-改-写裸奔（AP-01），与行情读面的 RLock 形成安全/危险两种待遇。最小演进路径：路由表 + 三装饰器闸 + per-player 写锁 + 连接工厂统一参数，即可在不触碰 kernel 的前提下收口 S1/S2 大半。
