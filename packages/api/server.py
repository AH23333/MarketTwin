# M4 API 层 MVP（D65）：标准库 http.server（零依赖——前端 zero-npm 哲学一致）。
# **D55 遗留兑现：server_secret 生产化**——secret 来源 = 环境变量 MARKETTWIN_SERVER_SECRET
#   （⛔ 硬编码演示值；⛔ 进日志/响应体；MVP 明文 header 传输——生产 TLS/HTTPS 随 M4 演进注记）。
# MVP 端点：GET /health、GET /season/{sid}/snapshot（BLIND 混淆面服务——leak_clean ⛔ 服务脏快照）、
#   GET /season/{sid}/reveal/{n}（揭示调度确定性）、POST /season/{sid}/freeze（写端点 secret 校验代表
#   ——settle/rank 接线 M4 续刀）。season_id 白名单（SYYYYQN——⛔ 路径穿越）。
# I6：snapshot 为 BLIND 混淆面（⛔ 原始 symbol/ts——服务前校验 audit leak_clean）。
# I4：冻结走服务端权威（frozen_at 服务端注入当前时刻——模块 ⛔ 取时钟纪律不适用于 API 网关层）。
# B144 二期：GET /season/{sid}/manual（生成器说明书——基准/oracle 现算 + audit 现读注入 D163
#   + threshold 服务面常量正式接线 D165）。
import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
import sys
import threading
import traceback
from decimal import Decimal
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

SEASON_RE = re.compile(r"^S\d{4}Q[1-4]$")

# B144/D165：生成器说明书服务面常量——threshold 正式接线（E110 演示值 0.10 转正 = MVP 产品
# 假设 ⛔ 伪装实测；docs/05 §4.2 只定闭环形状无数值条文——定案挂 D165）。产品假设归调用方
# （manual.py threshold 显式必传 ⛔ 魔法数默认——常量在此 ⛔ manual.py 默认）。
GENERATOR_FAMILY = "L1-bootstrap+L2-GARCH(MS)"
GENERATOR_DIVIDEND_THRESHOLD = Decimal("0.10")

# B147：单玩家 MVP 回测记账账户（G036 试验账 account_id——E110「唯一注册玩家」先例口径；
# 多玩家/注册面 = 后续刀 ⛔ 假设）。
MVP_ACCOUNT_ID = "mvp-player"
PLAYER_RE = re.compile(r"^[A-Za-z0-9_-]{1,32}$")   # D173：player_id 格式（用户自选 id）

# B295/D295：per-session 游客账户（B194 开放项②）——每个游客会话独立玩家 + 账户，
# 可关页重开（新会话 = 新账户），⛔ 污染榜单/定版/成就。语义边界：
#   ① 公开本地专用 POST /guest/session 签发（D16 自用——服务默认绑 127.0.0.1）；
#      容量上限 + 过期惰性清理（TTL 7 天）——⛔ 无限增长。
#   ② player_id 前缀 guest- = 游客判别的唯一单源（⛔ players 新列迁移——bot-
#      前缀先例 D181）；榜单/名单/入季计数/定版池/成就面统一排除。
#   ③ 鉴权 = X-Guest-Token 匹配本人 pid（_auth_write 第三路）；跨游客/伪造/
#      过期 token ⇒ 401（⛔ 沾光他人账户）。MVP 演示账户 D191 免鉴权面不变。
GUEST_PREFIX = "guest-"
GUEST_TTL_DAYS = 7
GUEST_SESSION_MAX = 500
_GUEST_LOCK = threading.Lock()


def _is_guest(pid: str) -> bool:
    """B295：游客玩家判别（前缀单源——榜单/定版/成就/承接面统一消费）。"""
    return str(pid).startswith(GUEST_PREFIX)


def _guest_player(con: sqlite3.Connection, token: str) -> "str | None":
    """B295：X-Guest-Token → 游客 player_id 现读（无/过期 ⇒ None；过期行惰性
    清扫 = auth_sessions I4 同族）。"""
    if not token:
        return None
    row = con.execute("SELECT player_id, expires_at FROM guest_sessions"
                      " WHERE token=?", (token,)).fetchone()
    if row is None:
        return None
    import datetime as _dt
    try:
        exp = _dt.datetime.fromisoformat(row[1])
    except ValueError:
        return None
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=_dt.timezone.utc)
    if exp < _dt.datetime.now(_dt.timezone.utc):
        con.execute("DELETE FROM guest_sessions WHERE token=?", (token,))
        con.commit()
        return None
    return str(row[0])


def _cleanup_guest_rows(con: sqlite3.Connection, now_iso: str) -> None:
    """B295：过期游客惰性清理——会话行 + 无活跃会话的游客玩家/账户/回执
    （⛔ 触碰非 guest- 前缀行；⛔ 触碰仍有效会话的游客）。"""
    con.execute("DELETE FROM guest_sessions WHERE expires_at < ?", (now_iso,))
    for tbl in ("account_states", "players", "trade_receipts", "advance_fills",
                "shadow_registrations"):
        con.execute(
            f"DELETE FROM {tbl} WHERE player_id LIKE 'guest-%'"
            " AND player_id NOT IN (SELECT player_id FROM guest_sessions)")


def _pick_default_season(con: sqlite3.Connection):
    """D14 选项 c / B295：缺省赛季推导单源（/season/default 与游客会话共用）——
    RUNNING 最新 → 任意态最新 → None（空表诚实）。返回 (sid, status, source)。"""
    row = con.execute(
        "SELECT season_id, status FROM seasons WHERE status='RUNNING'"
        " ORDER BY opened_at DESC, season_id DESC LIMIT 1").fetchone()
    if row is not None:
        return str(row[0]), str(row[1]), "running"
    row = con.execute(
        "SELECT season_id, status FROM seasons"
        " ORDER BY season_id DESC LIMIT 1").fetchone()
    return (str(row[0]), str(row[1]), "latest") if row is not None else None


def _reject_json_constant(c: str):
    """B233/AP-02（D239）：JSON 裸 NaN/Infinity/-Infinity 字面量拒收——
    parse_constant 接线 body 门卫层（全部 raw_body 解析位 try/except 包裹
    ⇒ 本函数 raise 归一 400     ⛔ 断连）。字符串形 "nan"/"Infinity" 门卫拦不住
    ——由值闸拦（loan.py is_finite + limit/stop_price is_finite）：双层防线
    （字面量门卫 + 字符串值闸），根因（卷 09 改判后真面）= 裸字面量放行后
    NaN 有序比较抛 InvalidOperation 逃 except ValueError 即断连（AP-03 簇）、
    Infinity 有序可比较真穿透金额面至 −∞/inf 落库——两层缺一即有洞。"""
    raise ValueError(f"body ⛔ JSON 非有限数字面量 {c}（NaN/Infinity——B233/AP-02）")

# B232/AP-01（D238）：per-(season,player) 写锁注册表——ThreadingHTTPServer 下
# 同玩家并发请求（双击/双标签页/重试）RMW（load→mutate→save）串行化——⛔
# last-writer-wins 整行覆写吞交易（zcode-found S1 AP-01）。粒度 = 玩家级（异玩家
# 并发 ⛔ 互阻）；跨端点共享（trade/loan/advance/settle/_bots_turn 同注册表）；
# 进程内互斥（MVP 单进程——多进程部署 = 遗留注记 ⛔ 假设）；RLock = 同线程重入
# 容忍（pid == bot_id 退化面 ⛔ 自死锁）；锁序恒「主玩家锁 → bot 锁」
# （_bots_turn per-bot 二级锁——两并发 advance 各跑 bot 回合无死锁：每线程至多
# 持「pid + 一 bot」锁、settle 单锁即释 ⇒ 无环）。
_PLAYER_LOCKS: dict = {}            # (season_id, player_id) -> threading.RLock
_PLAYER_LOCKS_GUARD = threading.Lock()


def _player_lock(sid: str, pid: str) -> threading.RLock:
    """B232/AP-01（D238）：per-(season,player) 写锁取用——guard 锁内
    get-or-create（惰性建锁；同键恒同 RLock 对象 = 跨端点共享互斥面；
    注册表即锁接线白盒锚——G134 臂②/④/⑤）。"""
    with _PLAYER_LOCKS_GUARD:
        lk = _PLAYER_LOCKS.get((sid, pid))
        if lk is None:
            lk = threading.RLock()
            _PLAYER_LOCKS[(sid, pid)] = lk
        return lk


# B284/M5（生产加固候选转正——B283 run4 观察项）：sqlite 读写并发修复——
# 三盘回测（重计算）持写事务期间并发 /account 读阻塞超时（run4 srv_log 6 条
# ConnectionAbortedError——服务端 200 写回时客户端已 abort）。修法 = WAL 日志
# 模式（读与单写并行的库级持久属性——首连接设一次即持久）+ per-连接
# busy_timeout=15s（锁竞争时排队等待 ⛔ 立抛 SQLITE_BUSY）。降级诚实：WAL
# 切换失败（只读盘/网络盘）⇒ 原日志模式继续（既有行为零漂移——try/except
# OperationalError 吞并显式 pass，busy_timeout 仍生效）。
_SQLITE_BUSY_TIMEOUT_MS = 15000


def _sqlite_connect(db_path) -> sqlite3.Connection:
    """B284/M5：统一连接工厂——WAL + busy_timeout（34 处散装 connect 单源收口；
    timeout 形参与 PRAGMA 同值双保险——sqlite3.connect timeout 即 busy_timeout
    秒形，PRAGMA 显式毫秒形可读性优先）。"""
    con = sqlite3.connect(str(db_path),
                          timeout=_SQLITE_BUSY_TIMEOUT_MS / 1000.0)
    try:
        con.execute(f"PRAGMA busy_timeout={_SQLITE_BUSY_TIMEOUT_MS}")
        con.execute("PRAGMA journal_mode=WAL")
    except sqlite3.OperationalError:
        pass   # WAL 不可用（只读盘/网络盘）——busy_timeout 尽力生效，缺省日志模式诚实降级
    return con


_DDL = """
CREATE TABLE IF NOT EXISTS models (
  strategy_hash TEXT NOT NULL, params_hash TEXT NOT NULL, season_id TEXT NOT NULL,
  feature_versions TEXT NOT NULL, experiment_N INTEGER NOT NULL, frozen_at TEXT NOT NULL,
  PRIMARY KEY (strategy_hash, params_hash, season_id)
);
CREATE TABLE IF NOT EXISTS loans (
  season_id TEXT NOT NULL PRIMARY KEY,
  loan_principal TEXT NOT NULL, interest_accrued TEXT NOT NULL, daily_rate TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS account_states (
  season_id TEXT NOT NULL, player_id TEXT NOT NULL,
  account_id TEXT NOT NULL, cash TEXT NOT NULL,
  positions TEXT NOT NULL, shorts TEXT NOT NULL DEFAULT '',
  loan_principal TEXT NOT NULL, loan_interest_accrued TEXT NOT NULL,
  loan_interest_last_date TEXT NOT NULL DEFAULT '',
  last_trade_date TEXT NOT NULL DEFAULT '',
  last_price TEXT NOT NULL DEFAULT '',
  pending_orders TEXT NOT NULL DEFAULT '',
  last_action_date TEXT NOT NULL DEFAULT '',
  updated_at TEXT NOT NULL,
  PRIMARY KEY (season_id, player_id)
);
CREATE TABLE IF NOT EXISTS seasons (
  season_id TEXT NOT NULL PRIMARY KEY,
  status TEXT NOT NULL, opened_at TEXT, settled_at TEXT, archived_at TEXT,
  events_enabled INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS season_results (
  season_id TEXT NOT NULL, player_id TEXT NOT NULL,
  final_rank INTEGER NOT NULL, equity TEXT NOT NULL, created_at TEXT NOT NULL,
  tier TEXT, medal TEXT,
  PRIMARY KEY (season_id, player_id)
);
CREATE TABLE IF NOT EXISTS players (
  player_id TEXT NOT NULL PRIMARY KEY,
  display_name TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS bots (
  season_id TEXT NOT NULL, bot_id TEXT NOT NULL,
  strategy TEXT NOT NULL, display_name TEXT NOT NULL,
  universe TEXT NOT NULL, last_act_date TEXT NOT NULL DEFAULT '',
  created_at TEXT NOT NULL,
  PRIMARY KEY (season_id, bot_id)
);
CREATE TABLE IF NOT EXISTS achievements (
  player_id TEXT NOT NULL, achievement_id TEXT NOT NULL,
  season_id TEXT NOT NULL, achieved_at TEXT NOT NULL,
  PRIMARY KEY (player_id, achievement_id, season_id)
);
CREATE TABLE IF NOT EXISTS accounts (
  username TEXT NOT NULL PRIMARY KEY,
  password_hash TEXT NOT NULL, salt TEXT NOT NULL,
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS auth_sessions (
  token TEXT NOT NULL PRIMARY KEY,
  username TEXT NOT NULL, created_at TEXT NOT NULL,
  expires_at TEXT NOT NULL
);
-- B295/D295：per-session 游客会话（POST /guest/session 签发——token 唯一 + 一
-- 游客一活跃 token；TTL 7 天；player_id 前缀 guest- 为隔离面判别单源）。
CREATE TABLE IF NOT EXISTS guest_sessions (
  token TEXT NOT NULL PRIMARY KEY,
  player_id TEXT NOT NULL UNIQUE,
  created_at TEXT NOT NULL,
  expires_at TEXT NOT NULL
);
-- B261/V-08（D267）：回执保留策略 = 首笔回执永久（跨 settle/archive/reopen
-- 生命周期保留 ⛔ archive 清退——reopen 循环后旧 oid 复用 = 双执行风险；
-- joined 玩家 distinct oid 慢增长——刷表配额不在案）。
CREATE TABLE IF NOT EXISTS trade_receipts (
  season_id TEXT NOT NULL, player_id TEXT NOT NULL, order_id TEXT NOT NULL,
  response TEXT, created_at TEXT NOT NULL,
  PRIMARY KEY (season_id, player_id, order_id)
);
-- B273/D277（GP-05 归因面扩展）：挂单 advance 成交持久面（独立新表——
-- D267/B261 回执保留语义零改：advance 成交 ⛔ 写 trade_receipts，回执面
-- 每单恰一行的对账锚维持）。side/qty/price/九费层/fill_ratio = 撮合前挂单
-- 快照 + kernel Fill 原值（Fill ⛔ side——order_id 关联挂单快照补齐）；历史
-- advance 成交不可补录（本表之前响应即弃——账本如实）。
CREATE TABLE IF NOT EXISTS advance_fills (
  season_id TEXT NOT NULL, player_id TEXT NOT NULL, adv_day TEXT NOT NULL,
  order_id TEXT NOT NULL, symbol_id TEXT NOT NULL, side TEXT NOT NULL,
  qty INTEGER NOT NULL, price TEXT NOT NULL, fill_ratio TEXT NOT NULL,
  costs_total TEXT NOT NULL,
  commission TEXT NOT NULL, stamp_tax TEXT NOT NULL, transfer_fee TEXT NOT NULL,
  handling_fee TEXT NOT NULL, regulatory_fee TEXT NOT NULL, sec_fee TEXT NOT NULL,
  finra_taf TEXT NOT NULL, spread_cost TEXT NOT NULL, impact_cost TEXT NOT NULL,
  estimated_costs INTEGER NOT NULL,
  PRIMARY KEY (season_id, player_id, order_id, adv_day, price, qty)
);
-- B281/C26④ 刀二（方案 A 拍板）：影子账户注册面（独立新表——LIVE 影子·
-- 游戏日同步）。一玩家一影子（season_id+player_id 主键——重注册 = 换树
-- 覆写 INSERT OR REPLACE）；dsl_json = canonical 树文本 + tree_hash =
-- 注册面指纹。影子 ⛔ 快照行（读时重算——评估窗随游戏日伸长，rank D83
-- 同构 ⛔ 增量状态）；⛔ 记账（ExperimentLedger 零涉）/⛔ 成绩/⛔ 折算。
CREATE TABLE IF NOT EXISTS shadow_registrations (
  season_id TEXT NOT NULL, player_id TEXT NOT NULL,
  dsl_json TEXT NOT NULL, tree_hash TEXT NOT NULL,
  registered_at TEXT NOT NULL,
  PRIMARY KEY (season_id, player_id)
);
"""


def _load_account(con: sqlite3.Connection, sid: str,
                  pid: str = MVP_ACCOUNT_ID):
    """D102：账户状态加载（account_states 表——无行 = 默认初始态 cash 100 万/loan 零——
    D102 裁决）。positions = JSON 序列化反解（Decimal→str D39 精度语义）。
    D103 扩列：last_trade_date（T+1 解锁锚——⛔ 不持久化则跨请求 bought_today 过早
    解锁——T+1 语义破坏）+ last_price（JSON dict——nav/强平比例估值——成本估兜底收窄）。
    D104 扩列：pending_orders（GTC 挂单持久化——OrderIntent JSON 反解——⛔ 不持久化则
    挂单跨请求丢失——advance 推进前提）。
    D173 扩参：player_id（复合 PK (season_id, player_id)——缺省 = MVP_ACCOUNT_ID
    向后兼容——既有调用点零改动零漂移；无行同款默认初始态——读面 ⛔ 闸）。"""
    from decimal import Decimal as _D
    from kernel.types import (AccountState, OrderIntent, OrderType, Position,
                              ShortPosition, Side, Tif)
    row = con.execute("SELECT account_id, cash, positions, loan_principal,"
                      " loan_interest_accrued, loan_interest_last_date,"
                      " last_trade_date, last_price,"
                      " pending_orders, last_action_date, shorts"
                      " FROM account_states"
                      " WHERE season_id=? AND player_id=?",
                      (sid, pid)).fetchone()
    if row is None:
        return AccountState(account_id="acct-" + sid, season_id=sid)   # 默认初始态
    positions = tuple(Position(symbol_id=p["symbol_id"], qty=int(p["qty"]),
                               avail_qty=int(p["avail_qty"]),
                               bought_today=int(p["bought_today"]),
                               cost_basis=_D(p["cost_basis"]),
                               lots=tuple((l[0], int(l[1]))
                                          for l in p.get("lots", ()))
                               )                     # D148：lots 反解（旧行缺键 ⇒ () 回退档）
                      for p in json.loads(row[2]))
    shorts = tuple(ShortPosition(symbol_id=s["symbol_id"], qty=int(s["qty"]),
                                  avg_entry_price=_D(s["avg_entry_price"]),
                                  fee_paid=_D(s["fee_paid"]),
                                  fee_last_date=s.get("fee_last_date", ""))
                    for s in json.loads(row[10])) if row[10] else ()   # D154 反解
    last_price = tuple((k, _D(v)) for k, v in json.loads(row[7]).items()) \
        if row[7] else ()
    pending = tuple(OrderIntent(
        order_id=o["order_id"], symbol_id=o["symbol_id"], side=Side(o["side"]),
        type=OrderType(o["type"]), qty=int(o["qty"]), tif=Tif(o["tif"]),
        limit_price=_D(o["limit_price"]) if o.get("limit_price") else None,
        stop_price=_D(o["stop_price"]) if o.get("stop_price") else None,
        strategy_id=o.get("strategy_id", ""))
                     for o in json.loads(row[8])) if row[8] else ()
    return AccountState(account_id=row[0], season_id=sid, cash=_D(row[1]),
                        positions=positions, shorts=shorts,
                        loan_principal=_D(row[3]),
                        loan_interest_accrued=_D(row[4]),
                        loan_interest_last_date=row[5] or "",   # D249/MK-04：计息游标
                        last_trade_date=row[6] or "",
                        last_price=last_price, pending_orders=pending,
                        last_action_date=row[9] or "")


def _save_account(con: sqlite3.Connection, sid: str, st,
                  pid: str = MVP_ACCOUNT_ID) -> None:
    """D102：账户状态保存（Decimal→str D39 精度语义 + positions JSON 序列化——
    B041/B070 教训：写后回读由调用方负责）。D103：显式列名（⛔ 占位符对齐漂移）
    + last_trade_date/last_price 扩列写回。D104：pending_orders 序列化写回。
    D173 扩参：player_id（复合 PK 第二键——缺省 = MVP_ACCOUNT_ID 向后兼容）。"""
    import datetime as _dt
    positions_json = json.dumps(
        [{"symbol_id": p.symbol_id, "qty": p.qty, "avail_qty": p.avail_qty,
          "bought_today": p.bought_today, "cost_basis": str(p.cost_basis),
          "lots": [[d, q] for d, q in p.lots]}      # D148：FIFO 台账序列化
         for p in st.positions], sort_keys=True)
    shorts_json = json.dumps(                       # D154：融券空头台账序列化
        [{"symbol_id": s.symbol_id, "qty": s.qty,
          "avg_entry_price": str(s.avg_entry_price),
          "fee_paid": str(s.fee_paid), "fee_last_date": s.fee_last_date}
         for s in st.shorts], sort_keys=True) if st.shorts else ""
    last_price_json = json.dumps({s: str(v) for s, v in st.last_price},
                                 sort_keys=True) if st.last_price else ""
    pending_json = json.dumps(
        [{"order_id": o.order_id, "symbol_id": o.symbol_id, "side": o.side.value,
          "type": o.type.value, "qty": o.qty, "tif": o.tif.value,
          "limit_price": str(o.limit_price) if o.limit_price is not None else None,
          "stop_price": str(o.stop_price) if o.stop_price is not None else None,
          "strategy_id": o.strategy_id} for o in st.pending_orders],
        sort_keys=True) if st.pending_orders else ""
    con.execute("INSERT OR REPLACE INTO account_states"
                " (season_id, player_id, account_id, cash, positions, shorts,"
                "  loan_principal, loan_interest_accrued, loan_interest_last_date,"
                "  last_trade_date,"
                "  last_price, pending_orders, last_action_date, updated_at)"
                " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (sid, pid, st.account_id, str(st.cash), positions_json,
                 shorts_json, str(st.loan_principal),
                 str(st.loan_interest_accrued), st.loan_interest_last_date,
                 st.last_trade_date,
                 last_price_json, pending_json, st.last_action_date,
                 _dt.datetime.now(_dt.timezone.utc).isoformat()))


def _season_status(con: sqlite3.Connection, sid: str) -> str:
    """D172：赛季生命周期状态现读（B151 一期刀一）。四态 = DRAFT/RUNNING/SETTLED/
    ARCHIVED（ARCHIVED = 二期归档转移入口预留——本刀无端点 ⛔ 越期假设）；
    **无行 = RUNNING（D172 ② 向后兼容——既有证人零破坏：显式 open/settle 落行后
    才受状态机管）**。"""
    row = con.execute("SELECT status FROM seasons WHERE season_id=?",
                      (sid,)).fetchone()
    return str(row[0]) if row is not None else "RUNNING"


def _next_season_id(sid: str) -> str:
    """D182（B171 游戏系统续期序二）：新季 sid 季度自动推导（S2026Q1 → S2026Q2；
    Q4 → 次年 Q1——S2026Q4 → S2027Q1）。输入已过 SEASON_RE 前置闸（调用方保证
    ——本函数 ⛔ 重复校验防线）。"""
    year, quarter = int(sid[1:5]), int(sid[6])
    if quarter == 4:
        year, quarter = year + 1, 1
    else:
        quarter += 1
    return f"S{year}Q{quarter}"


def _apply_due_actions(live_store, st, as_of: str):
    """D147：G021 通道接线——企业行动到账（(last_action_date, as_of] 窗口现读现应用）。
    游标 ''（新账户/存量行）⇒ 窗口空 + 游标起算（⛔ 追溯——历史行动不补发——玩家
    未持有期的行动误发防线）；as_of ≤ cursor ⇒ 空窗（⛔ 游标回退——旧 trade_date 重放）。
    数据源 = live_store.read_actions（Store 既有面——行 = schema 序元组：
    board/symbol_id/ts/type/per_share_cash/split_ratio/...）；持仓 qty>0 的 symbol
    逐个读——D153 多市场画像路由：行动按 symbol 形态路由画像应用（CN 数字码 =
    差别化三档红利税（D148）/ US 字母码（US.AAPL 形态）= 30% NRA 预扣
    （us_eq 画像）——⛔ 错画像税制应用防线）；(ts, type) 排序——同日 DIVIDEND
    先 SPLIT 后（10派5送3 同日双行 D125 口径：per_share_cash 为拆前股本口径
    ——先派后拆）；D160：ST_HAT_ON/OFF 信息性行（库内派生——apply_action
    no-op 分支）同路流过——actions_applied 可见面（持有期跨转换日事件可见）。
    返回 (st, applied)。"""
    from dataclasses import replace
    from kernel.actions import apply_action
    from kernel.types import CorporateAction
    cursor = st.last_action_date
    if not cursor:
        return replace(st, last_action_date=as_of), []
    if as_of <= cursor:
        return st, []
    syms = sorted({p.symbol_id for p in st.positions if p.qty > 0}
                  | {s.symbol_id for s in st.shorts if s.qty > 0})   # D154 空头双面
    rows = []
    for sym in syms:
        rows.extend(live_store.read_actions("LIVE", sym, cursor, as_of))
    rows = [r for r in rows if str(r[2]) > cursor]   # BETWEEN 含端——cursor 当日已发排除
    rows.sort(key=lambda r: (str(r[2]), str(r[3])))
    applied = []
    for r in rows:
        act = CorporateAction(type=str(r[3]), symbol_id=str(r[1]), ts=str(r[2]),
                              per_share_cash=r[4], split_ratio=r[5])
        st = apply_action(st, act, _profile_for(act.symbol_id))
        applied.append({"type": act.type, "symbol_id": act.symbol_id,
                        "ts": act.ts})
    return replace(st, last_action_date=as_of), applied


def _next_bar_day(es, live_store, after_iso: str):
    """B257/V-02（D263·产品拍板修法②）：after_iso 后全市场首个有 bar 交易日
    （各 LIVE 标的首根 bar ts 取最早——全市场相邻口径：任一标的的更早 bar 都
    构成「被跳过的交易日」，停牌标的跨标的时钟跳传锚 ⛔）。after_iso 非日期形
    （B158 同族防御）或全市场无更早 bar（数据前沿外——无成交面）⇒ None——
    调用方闸自然放行。
    B286/ENG：原实现逐标行情读取（901 标 × 双查询）⇒ /account 6.65s 慢现实——
    改 Store.first_bar_date 单条 MIN 聚合（语义恒等：跨标的最早 ts = 逐标首行
    最小值）；es = EventStore 时 __getattr__ 透传（事件不改 ts 轴——D184 只缩放
    OHLC）。live_store 缺席（测试无数据面）⇒ None（诚实放行 ⛔ 500）。"""
    import datetime as _dt
    try:
        _start = (_dt.date.fromisoformat(after_iso)
                  + _dt.timedelta(days=1)).isoformat()
    except ValueError:
        return None
    if es is None:
        return None
    return es.first_bar_date("LIVE", _start)


def _profile_for(symbol_id: str):
    """D153：多市场画像路由（D147 注记兑现——server 单画像 CN_A 现状废除）。
    按 symbol 形态路由市场画像：纯数字码（600000/300100）⇒ CN_A；字母码
    （US.AAPL——库内 US 段 US. 前缀形态）⇒ US_EQ。费用/税制/单位/滑点全画像面
    经此路由——⛔ 调用方硬编码单画像（错画像税制应用防线）。"""
    if symbol_id.isdigit():
        from profiles.cn_a import cn_a_profile
        return cn_a_profile()
    from profiles.us_eq import us_eq_profile
    return us_eq_profile()


def _accrue_short_fees(st, as_of: str):
    """D154：融券费 checkpoint 计提（trade 四动作/advance/settle 三入口单源
    ⛔ 三处漂移）——逐 short 画像路由费率（kernel.shorts.accrue_short_fee：
    fee = avg×qty×自然日×rate，计提即扣现金，as_of ≤ 游标幂等）。"""
    from kernel.shorts import accrue_short_fee
    for s in list(st.shorts):
        st = accrue_short_fee(st, s.symbol_id, as_of, _profile_for(s.symbol_id))
    return st


def _accrue_loan_interest(st, as_of: str):
    """D249/MK-04：贷款利息窗口计提 checkpoint（advance/settle 单源 ⛔ 两处
    漂移——_accrue_short_fees 先例镜像）：kernel.loan.accrue_interest_days——
    游标 loan_interest_last_date（borrow 置位 = 游戏日〔apply_borrow as_of〕；
    '' = 窗未起 ⇒ 此处惰性起算 = as_of 零计提〔borrow 时游戏日未起——计息窗
    不可知 ⛔ 假窗〕），days = 自然日窗，单利只对本金（D97），as_of ≤ 游标
    幂等（重复结算/同窗重推进 ⛔ 重复计息——NC-02 重结算幂等同族）。"""
    from dataclasses import replace as _replace
    if st.loan_principal > 0 and not st.loan_interest_last_date:
        st = _replace(st, loan_interest_last_date=as_of)   # 惰性起算（零计提）
    from kernel.loan import accrue_interest_days
    return accrue_interest_days(st, as_of)


def _account_price_for(st):
    """B251/T-02（D158）：无 store 兜底价面 = nav() 同款持久账价
    （last_price ‖ 多仓 cost_basis / 空头 avg_entry）——与同响应 nav() 同基
    ⛔ 撕裂读数（卷 21 雷②）。"""
    def _pf(sym):
        lp = st.price_of(sym)
        if lp is not None:
            return lp
        p = st.pos(sym)
        if p.qty > 0:
            return p.cost_basis
        return st.short(sym).avg_entry_price
    return _pf


def _shorts_price_for(store, st, as_of: str):
    """B251/T-02（D158）：空头价面单源闭包——store = es/live_store（事件季
    覆写价透传）；价 = LIVE 最近 bar close ≤ as_of（停牌缺口取最近收盘；
    无行情兜底 = 多仓 cost_basis / 空头 avg_entry——nav 同款估口径）。
    强平检查（liquidate_shorts）与响应 maintenance_ratio 键同闭包同 cache
    一次取价（卷 21 雷②「两处必须同函数值」——检查后未变/变了都如实）；
    store None ⇒ None（调用方 _account_price_for 兜底）。"""
    from decimal import Decimal as _D
    if store is None:
        return None
    cache: dict = {}
    def _pf(sym):
        if sym not in cache:
            rows = store.read_bars("LIVE", sym, "1900-01-01", as_of)
            if rows:
                cache[sym] = _D(str(rows[-1]["close"]))
            else:
                p = st.pos(sym)
                cache[sym] = p.cost_basis if p.qty > 0 \
                    else st.short(sym).avg_entry_price
        return cache[sym]
    return _pf


def _maintenance_ratio_json(st, price_for):
    """B251/T-02（D158·卷 21 §一）：空头维保比例回包单源——kernel.shorts.
    short_maintenance_ratio 同源直调（⛔ API 层重实现）；账户级标量 ⛔ 塞
    _shorts_view 逐列；空头 0 ⇒ None 原样透传（前端按缺省态渲染 ⛔ "1.00"
    伪数）；money 两位随 kernel 自带（⛔ API 层二轮格式化——逐字等式验收）；
    price_for None ⇒ nav() 同款持久账价兜底。"""
    from kernel.shorts import short_maintenance_ratio
    _pf = price_for if price_for is not None else _account_price_for(st)
    r = short_maintenance_ratio(st, _pf)
    return str(r) if r is not None else None


def _maybe_liquidate_shorts(live_store, st, as_of: str, price_for=None):
    """D158：维保比例不足自动强平空头（advance 唯一 checkpoint——计提/撮合后
    存账前调用；trade 端点 ⛔ 检查——请求驱动 advance 语义 I4）。ratio =
    (cash + Σ 多头 mv)/(Σ 空头 qty × 价) < 1.30 触发全平（恰等不触发——
    loan.check_margin_call 边界对称）；价 = LIVE 最近 bar close（≤ as_of——
    停牌缺口取最近收盘；无行情兜底 = 多仓 cost_basis / 空头 avg_entry——
    nav 同款估口径）；零空头 / live_store 未注入 ⇒ no-op。
    kernel.shorts.liquidate_shorts 单源（费用 COVER 买边——现金透支如实）。
    B251/T-02：price_for 外注共享（advance 主分支与响应 maintenance_ratio
    键同闭包——卷 21 雷②；缺省内部自建 = 既有调用零漂移）。"""
    from kernel.shorts import liquidate_shorts
    if live_store is None or not st.shorts:
        return st, ()
    _pf = price_for if price_for is not None \
        else _shorts_price_for(live_store, st, as_of)
    return liquidate_shorts(st, _pf, _profile_for)


def _bots_turn(con: sqlite3.Connection, live_store, sid: str, adv_day) -> list:
    """D181（B170 游戏系统续期序一）：bot 回合（advance 尾——人类推进后全场
    bot 行动；请求驱动回合 I4/I2 ⛔ 后台自动推进）。信号面 = hist（≤ adv_day-1
    ——G019/D103 次日 open 同款：advance 日 bar 撮合 = 信号日次日成交）；
    last_act_date 逐 bot 幂等闸（同日重复推进 ⛔ 双行动双扣款）；bot 无挂单/
    空头面（策略即时 buy/sell——pending/shorts/强平面 ⛔ 复读——如实省略）。"""
    import datetime as _dt
    from decimal import Decimal as _D
    from kernel.matching import step as kernel_step
    from kernel.types import Bar, OrderIntent, OrderType, Side, Tif
    from api import bots as _bots
    rows = con.execute("SELECT bot_id, strategy, universe, last_act_date"
                       " FROM bots WHERE season_id=?", (sid,)).fetchall()
    out: list = []
    day_iso = adv_day.isoformat()
    prev_iso = (adv_day - _dt.timedelta(days=1)).isoformat()
    for bot_id, strategy, universe_s, last_act in rows:
        if last_act >= day_iso:
            continue                       # 幂等闸（同日 ⛔ 双行动——D181）
        with _player_lock(sid, bot_id):    # D238：per-bot 写锁（两并发 advance 各跑 bot 回合竞态面）
            # NC-03（B242/D248）：锁内抢占式幂等闸——claim 形 UPDATE ...
            # WHERE last_act_date<?：写串行化于 sqlite 单写者（纯 SELECT 重读
            # ⛔ 阻塞等待——每请求独立连接，并发未提交写互不可见），WHERE 判
            # 定即并发提交序；rowcount=0 = 并发先到者已占日 ⇒ 跳过（同日 ⛔
            # 双行动双扣款——卷 10 :28-33）。
            if con.execute(
                    "UPDATE bots SET last_act_date=? WHERE season_id=?"
                    " AND bot_id=? AND last_act_date<?",
                    (day_iso, sid, bot_id, day_iso)).rowcount != 1:
                continue
            universe = json.loads(universe_s)
            st = _load_account(con, sid, bot_id)
            st, _acts = _apply_due_actions(live_store, st, day_iso)
            st = _accrue_short_fees(st, day_iso)
            hist = {sym: [_D(str(r["close"]))
                          for r in live_store.read_bars("LIVE", sym,
                                                        "1900-01-01", prev_iso)]
                    for sym in universe}
            hist = {s: h for s, h in hist.items() if h}   # 无行情符号如实剔（⛔ 虚构价）
            acts = _bots.decide(strategy, sid=sid, bot_id=bot_id, adv_day=day_iso,
                                cash=st.cash,
                                positions={p.symbol_id: p.qty for p in st.positions},
                                hist=hist)
            fills: list = []
            for side, sym, qty in acts:
                if side == "buy":             # 手数取整（lot 整数倍——kernel 拒面预防；
                    _prof = _profile_for(sym)  # D153 画像路由同源 ⛔ 第二套手数表）
                    _seg = ("star" if sym.startswith("688")
                            else "bjb" if sym.startswith(("8", "4", "92"))
                            else "main")
                    _lot = _prof.lot_size_buy
                    for _s, _l in _prof.segment_lots:
                        if _s == _seg:
                            _lot = _l
                            break
                    qty = qty // _lot * _lot
                if qty <= 0:
                    continue                   # 取整后零股 ⇒ 跳过（预算不足如实）
                rows_b = live_store.read_bars("LIVE", sym, day_iso, day_iso)
                if not rows_b:
                    continue                   # 无该日 bar ⇒ 跳过（次日重估——如实）
                r0 = rows_b[0]
                prev_rows = live_store.read_bars("LIVE", sym, "1900-01-01", prev_iso)
                d_lu, d_ld = _derive_seal(live_store, sym,
                                          prev_rows[-1] if prev_rows else None, r0)
                bar = Bar(symbol_id=sym, ts=str(r0["ts"]),
                          open=_D(str(r0["open"])), high=_D(str(r0["high"])),
                          low=_D(str(r0["low"])), close=_D(str(r0["close"])),
                          volume=int(r0["volume"]), halted=bool(r0["halted"]),
                          limit_up=bool(r0["limit_up"]) or d_lu,
                          limit_down=bool(r0["limit_down"]) or d_ld)
                segment = ("star" if sym.startswith("688")
                           else "bjb" if sym.startswith(("8", "4", "92"))
                           else "main")   # O8 板别判定先例 + D114 北交所 bjb
                intent = OrderIntent(
                    order_id=f"bot:{bot_id}:{side}:{sym}:{day_iso}:{qty}",
                    symbol_id=sym,
                    side=Side.BUY if side == "buy" else Side.SELL,
                    type=OrderType.MARKET, qty=qty, tif=Tif.DAY,
                    limit_price=None, stop_price=None)
                res = kernel_step(st, bar, (intent,), _profile_for(sym), segment,
                                  profile_for=_profile_for)   # D157 账户级保证金合并
                st = res.new_state
                fills.extend({"order_id": f.order_id, "qty": f.qty,
                              "price": str(f.price), "costs_total": str(f.costs.total),
                              "symbol_id": sym} for f in res.fills)
            _save_account(con, sid, st, bot_id)
            # NC-03：last_act_date 已由锁内 claim 闸置位（尾部重复 UPDATE 退场）
            out.append({"bot_id": bot_id, "strategy": strategy, "fills": fills,
                        "cash": str(st.cash), "nav": str(st.nav())})
    return out


def _shorts_view(st) -> list:
    """D154：融券空头 JSON 视图（trade 四动作/advance/account 响应共用——
    ⛔ 多处漂移；_pending_view 同族）；金额 money 两位规范（str(ZERO)="0"
    陷阱——与 costs/positions 视图 2dp 一致）。"""
    from kernel.types import money
    return [{"symbol_id": s.symbol_id, "qty": s.qty,
             "avg_entry_price": str(money(s.avg_entry_price)),
             "fee_paid": str(money(s.fee_paid)),
             "fee_last_date": s.fee_last_date} for s in st.shorts]


def _grant_achievement(con: sqlite3.Connection, pid: str, sid: str,
                        ach_id: str) -> bool:
    """D183（B172 游戏系统续期序三）：成就授予（幂等——achievements 表 PK
    (player_id, achievement_id, season_id) INSERT OR IGNORE——同季重复检测
    ⛔ 重复行；achieved_at 服务端权威 I4）；**隐式 mvp-player ⛔ 授予**
    （players 无行 ⇒ return False——无主成就 ⛔ 落行：GET /player 404 面自然
    不可见）；bot 有 players 行（D181）⇒ 照授（真玩家池同族）；B295：guest-
    前缀游客账户 ⛔ 授予（会话级体验账户——成就面仅注册档案）。返回是否新落行。"""
    from api.achievements import ACHIEVEMENTS
    if ach_id not in ACHIEVEMENTS:
        raise ValueError(f"achievement ⛔ {ach_id}（注册表外——D183）")
    if _is_guest(pid):
        return False   # B295：游客账户不发成就（会话级体验账户——⛔ 污染档案面）
    if con.execute("SELECT 1 FROM players WHERE player_id=?",
                   (pid,)).fetchone() is None:
        return False
    import datetime as _dt
    cur = con.execute(
        "INSERT OR IGNORE INTO achievements VALUES (?,?,?,?)",
        (pid, ach_id, sid, _dt.datetime.now(_dt.timezone.utc).isoformat()))
    return cur.rowcount > 0


def _derive_seal(live_store, symbol_id: str, prev_row, cur_row):
    """D152：live 封板标记盘层派生（DB flag 恒 False——ingest ⛔ 置位——G016 二值
    封锁在 live 盘从未生效的补救）。涨停价 = ROUND_HALF_UP(前收 × (1+板位幅率),
    0.01)（A 股四舍五入到分口径）；封板 ⇔ close ≥ 涨停价 / close ≤ 跌停价
    （schema DECIMAL(18,4) 精确无浮点噪）。板位幅率 = profiles.cn_a
    CN_A_BOARD_LIMITS 前缀表（主板 10%/创业板·科创板 20%/北交所 30%）。D155：
    ST 动态段位——主板段位 ∧ ts < CN_A_ST_UNIFY_DATE（2026-07-06 施行——E013）
    ∧ live_store.is_st（正行 st_status 表——缺行 False）⇒ 幅率 0.05
    （CN_A_ST_MAIN_LIMIT_OLD——旧规主板 ST ±5% 补洞；施行日后统一 10%；
    创/科 ST 幅率同板位无 ST 分支）。除权除息日参考价校正 = (前收 − 现金红利)
    / 拆股倍数（同日先派后拆 D125 口径——大额送转除权日 ⛔ 假跌停封锁卖单）；
    参考价 ≤ 0（异常数据）⇒ 不派生。无前收（新股/首日/无行情）⇒ (False, False)
    （上市首日无涨跌幅近似）。D153：US 字母码 ⇒ (False, False)（US 无涨跌幅
    制度——⛔ CN 前缀表误派生封板——±10% 行情误封锁防线）。返回 (limit_up,
    limit_down)。"""
    if not symbol_id.isdigit():
        return False, False
    if prev_row is None:
        return False, False
    from decimal import Decimal as _D, ROUND_HALF_UP as _RHU
    from profiles.cn_a import (CN_A_BOARD_LIMITS, CN_A_MAIN_LIMIT,
                               CN_A_ST_MAIN_LIMIT_OLD, CN_A_ST_UNIFY_DATE)
    ref = _D(str(prev_row["close"]))
    for r in sorted(live_store.read_actions("LIVE", symbol_id, str(cur_row["ts"]),
                                            str(cur_row["ts"])),
                    key=lambda a: str(a[3])):          # DIVIDEND 先 SPLIT 后
        if str(r[3]) == "DIVIDEND" and r[4] is not None:   # ST_HAT_* 行 type-guard 天然跳过（D160）
            ref -= _D(str(r[4]))
        elif str(r[3]) == "SPLIT" and r[5] is not None:
            ref = ref / _D(str(r[5]))
    if ref <= 0:
        return False, False
    lim = CN_A_MAIN_LIMIT
    for pref, v in CN_A_BOARD_LIMITS:
        if symbol_id.startswith(pref):
            lim = v
            break
    # D155：ST 动态段位——主板段位（前缀表未命中 ⇒ lim==主板幅率）∧ 施行日前
    # ∧ is_st（正行表单日查——缺行 False 保守缺省）⇒ 旧规 ±5%。
    if (lim == CN_A_MAIN_LIMIT
            and str(cur_row["ts"]) < CN_A_ST_UNIFY_DATE
            and live_store.is_st("LIVE", symbol_id, str(cur_row["ts"]))):
        lim = CN_A_ST_MAIN_LIMIT_OLD
    up = (ref * (_D(1) + lim)).quantize(_D("0.01"), rounding=_RHU)
    dn = (ref * (_D(1) - lim)).quantize(_D("0.01"), rounding=_RHU)
    close = _D(str(cur_row["close"]))
    return close >= up, close <= dn


def _events_enabled(con: sqlite3.Connection, sid: str) -> bool:
    """D184（B173 游戏系统续期序四）：赛季市场事件闸现读（seasons.
    events_enabled；无行隐式季缺省 0 ⛔ 事件——opt-in 显式开赛面）。"""
    row = con.execute("SELECT events_enabled FROM seasons WHERE season_id=?",
                      (sid,)).fetchone()
    return bool(row[0]) if row is not None else False


def _event_store(con: sqlite3.Connection, live_store, sid: str):
    """D184（B173 游戏系统续期序四）：per-season 事件价格覆写代理——
    events_enabled=1 ⇒ api.events.EventStore 包 live_store（read_bars 唯一
    覆写点——trade/advance/leaderboard/settle 定价面同源；read_actions
    现金流 ⛔ 覆写）；缺省原样透传（既有赛季行为零漂移）；live_store
    None ⇒ None 透传（settle 无 store 兜底语义 D175 同族）。universe =
    list_symbols("LIVE") 现读（题材潮子集面——D181 读面复用）。"""
    if live_store is None:
        return None
    if not _events_enabled(con, sid):
        return live_store
    from api.events import EventStore
    return EventStore(live_store, sid, live_store.list_symbols("LIVE"))


def _ensure_schema(con: sqlite3.Connection) -> None:
    """建表 + 幂等迁移（D103：account_states 加 last_trade_date/last_price——
    D104：加 pending_orders——CREATE TABLE IF NOT EXISTS ⛔ 给已存在表加列——
    PRAGMA table_info 检查 + ALTER）。
    D173：多玩家 rebuild 迁移（一期刀二）——旧形表单列 PK season_id ⛔ ALTER 改
    复合 PK (season_id, player_id) ⇒ rename→重建→搬运→drop 四步（搬运失败 sqlite
    报错诚实上抛 ⛔ 半迁移静默）。旧行 player_id='mvp-player'（MVP_ACCOUNT_ID——
    隐式在籍语义延续；api_models.db 实底 28KB 首请求自动迁移无损）。
    B248/EM-12：崩溃恢复面——原序 RENAME→executescript（隐式 COMMIT）→搬运，若
    RENAME/建表持久后搬运前崩溃 ⇒ 下轮新形表在场 _legacy=False 永不重试，旧账户
    孤儿化（D173 迁移崩溃窗口）。修法：检测改「account_states_legacy 表在场」即
    收口（本轮 RENAME 与历史崩溃残留同路）；搬运 INSERT OR REPLACE（重试幂等）+
    DROP 同一 commit 收口（崩溃任何点位 ⇒ legacy 表仍在 ⇒ 下轮自动续收）。"""
    _pre = con.execute("SELECT 1 FROM sqlite_master WHERE type='table'"
                       " AND name='account_states'").fetchone()
    if _pre is not None:
        _pre_cols = [r[1] for r in con.execute(
            "PRAGMA table_info(account_states)").fetchall()]
        if "player_id" not in _pre_cols:            # 旧形表（D102 单列 PK）
            con.execute("ALTER TABLE account_states"
                        " RENAME TO account_states_legacy")
    con.executescript(_DDL)
    if con.execute("SELECT 1 FROM sqlite_master WHERE type='table'"
                   " AND name='account_states_legacy'").fetchone() is not None:
        # B248/EM-12：legacy 表在场 = 本轮 RENAME 或历史崩溃残留（恢复面同路收口）。
        # B268/P0a（EM-12 列交集恢复——B267 走查实锤）：历史崩溃残留可能是任一
        # 迁移代际形态——生产库实锤「缺列 legacy」（shorts/last_action_date 等
        # ALTER 代列不在场）⇒ 原显式 13 列 SELECT 抛 no such column ⇒
        # _ensure_schema 每调必炸三端点 500 零日志（D272 catch-all 日志同批补）。
        # 修法：目标列 ∩ legacy 实有列照搬 + 缺列补 ''（诚实空值 ⛔ 假装在场；
        # NOT NULL 无 DEFAULT 列硬缺省——交集省列即 IntegrityError 咬出）；
        # INSERT OR REPLACE 幂等（崩溃重试 ⛔ 主键冲突假失败）+ DROP 同 commit
        # 收口不变。
        _lcols = [r[1] for r in con.execute(
            "PRAGMA table_info(account_states_legacy)").fetchall()]
        _want = ["season_id", "account_id", "cash", "positions", "shorts",
                 "loan_principal", "loan_interest_accrued", "last_trade_date",
                 "last_price", "pending_orders", "last_action_date",
                 "loan_interest_last_date", "updated_at"]
        _sel = ", ".join(c if c in _lcols else "''" for c in _want)
        con.execute(
            "INSERT OR REPLACE INTO account_states (season_id, player_id, "
            + ", ".join(_want) + ")"
            + " SELECT season_id, ?, " + _sel
            + " FROM account_states_legacy", (MVP_ACCOUNT_ID,))
        con.execute("DROP TABLE account_states_legacy")
        con.commit()
    cols = [r[1] for r in con.execute("PRAGMA table_info(account_states)").fetchall()]
    if cols and "last_trade_date" not in cols:
        con.execute("ALTER TABLE account_states ADD COLUMN"
                    " last_trade_date TEXT NOT NULL DEFAULT ''")
    if cols and "last_price" not in cols:
        con.execute("ALTER TABLE account_states ADD COLUMN"
                    " last_price TEXT NOT NULL DEFAULT ''")
    if cols and "pending_orders" not in cols:
        con.execute("ALTER TABLE account_states ADD COLUMN"
                    " pending_orders TEXT NOT NULL DEFAULT ''")
    if cols and "last_action_date" not in cols:
        con.execute("ALTER TABLE account_states ADD COLUMN"
                    " last_action_date TEXT NOT NULL DEFAULT ''")   # D147 游标列
    if cols and "shorts" not in cols:
        con.execute("ALTER TABLE account_states ADD COLUMN"
                    " shorts TEXT NOT NULL DEFAULT ''")   # D154 融券空头台账列
    if cols and "loan_interest_last_date" not in cols:
        # D249（B243/MK-04）：account_states 加 loan_interest_last_date（计息
        # 游标——PRAGMA + ALTER 同款 additive 迁移；旧行 '' = 窗未起 ⛔ 假窗）。
        con.execute("ALTER TABLE account_states ADD COLUMN"
                    " loan_interest_last_date TEXT NOT NULL DEFAULT ''")
    _scols = [r[1] for r in con.execute("PRAGMA table_info(seasons)").fetchall()]
    if _scols and "archived_at" not in _scols:
        # D175（B154 二期刀一）：seasons 加 archived_at（归档转移时间戳 I4——
        # PRAGMA 检查 + ALTER 同款迁移——season_results 新表随 _DDL 建零迁移）。
        con.execute("ALTER TABLE seasons ADD COLUMN archived_at TEXT")
    if _scols and "events_enabled" not in _scols:
        # D184（B173 游戏系统续期序四）：seasons 加 events_enabled（市场事件
        # opt-in 闸——open/reopen 落列；缺省 0 既有赛季/证人群零漂移；PRAGMA
        # 检查 + ALTER 同款迁移）。
        con.execute("ALTER TABLE seasons ADD COLUMN"
                    " events_enabled INTEGER NOT NULL DEFAULT 0")
    _rcols = [r[1] for r in con.execute(
        "PRAGMA table_info(season_results)").fetchall()]
    if _rcols and "tier" not in _rcols:
        # D176（B155 三期刀一）：season_results 加 tier/medal（段位/奖牌定版
        # 落表——question 拍板②③；PRAGMA + ALTER 同款 additive 迁移；B155 前
        # 定版行 NULL 如实（⛔ 补评——阈值定版语义：结算时定段落）。
        con.execute("ALTER TABLE season_results ADD COLUMN tier TEXT")
        con.execute("ALTER TABLE season_results ADD COLUMN medal TEXT")
    _pcols = [r[1] for r in con.execute(
        "PRAGMA table_info(players)").fetchall()]
    if _pcols and "owner_username" not in _pcols:
        # D186（B175 登录体系序一）：players 加 owner_username（账号归属列——
        # NULL = 本地档案（拍板③ 保留不迁移 ⛔ 认领）；token 写面归属判定
        # 单点；PRAGMA + ALTER 同款 additive 迁移——既有行 NULL 如实）。
        con.execute("ALTER TABLE players ADD COLUMN owner_username TEXT")


def _joined(con: sqlite3.Connection, sid: str, pid: str) -> bool:
    """D173：入籍闸门——显式玩家须入季（POST /season/{sid}/join 落行）方可交易/
    推进/借贷；缺省玩家 MVP_ACCOUNT_ID 隐式在籍（D172 ② 同族向后兼容——既有证人
    与前端零破坏）。"""
    if pid == MVP_ACCOUNT_ID:
        return True
    return con.execute("SELECT 1 FROM account_states WHERE season_id=?"
                       " AND player_id=?", (sid, pid)).fetchone() is not None


DEFAULT_LIQ_CONFIG_PATH = Path(__file__).resolve().parents[2] / "data" / \
    "liquidation_config.json"


def _read_liq_config(path) -> bool:
    """D104：强平自动还贷开关（用户拍板「做成开关」——data/liquidation_config.json
    {"auto_repay": bool}——gitignored 用户设置——真配置 ⛔ 进版本库）。文件不存在 ⇒
    True 缺省（两融卖券还款专项语义——变现回款全额还贷 ⛔ 吞原有 cash——D104 裁决
    注记可翻案）；解析失败/形态非 bool ⇒ raise（⛔ 静默照收——K016/D101 先例）。"""
    p = Path(path)
    if not p.exists():
        return True
    try:
        cfg = json.loads(p.read_text(encoding="utf-8"))
    except Exception as e:
        raise ValueError(f"liquidation_config ⛔ 解析失败（{e}）")
    v = cfg.get("auto_repay")
    if not isinstance(v, bool):
        raise ValueError("liquidation_config ⛔ auto_repay 非 bool")
    return v


def _settle_account(con: sqlite3.Connection, live_store, liq_config_path,
                    snap: dict, sid: str, pid: str) -> dict:
    """D174（B153 一期刀三）：单账户结算管线（settle 按玩家混合形态的批量/单结算
    两路径共面单源）。管线语义原样搬运（D98/D102/D104/D150/D153/D154——
    ⛔ 重写只重构）：(cursor, 盲盘窗末] 行动到账 → 融券费 checkpoint → 贷款
    单利计提 → 强平检查/完整强平变现。返回 per-账户结果 dict
    （actions_applied/loan/margin_call/liquidation——响应顶层与 players 分组共用）。"""
    st = _load_account(con, sid, pid)
    loan_note = None
    margin_call = None
    liquidation = None
    settle_actions: list = []
    end_ts: str | None = None   # D249/MK-04：计息窗锚（盲盘窗末——无窗/非日期形 = None ⛔ 计息）
    # D150：settle 尾部行动应用（D146 ④——盲盘快照窗口整合）：计息/强平前
    # (cursor, 盲盘窗末] 行动到账——建仓后不再交易直接 settle 的窗内
    # 分红/拆股死线（窗口端 = 盲盘快照 max ts——赛季数据面边界 ⛔ 越季）。
    if snap["blind_bars"] and live_store is not None:
        end_ts = max(str(b["ts"]) for b in snap["blind_bars"])
        # B158 走查发现：盲盘快照 ts = 盲 id（B-xxxx）非日期形——流入
        # read_actions/fromisoformat 即 500（tests 全用日期形 fixture 零覆盖）。
        # 盲 ts 无日历语义 ⇒ 行动/计息窗口整块跳过（⛔ 假窗口应用）。
        import datetime as _dt
        try:
            _dt.date.fromisoformat(end_ts)
        except ValueError:
            end_ts = None
        if end_ts is not None:
            st, settle_actions = _apply_due_actions(live_store, st, end_ts)
            _pre_cash = st.cash
            st = _accrue_short_fees(st, end_ts)    # D154：融券费 checkpoint（计息/强平前）
            if settle_actions or st.cash != _pre_cash:
                _save_account(con, sid, st, pid)   # 无贷款路径原只读——行动/计提落账需持久化
    # D98 二期/D102：settle 贷款利息结算接线（服务端权威计息——D71/D72/D83 同族——
    # ⛔ body 传利息）；强平检查 = check_margin_call（margin_call = 警告字段
    # ⛔ 自动强平执行——完整强平见下）。
    if st.loan_principal + st.loan_interest_accrued > 0:
        from kernel.loan import (apply_repay,
                                 check_margin_call, margin_ratio)
        # D249（B243/MK-04）：flat 一日计提（accrue_interest——D98 旧形）退场——
        # 窗口计提（游标→盲盘窗末——advance 沿途已计部分游标推进 ⛔ 重复计息；
        # 重结算幂等〔G080③ 双计旧形废止——NC-02 重结算幂等同族〕；无窗锚
        # 〔快照空/live_store 未注入/盲 ts 非日期形 B158〕⇒ ⛔ 计息——诚实缺省）。
        st2 = _accrue_loan_interest(st, end_ts) if end_ts else st

        margin_call = check_margin_call(st2)   # D98 收缩注记兑现——检查接线
        if margin_call and live_store is not None:
            # D104 二期：完整强平自动变现（D102 注记兑现——用户拍板：执行价 =
            # live_store 现读最新 bar close；强平 = 账户清算行为非市场撮合——
            # ⛔ 不走 kernel.step 常规交易路径（费用仍复用 compute_costs——G010）
            # ；auto_repay 开关（用户拍板「做成开关」——变现回款专项还贷——
            # ⛔ 吞原有 cash）；强平同时撤销全部挂单（清算语义）；
            # ratio_after 可能仍 < 0.30（深度穿仓态如实暴露 ⛔ 掩盖）。
            from dataclasses import replace as _replace
            from decimal import Decimal as _D
            from kernel.fees import compute_costs
            from kernel.types import Side, money
            st3 = _replace(st2, pending_orders=())   # 强平撤销全部挂单
            sold = []
            proceeds = _D("0")
            for p in sorted(st3.positions, key=lambda x: x.symbol_id):
                if p.qty <= 0:
                    continue
                rows = live_store.read_bars("LIVE", p.symbol_id,
                                            "1900-01-01", "2999-12-31")
                if not rows:
                    continue                   # 无行情 ⇒ 如实跳过（⛔ 假装卖出）
                px = money(_D(str(rows[-1]["close"])))   # 最新 bar close（用户拍板——money D20 精度语义 ⛔ 裸 Decimal str "12.0000"）
                notional = money(px * _D(p.qty))
                costs = compute_costs(notional, p.qty, Side.SELL,
                                      _profile_for(p.symbol_id),
                                      ts=str(rows[-1]["ts"]))   # D153 逐持仓画像路由 + D162 TAF 暂停窗（最新 bar 日上下文）
                proceeds += notional - costs.total
                st3 = st3.with_pos(_replace(p, qty=0, avail_qty=0,
                                            lots=()))  # D148：台账同清（清仓后再买重置起算）
                sold.append({"symbol_id": p.symbol_id, "qty": p.qty,
                             "price": str(px),
                             "costs_total": str(costs.total)})
            st3 = _replace(st3, cash=st3.cash + proceeds)
            auto_repay = _read_liq_config(
                liq_config_path or DEFAULT_LIQ_CONFIG_PATH)
            repaid = None
            if auto_repay and sold:
                pre = st3.cash
                st3 = apply_repay(st3, proceeds)   # 卖券还款专项（利息优先——D97）
                repaid = {"amount": str(pre - st3.cash)}
            _save_account(con, sid, st3, pid)
            margin_call = check_margin_call(st3)   # 强平后重算（如实）
            ratio_after = margin_ratio(st3)
            liquidation = {"triggered": True, "sold": sold,
                           "auto_repay": auto_repay, "repaid": repaid,
                           "ratio_after": str(ratio_after)
                           if ratio_after is not None else None}
            loan_note = {"interest_accrued": str(st3.loan_interest_accrued),
                         "loan_principal": str(st3.loan_principal)}
        else:
            _save_account(con, sid, st2, pid)
            loan_note = {"interest_accrued": str(st2.loan_interest_accrued),
                         "loan_principal": str(st2.loan_principal)}
    return {"actions_applied": settle_actions, "loan": loan_note,
            "margin_call": margin_call, "liquidation": liquidation}


# D176（B155 三期刀一）：段位表（question 拍板②——绝对收益段位：本地多玩家池小
# （2–4 人）相对名次段位退化全员同档 ⇒ 收益率四档；服务面常量——D165 threshold
# family 先例；阈值后改 ⛔ 改历史段位——结算时定段落 season_results 定版语义）。
# return = equity/初始资金 − 1（初始资金 100 万同源 D102——kernel/types.AccountState
# 默认 cash；loan.BORROW_LIMIT 同款锚定先例）。wire 枚举英文 + 前端展示层翻译
# （status 同款先例）：LEGEND 传奇（≥+10%）/ STAR 明星（≥0）/ STEADY 稳健
# （≥−10%）/ APPRENTICE 学徒（<−10% 兜底档）。
_TIERS = (
    (Decimal("0.10"), "LEGEND"),
    (Decimal("0.00"), "STAR"),
    (Decimal("-0.10"), "STEADY"),
)
_TIER_FLOOR = "APPRENTICE"
_INITIAL_CASH = Decimal("1000000")   # = AccountState 默认 cash（D102 同源）
# D176 ③：奖牌 = final_rank 1/2/3 → 金/银/铜（相对竞技面——与绝对段位互补；
# 留档累积进玩家档案 D171 ③——GET /player seasons 定版条目 additive）。
_MEDALS = ("GOLD", "SILVER", "BRONZE")


def _tier_for(equity: Decimal) -> str:
    """D176 ②：equity → 段位（return 降序匹配首档——兜底 APPRENTICE）。"""
    ret = equity / _INITIAL_CASH - Decimal(1)
    for floor, name in _TIERS:
        if ret >= floor:
            return name
    return _TIER_FLOOR


def _medal_for(rank: int) -> "str | None":
    """D176 ③：final_rank → 奖牌（1/2/3 金/银/铜；其余 None ⛔ 人人有奖）。"""
    return _MEDALS[rank - 1] if 1 <= rank <= 3 else None


def _leaderboard_equity(st, live_store):
    """D174（B153 一期刀三）：真玩家池排行度量——equity = nav() − 负债
    （净值 = 总资产 − 贷款本息——杠杆玩家公平口径；nav() 单源 D154 ⛔ 第二套）。
    定价 = live_store 现读最新收盘刷新 last_price（多仓+空头 symbol 集——
    无行情 symbol nav() 成本估兜底 ⛔ 假装定价）；返回 (nav, debt, equity)
    ——money D20 精度语义（展示/排序同源 ⛔ 排序裸 Decimal 漂移）。
    D175（B154 二期刀一）：live_store None 容忍（定版落表复用——持久化
    last_price/nav() 成本估兜底口径——leaderboard 运行时端点 503 闸（D174）
    不变——两语义并行：运行时现算面 + 定版存档面）。"""
    from decimal import Decimal as _D
    from kernel.types import money
    syms = sorted({p.symbol_id for p in st.positions if p.qty > 0}
                  | {s.symbol_id for s in st.shorts if s.qty > 0})
    for sym in syms:
        if live_store is None:
            break                       # D175：定版面无 live_store ⇒ 持久化价/成本估（nav() 兜底）
        rows = live_store.read_bars("LIVE", sym, "1900-01-01", "2999-12-31")
        if rows:
            st = st.with_price(sym, money(_D(str(rows[-1]["close"]))))
    nav = st.nav()
    debt = st.debt()                          # D246：kernel 单源（⛔ 手写第二套）
    return nav, debt, st.equity()             # D246/NC-04：equity 同 kernel 单源


def _pending_view(st) -> list:
    """D104：挂单 JSON 视图（trade/advance/account 响应共用——⛔ 三处漂移）。"""
    return [{"order_id": o.order_id, "symbol_id": o.symbol_id, "side": o.side.value,
             "type": o.type.value, "qty": o.qty, "tif": o.tif.value,
             "limit_price": str(o.limit_price) if o.limit_price is not None else None,
             "stop_price": str(o.stop_price) if o.stop_price is not None else None}
             for o in st.pending_orders]

def _attribution_view(con: sqlite3.Connection, live_store, sid: str, pid: str) -> dict:
    """B271/D275（GP-01 归因上桌第一刀）：玩家季内归因组装——report 模块
    （cost_waterfall/behavior_metrics——G040/G048 物理单源 ⛔ 二套指标计算）
    首次接生产消费方（08 发现#1 零调用方根除——waterfall/behavior 两模块）。
    数据面 = trade_receipts（显式 order_id 交易回执——web 客户端全径）。
    B273/D277（GP-05 归因面扩展）：advance_fills 并源（挂单 advance 成交
    持久面——D267/B261 回执保留语义维持：advance 成交 ⛔ 写回执，本面独立
    并源；响应即弃历史收口）。orders 面 order_id 去重（同 oid 即时+advance
    双源恰一面——behavior traded 按订单条目计，重条目 = 双计）；trades =
    有 fill 回执数 + 非重复 advance order_id 数。历史 advance 成交不可补录
    （表启用前响应即弃——账本如实，口径键如实）。
    组装 = 真 BacktestResult：fills 九费层 CostBreakdown 原值重建（fill_ratio
    additive 落回执，旧行缺键兜底 1——报告模块 ⛔ 消费该位）；orders 面 =
    buy/sell 现货单（D43：OrderIntent 是 symbol/side 唯一显式来源；short/cover
    ⛔ 入处置效应面——融券非「卖盈持亏」现货决策，scope 键如实）；track =
    季内已过交易日（trading_days_since 单源——行为面仅 len 消费〔年化分母
    n_bars〕，nav 位占位 ⛔ 消费）；final_state = _load_account 现态。
    空面：零回执（或全 NULL 崩溃残余）⇒ empty True + 两模块 null——
    ⛔ 假零指标（behavior 空成交 raise 语义保持）。Decimal wire = _json
    default=str（D20）。"""
    from backtest.runner import BacktestResult
    from kernel.types import CostBreakdown, Fill, OrderIntent, OrderType, Side, Tif
    from report.behavior import behavior_metrics
    from report.waterfall import cost_waterfall

    rows = con.execute(
        "SELECT order_id, response FROM trade_receipts"
        " WHERE season_id=? AND player_id=? ORDER BY created_at, order_id",
        (sid, pid)).fetchall()
    fills = []            # (bar_ts, Fill)——全动作成交（成本面真实）
    orders_by_oid: dict = {}   # (bar_ts, OrderIntent)——order_id 去重（B273 双源恰一面）
    costs_by_bar: dict = {}
    trades = 0            # 成交回执数（≥1 fill）+ 非重复 advance order_id 数
    window: list = []     # [first_exec, last_exec] 成交窗（回执+advance 并源）
    receipt_filled_oids: set = set()   # 有 fill 回执 oid（advance 去重计数锚）
    for oid, raw in rows:
        if raw is None:                      # 崩溃 claim 残余——数据未落 ⛔ 计入
            continue
        p = json.loads(raw)
        pfills = p.get("fills") or []
        if not isinstance(pfills, list):
            pfills = []
        if pfills:
            trades += 1
            receipt_filled_oids.add(str(oid))
        ex = str(p.get("exec_date") or "")
        if ex and pfills:      # B273：成交窗由成交定义（零 fill 回执——纯挂单
            # NO_TRIGGER——⛔ 撑宽窗：n_bars 年化分母随动虚增）
            if not window:
                window = [ex, ex]
            else:
                window[0] = min(window[0], ex)
                window[1] = max(window[1], ex)
        for f in pfills:
            costs = CostBreakdown(
                commission=Decimal(str(f.get("commission", "0"))),
                stamp_tax=Decimal(str(f.get("stamp_tax", "0"))),
                transfer_fee=Decimal(str(f.get("transfer_fee", "0"))),
                handling_fee=Decimal(str(f.get("handling_fee", "0"))),
                regulatory_fee=Decimal(str(f.get("regulatory_fee", "0"))),
                sec_fee=Decimal(str(f.get("sec_fee", "0"))),
                finra_taf=Decimal(str(f.get("finra_taf", "0"))),
                spread_cost=Decimal(str(f.get("spread_cost", "0"))),
                impact_cost=Decimal(str(f.get("impact_cost", "0"))))
            fills.append((ex, Fill(order_id=str(f.get("order_id") or oid),
                                   ts=ex, qty=int(f.get("qty") or 0),
                                   price=Decimal(str(f.get("price") or "0")),
                                   fill_ratio=Decimal(str(f.get("fill_ratio", "1"))),
                                   costs=costs,
                                   estimated_costs=bool(f.get("estimated_costs")))))
            costs_by_bar[ex] = costs_by_bar.get(ex, Decimal("0")) \
                + Decimal(str(f.get("costs_total", "0")))
        # orders 面：buy/sell 现货单（qty = Σ该回执 fill——报告 ⛔ 消费意图量）；
        # B273：order_id 去重（同 oid 即时+advance 双源恰一面——重条目双计 traded）
        if p.get("action") in ("buy", "sell"):
            orders_by_oid[str(oid)] = (ex, OrderIntent(
                order_id=str(oid), symbol_id=str(p.get("symbol_id") or ""),
                side=Side.BUY if p["action"] == "buy" else Side.SELL,
                type=OrderType.MARKET,     # 报告 ⛔ 消费（回执无 type 位——占位如实）
                qty=sum(int(f.get("qty") or 0) for f in pfills),
                tif=Tif.DAY))
    # B273/D277（GP-05 归因面扩展）：advance_fills 并源——挂单 advance 成交
    # 持久面（D267 回执保留语义维持：⛔ 写 trade_receipts；历史不可补录）。
    # side/symbol_id = 撮合前挂单快照（写面持久——Fill ⛔ side 补齐）；orders
    # 面仅 buy/sell（D43 spot scope 维持——short/cover ⛔ 处置效应面）。
    adv_rows = con.execute(
        "SELECT adv_day, order_id, symbol_id, side, qty, price, fill_ratio,"
        " costs_total, commission, stamp_tax, transfer_fee, handling_fee,"
        " regulatory_fee, sec_fee, finra_taf, spread_cost, impact_cost,"
        " estimated_costs FROM advance_fills"
        " WHERE season_id=? AND player_id=? ORDER BY adv_day, order_id, price, qty",
        (sid, pid)).fetchall()
    for (a_day, a_oid, a_sym, a_side, a_qty, a_price, a_fr, a_ct,
         a_comm, a_st, a_tf, a_hf, a_rf, a_sf, a_ft, a_sc, a_ic, a_ec) in adv_rows:
        if not window:
            window = [a_day, a_day]
        else:
            window[0] = min(window[0], a_day)
            window[1] = max(window[1], a_day)
        acosts = CostBreakdown(
            commission=Decimal(a_comm), stamp_tax=Decimal(a_st),
            transfer_fee=Decimal(a_tf), handling_fee=Decimal(a_hf),
            regulatory_fee=Decimal(a_rf), sec_fee=Decimal(a_sf),
            finra_taf=Decimal(a_ft), spread_cost=Decimal(a_sc),
            impact_cost=Decimal(a_ic))
        fills.append((a_day, Fill(order_id=str(a_oid), ts=a_day,
                                  qty=int(a_qty), price=Decimal(a_price),
                                  fill_ratio=Decimal(a_fr),
                                  costs=acosts, estimated_costs=bool(a_ec))))
        costs_by_bar[a_day] = costs_by_bar.get(a_day, Decimal("0")) + Decimal(a_ct)
        if str(a_oid) not in receipt_filled_oids:
            trades += 1                          # 非重复 advance order_id（恰计一次）
            receipt_filled_oids.add(str(a_oid))
        if a_side in ("buy", "sell") and str(a_oid) not in orders_by_oid:
            orders_by_oid[str(a_oid)] = (a_day, OrderIntent(
                order_id=str(a_oid), symbol_id=str(a_sym),
                side=Side.BUY if a_side == "buy" else Side.SELL,
                type=OrderType.MARKET,           # 报告 ⛔ 消费（挂单撮合后 = 市价化）
                qty=int(a_qty), tif=Tif.DAY))
    orders = list(orders_by_oid.values())
    if not fills and not orders:
        # 零回执/纯崩溃残余/零决策面：空面诚实（⛔ 假零指标）
        return {"season_id": sid, "player_id": pid, "empty": True,
                "scope": "receipted_trades+advance_fills", "trades": 0,
                "window": None, "n_bars": 0,
                "waterfall": None, "behavior": None}
    st = _load_account(con, sid, pid)
    days = live_store.trading_days_since("LIVE", window[0]) if window else []
    track = [(d, Decimal("0")) for d in days]   # nav 位占位（行为面仅 len——年化分母）
    by_bar = sorted(costs_by_bar.items(), key=lambda kv: kv[0])
    result = BacktestResult(
        track=track, fills=fills, rejects=[],
        costs_total=sum((v for _, v in by_bar), Decimal("0")),
        costs_by_bar=by_bar, orders=orders,
        final_state=st)
    wf = cost_waterfall(result)      # Σby_bar==total 逐位对账（ValueError = 回执面撕裂）
    bh = behavior_metrics(result)    # PGR/PLR/换手 + E017 对照 flag（单源）
    return {"season_id": sid, "player_id": pid, "empty": False,
            "scope": "receipted_trades+advance_fills",  # 数据面口径（回执 + 挂单 advance 成交并源）
            "behavior_scope": "spot",             # 处置效应面 = buy/sell 现货单
            "trades": trades,
            "window": {"first": window[0], "last": window[1]} if window else None,
            "n_bars": len(track),                 # 年化分母（首笔以来交易日数）
            "waterfall": wf, "behavior": bh}


def server_secret() -> str:
    """D55 生产化：secret ⛔ 硬编码（B028 的 demo 值 ⛔ 复用为 API secret）。"""
    s = os.environ.get("MARKETTWIN_SERVER_SECRET", "")
    if not s:
        raise RuntimeError(
            "MARKETTWIN_SERVER_SECRET ⛔ 未设置（D55——secret 来源 = 环境变量，⛔ 硬编码）")
    return s


# ---------------- D186（B175 登录体系序一）：账号鉴权原语 ----------------
USERNAME_RE = re.compile(r"[A-Za-z0-9_-]{3,32}")   # 与 PLAYER_RE 同族（用户名 ⛔ 中文——URL/头安全）
AUTH_TOKEN_TTL_DAYS = 7                            # 会话有效期（I4 服务端权威——expires_at 落库）
_PBKDF2_ITER = 120_000                             # OWASP 2023 ≥ 600k？本地单机档折中 12 万 + per-user salt


def _hash_password(password: str, salt_hex: str) -> str:
    """PBKDF2-HMAC-SHA256（stdlib hashlib——零依赖纪律；⛔ 明文/可逆哈希）。"""
    return hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), bytes.fromhex(salt_hex),
        _PBKDF2_ITER).hex()


def _new_salt_hex() -> str:
    return secrets.token_hex(16)


def _load_snapshot(probes_root: Path, season_id: str) -> dict:
    """probes 扫描 season_id 匹配的快照（MVP 注册口径——生产 = 对象存储/库）；
    ⛔ 服务脏快照（audit.leak_clean + audit.brute_force_guard_clean 必须为 True
    ——I6 服务面防线；B258/V-04：guard 键 ⛔ 只写不查——六审计键缺一 ⛔ 服务）。"""
    for d in sorted(probes_root.glob("*/snapshot.json")):
        try:
            snap = json.loads(d.read_text(encoding="utf-8"))
        except Exception:
            continue
        if snap.get("season_id") == season_id:
            audit_p = d.parent / "audit.json"
            if not audit_p.exists():
                # B258/V-04 连坐收口：无审计 = 未检——快照面无豁免形态
                raise ValueError(
                    f"{d.parent.name} ⛔ 无 audit.json——未检快照 ⛔ 服务（I6/B258）")
            audit = json.loads(audit_p.read_text(encoding="utf-8"))
            # B055 兼容修复：audit 两种形态等价读数（B043 重产版 = 嵌套 leak_scan.clean——
            # 管道产物形态演进，服务面适配 ⛔ 改产物迁就；防线语义不变 = 泄漏扫描必须通过）
            clean = audit.get("leak_clean") is True or \
                audit.get("leak_scan", {}).get("clean") is True
            if not clean:
                raise ValueError(
                    f"{d.parent.name} ⛔ leak_clean≠True——脏快照 ⛔ 服务（I6）")
            # B258/V-04：brute_force_guard_clean 必须为 True——已泄露 secret 暴举
            # 去匿名检测 ⛔ 只写不查（blind_snapshot.py :133 写键、服务面原无消费方）。
            # 双形态等价读数（B055 同款）：top-level（重钥/手戳形）∪ 嵌套 audit
            # （B229 后管道产物形——rep["audit"]["brute_force_guard_clean"]）。
            bf_clean = audit.get("brute_force_guard_clean") is True or \
                (isinstance(audit.get("audit"), dict) and
                 audit["audit"].get("brute_force_guard_clean") is True)
            if not bf_clean:
                raise ValueError(
                    f"{d.parent.name} ⛔ brute_force_guard_clean≠True"
                    f"——暴举未检/破防快照 ⛔ 服务（MK-01/B258）")
            return snap
    raise LookupError(f"season {season_id} ⛔ 无快照")


def _load_synth_snapshot(probes_root: Path, season_id: str) -> dict:
    """D83：SYNTH 盘快照注册口径（probes 扫描——与 _load_snapshot 同构）。合成数据
    ⛔ I6 语义（合成盘无原始 symbol 泄漏概念——audit 不强制）；synth_bars = synth
    生成器产物（pipelines/alpha_scan.py 落盘——演示口径 ⛔ 当实时成分）。"""
    for d in sorted(probes_root.glob("*/synth_snapshot.json")):
        try:
            snap = json.loads(d.read_text(encoding="utf-8"))
        except Exception:
            continue
        if snap.get("season_id") == season_id:
            return snap
    raise LookupError(f"season {season_id} ⛔ 无 SYNTH 快照"
                      f"（synth_snapshot.json——先跑 pipelines/alpha_scan.py）")


def _load_live_scan(probes_root: Path, season_id: str) -> dict:
    """D83：LIVE 盘窗口注册口径（probes 扫描——window + symbols 元数据 ⛔ bars 本体，
    真数据只进 data/）；bars 服务端从 live_store 现读重算（⛔ 读注册文件里的预计算 α）。"""
    for d in sorted(probes_root.glob("*/live_scan.json")):
        try:
            scan = json.loads(d.read_text(encoding="utf-8"))
        except Exception:
            continue
        if scan.get("season_id") == season_id:
            w = scan.get("window")
            if not (isinstance(w, list) and len(w) == 2
                    and isinstance(scan.get("symbols"), list) and scan["symbols"]):
                raise ValueError(
                    f"{d.parent.name} live_scan ⛔ 结构（window[2] + symbols 非空）")
            return scan
    raise LookupError(f"season {season_id} ⛔ 无 live_scan 注册"
                      f"（先跑 pipelines/alpha_scan.py）")


def _backtest_board_arms(dsl, season_id: str, probes_root, live_store,
                         synth_res: dict) -> list:
    """B280/C26④ 刀一：同树三盘对照只读臂（LIVE/SYNTH/BLIND）。
    语义：对照 = 展示读数 ⛔ 记账（ExperimentLedger 只记 SYNTH 主跑——本函数
    ⛔ 触碰账本）/⛔ 成绩/⛔ 折算（GP-02 a 不做——绕开折算争议）。臂独立容错
    （缺席 = absent + note 诚实缺席 ⛔ 假线——三盘曲线 D222/B225 同族）；
    臂失败 ⛔ 主面失败。数据源三件（D83 注册口径同族）：LIVE = live_scan 窗口
    注册 + live_store 现读（rank 重算同构）；SYNTH = 主跑 res 复用（同树同
    数据 ⛔ 二跑）；BLIND = 盲盘快照混淆面（_load_snapshot 审计门 I6——
    leak_clean + brute_force_guard_clean 双键 B258/V-04；树 symbol 无关 ⇒
    混淆面可跑，指标 = 聚合读数 ⛔ 单标的身份信息）。"""
    from experiment.runner import run_backtest

    def _ok(board, res):
        m = res["metrics"]
        return {"board": board, "status": "ok",
                "metrics": {"sharpe": str(m["sharpe"]), "cum_ret": str(m["cum_ret"]),
                            "max_dd": str(m["max_dd"])},
                "n_ts": res["n_ts"], "n_symbols": res["n_symbols"],
                "window": f"{board}:{res['window'][0]}..{res['window'][1]}",
                "note": None}

    def _absent(board, note):
        return {"board": board, "status": "absent", "metrics": None,
                "n_ts": None, "n_symbols": None, "window": None, "note": note}

    # —— SYNTH 臂：主跑 res 复用（单跑 ⛔ 二跑——同树同数据重复执行浪费）——
    synth_arm = _ok("SYNTH", synth_res)
    # —— BLIND 臂：盲盘快照混淆面（I6 审计门）——
    try:
        snap = _load_snapshot(Path(probes_root), season_id)
        blind_bars = snap.get("blind_bars")
        if not isinstance(blind_bars, list) or not blind_bars:
            raise ValueError("盲盘快照 ⛔ 结构（blind_bars 空缺）")
        blind_arm = _ok("BLIND", run_backtest(dsl, blind_bars))
    except LookupError:
        blind_arm = _absent("BLIND", "盲盘快照不可得（前置未跑——对照臂诚实缺席）")
    except ValueError as e:
        blind_arm = _absent("BLIND", f"盲盘对照面不可用：{str(e)[:160]}")
    # —— LIVE 臂：live_scan 窗口注册 + live_store 现读 → 共用 LIVE 物化层（B282/D286
    #     主跑数据面统一——缺格生产面诚实缺席 → 物化在场 + 注记披露；全格面恒等零影响）——
    if live_store is None:
        live_arm = _absent("LIVE", "live_store ⛔ 未注入（LIVE 对照臂需要）")
    else:
        try:
            scan = _load_live_scan(Path(probes_root), season_id)
            # B291/ENG：517 标逐标读 → 单条 IN 查询（rank/影子同源收口）
            rows = live_store.read_bars_many(
                "LIVE", scan["symbols"], scan["window"][0], scan["window"][1])
            bars, mat_note = _live_materialize(rows, scan["symbols"])
            if not bars:
                live_arm = _absent("LIVE", "LIVE 真实盘窗内不足 2 个交易日（诚实缺席）")
            else:
                live_arm = _ok("LIVE", run_backtest(dsl, bars))
                if mat_note:
                    live_arm["note"] = mat_note    # 物化注记（补格/剔除——口径披露）
        except LookupError:
            live_arm = _absent("LIVE", "live_scan 注册不可得（前置未跑——先跑 pipelines/alpha_scan.py）")
        except ValueError as e:
            live_arm = _absent("LIVE", f"LIVE 真实盘 ⛔ {str(e)[:160]}")
    # 展示列序：LIVE/SYNTH/BLIND（对照卡列序——三盘曲线同序）
    return [live_arm, synth_arm, blind_arm]


def _live_materialize(rows, expected_symbols) -> tuple:
    """B282/D286：LIVE 物化层（三面共用——boards LIVE 臂 / rank live_alpha / 影子
    账户；B281 影子私有层提升共用——主跑数据面统一）。生产 LIVE 盘缺格实锤
    （D284 ④）：注册窗 517 标的全部 <25 行（停牌 = 缺行非 halted 标志行）⇒
    原始行直喂 run_backtest/_recompute_metrics 必缺格。物化语义 = 真实行情
    feed 同族：轴 = 窗内实际 ts 并集（⛔ 发明日历）；universe = 轴首日有价
    标的（首日无价/全窗无行剔除——上市晚/长期停牌，诚实计数入 note）；
    停牌/缺行/非正价日 close = 前收补格（DSL 见 0 收益——⛔ 假信号；非正价
    D247/EM-09 同族防御）。返回 (bars, note)——bars = {symbol_id, ts, close}
    严格网格行（全格面 = 恒等变换——三面读数零影响）；窗内 <2 ts ⇒
    ([], None)（pending/缺席归一——调用方判定）。"""
    tss = sorted({str(r["ts"]) for r in rows})
    if len(tss) < 2:
        return [], None
    first = tss[0]
    px: dict = {}
    for r in rows:
        s, t = str(r["symbol_id"]), str(r["ts"])
        c = r["close"]
        px.setdefault(s, {})[t] = float(c) if isinstance(c, (int, float)) \
            else float(str(c))
    universe = sorted(s for s in px if px[s].get(first, 0.0) > 0.0)
    dropped = sorted((set(px) | {str(s) for s in expected_symbols})
                     - set(universe))
    bars: list = []
    filled = 0
    for s in universe:
        last = px[s][first]
        for t in tss:
            if px[s].get(t, 0.0) > 0.0:
                last = px[s][t]
            else:
                filled += 1    # 缺行/非正价 ⇒ 前收补格（0 收益段）
            bars.append({"symbol_id": s, "ts": t, "close": last})
    notes: list = []
    if filled:
        notes.append(f"停牌/缺行日按前收盘补格（{filled} 格）")
    if dropped:
        shown = "、".join(dropped[:5]) + ("…" if len(dropped) > 5 else "")
        notes.append(f"窗首日无价标的剔除 {len(dropped)} 个（{shown}）")
    return bars, ("；".join(notes) if notes else None)


def _shadow_view(con: sqlite3.Connection, sid: str, pid: str,
                 live_store, probes_root) -> dict:
    """B281/C26④ 刀二（方案 A 拍板）：LIVE 影子账户视图（读时重算——游戏日同步）。
    语义：注册策略挂「上场影子」——评估窗 = [live_scan 窗起, min(窗末, 玩家
    游戏日)]（游戏日 = account_states.last_action_date 单源——'' = 首动作前）；
    推进/交易 ⇒ 影子多走一天（W10 推进可见变化兑现）；游戏日超窗末 ⇒ cap 窗末
    （窗末封口——note 诚实披露）。读时重算 ⛔ 增量状态（rank D83 同构）；数据面
    = _live_materialize 共用 LIVE 物化层（B282/D286 三面共用——影子行为零变）。⛔ 记账（试验台账零涉——源级负锚
    G181 ③）/⛔ 成绩/⛔ 折算（GP-02 a 不做）。status：none = 未注册 / pending = 窗未足
    （游戏日未起/未到窗起/<2 交易日）/ ok = 可算 / absent = 数据面不可用
    （诚实缺席 ⛔ 假线——三盘曲线 D222 同族）。"""
    st = _load_account(con, sid, pid)
    view = {"season_id": sid, "player_id": pid, "registered": False,
            "status": "none", "dsl_json": None, "tree_hash": None,
            "registered_at": None, "as_of": st.last_action_date,
            "window": None, "metrics": None, "n_ts": None,
            "n_symbols": None, "note": None}
    row = con.execute("SELECT dsl_json, tree_hash, registered_at"
                      " FROM shadow_registrations"
                      " WHERE season_id=? AND player_id=?",
                      (sid, pid)).fetchone()
    if row is None:
        return view
    view.update(registered=True, tree_hash=row[1], registered_at=row[2])
    try:
        tree = json.loads(row[0])
    except Exception:
        view.update(status="absent",
                    note="注册树解析失败（注册行损坏——诚实缺席）")
        return view
    view["dsl_json"] = row[0]
    game_day = st.last_action_date
    if not game_day:
        view.update(status="pending",
                    note="游戏日未起（首笔交易/推进后影子开算——注册即挂影）")
        return view
    if live_store is None:
        view.update(status="absent",
                    note="live_store ⛔ 未注入（影子 LIVE 面需要）")
        return view
    try:
        scan = _load_live_scan(Path(probes_root), sid)
    except LookupError:
        view.update(status="absent",
                    note="live_scan 注册不可得（先跑 pipelines/alpha_scan.py）")
        return view
    except ValueError as e:
        view.update(status="absent", note=f"live_scan ⛔ {str(e)[:160]}")
        return view
    w0, w1 = str(scan["window"][0]), str(scan["window"][1])
    if game_day < w0:   # ISO 日期串比较（ts/scan/last_action_date 均 YYYY-MM-DD）
        view.update(status="pending",
                    note=f"游戏日 {game_day} 未到 LIVE 扫描窗起点 {w0}（推进后开算）")
        return view
    end = w1 if game_day > w1 else game_day    # 窗末封口（游戏日超窗末 ⇒ cap）
    # B291/ENG：517 标逐标读 → 单条 IN 查询（影子现读随游戏日伸长反复调用）
    rows = live_store.read_bars_many("LIVE", scan["symbols"], w0, end)
    bars, mat_note = _live_materialize(rows, scan["symbols"])
    if not bars:
        view.update(status="pending",
                    note="窗内不足 2 个交易日（继续推进后开算）")
        return view
    from experiment.runner import run_backtest
    try:
        res = run_backtest(tree, bars)
    except ValueError as e:
        view.update(status="absent", note=f"影子 LIVE 面 ⛔ {str(e)[:160]}")
        return view
    m = res["metrics"]
    notes: list = []
    if mat_note:
        notes.append(mat_note)
    if game_day > w1:
        notes.append(f"窗末封口（游戏日 {game_day} 超扫描窗末 {w1}——cap 窗末）")
    view.update(status="ok",
                window=f"LIVE:{res['window'][0]}..{res['window'][1]}",
                metrics={"sharpe": str(m["sharpe"]), "cum_ret": str(m["cum_ret"]),
                         "max_dd": str(m["max_dd"])},
                n_ts=res["n_ts"], n_symbols=res["n_symbols"],
                note="；".join(notes) if notes else None)
    return view


def _load_manual_readings(probes_root: Path, season_id: str) -> dict:
    """B144：闸门现读注册口径（D163 服务端注入 audit 现读 ⛔ 硬编码——说明书 = 存档审计面
    公开，⛔ D83 rank 式运行时重算——两语义有意并行）；⛔ 目录名特判（b037 teaching-demo
    硬编码先例反面——键形判别扫描）：sharpe_synth_audit（α 扫描形态——audit 顶层 float）+
    settle_sharpe（赛季 e2e 形态——settle.sharpe 字符串→float）。任一缺 ⇒ ValueError
    （路由层 404——前置管道未跑）。"""
    readings: dict = {}
    for d in sorted(probes_root.glob("*/audit.json")):
        try:
            audit = json.loads(d.read_text(encoding="utf-8"))
        except Exception:
            continue
        if audit.get("season_id") != season_id:
            continue
        if isinstance(audit.get("sharpe_synth_audit"), (int, float)):
            readings["sharpe_synth_audit"] = float(audit["sharpe_synth_audit"])
        settle = audit.get("settle")
        if isinstance(settle, dict) and "sharpe" in settle:
            readings["settle_sharpe"] = float(str(settle["sharpe"]))
    missing = [k for k in ("sharpe_synth_audit", "settle_sharpe") if k not in readings]
    if missing:
        raise ValueError(
            f"season {season_id} 闸门读数 ⛔ 缺 {missing}"
            f"（先跑 pipelines/alpha_scan.py + season e2e settle）")
    return readings


def _recompute_metrics(blind_bars):
    """D71 服务端重算：等权组合日收益 → sharpe/cum_ret/max_dd。
    「收益序列 → metrics」段 = experiment.metrics 物理单源（D164——B147 用户拍板并源
    ⛔ 第二套口径）；bars → 等权收益段 = 服务面语义保留（B033 season_e2e._metrics 同构
    ——历史件；数据源 = BLIND 混淆面快照（I6 服务面——rand_id ⛔ 原始 symbol；
    等权收益对 rand_id 排序不敏感））。"""
    import numpy as np
    from experiment.metrics import metrics_from_returns
    tss = sorted({str(b["ts"]) for b in blind_bars})
    syms = sorted({str(b["symbol_id"]) for b in blind_bars})
    tp = {t: i for i, t in enumerate(tss)}
    sp = {s: j for j, s in enumerate(syms)}
    px = np.full((len(tss), len(syms)), np.nan)
    for b in blind_bars:
        px[tp[str(b["ts"])], sp[str(b["symbol_id"])]] = float(b["close"])
    if np.isnan(px).any():
        raise ValueError("快照 ⛔ 缺格（每 symbol×ts 必须齐——重算前提）")
    R = px[1:] / px[:-1] - 1.0
    r = R.mean(axis=1)                                   # 等权组合日收益
    return metrics_from_returns(r)


def _recompute_percentile(blind_bars):
    """D72 服务端重算：BLIND 盘演示池分位（主策略等权 + 4 随机权重基准——B033 season_e2e
    池语义同构 ⛔ 另立第二套口径；seed 固定 33000+k 可复现）。Decimal 原生 round 4。"""
    import numpy as np
    from decimal import Decimal as _D
    tss = sorted({str(b["ts"]) for b in blind_bars})
    syms = sorted({str(b["symbol_id"]) for b in blind_bars})
    tp = {t: i for i, t in enumerate(tss)}
    sp = {s: j for j, s in enumerate(syms)}
    px = np.full((len(tss), len(syms)), np.nan)
    for b in blind_bars:
        px[tp[str(b["ts"])], sp[str(b["symbol_id"])]] = float(b["close"])
    if np.isnan(px).any():
        raise ValueError("快照 ⛔ 缺格（每 symbol×ts 必须齐——重算前提）")
    R = px[1:] / px[:-1] - 1.0

    def sharpe_of(w):
        r = R @ (np.asarray(w) / len(w))
        sd = float(r.std())
        return float(r.mean() / sd * np.sqrt(len(r))) if sd > 0 else 0.0

    main = sharpe_of(np.ones(px.shape[1]))
    bench = [sharpe_of(np.random.default_rng(33000 + k).uniform(0.2, 1.8, px.shape[1]))
             for k in range(4)]
    below = sum(1 for v in bench if v < main)
    pct = below / len(bench) if bench else 1.0
    return _D(str(round(min(max(pct, 0.0), 1.0), 4)))


def _log_internal_error(route: str) -> None:
    """B268/D272（B267 走查 P0a 附刀）：HTTP 兜底 catch-all 500 落痕——
    stderr 全栈 + 路由 tag（⛔ 栈入响应体——对客户端仍归一 {"error":"internal"}，
    AP-03 语义零漂移；仅服务端侧留痕可诊断）。原伤：EM-12 恢复面对缺列
    legacy 表抛 no such column ⇒ 三端点每调必 500 且零日志（黑盒无从定位）。"""
    sys.stderr.write(f"[mt-500 {route}] {traceback.format_exc()}\n")


def make_handler(*, probes_root: Path, db_path: Path, secret: str, live_store=None,
                 liq_config_path=None, experiments_path=None):
    """工厂（证人注入 tmp 零外部依赖——⛔ 证人读 data//probes 实物）。
    live_store = LIVE 盘只读 Store（D83——rank 端点 live_alpha 服务端重算数据源；
    None ⇒ rank 503——生产 main() 注入 market.duckdb，⛔ rank 走无 live_store 实例）。
    liq_config_path = 强平自动还贷开关配置（D104——None ⇒ DEFAULT_LIQ_CONFIG_PATH——
    证人 tmp 注入 ⛔ 全局副作用——D101 config_path 先例）。
    experiments_path = 试验账本 sqlite（G036——B147 回测记账落账；None ⇒
    db_path 同目录 experiments.sqlite 派生：生产 main() db_path=data/ ⇒
    data/experiments.sqlite = ledger.py 头注默认口径；证人 tmp db_path ⇒
    同 tmp 派生 ⛔ 读 data/ 实物）。"""
    _experiments_path = Path(experiments_path) if experiments_path is not None \
        else Path(db_path).parent / "experiments.sqlite"
    # D209（B203/W2）：rank 按季缓存——分位三输入（BLIND 快照/synth/live_scan）皆赛季
    # 静态注册面，与玩家无关 ⇒ 首查全量重算（实测 13-14.5s——live_scan 逐标的 read_bars
    # 主导），结果进程内缓存，复查即时。失效口径：进程生命周期内不自动失效——重产注册
    # 快照须重启服务方见新值（本地 MVP 演示可接受，G105 注记）；sid 键隔离跨季。
    _rank_cache: dict[str, dict] = {}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):        # ⛔ secret 进日志（MVP 静默访问日志）
            pass

        def _json(self, code: int, obj: dict):
            body = json.dumps(obj, ensure_ascii=False, default=str).encode()
            # B288/ENG：客户端提前断开（导航/超时 abort——B283 run4 六条
            # ConnectionAbortedError 实录）⇒ 写响应必抛；原实现让异常逃到
            # do_GET 兜底再写 500 ⇒ 二次异常 + 双 traceback 日志噪声（会
            # 淹没真错）。写面异常属传输层终态（对端已走）——静默收口。
            try:
                self.send_response(code)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                # D73 CORS（MVP 本地演示口径——⛔ 生产 CORS 策略随 M4 收紧：白名单 origin/凭证语义）
                self.send_header("Access-Control-Allow-Origin", "*")
                self.end_headers()
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionAbortedError, ConnectionResetError):
                pass   # 对端已断开——⛔ 级联 500

        def do_OPTIONS(self):
            # D73 CORS 预检：跨源 POST 的 X-Server-Secret/X-Auth-Token/Content-Type 头需预检放行
            # （D186/B175：+X-Auth-Token——登录态 token 头跨源写面需要；
            # B295：+X-Guest-Token——游客会话写面头；漏放行 ⇒ 浏览器 fetch 直接
            # 拒发（玩家面误读「服务端没启动」——G127⑦ 行为臂实锤））
            self.send_response(204)
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers",
                             "Content-Type, X-Server-Secret, X-Auth-Token, X-Guest-Token")
            self.send_header("Content-Length", "0")
            self.end_headers()

        def _check_secret(self) -> bool:
            return self.headers.get("X-Server-Secret", "") == secret

        def _session_user(self, con: sqlite3.Connection) -> "str | None":
            """D186（B175 登录体系序一）：X-Auth-Token → 会话用户名（过期/无效/缺头
            ⇒ None——⛔ 区分错误码：调用方按语境归一 401/403）。过期行顺手 DELETE
            （惰性清扫——请求驱动 I4 同族）。"""
            tok = self.headers.get("X-Auth-Token", "")
            if not tok:
                return None
            import datetime as _dt
            row = con.execute("SELECT username, expires_at FROM auth_sessions"
                              " WHERE token=?", (tok,)).fetchone()
            if row is None:
                return None
            try:
                exp = _dt.datetime.fromisoformat(row[1])
            except ValueError:
                return None
            now = _dt.datetime.now(_dt.timezone.utc)
            if exp.tzinfo is None:
                exp = exp.replace(tzinfo=_dt.timezone.utc)
            if exp < now:
                con.execute("DELETE FROM auth_sessions WHERE token=?", (tok,))
                con.commit()
                return None
            return str(row[0])

        def _auth_write(self, con: sqlite3.Connection, pid: str) -> bool:
            """D186 玩家写面鉴权（拍板②「玩家操作免 secret」）：① X-Server-Secret
            （管理员/本地全权——既有证人零破坏向后兼容）或 ② X-Auth-Token 会话
            拥有该玩家（players.owner_username == 会话用户——token 自建档案）。
            MVP 缺省玩家/旧本地档案（owner NULL）仅 ① 路可达（拍板③ ⛔ 认领）。
            D191（B183 恢复先玩后注册）：游客臂置顶——pid = MVP_ACCOUNT_ID
            （公共演示账户）写面免鉴权直过（本地单机绑定 127.0.0.1 + 共享演示
            语义；三路人走查实锤 B175 后「欢迎语承诺能玩、实测 401」漏斗断裂）；
            管理面（open/settle/archive/bots）走 _check_secret 独立闸 ⛔ 受影响；
            注册保留字防线（server.py register 路由）⛔ 劫持缺省玩家面依旧 400；
            成就授予（_grant_achievement players 无行 ⇒ False）⇒ 游客成交 ⛔ 领
            成就——「注册才算数」语义自洽。B295：第三路 = X-Guest-Token 游客会话
            （令牌匹配本人 pid——游客独立账户写面；⛔ 跨游客/伪造/过期）。"""
            if pid == MVP_ACCOUNT_ID:
                return True
            # B295/D295：游客臂——X-Guest-Token 匹配本人 pid 才放行（会话级账户；
            # 跨游客/伪造/过期 token ⇒ 落空 401——⛔ 沾光他人账户；guest ⛔ 认领
            # 注册账户（owner NULL 非 token 路），注册账户 token ⛔ 写游客 pid）。
            gtok = self.headers.get("X-Guest-Token", "")
            if gtok:
                gpid = _guest_player(con, gtok)
                if gpid is not None and gpid == pid:
                    return True
            if self._check_secret():
                return True
            user = self._session_user(con)
            if user is None:
                return False
            prow = con.execute("SELECT owner_username FROM players"
                               " WHERE player_id=?", (pid,)).fetchone()
            return prow is not None and prow[0] == user

        def _auth_progression(self) -> bool:
            """D193（B188 D13 落地）：进阶动作（rank/backtest）免管理口令——
            用户拍板「都免口令（按用户注册后的开户市场账户为准，而不是口令）」。
            鉴权 = ① X-Server-Secret（管理员/本地全权——既有证人零破坏向后兼容）
            或 ② X-Auth-Token 有效会话（注册账户登录态——开户账户口径）。
            游客（无账户无口令）⇒ False（D191「注册才算数」同族——进阶动作 =
            注册后内容）；管理面（open/settle/archive/bots）走 _check_secret
            独立闸 ⛔ 受影响——token ⛔ 沾光管理权；ml/experiment 端点已在
            D13 延伸面（B195/D200 拍板「同免口令：登录 token 也可用」——
            secret 闸改走本闸，游客/伪 token 仍 401）。"""
            if self._check_secret():
                return True
            con = _sqlite_connect(db_path)
            try:
                _ensure_schema(con)   # 分支惯例同构（auth_sessions 首触可存在）
                return self._session_user(con) is not None
            finally:
                con.close()

        def do_GET(self):
            parts = [p for p in self.path.split("/") if p]
            try:
                if not parts:
                    # B174/D185：根路由友好提示——用户浏览器直访 API 端口原裸
                    # {"error": "not found"}（实测困惑「这是什么」）。本服务 =
                    # 纯 JSON API（⛔ 界面托管——web 静态面独立于 apps/web），
                    # 根路由回服务自述 + 界面入口 + 路由样例（⛔ secret——
                    # 观测面公开语义，health 同款 D102 先例）。
                    return self._json(200, {
                        "service": "markettwin-api", "mvp": True,
                        "hint": "纯 JSON API——本端口无界面；游戏界面请开 web 客户端"
                                " apps/web/index.html?src=api&port=<本端口>",
                        "routes_sample": ["GET /health", "GET /data/health",
                                          "GET /seasons", "GET /season/default",
                                          "GET /season/<sid>", "GET /data/index/<board>/<days>"],
                        "routes_doc": "work/01-产品技术文档.md §5（路由清单；完整判定以本文件 dispatch 源码为准——B300/GW-05）",
                    })
                if parts == ["health"]:
                    return self._json(200, {"ok": True, "service": "markettwin-api",
                                            "mvp": True})
                if parts == ["auth", "me"]:
                    # D186（B175 登录体系序一）：登录身份现读（X-Auth-Token 闸——
                    # ⛔ secret 替代：并行双鉴权面；档案面 = owner 归属行现读）。
                    con = _sqlite_connect(db_path)
                    _ensure_schema(con)
                    user = self._session_user(con)
                    if user is None:
                        con.close()
                        return self._json(401, {"error": "⛔ 未登录/会话过期"
                                                 "（X-Auth-Token——先 POST /auth/login）"})
                    arow = con.execute("SELECT created_at FROM accounts"
                                       " WHERE username=?", (user,)).fetchone()
                    profs = con.execute(
                        "SELECT player_id, display_name, created_at FROM players"
                        " WHERE owner_username=? ORDER BY created_at",
                        (user,)).fetchall()
                    con.close()
                    return self._json(200, {
                        "username": user,
                        "created_at": arow[0] if arow else None,
                        "profiles": [{"player_id": r[0], "display_name": r[1],
                                      "created_at": r[2]} for r in profs]})
                if parts == ["data", "health"]:
                    # B166（差距③序二刀一）：数据健康读端点——docs/02 §七 屏 3
                    # 「数据健康页」（M1 优先级——「第 3 屏 M1 就要有」）。
                    # 数据面 = live_store 每源聚合现读（source_id × board：条数/
                    # 标的数/min-max ts + freshness 三值分布——I5 列现读）——
                    # 「每源状态灯/新鲜度」实底；配额余量/故障转移日志 = ⛔ 数据
                    # 未持久化——诚实缺省 ⛔ 假数据（D10）。
                    # ⛔ secret——health/snapshot 同款公开语义（只读观测面——
                    # D102 GET 先例）。
                    if live_store is None:
                        return self._json(503, {"error": "live_store ⛔ 未注入"
                                                 "（数据健康需要——rank D83 同族）"})
                    import datetime as _dt
                    return self._json(200, {"ok": True, "service": "markettwin-api",
                                            "generated_at": _dt.datetime.now(
                                                _dt.timezone.utc).isoformat(),
                                            "sources": live_store.source_health()})
                if parts == ["data", "quotes"]:
                    # B190/D195（游戏外壳批二·交易台标的点选）：LIVE 可交易标的
                    # 最新行情读面（每标的最新一根 + 前收——点选列表「代码/最新价/
                    # 涨跌」实底；「股票代码还要自己找」痛点收口）。⛔ secret——
                    # data/health 同款公开只读语义；live_store None ⇒ 503（同族）。
                    if live_store is None:
                        return self._json(503, {"error": "live_store ⛔ 未注入"
                                                 "（行情点选需要）"})
                    import datetime as _qdt
                    return self._json(200, {"ok": True, "service": "markettwin-api",
                                            "generated_at": _qdt.datetime.now(
                                                _qdt.timezone.utc).isoformat(),
                                            "quotes": live_store.latest_quotes("LIVE")})
                if (len(parts) == 4 and parts[0] == "data" and parts[1] == "bars"):
                    # B193/D198（游戏外壳批三·核心循环一屏）：单标的最近 N 根 bar
                    # 公开读面（交易台行情速览卡迷你 K 线实底——「来回切换麻烦的
                    # 要死」痛点：行情/下单/持仓/推进同屏闭环）。days 走纯路径段
                    # （⛔ query 解析器——teaching/level/{n} 三段先例）；⛔ secret
                    # （data/quotes 同款公开只读语义）；board 锁 LIVE（SYNTH/BLIND
                    # ⛔ 泄）；未知标的 404（⛔ 空 200 假面）。
                    if live_store is None:
                        return self._json(503, {"error": "live_store ⛔ 未注入"
                                                 "（行情图需要）"})
                    sym = parts[2]
                    if not re.fullmatch(r"[0-9A-Za-z._-]{1,16}", sym):
                        return self._json(400, {"error": "股票代码格式 ⛔"
                                                 "（仅字母/数字/._-，1-16 位）"})
                    if not parts[3].isdigit() or not 1 <= int(parts[3]) <= 250:
                        return self._json(400, {"error": "天数 ⛔ 非法"
                                                 "（1-250 整数）"})
                    bars = live_store.recent_bars("LIVE", sym, int(parts[3]))
                    if not bars:
                        return self._json(404, {"error": f"标的 {sym} ⛔ LIVE 无行情"
                                                 "数据（不在可交易列表——先跑数据管道）"})
                    import datetime as _bdt
                    return self._json(200, {"ok": True, "service": "markettwin-api",
                                            "generated_at": _bdt.datetime.now(
                                                _bdt.timezone.utc).isoformat(),
                                            "symbol_id": sym, "days": int(parts[3]),
                                            "bars": bars})
                if (len(parts) == 4 and parts[0] == "data" and parts[1] == "index"):
                    # B215/D222（三盘叠图）：board 全标的每日等权均价公开读面（总览落差区
                    # 三盘对照曲线实底——C26②「三盘对照乐趣」第一刀）。days 纯路径段
                    # 1-250（bars 同款）；⛔ secret（公开只读语义——data/quotes 同族）；
                    # board 三值白名单；BLIND 等权均价 = 全池聚合统计（与盲盘揭示面全池
                    # 聚均线同族——⛔ 单标的身份信息，I6 不泄）；空盘 ⇒ 200 空列表
                    # （诚实——盘存在只是无数据，⛔ 404 假面）。
                    if live_store is None:
                        return self._json(503, {"error": "live_store ⛔ 未注入"
                                                 "（三盘叠图需要）"})
                    board = parts[2].upper()
                    if board not in ("LIVE", "SYNTH", "BLIND"):
                        return self._json(400, {"error": "board ⛔ 非法"
                                                 "（LIVE/SYNTH/BLIND 三值）"})
                    if not parts[3].isdigit() or not 1 <= int(parts[3]) <= 250:
                        return self._json(400, {"error": "天数 ⛔ 非法"
                                                 "（1-250 整数）"})
                    import datetime as _bdt
                    pts = live_store.equal_weight_index(board, int(parts[3]))
                    return self._json(200, {"ok": True, "service": "markettwin-api",
                                            "generated_at": _bdt.datetime.now(
                                                _bdt.timezone.utc).isoformat(),
                                            "board": board, "days": int(parts[3]),
                                            "points": pts})
                if parts == ["probes", "teaching-demo"]:
                    # B041/D68：教学关演示审计只读端点（摘要口径——⛔ 真数据；先跑 pipelines/teaching_demo.py）
                    audit_p = Path(probes_root) / "b037-teaching-demo" / "audit.json"
                    if not audit_p.exists():
                        return self._json(404, {"error": "teaching-demo audit ⛔ 无（先跑 pipelines/teaching_demo.py）"})
                    return self._json(200, json.loads(audit_p.read_text(encoding="utf-8")))
                if parts == ["teaching", "levels"]:
                    # B178/D188 教学互动化：关卡元数据列表（公开面 ⛔ secret——
                    # health 同款 D102 观测语义；进度 = 客户端 localStorage——
                    # 服务端零库表零会话）。
                    from api.teaching import list_levels
                    return self._json(200, {"levels": list_levels()})
                if len(parts) == 3 and parts[0] == "teaching" and parts[1] == "level":
                    # B178/D188：单关公开面（场景 + 选项——⛔ 答案/讲解：
                    # level_payload 私键全过滤；未知关 404）。
                    from api.teaching import level_payload
                    if not parts[2].isdigit():
                        return self._json(400, {"error": "关卡号 ⛔ 非数字"})
                    payload = level_payload(int(parts[2]))
                    if payload is None:
                        return self._json(404, {"error": f"关卡 {parts[2]} ⛔ 不存在（1-15 链）"})
                    return self._json(200, payload)
                if len(parts) == 4 and parts[0] == "teaching" and parts[1] == "quest":
                    # D190（B181 第一局任务链）：真实流程引导状态现读（公开面 ⛔
                    # secret——teaching 同族；完成态 = 真实库派生 ⛔ 打卡制：
                    # registered = players 行 / joined = account_states 行 /
                    # first_trade = achievements 落账 / loan_principal = 账户
                    # 贷款本金——四事实现读入纯函数 teaching.quest_status；
                    # 未注册/未入季 = 全未完成事实如实（⛔ 400——引导面要的就是
                    # 「先去做」状态）。D191（B183）：注册闸——游客
                    # （mvp-player）写面开放后 account_states 可有行但 players
                    # 永无行（保留字 ⛔ 注册）⇒ 单 account_states 谓词会把游客
                    # 成交误判 Q1 完成——注册 ∧ 入季双事实才算（passed 取合取）。
                    # B270/P2①：两事实分传——evidence 三态拆分（尚未注册/已注册
                    # 未入季/已注册并入季——B267 走查实锤合并串对刚注册者困惑）。
                    sid, pid = parts[2], parts[3]
                    if not SEASON_RE.fullmatch(sid):
                        return self._json(400, {"error": "season_id ⛔ 格式（SYYYYQN）"})
                    if not PLAYER_RE.fullmatch(pid):
                        return self._json(400, {"error": "player_id ⛔ 格式（1-32 位字母数字_-）"})
                    from decimal import Decimal as _D
                    from api.teaching import quest_status
                    con = _sqlite_connect(db_path)
                    _ensure_schema(con)
                    _row = con.execute(
                        "SELECT loan_principal FROM account_states"
                        " WHERE season_id=? AND player_id=?", (sid, pid)).fetchone()
                    _reg = con.execute("SELECT 1 FROM players WHERE player_id=?",
                                       (pid,)).fetchone() is not None
                    ft = con.execute(
                        "SELECT 1 FROM achievements WHERE player_id=?"
                        " AND achievement_id='first_trade' AND season_id=?",
                        (pid, sid)).fetchone() is not None
                    # B270/P2①：registered/joined 两事实分传入纯函数（quest_status
                    # 三态 evidence 拆分——「尚未注册」vs「已注册未入季」分立）；
                    # passed = registered ∧ joined（D191 语义不变——游客 ⛔ 冒充）。
                    qs = quest_status(registered=_reg,
                                      joined=_row is not None,
                                      first_trade=ft,
                                      loan_principal=_D(_row[0]) if _row is not None
                                      else _D(0))
                    con.close()
                    return self._json(200, {"season_id": sid, "player_id": pid,
                                            "quests": qs})
                if len(parts) == 3 and parts[0] == "season" and parts[2] == "snapshot":
                    sid = parts[1]
                    if not SEASON_RE.fullmatch(sid):
                        return self._json(400, {"error": "season_id ⛔ 格式（SYYYYQN）"})
                    try:
                        snap = _load_snapshot(Path(probes_root), sid)
                    except LookupError as e:
                        return self._json(404, {"error": str(e)})
                    except ValueError as e:
                        return self._json(503, {"error": str(e)})
                    return self._json(200, snap)
                if len(parts) in (3, 4) and parts[0] == "season" \
                        and parts[2] == "account":
                    # D102 一期：账户状态读端点（⛔ secret——快照同款公开语义——前端面板
                    # 数据源升级预留——nav/强平仪表 ⛔ 假接线注记延续）。
                    # D173：len==4 = /season/{sid}/account/{player_id} 路径形
                    # （reveal/{n} 先例）；len==3 = 缺省玩家（MVP 向后兼容零漂移）。
                    sid = parts[1]
                    if not SEASON_RE.fullmatch(sid):
                        return self._json(400, {"error": "season_id ⛔ 格式（SYYYYQN）"})
                    pid = parts[3] if len(parts) == 4 else MVP_ACCOUNT_ID
                    if len(parts) == 4 and not PLAYER_RE.fullmatch(pid):
                        return self._json(400, {"error": "player_id ⛔ 格式（1-32 位字母数字_-）"})
                    con = _sqlite_connect(db_path)
                    _ensure_schema(con)
                    st = _load_account(con, sid, pid)
                    # B297/D297（B285 观察项①）：账户净值按「我的游戏日」盯市——
                    # 原实现只沿用上次成交/推进留下的 last_price，前端却标注「按
                    # 游戏日定价」（持仓当日无动作时实为旧价）。现对全部多头/空头
                    # 取 ≤ last_action_date 最近收盘（事件季 es 同源；无行情 ⇒
                    # 成本/开仓价兜底）。live_store 缺席/游标为空 ⇒ 持久账价并
                    # 如实回传 LAST_KNOWN（⛔ 假称 GAME_DAY_CLOSE）。
                    _es_acct = _event_store(con, live_store, sid)
                    _st_view = st
                    _pricing_basis = "LAST_KNOWN"
                    if st.last_action_date and live_store is not None:
                        _pf_acct = _shorts_price_for(
                            _es_acct, st, st.last_action_date)
                        _syms_acct = sorted(
                            {p.symbol_id for p in st.positions if p.qty > 0}
                            | {s.symbol_id for s in st.shorts if s.qty > 0})
                        for _sym in _syms_acct:
                            _st_view = _st_view.with_price(_sym, _pf_acct(_sym))
                        _pricing_basis = "GAME_DAY_CLOSE"
                    from kernel.loan import margin_ratio
                    _ratio = margin_ratio(_st_view)       # D106：服务端权威（前端 ⛔ 重算净值口径）
                    from kernel.shorts import short_margin_used
                    _smu = short_margin_used(_st_view, _profile_for)   # D154：逐 short 画像路由
                    # B251/T-02（D158·卷 21 §一）：空头维保比例（130% 线仪表数据源
                    # ——advance 强平检查同款价面：es 最近收盘 ≤ 账户游戏前沿
                    # last_action_date（trade/advance 双入口 _apply_due_actions
                    # 游标无条件推进〔:275/:292〕= 引擎已行至日——advance 响应
                    # 同串 ⛔ "2999" 未来价泄漏/⛔ last_trade_date 无成交不推进
                    # 〔B251 实测 11.00≠6.87 撕裂〕；空头 0 ⇒ None 透传；验收
                    # 「引擎单源三方一致」kernel/UI/教学）。
                    _es_acct = _event_store(con, live_store, sid)
                    _smr = _maintenance_ratio_json(
                        _st_view, _shorts_price_for(_es_acct, st, st.last_action_date))
                    con.close()
                    return self._json(200, {
                        "season_id": sid, "player_id": pid,
                        "account_id": st.account_id,
                        "cash": str(st.cash),
                        "positions": [{"symbol_id": p.symbol_id, "qty": p.qty,
                                       "avail_qty": p.avail_qty,   # B226/卷12 G-04：T+1 可卖真值 additive——与 /trade 回执面同键同源（kernel 持久账现读，⛔ 前端派生第二套）
                                       "cost_basis": str(p.cost_basis)}
                                      for p in st.positions],
                        "shorts": _shorts_view(st),             # D154 空头视图
                        "short_margin_used": str(_smu),         # D154 保证金占用仪表
                        "maintenance_ratio": _smr,              # B251/T-02：维保比例仪表（空头 0 ⇒ None）
                        "loan_principal": str(st.loan_principal),
                        "loan_interest_accrued": str(st.loan_interest_accrued),
                         "pending_orders": _pending_view(st),
                         "last_action_date": st.last_action_date,   # B275/走查 UX 伤：游戏进度游标 additive（'' = 首动作前——前端缺省信号日据此锚定，⛔ 与 LIVE max 脱节致首单跳日 400）
                         "next_trade_day": _next_bar_day(_es_acct, live_store,
                                                         st.last_action_date),   # B275：游标后全市场首个有 bar 交易日（None = 首动作前/前沿外——推进缺省日权威源）
                         "margin_ratio": str(_ratio) if _ratio is not None else None,
                         "pricing_basis": _pricing_basis,   # B297：GAME_DAY_CLOSE / LAST_KNOWN 诚实标注
                         "pricing_as_of": st.last_action_date or None,
                         "nav": str(_st_view.nav()),
                          "debt": str(_st_view.debt()),     # D246/NC-04：负债合计 additive
                          "equity": str(_st_view.equity())})   # D246/NC-04：净值 = nav − 负债（展示面与 leaderboard 同口径——借入 ⛔ 虚增）
                if len(parts) in (3, 4) and parts[0] == "season" \
                        and parts[2] == "shadow":
                    # B281/C26④ 刀二（方案 A）：影子账户读端点（⛔ secret——account
                    # 同款公开读面 D102 GET 先例；路径形 D173 len==4——缺省 MVP
                    # 向后兼容）。读时重算（_shadow_view——评估窗随游戏日伸长，
                    # W10 推进可见变化；rank D83 同构 ⛔ 增量状态）；数据面缺口
                    # = status/note 诚实降级（pending/absent）⛔ 假线。
                    sid = parts[1]
                    if not SEASON_RE.fullmatch(sid):
                        return self._json(400, {"error": "season_id ⛔ 格式（SYYYYQN）"})
                    pid = parts[3] if len(parts) == 4 else MVP_ACCOUNT_ID
                    if len(parts) == 4 and not PLAYER_RE.fullmatch(pid):
                        return self._json(400, {"error": "player_id ⛔ 格式（1-32 位字母数字_-）"})
                    con = _sqlite_connect(db_path)
                    _ensure_schema(con)
                    v = _shadow_view(con, sid, pid, live_store, probes_root)
                    con.close()
                    return self._json(200, v)
                if len(parts) in (3, 4) and parts[0] == "season" \
                        and parts[2] == "loan":

                     # D100 四期（D96 兑现）：贷款状态读端点（⛔ secret——快照同款公开语义）；
                    # **D102 改造：数据源 = account_states（loans 表退役——⛔ 双写漂移——
                    # D102 裁决：读写全改 account_states，loans 表结构保留历史兼容 ⛔ 读写）**；
                    # 强平仪表 ⛔ 假接线注记延续（真接线 = D102 GET /account——前端升级留四期后）。
                    # D173：len==4 = /season/{sid}/loan/{player_id} 路径形（len==3 缺省 MVP）。
                    from kernel.loan import DAILY_RATE   # ⛔ 分支作用域陷阱（B070 body 同族）
                    sid = parts[1]
                    if not SEASON_RE.fullmatch(sid):
                        return self._json(400, {"error": "season_id ⛔ 格式（SYYYYQN）"})
                    pid = parts[3] if len(parts) == 4 else MVP_ACCOUNT_ID
                    if len(parts) == 4 and not PLAYER_RE.fullmatch(pid):
                        return self._json(400, {"error": "player_id ⛔ 格式（1-32 位字母数字_-）"})
                    con = _sqlite_connect(db_path)
                    _ensure_schema(con)
                    st = _load_account(con, sid, pid)
                    con.close()
                    return self._json(200, {"season_id": sid, "player_id": pid,
                                            "loan_principal": str(st.loan_principal),
                                            "interest_accrued": str(st.loan_interest_accrued),
                                            "daily_rate": str(DAILY_RATE),
                                            "updated_at": None})   # D102：实时视图（无独立 updated_at）
                if len(parts) == 3 and parts[0] == "season" and parts[2] == "status":
                    # D172：赛季状态读端点（⛔ secret——account/loan 同款公开语义；
                    # 四期 P11 状态卡数据源预留——无行 = RUNNING 视图（D172 ②））。
                    sid = parts[1]
                    if not SEASON_RE.fullmatch(sid):
                        return self._json(400, {"error": "season_id ⛔ 格式（SYYYYQN）"})
                    con = _sqlite_connect(db_path)
                    _ensure_schema(con)
                    row = con.execute("SELECT status, opened_at, settled_at"
                                      " FROM seasons WHERE season_id=?",
                                      (sid,)).fetchone()
                    con.close()
                    return self._json(200, {
                        "season_id": sid,
                        "status": str(row[0]) if row is not None else "RUNNING",
                        "opened_at": row[1] if row is not None else None,
                        "settled_at": row[2] if row is not None else None})
                if len(parts) == 3 and parts[0] == "season" and parts[2] == "players":
                    # D173（B152 一期刀二）：入季名单读端点（⛔ secret——status 同款
                    # 公开语义；四期 P11 玩家列表数据源预留）。名单 = 显式注册玩家
                    # （players ⋈ account_states 内连——隐式缺省玩家 mvp-player 无
                    # players 行 ⛔ 列出——名单语义 = 注册玩家）。
                    sid = parts[1]
                    if not SEASON_RE.fullmatch(sid):
                        return self._json(400, {"error": "season_id ⛔ 格式（SYYYYQN）"})
                    con = _sqlite_connect(db_path)
                    _ensure_schema(con)
                    rows = con.execute(
                        "SELECT a.player_id, p.display_name FROM account_states a"
                        " JOIN players p ON p.player_id = a.player_id"
                        " WHERE a.season_id=? AND a.player_id NOT LIKE 'guest-%'"
                        " ORDER BY a.player_id",
                        (sid,)).fetchall()
                    con.close()
                    return self._json(200, {"season_id": sid,
                                            "players": [{"player_id": r[0],
                                                         "display_name": r[1]}
                                                        for r in rows]})
                if len(parts) == 3 and parts[0] == "season" and parts[2] == "leaderboard":
                    # D174（B153 一期刀三）：真玩家池排行读端点（⛔ secret——status/
                    # players 同款公开语义；四期 P11 排行榜数据源预留）。D171 ②
                    # rank 面升级真玩家池语义——现 /rank 演示池口径（G044–G047 +
                    # 前端 panels）⛔ 不动（additive 双语义并行）；池 = players ⋈
                    # account_states 内连（仅显式注册玩家——隐式缺省玩家 mvp-player
                    # 无 players 行 ⛔ 列——MVP_ACCOUNT_ID 废止方向 D171 ②）；
                    # 度量 = equity = nav() − 负债（_leaderboard_equity 单源——
                    # live_store 现读最新收盘定价；无 live_store 503 诚实——
                    # rank 同族）；排序 = equity 降序 + 平局 player_id 字典序
                    # （I2 确定性先例）；读面 ⛔ 闸（SETTLED 后仍可读——最终名次
                    # 语义——D172 读面宽松写面闸族）。
                    sid = parts[1]
                    if not SEASON_RE.fullmatch(sid):
                        return self._json(400, {"error": "season_id ⛔ 格式（SYYYYQN）"})
                    if live_store is None:
                        return self._json(503, {"error": "live_store ⛔ 未注入"
                                                 "（D174——leaderboard 现读定价需要）"})
                    con = _sqlite_connect(db_path)
                    _ensure_schema(con)
                    # D184（B173 序四）：事件季估值面覆写（events_enabled=1 ⇒
                    # es——最新收盘事件价；缺省原样透传零漂移）。
                    es = _event_store(con, live_store, sid)
                    # B274/D278（GP-06 备选「bot 影子名次」）：entries additive
                    # is_bot 旗标（bots.is_system_bot 单源判别——运行时榜含 bot
                    # 语义 D174/D182 有意不变；FE 放榜面据此渲染 AI 影子行
                    # ——SETTLED 终榜 = 定版名次（人类）+ bot 影子对照行）。
                    from api import bots as _bots
                    rows = con.execute(
                        "SELECT a.player_id, p.display_name FROM account_states a"
                        " JOIN players p ON p.player_id = a.player_id"
                        " WHERE a.season_id=? AND a.player_id NOT LIKE 'guest-%'"
                        " ORDER BY a.player_id",
                        (sid,)).fetchall()
                    entries = []
                    for r in rows:
                        st = _load_account(con, sid, r[0])
                        nav, debt, equity = _leaderboard_equity(st, es)
                        entries.append({"player_id": r[0], "display_name": r[1],
                                        "nav": nav, "debt": debt,
                                        "equity": equity,
                                        "is_bot": _bots.is_system_bot(r[0])})
                    con.close()
                    entries.sort(key=lambda e: (-e["equity"], e["player_id"]))
                    return self._json(200, {
                        "season_id": sid, "count": len(entries),
                        "entries": [{"rank": i + 1, "player_id": e["player_id"],
                                     "display_name": e["display_name"],
                                     "nav": str(e["nav"]), "debt": str(e["debt"]),
                                     "equity": str(e["equity"]),
                                     "is_bot": e["is_bot"]}
                                     for i, e in enumerate(entries)],
                        "pricing": "定价 = 最新收盘价现读（无行情标的按持仓成本估值）"})
                if len(parts) == 3 and parts[0] == "season" and parts[2] == "report":
                    # D176（B155 三期刀一）：结算成绩单读端点（⛔ secret——
                    # leaderboard/status 同款公开语义；四期 P11 成绩单数据源
                    # 预留）——定版镜像聚合面：赛季元信息 + 逐玩家 rank/tier/
                    # medal/equity/return + 段位分布计数；return = equity/初始
                    # 资金 − 1（Decimal str D20——nav/debt 面同款 wire 语义）；
                    # 仅定版后可读（RUNNING/无行隐式 RUNNING 拒 400 成绩单闸门
                    # ——单结算 ⛔ 定版 D175 ③ 同族 ⛔ 假成绩单）；读面 ⛾ 闸
                    # （ARCHIVED 后仍可读——历史可查 D175 同族）；B155 前定版行
                    # tier NULL 如实缺键（⛔ 补评——阈值定版语义）。
                    sid = parts[1]
                    if not SEASON_RE.fullmatch(sid):
                        return self._json(400, {"error": "season_id ⛔ 格式（SYYYYQN）"})
                    con = _sqlite_connect(db_path)
                    _ensure_schema(con)
                    srow = con.execute(
                        "SELECT status, opened_at, settled_at, archived_at"
                        " FROM seasons WHERE season_id=?", (sid,)).fetchone()
                    if srow is None or srow[0] not in ("SETTLED", "ARCHIVED"):
                        con.close()
                        return self._json(400, {"error":
                            "season RUNNING——成绩单闸门（仅定版后可读）"})
                    rows = con.execute(
                        "SELECT r.player_id, p.display_name, r.final_rank,"
                        " r.equity, r.tier, r.medal FROM season_results r"
                        " JOIN players p ON p.player_id = r.player_id"
                        " WHERE r.season_id=?"
                        " ORDER BY r.final_rank, r.player_id",
                        (sid,)).fetchall()
                    con.close()
                    tiers: dict = {}
                    entries = []
                    for r in rows:
                        _ret = Decimal(r[3]) / _INITIAL_CASH - Decimal(1)
                        e = {"rank": r[2], "player_id": r[0],
                             "display_name": r[1], "equity": r[3],
                             "return": str(_ret)}
                        if r[4] is not None:   # B155 前定版行 NULL 如实缺键
                            e["tier"] = r[4]
                            tiers[r[4]] = tiers.get(r[4], 0) + 1
                        if r[5] is not None:
                            e["medal"] = r[5]
                        entries.append(e)
                    return self._json(200, {
                        "season_id": sid, "status": srow[0],
                        "opened_at": srow[1], "settled_at": srow[2],
                        "archived_at": srow[3], "count": len(entries),
                        "tiers": tiers, "entries": entries})
                if len(parts) in (3, 4) and parts[0] == "season" \
                        and parts[2] == "attribution":
                    # B271/D275（GP-01 归因上桌第一刀）：玩家季内归因读端点
                    # （⛔ secret——account/leaderboard 同款公开语义；
                    # len==4 = /season/{sid}/attribution/{player_id} 路径形——
                    # account 先例；len==3 = 缺省玩家 MVP 向后兼容零漂移）。
                    # 归因 = 把玩家自己的成交回执（trade_receipts）交给
                    # report 模块（cost_waterfall/behavior_metrics 单源——
                    # ⛔ API 层二套指标）；gap 三盘归因 ⛔ 本端点（需同策略
                    # 三盘 α——玩家级数据结构性缺席，08 发现原文建议的
                    # 两段分解条留 build_report_page settle 工件面）。
                    sid = parts[1]
                    if not SEASON_RE.fullmatch(sid):
                        return self._json(400, {"error": "season_id ⛔ 格式（SYYYYQN）"})
                    pid = parts[3] if len(parts) == 4 else MVP_ACCOUNT_ID
                    if len(parts) == 4 and not PLAYER_RE.fullmatch(pid):
                        return self._json(400, {"error": "player_id ⛔ 格式（1-32 位字母数字_-）"})
                    if live_store is None:      # 年化分母交易日单源依赖（诚实缺省 ⛔ 假日历）
                        return self._json(503, {"error": "行情数据源未接（归因不可用）"})
                    con = _sqlite_connect(db_path)
                    _ensure_schema(con)
                    try:
                        view = _attribution_view(con, live_store, sid, pid)
                    except ValueError as e:     # 瀑布对账撕裂（D40）——回执面故障如实上抛
                        con.close()
                        return self._json(500, {"error": str(e)})
                    con.close()
                    return self._json(200, view)
                if len(parts) == 2 and parts[0] == "season" \
                        and parts[1] == "default":
                    # D14 选项 c（B195/D200 拍板落地）：缺省赛季服务端权威推导——
                    # web api 模式缺省 SEASON 的唯一权威源（api.ts resolveSeason
                    # boot 首步调用；URL ?season= 显式优先——本端点只在无显式
                    # 参数时被触达）。推导序：① seasons 表 status='RUNNING' 行 ⇒
                    # opened_at DESC（平局 season_id DESC——I2 确定性）取最新 →
                    # ② 无 RUNNING 行 ⇒ season_id DESC 取最新任意态（赛季表
                    # 非空即有缺省——定版/归档季亦可续玩历史面）→ ③ 空表 ⇒
                    # 404 诚实（⛔ 虚构 S2026Q1——旧硬编码缺省语义废止；客户端
                    # 自会兜底回退）。⛔ secret——status/seasons 同款公开读语义；
                    # 「default」非 SEASON_RE sid——纯字面分支 ⛔ 与
                    # /season/{sid}/... 系列冲突（len==2 各归各）。
                    con = _sqlite_connect(db_path)
                    _ensure_schema(con)
                    # B295：推导序单源抽出（_pick_default_season——游客会话缺省季同源）
                    picked = _pick_default_season(con)
                    con.close()
                    if picked is None:
                        return self._json(404, {"error": "赛季表为空——无缺省赛季"
                                                 "可推导（先开赛或以 ?season= "
                                                 "显式指定）"})
                    return self._json(200, {"season_id": picked[0],
                                            "status": picked[1],
                                            "source": picked[2]})
                if len(parts) == 1 and parts[0] == "seasons":
                    # D175（B154 二期刀一）：赛季列表读端点（⛔ secret——status/
                    # players 同款公开语义；四期 P11 历史赛季列表数据源预留）——
                    # 历史赛季可查（缺口 c）：seasons 全量（season_id 字典序 I2）+
                    # 入季数/定版数计数（子查询现读——定版数 > 0 ⇔ 已批量结算
                    # 定版 D175 拍板③）；仅显式落行季（无行隐式 RUNNING D172 ②
                    # 不在列表——未受状态机管如实 ⛔ 虚构行）。
                    con = _sqlite_connect(db_path)
                    _ensure_schema(con)
                    # B270/P2④：入季数与名单/排行/定版同口径（players ⋈
                    # account_states 内连——隐式缺省玩家 mvp-player 演示行 ⛔ 计入；
                    # B267 走查实锤：console 入季数 8 vs 名单/排行 7 差一——原
                    # COUNT(account_states) 把游客演示行计入）。
                    rows = con.execute(
                        "SELECT s.season_id, s.status, s.opened_at, s.settled_at,"
                        " s.archived_at,"
                        " (SELECT COUNT(*) FROM account_states a"
                        "  JOIN players p ON p.player_id = a.player_id"
                        "  WHERE a.season_id = s.season_id"
                        "  AND a.player_id NOT LIKE 'guest-%'),"
                        " (SELECT COUNT(*) FROM season_results r"
                        "  WHERE r.season_id = s.season_id)"
                        " FROM seasons s ORDER BY s.season_id").fetchall()
                    con.close()
                    return self._json(200, {"count": len(rows),
                                            "seasons": [
                        {"season_id": r[0], "status": r[1], "opened_at": r[2],
                         "settled_at": r[3], "archived_at": r[4],
                         "player_count": r[5], "results_count": r[6]}
                        for r in rows]})
                if len(parts) == 2 and parts[0] == "player":
                    # D173（B152 一期刀二）：玩家档案读端点（⛔ secret——status 同款
                    # 公开语义；四期 P11 玩家注册/切换数据源预留）——入季赛季 =
                    # account_states 现读（player_id 跨赛季全量）。
                    pid = parts[1]
                    if not PLAYER_RE.fullmatch(pid):
                        return self._json(400, {"error": "player_id ⛔ 格式（1-32 位字母数字_-）"})
                    con = _sqlite_connect(db_path)
                    _ensure_schema(con)
                    row = con.execute("SELECT display_name, created_at FROM players"
                                      " WHERE player_id=?", (pid,)).fetchone()
                    if row is None:
                        con.close()
                        return self._json(404, {"error": f"player ⛔ 未注册：{pid}"})
                    # D175（B154 二期刀一）：档案战绩跨季累积（缺口 c）——per-季
                    # 状态（无行 = RUNNING D172 ②）+ 定版战绩现读（season_results
                    # 定版镜像 D175 拍板③：rank/equity——rank = 定版名次 int、
                    # equity = Decimal str D20；未定版季 results_frozen=False
                    # 如实 ⛔ 假名次；live_store ⛔ 依赖——定版面现读存档）。
                    seasons = []
                    for r in con.execute(
                            "SELECT season_id, account_id FROM account_states"
                            " WHERE player_id=? ORDER BY season_id",
                            (pid,)).fetchall():
                        srow = con.execute("SELECT status FROM seasons"
                                           " WHERE season_id=?", (r[0],)).fetchone()
                        frozen = con.execute(
                            "SELECT final_rank, equity, tier, medal"
                            " FROM season_results"
                            " WHERE season_id=? AND player_id=?",
                            (r[0], pid)).fetchone()
                        entry = {"season_id": r[0], "account_id": r[1],
                                 "status": srow[0] if srow is not None else "RUNNING"}
                        if frozen is not None:
                            entry["rank"] = frozen[0]
                            entry["equity"] = frozen[1]
                            # D176（B155 三期刀一）：档案段位/奖牌留档（additive
                            # ——D171 ③ 奖牌留档累积进玩家档案）；B155 前定版行
                            # NULL 如实缺键（⛔ 补评——阈值定版语义）。
                            if frozen[2] is not None:
                                entry["tier"] = frozen[2]
                            if frozen[3] is not None:
                                entry["medal"] = frozen[3]
                            entry["results_frozen"] = True
                        else:
                            entry["results_frozen"] = False
                        seasons.append(entry)
                    # D183（B172 游戏系统续期序三）：档案成就展示——跨季全集
                    # （achievements 现读倒序：achieved_at DESC + season_id +
                    # achievement_id I2 确定性；名称 = api.achievements 注册表
                    # 单源现读 ⛔ server 第二套文案）；达成时刻留档语义（事件
                    # 驱动落账 ⛔ 读面现算）。
                    from api.achievements import ACHIEVEMENTS
                    achievements = [
                        {"achievement_id": r[0],
                         "name": ACHIEVEMENTS[r[0]][0],
                         "season_id": r[1], "achieved_at": r[2]}
                        for r in con.execute(
                            "SELECT achievement_id, season_id, achieved_at"
                            " FROM achievements WHERE player_id=?"
                            " ORDER BY achieved_at DESC, season_id,"
                            " achievement_id", (pid,)).fetchall()]
                    con.close()
                    return self._json(200, {"player_id": pid, "display_name": row[0],
                                            "created_at": row[1], "seasons": seasons,
                                            "achievements": achievements})
                if len(parts) == 3 and parts[0] == "season" and parts[2] == "manual":
                    # B144 赛季运营二期：生成器说明书端点（docs/02 屏 9 / docs/05 §4——赛季存档
                    # 公开面）。基准/oracle 服务端现算（SYNTH 盘面 ⛔ BLIND 快照——说明书 =
                    # 生成器面公开语义）；闸门读数 = audit 现读注入（D163 ⛔ 硬编码）；threshold =
                    # 服务面常量正式接线（D165——⛔ manual.py 魔法数默认）；dividends = [现读差]
                    # 单玩家 MVP（audit 演示策略 = 唯一注册玩家——E110 先例口径）。
                    sid = parts[1]
                    if not SEASON_RE.fullmatch(sid):
                        return self._json(400, {"error": "season_id ⛔ 格式（SYYYYQN）"})
                    try:
                        snap = _load_synth_snapshot(Path(probes_root), sid)
                        readings = _load_manual_readings(Path(probes_root), sid)
                    except (LookupError, ValueError) as e:
                        return self._json(404, {"error": str(e)})
                    from season.manual import build_generator_manual
                    manual = build_generator_manual(
                        snap["synth_bars"], season_id=sid,
                        generator_family=GENERATOR_FAMILY,
                        noise_floor=None,
                        dividends=[readings["sharpe_synth_audit"] - readings["settle_sharpe"]],
                        threshold=GENERATOR_DIVIDEND_THRESHOLD,
                        gate_readings=readings)
                    return self._json(200, manual)
                if len(parts) == 4 and parts[0] == "season" and parts[2] == "ml" \
                        and parts[3] == "dataset":
                    # B179（T2 Pyodide 档）：ML 训练数据集端点（公开读面 ⛔ secret——
                    # manual/snapshot 同款 D102 观测语义；数据面 = SYNTH 快照 ⛔ BLIND/LIVE
                    # ——D168 同族）。行 = ts/symbol_id/close/volume + 金丝雀 f_aux_07
                    # （docs/07 §6.2 中性名陷阱列——真实世界 t 时刻 ⛔ 可知；误用即
                    # 未来信息实锤 ⇒ 成绩作废——实验提交面静态扫描 + 客户端置换自检双拦）。
                    sid = parts[1]
                    if not SEASON_RE.fullmatch(sid):
                        return self._json(400, {"error": "season_id ⛔ 格式（SYYYYQN）"})
                    try:
                        snap = _load_synth_snapshot(Path(probes_root), sid)
                    except LookupError as e:
                        return self._json(404, {"error": str(e)})
                    except ValueError as e:
                        return self._json(404, {"error": str(e)})
                    from api.ml_lab import build_ml_dataset
                    try:
                        ds = build_ml_dataset(snap["synth_bars"])
                    except ValueError as e:
                        return self._json(503, {"error": f"synth 快照 ⛔ {str(e)[:160]}"})
                    return self._json(200, {
                        "season_id": sid,
                        "n_ts": ds["n_ts"], "n_symbols": ds["n_symbols"],
                        "window": f"SYNTH:{ds['window'][0]}..{ds['window'][1]}",
                        "columns": ["ts", "symbol_id", "close", "volume", ds["canary"]],
                        "rows": ds["rows"],
                        "note": "行含中性名陷阱列（误用即未来信息——成绩作废）；"
                                "正式成绩只认服务端重跑（模型只输出信号）"})
                if (len(parts) == 4 and parts[0] == "season" and parts[2] == "reveal"
                        and parts[3].isdigit()):
                    sid = parts[1]
                    if not SEASON_RE.fullmatch(sid):
                        return self._json(400, {"error": "season_id ⛔ 格式（SYYYYQN）"})
                    from season.reveal import reveal_schedule
                    n = int(parts[3])
                    if not 1 <= n <= 250:
                        return self._json(400, {"error": "n ⛔ ∉ [1,250]"})
                    return self._json(200, {"season_id": sid, "schedule": reveal_schedule(sid, n)})
                return self._json(404, {"error": "not found"})
            except Exception as e:                       # ⛔ 栈泄漏（内部错误归一 500）
                _log_internal_error(f"GET {self.path}")   # B268/D272：黑盒 500 落痕（栈归 stderr ⛔ 响应体）
                return self._json(500, {"error": "internal"})

        def do_POST(self):
            # B235/AP-03（D241）：do_POST 兜底 catch-all——路由体任一未捕获异常
            # 归一 500 JSON（do_GET 归一 500 同构）——⛔ 断连黑盒化（异常冒泡
            # socketserver ⇒ 打栈 stderr 后连接重置——客户端无任何 HTTP 响应；
            # 实害面：SQLite database is locked（AP-09）/positions JSON 反解失败/
            # _read_liq_config 解析失败 raise/未来新抛点——AP-02 改判出口 + DS-03 +
            # MK-13 三条异常链同批收口〔top5 队列④〕；用户输入面抛点归一 400
            # 另修〔freeze experiment_N——本批〕——内错（500）/外输（400）两分面）。
            try:
                n = int(self.headers.get("Content-Length", "0") or 0)
            except ValueError:
                n = 0
            raw_body = self.rfile.read(n) if n else b""   # 先消费 body（⛔ 未读即响应 ⇒ 连接重置）
            try:
                return self._do_post_route(raw_body)
            except Exception:
                _log_internal_error(f"POST {self.path}")   # B268/D272：黑盒 500 落痕（栈归 stderr ⛔ 响应体）
                return self._json(500, {"error": "internal"})

        def _do_post_route(self, raw_body):
            parts = [p for p in self.path.split("/") if p]
            if len(parts) == 4 and parts[0] == "teaching" and parts[1] == "level" \
                    and parts[3] == "attempt":
                # B178/D188 教学互动化：玩家作答判定（公开面 ⛔ secret——教学
                # 无状态：判定纯函数 + levels.checks 引擎同源；进度客户端管）。
                # 体验关 = 完成触发即过；判定关 = 预期与引擎判决对拍；阅读关 =
                # 点了算读完（engine.check_passed=None 诚实缺省）。
                try:
                    body = json.loads(raw_body or b"{}", parse_constant=_reject_json_constant)
                except Exception:
                    return self._json(400, {"error": "body ⛔ JSON"})
                if "answer" not in body:
                    return self._json(400, {"error": "body ⛔ 缺 answer"})
                if not parts[2].isdigit():
                    return self._json(400, {"error": "关卡号 ⛔ 非数字"})
                from api.teaching import attempt as teach_attempt
                try:
                    r = teach_attempt(int(parts[2]), str(body["answer"]))
                except ValueError as e:
                    return self._json(400, {"error": str(e)})
                if r is None:
                    return self._json(404, {"error": f"关卡 {parts[2]} ⛔ 不存在（1-13 链）"})
                return self._json(200, r)
            if parts == ["auth", "register"]:
                # D186（B175 登录体系序一）：账号注册（⛔ secret——开放注册面；
                # 用户名 3-32 位字母数字_- 同 PLAYER_RE 族；密码 6-128 位；
                # PBKDF2-HMAC-SHA256 per-user salt 落库 ⛔ 明文；幂等口径 =
                # 同用户名同密码再注册 ⇒ 200 idempotent（异密码 ⇒ 400 ⛔ 覆写））。
                try:
                    body = json.loads(raw_body or b"{}", parse_constant=_reject_json_constant)
                except Exception:
                    return self._json(400, {"error": "body ⛔ JSON"})
                for k in ("username", "password"):
                    if k not in body:
                        return self._json(400, {"error": f"body ⛔ 缺 {k}"})
                username = str(body["username"])
                if not USERNAME_RE.fullmatch(username):
                    return self._json(400, {"error": "username ⛔ 格式"
                                             "（3-32 位字母数字_-）"})
                password = str(body["password"])
                if not 6 <= len(password) <= 128:
                    return self._json(400, {"error": "password ⛔ 长度（6-128）"})
                con = _sqlite_connect(db_path)
                _ensure_schema(con)
                row = con.execute("SELECT password_hash, salt, created_at"
                                  " FROM accounts WHERE username=?",
                                  (username,)).fetchone()
                if row is not None:
                    if _hash_password(password, row[1]) != row[0]:
                        con.close()
                        return self._json(400, {"error": "username ⛔ 已注册"
                                                 "（密码不符——⛔ 覆写）"})
                    con.close()
                    return self._json(200, {"username": username,
                                            "created_at": row[2],
                                            "idempotent": True})
                import datetime as _dt
                salt = _new_salt_hex()
                created_at = _dt.datetime.now(_dt.timezone.utc).isoformat()
                con.execute("INSERT INTO accounts (username, password_hash,"
                            " salt, created_at) VALUES (?,?,?,?)",
                            (username, _hash_password(password, salt),
                             salt, created_at))
                con.commit()
                con.close()
                return self._json(200, {"username": username,
                                        "created_at": created_at,
                                        "idempotent": False})
            if parts == ["auth", "login"]:
                # D186：账号登录（⛔ secret）——PBKDF2 恒时比较（ hashlib.
                # compare_digest ⛔ 计时侧信道——本地档注记延续）；token =
                # secrets.token_urlsafe(32)（I4 服务端权威——auth_sessions 落库
                # 7 天 TTL；⛔ 回显密码哈希/salt）。
                try:
                    body = json.loads(raw_body or b"{}", parse_constant=_reject_json_constant)
                except Exception:
                    return self._json(400, {"error": "body ⛔ JSON"})
                for k in ("username", "password"):
                    if k not in body:
                        return self._json(400, {"error": f"body ⛔ 缺 {k}"})
                username = str(body["username"])
                password = str(body["password"])
                con = _sqlite_connect(db_path)
                _ensure_schema(con)
                row = con.execute("SELECT password_hash, salt FROM accounts"
                                  " WHERE username=?", (username,)).fetchone()
                if row is None or not hmac.compare_digest(
                        _hash_password(password, row[1]), row[0]):
                    con.close()
                    return self._json(401, {"error": "用户名/密码 ⛔ 不符"})
                import datetime as _dt
                now = _dt.datetime.now(_dt.timezone.utc)
                expires_at = (now + _dt.timedelta(days=AUTH_TOKEN_TTL_DAYS)).isoformat()
                token = secrets.token_urlsafe(32)
                con.execute("INSERT INTO auth_sessions (token, username,"
                            " created_at, expires_at) VALUES (?,?,?,?)",
                            (token, username, now.isoformat(), expires_at))
                con.commit()
                con.close()
                return self._json(200, {"token": token, "username": username,
                                        "expires_at": expires_at})
            if parts == ["auth", "logout"]:
                # D186：登出（token 撤销——行删除；无 token/无效 token ⇒ 200
                # idempotent ⛔ 报错——登出语义幂等）。
                tok = self.headers.get("X-Auth-Token", "")
                con = _sqlite_connect(db_path)
                _ensure_schema(con)
                if tok:
                    con.execute("DELETE FROM auth_sessions WHERE token=?", (tok,))
                    con.commit()
                con.close()
                return self._json(200, {"ok": True})
            if len(parts) == 3 and parts[0] == "season" and parts[2] == "freeze":
                # B165（差距②重构）：原三合一匹配（freeze|settle|rank）拆除为三独立分支
                # ——settle/rank 前置闸（secret/sid/body）自持于各自分支首（闸序同构：
                # secret(401) → sid(400) → body(400)——原 1089 段 fallthrough 540+ 行
                # 层积（B153/B154 重写遗留）消除——功能零漂移：坏 body 400 语义保持）。
                if not self._check_secret():
                    return self._json(401, {"error": "⛔ secret 校验失败"})   # ⛔回显 secret 值
                sid = parts[1]
                if not SEASON_RE.fullmatch(sid):
                    return self._json(400, {"error": "season_id ⛔ 格式（SYYYYQN）"})
                try:
                    body = json.loads(raw_body or b"{}", parse_constant=_reject_json_constant)
                except Exception:
                    return self._json(400, {"error": "body ⛔ JSON"})
                for k in ("strategy_hash", "params_hash", "feature_versions",
                          "experiment_N"):
                    if k not in body:
                        return self._json(400, {"error": f"body ⛔ 缺 {k}"})
                # B235/AP-03（D241）：experiment_N 类型闸——int() 裸转原抛
                # ValueError ⇒ 断连（本兜底后归 500）；用户输入面归一 400
                # （内错 500 / 外输 400 两分面——卷 04 AP-03 确证抛点①）。
                try:
                    exp_n = int(body["experiment_N"])
                except (ValueError, TypeError):
                    return self._json(400, {"error": "experiment_N ⛔ 非整数"
                                             "（B235/AP-03——输入面归一 400）"})
                import datetime as dt
                con = _sqlite_connect(db_path)
                _ensure_schema(con)
                row = con.execute(
                    "SELECT experiment_N FROM models WHERE strategy_hash=? AND params_hash=?"
                    " AND season_id=?", (str(body["strategy_hash"]), str(body["params_hash"]),
                                         sid)).fetchone()
                frozen_at = dt.datetime.now(dt.timezone.utc).isoformat()   # 服务端权威（I4）
                if row is not None:
                    con.close()
                    return self._json(200, {"idempotent": True,
                                            "experiment_N": row[0],
                                            "season_id": sid})             # N 继承（G045）
                con.execute("INSERT INTO models VALUES (?,?,?,?,?,?)",
                            (str(body["strategy_hash"]), str(body["params_hash"]), sid,
                             json.dumps(body["feature_versions"], sort_keys=True),
                             exp_n, frozen_at))
                con.commit()
                con.close()
                return self._json(200, {"idempotent": False, "season_id": sid,
                                        "frozen_at": frozen_at})
            if len(parts) == 3 and parts[0] == "season" and parts[2] == "open":
                # D172（B151 一期刀一）：开赛端点——状态机显式入口（无行隐式 RUNNING →
                # 落行受管；opened_at 服务端权威 I4）。幂等 = 已 RUNNING 原样 200
                # （opened_at ⛔ 重写漂移）；SETTLED/ARCHIVED ⛔ 重开（赛季循环衔接 =
                # 二期 D171 注记——本刀 ⛔ 越期假设）。
                if not self._check_secret():
                    return self._json(401, {"error": "⛔ secret 校验失败"})
                sid = parts[1]
                if not SEASON_RE.fullmatch(sid):
                    return self._json(400, {"error": "season_id ⛔ 格式（SYYYYQN）"})
                try:                                       # 平级分支自带 body 解析（B070）
                    body = json.loads(raw_body or b"{}", parse_constant=_reject_json_constant)
                except Exception:
                    return self._json(400, {"error": "body ⛔ JSON"})
                events_enabled = body.get("events_enabled", False)   # D184 opt-in 闸
                if not isinstance(events_enabled, bool):
                    return self._json(400, {"error": "events_enabled ⛔ 布尔"})
                con = _sqlite_connect(db_path)
                _ensure_schema(con)
                row = con.execute("SELECT status, opened_at, events_enabled"
                                  " FROM seasons WHERE season_id=?",
                                  (sid,)).fetchone()
                if row is not None and row[0] in ("SETTLED", "ARCHIVED"):
                    con.close()
                    return self._json(400, {"error": f"season ⛔ {row[0]}——"
                                             "重开 = 赛季循环（二期 D171——D172）"})
                if row is not None and row[0] == "RUNNING":
                    con.close()
                    return self._json(200, {"season_id": sid, "status": "RUNNING",
                                            "opened_at": row[1], "idempotent": True,
                                            "events_enabled": bool(row[2])})
                import datetime as _dt
                opened_at = _dt.datetime.now(_dt.timezone.utc).isoformat()
                # 无行（隐式 RUNNING → 显式落行）/ DRAFT（占位——本刀无创建入口）
                # → RUNNING。D175：显式列名（seasons 加 archived_at 列——位置式
                # VALUES ⛔ 列数漂移炸点）。D184：events_enabled 随行落列（开赛
                # 拍板市场事件闸——缺省 False 既有证人零漂移）。
                con.execute("INSERT OR REPLACE INTO seasons"
                            " (season_id, status, opened_at, settled_at,"
                            " archived_at, events_enabled)"
                            " VALUES (?,?,?,?,?,?)",
                            (sid, "RUNNING", opened_at, None, None,
                             1 if events_enabled else 0))
                con.commit()
                con.close()
                return self._json(200, {"season_id": sid, "status": "RUNNING",
                                        "opened_at": opened_at, "idempotent": False,
                                        "events_enabled": events_enabled})
            if len(parts) == 3 and parts[0] == "season" and parts[2] == "reopen":
                # D182（B171 游戏系统续期序二）：赛季一键续开端点——老季 sid → 新季
                # sid 季度自动推导（_next_season_id——S2026Q1→S2026Q2；Q4→次年 Q1）
                # + 新季 open（opened_at 服务端权威 I4——open 端点同族）+ 真玩家批量
                # join 承接（body 可选 carry_over_players 缺省 True——老季 players ⋈
                # account_states 内连真玩家（系统 bot 排除——bots.is_system_bot 单源；
                # 隐式 mvp-player ⛔ players 行天然不列）逐玩家 join 语义（初始资金
                # 新发 cash 100 万——join 幂等闸同源 ⛔ 双发））；**bot 不承接**
                # （bots 表 per-season——新季无行 ⛔ 回合行动；玩家可再 spawn——
                # bot_id 续号幂等 D181）；老季闸 = 仅 SETTLED/ARCHIVED 可续开
                # （RUNNING/无行 拒 400——未收口季 ⛔ 续开）；新季闸 = SETTLED/
                # ARCHIVED 拒 400（跳跃两季 ⛔——逐季 reopen）；新季 RUNNING/DRAFT/
                # 无行 ⇒ 开（open 端点同族语义）；幂等 = 新季已 RUNNING 原样 200
                # （opened_at ⛔ 重写漂移 + carry_over 逐玩家幂等跳过）。
                if not self._check_secret():
                    return self._json(401, {"error": "⛔ secret 校验失败"})
                sid = parts[1]
                if not SEASON_RE.fullmatch(sid):
                    return self._json(400, {"error": "season_id ⛔ 格式（SYYYYQN）"})
                try:
                    body = json.loads(raw_body or b"{}", parse_constant=_reject_json_constant)
                except Exception:
                    return self._json(400, {"error": "body ⛔ JSON"})
                carry = body.get("carry_over_players", True)
                if not isinstance(carry, bool):
                    return self._json(400, {"error": "carry_over_players ⛔ 布尔"})
                # D184（B173 序四）：续开季事件旗——body 可选 events_enabled
                #（None ⇒ 承接老季旗标——游戏体验随季延续；显式布尔覆盖）。
                ev_flag = body.get("events_enabled")
                if ev_flag is not None and not isinstance(ev_flag, bool):
                    return self._json(400, {"error": "events_enabled ⛔ 布尔"})
                new_sid = _next_season_id(sid)
                con = _sqlite_connect(db_path)
                _ensure_schema(con)
                _old = _season_status(con, sid)
                if _old not in ("SETTLED", "ARCHIVED"):
                    con.close()
                    return self._json(400, {"error": f"season ⛔ {_old}——续开闸门"
                                                     "（仅 SETTLED/ARCHIVED 可续开——D182）"})
                if ev_flag is None:                 # 旗标缺省 = 老季承接（D184）
                    _old_ev = con.execute(
                        "SELECT events_enabled FROM seasons WHERE season_id=?",
                        (sid,)).fetchone()
                    ev_flag = bool(_old_ev[0]) if _old_ev is not None else False
                _new_row = con.execute("SELECT status, opened_at FROM seasons"
                                       " WHERE season_id=?", (new_sid,)).fetchone()
                if _new_row is not None and _new_row[0] in ("SETTLED", "ARCHIVED"):
                    con.close()
                    return self._json(400, {"error": f"season {new_sid} ⛔ {_new_row[0]}"
                                                     "——跳跃闸门（逐季 reopen——D182）"})
                idem = _new_row is not None and _new_row[0] == "RUNNING"
                if idem:
                    opened_at = _new_row[1]
                else:
                    import datetime as _dt
                    opened_at = _dt.datetime.now(_dt.timezone.utc).isoformat()
                    # 新季无行/DRAFT → RUNNING（open 端点 INSERT OR REPLACE 同构；
                    # D184：events_enabled 随行落列——承接/覆盖后的旗标定版）。
                    con.execute("INSERT OR REPLACE INTO seasons"
                                " (season_id, status, opened_at, settled_at,"
                                " archived_at, events_enabled)"
                                " VALUES (?,?,?,?,?,?)",
                                (new_sid, "RUNNING", opened_at, None, None,
                                 1 if ev_flag else 0))
                carried: list = []
                if carry:
                    from api import bots as _bots
                    from kernel.types import AccountState
                    _rows = con.execute(
                        "SELECT DISTINCT a.player_id FROM account_states a"
                        " JOIN players p ON p.player_id = a.player_id"
                        " WHERE a.season_id=? ORDER BY a.player_id",
                        (sid,)).fetchall()
                    for (p_,) in _rows:
                        if _bots.is_system_bot(p_):
                            continue          # 系统 bot 不承接（新季再 spawn——D182）
                        if _is_guest(p_):
                            continue          # B295：游客会话 ⛔ 跨季承接（新会话 = 新账户）
                        if con.execute("SELECT 1 FROM account_states"
                                       " WHERE season_id=? AND player_id=?",
                                       (new_sid, p_)).fetchone() is not None:
                            continue          # join 幂等闸（⛔ 初始资金双发 D173）
                        st = AccountState(account_id=f"acct-{new_sid}:{p_}",
                                          season_id=new_sid)
                        _save_account(con, new_sid, st, p_)
                        carried.append(p_)
                con.commit()
                con.close()
                return self._json(200, {"old_season_id": sid, "new_season_id": new_sid,
                                        "status": "RUNNING", "opened_at": opened_at,
                                        "carried_over": carried, "idempotent": idem,
                                        "events_enabled": ev_flag})   # D184 旗标可见
            if len(parts) == 3 and parts[0] == "season" and parts[2] == "archive":
                # D175（B154 二期刀一）：手动归档端点（question 拍板②——显式操作
                # 无隐式副作用 K016 族防线）。仅 SETTLED 可归档（RUNNING 拒 400——
                # 未结算季 ⛔ 归档；无行 = RUNNING D172 ② 同拒）；ARCHIVED 幂等 200
                # （archived_at ⛔ 重写漂移——open 幂等同族）；SETTLED → ARCHIVED
                # 转移 + archived_at 服务端权威 I4。归档后写面全闸拒（trade/
                # advance/settle/open 四闸 D172 族——leaderboard/战绩读面 ⛔ 闸
                # ——历史可查 D174 读面语义）。
                if not self._check_secret():
                    return self._json(401, {"error": "⛔ secret 校验失败"})
                sid = parts[1]
                if not SEASON_RE.fullmatch(sid):
                    return self._json(400, {"error": "season_id ⛔ 格式（SYYYYQN）"})
                con = _sqlite_connect(db_path)
                _ensure_schema(con)
                row = con.execute("SELECT status, archived_at FROM seasons"
                                  " WHERE season_id=?", (sid,)).fetchone()
                if row is not None and row[0] == "ARCHIVED":
                    con.close()
                    return self._json(200, {"season_id": sid, "status": "ARCHIVED",
                                            "archived_at": row[1], "idempotent": True})
                _st = row[0] if row is not None else "RUNNING"   # 无行 = RUNNING（D172 ②）
                if _st != "SETTLED":
                    con.close()
                    return self._json(400, {"error": f"season ⛔ {_st}——归档闸门"
                                                     "（仅 SETTLED 可归档——D175）"})
                import datetime as _dt
                archived_at = _dt.datetime.now(_dt.timezone.utc).isoformat()
                con.execute("UPDATE seasons SET status='ARCHIVED', archived_at=?"
                            " WHERE season_id=?", (archived_at, sid))
                con.commit()
                con.close()
                return self._json(200, {"season_id": sid, "status": "ARCHIVED",
                                        "archived_at": archived_at,
                                        "idempotent": False})
            if parts == ["guest", "session"]:
                # B295/D295（B194 开放项②）：per-session 游客账户签发——公开本地
                # 专用面（D16——服务默认绑 127.0.0.1；⛔ secret 要求：游客体验的
                # 第一道门不能是管理口令）。一次调用 = 建 players 行（owner NULL
                # ——⛔ 账号档案认领）+ guest_sessions 令牌（TTL 7 天）+ 指定/缺省
                # RUNNING 赛季 100 万初始账户；同 X-Guest-Token 重取幂等（⛔ 双发
                # 资金/⛔ 换人）。容量上限 + 过期惰性清理；非 RUNNING 季照发会话
                # （joined=False——交易/推进由赛季闸拒，前端如实引导）。
                try:
                    body = json.loads(raw_body or b"{}", parse_constant=_reject_json_constant)
                except Exception:
                    return self._json(400, {"error": "body ⛔ JSON"})
                sid_in = body.get("season_id")
                if sid_in is not None and (not isinstance(sid_in, str)
                                           or not SEASON_RE.fullmatch(sid_in)):
                    return self._json(400, {"error": "season_id ⛔ 格式（SYYYYQN）"})
                con = _sqlite_connect(db_path)
                _ensure_schema(con)
                import datetime as _dt
                _now = _dt.datetime.now(_dt.timezone.utc)
                _tok = self.headers.get("X-Guest-Token", "")
                # B296/D296：显式重开——body reset=true 且 token 有效 ⇒ 先吊销旧
                # 会话（旧账户保留至 TTL 清理，⛔ 请求链内删账），随后走新签发臂。
                # 无 token/伪造 token 的 reset 不影响任何既有会话（仍新建）。
                _reset = body.get("reset") is True
                with _GUEST_LOCK:
                    _cleanup_guest_rows(con, _now.isoformat())
                    pid = _guest_player(con, _tok) if _tok else None
                    if _reset and pid is not None:
                        con.execute("DELETE FROM guest_sessions WHERE token=?", (_tok,))
                        pid = None
                    reused = pid is not None
                    if not reused:
                        n_active = con.execute(
                            "SELECT COUNT(*) FROM guest_sessions").fetchone()[0]
                        if n_active >= GUEST_SESSION_MAX:
                            con.close()
                            return self._json(429, {"error": "游客账户已达本机上限"
                                                             "——稍后再试（过期会话自动释放）"})
                        pid = ""
                        for _ in range(8):
                            _cand = GUEST_PREFIX + secrets.token_hex(6)
                            if con.execute("SELECT 1 FROM players WHERE player_id=?",
                                           (_cand,)).fetchone() is None:
                                pid = _cand
                                break
                        if not pid:
                            con.close()
                            return self._json(503, {"error": "游客账户生成失败——重试"})
                        _tok = secrets.token_urlsafe(32)
                        _created = _now.isoformat()
                        _expires = (_now + _dt.timedelta(days=GUEST_TTL_DAYS)).isoformat()
                        _display = "游客 " + pid[len(GUEST_PREFIX):].upper()[:4]
                        con.execute("INSERT INTO players (player_id, display_name,"
                                    " created_at, owner_username) VALUES (?,?,?,NULL)",
                                    (pid, _display, _created))
                        con.execute("INSERT INTO guest_sessions (token, player_id,"
                                    " created_at, expires_at) VALUES (?,?,?,?)",
                                    (_tok, pid, _created, _expires))
                    else:
                        row = con.execute(
                            "SELECT g.created_at, g.expires_at, p.display_name"
                            " FROM guest_sessions g JOIN players p"
                            " ON p.player_id = g.player_id WHERE g.token=?",
                            (_tok,)).fetchone()
                        _expires = row[1] if row is not None else ""
                        _display = (row[2] if row is not None
                                    else "游客 " + pid[len(GUEST_PREFIX):].upper()[:4])
                    # 赛季绑定：显式参数优先；缺省 = 服务端缺省推导单源
                    target = _pick_default_season(con) if sid_in is None \
                        else (sid_in, _season_status(con, sid_in))
                    joined = False
                    if target is not None and target[1] == "RUNNING":
                        if con.execute("SELECT 1 FROM account_states"
                                       " WHERE season_id=? AND player_id=?",
                                       (target[0], pid)).fetchone() is None:
                            from kernel.types import AccountState
                            _save_account(con, target[0],
                                          AccountState(account_id=f"acct-{target[0]}:{pid}",
                                                       season_id=target[0]), pid)
                        joined = True
                    con.commit()
                con.close()
                return self._json(200, {
                    "guest_token": _tok, "player_id": pid,
                    "display_name": _display,
                    "season_id": target[0] if target is not None else None,
                    "joined": joined, "expires_at": _expires, "reused": reused})
            if len(parts) == 2 and parts[0] == "player" and parts[1] == "register":
                # D173（B152 一期刀二）：玩家注册端点——本地多玩家（D171 一期）；player_id
                # 用户自选 + 幂等注册（D173 ③：同 id 同 display_name 再注册 ⇒ 200
                # idempotent；同 id 异 display_name ⇒ 400 冲突 ⛔ 静默改写）；
                # ⛔ 保留 id MVP_ACCOUNT_ID（劫持缺省玩家面防线——隐式在籍语义保护）。
                # D186（B175 登录体系序一）：双鉴权（拍板②③）——X-Auth-Token ⇒
                # 账号档案（owner_username = 会话用户）；X-Server-Secret ⇒ 本地
                # 档案（owner NULL——D171 旧形态延续）；两者皆无 ⇒ 401。劫持
                # 防线：token 再注册已存在档案须归属相符（NULL/异主 ⇒ 403
                # ⛔ 认领——拍板③ 旧档案保留不迁移）。
                try:
                    body = json.loads(raw_body or b"{}", parse_constant=_reject_json_constant)
                except Exception:
                    return self._json(400, {"error": "body ⛔ JSON"})
                for k in ("player_id", "display_name"):
                    if k not in body:
                        return self._json(400, {"error": f"body ⛔ 缺 {k}"})
                pid = str(body["player_id"])
                if not PLAYER_RE.fullmatch(pid):
                    return self._json(400, {"error": "player_id ⛔ 格式（1-32 位字母数字_-）"})
                if pid == MVP_ACCOUNT_ID:
                    return self._json(400, {"error": f"player_id ⛔ 保留字"
                                             f"（{MVP_ACCOUNT_ID}——缺省玩家）"})
                if _is_guest(pid):
                    return self._json(400, {"error": "player_id ⛔ 保留前缀"
                                             "（guest- ——游客会话专用）"})
                display_name = str(body["display_name"])
                if not display_name or len(display_name) > 32:
                    return self._json(400, {"error": "display_name ⛔ 空/超 32 字"})
                con = _sqlite_connect(db_path)
                _ensure_schema(con)
                owner = self._session_user(con)          # D186：token 路档案归属
                if owner is None and not self._check_secret():
                    con.close()
                    return self._json(401, {"error": "⛔ 鉴权失败"
                                             "（secret 或账号 token——其一）"})
                row = con.execute("SELECT display_name, created_at, owner_username"
                                  " FROM players WHERE player_id=?", (pid,)).fetchone()
                if row is not None:
                    if row[0] != display_name:
                        con.close()
                        return self._json(400, {"error": f"player_id ⛔ 已注册"
                                                 f"（display_name 冲突：{row[0]}）"})
                    if owner is not None and row[2] != owner:
                        con.close()
                        return self._json(403, {"error": "player_id ⛔ 已存在且归属"
                                                 "不符（本地/他人档案 ⛔ 认领）"})
                    con.close()
                    # B176 自查：幂等臂响应补 owner_username（与新行臂面一致——
                    # 原新行有/幂等行无 = API 面不一致；值 = 现读归属非请求态）。
                    return self._json(200, {"player_id": pid, "display_name": row[0],
                                            "created_at": row[1],
                                            "owner_username": row[2],
                                            "idempotent": True})
                import datetime as _dt
                created_at = _dt.datetime.now(_dt.timezone.utc).isoformat()
                con.execute("INSERT INTO players (player_id, display_name,"
                            " created_at, owner_username) VALUES (?,?,?,?)",
                            (pid, display_name, created_at, owner))
                con.commit()
                con.close()
                return self._json(200, {"player_id": pid, "display_name": display_name,
                                        "created_at": created_at,
                                        "owner_username": owner,
                                        "idempotent": False})
            if len(parts) == 3 and parts[0] == "season" and parts[2] == "join":
                # D173（B152 一期刀二）：入季端点——注册玩家进赛季 + 初始资金发放（cash
                # 100 万——AccountState 默认初始态同源 D102 ⛔ 第二套口径）；三前置闸：
                # 注册（players 有行）+ 赛季状态 RUNNING（D172 状态机）+ 幂等（已入季 ⇒
                # 200 idempotent ⛔ 初始资金双发）；account_id = f"acct-{sid}:{pid}"。
                # D186（B175 登录体系序一）：写面鉴权 = _auth_write（secret 或账号
                # token 拥有该玩家——拍板② 玩家操作免 secret；闸序后移 = body 先解析
                # player_id 方可归属判定——闸序语义零漂移：401 仍在业务闸前）。
                sid = parts[1]
                if not SEASON_RE.fullmatch(sid):
                    return self._json(400, {"error": "season_id ⛔ 格式（SYYYYQN）"})
                try:
                    body = json.loads(raw_body or b"{}", parse_constant=_reject_json_constant)
                except Exception:
                    return self._json(400, {"error": "body ⛔ JSON"})
                if "player_id" not in body:
                    return self._json(400, {"error": "body ⛔ 缺 player_id"})
                pid = str(body["player_id"])
                if not PLAYER_RE.fullmatch(pid):
                    return self._json(400, {"error": "player_id ⛔ 格式（1-32 位字母数字_-）"})
                con = _sqlite_connect(db_path)
                _ensure_schema(con)
                if not self._auth_write(con, pid):
                    con.close()
                    return self._json(401, {"error": "⛔ 鉴权失败"
                                             "（secret 或账号 token 拥有该玩家——其一）"})
                prow = con.execute("SELECT display_name FROM players"
                                   " WHERE player_id=?", (pid,)).fetchone()
                if prow is None:
                    con.close()
                    return self._json(400, {"error": "player_id ⛔ 未注册"
                                             "（先 POST /player/register）"})
                status = _season_status(con, sid)
                if status != "RUNNING":
                    con.close()
                    return self._json(400, {"error": f"season ⛔ {status}"
                                             "——入季闸门（D172/D173）"})
                if con.execute("SELECT 1 FROM account_states WHERE season_id=?"
                               " AND player_id=?", (sid, pid)).fetchone() is not None:
                    con.close()
                    return self._json(200, {"season_id": sid, "player_id": pid,
                                            "idempotent": True})
                from kernel.types import AccountState
                st = AccountState(account_id=f"acct-{sid}:{pid}", season_id=sid)
                _save_account(con, sid, st, pid)     # 初始资金发放（cash 100 万落行）
                con.commit()
                con.close()
                return self._json(200, {"season_id": sid, "player_id": pid,
                                        "account_id": st.account_id,
                                        "cash": str(st.cash), "idempotent": False})
            if len(parts) == 3 and parts[0] == "season" and parts[2] == "bots":
                # D181（B170 游戏系统续期序一）：AI 机器人玩家 spawn 端点——
                # bot = players 普通行（bot-{strategy}-{nn} 前缀约定 ⛔ 新列零
                # 迁移）+ join 同源初始资金（cash 100 万 D102/D173——幂等闸继承
                # ⛔ 双发）；universe = body symbols（1-20 去重字典序）缺省
                # live_store LIVE 盘字典序前 8（list_symbols——B170 新读面）；
                # 回合行动挂 advance 尾（_bots_turn——请求驱动回合 I4/I2
                # ⛔ 后台自动推进）；rank/leaderboard/settle 真玩家池自动兼容。
                if not self._check_secret():
                    return self._json(401, {"error": "⛔ secret 校验失败"})
                sid = parts[1]
                if not SEASON_RE.fullmatch(sid):
                    return self._json(400, {"error": "season_id ⛔ 格式（SYYYYQN）"})
                try:
                    body = json.loads(raw_body or b"{}", parse_constant=_reject_json_constant)
                except Exception:
                    return self._json(400, {"error": "body ⛔ JSON"})
                from api import bots as _bots
                strategy = str(body.get("strategy", "momentum"))
                if strategy not in _bots.BOT_STRATEGIES:
                    return self._json(400, {"error": f"strategy ⛔ {strategy}"
                                             f"（{'/'.join(_bots.BOT_STRATEGIES)}"
                                             "——D181）"})
                try:
                    count = int(body.get("count", 1))
                except (TypeError, ValueError):
                    return self._json(400, {"error": "count ⛔ 非整数"})
                if not 1 <= count <= _bots.BOT_COUNT_MAX:
                    return self._json(400, {"error": f"count ⛔ {count}"
                                             f"（1-{_bots.BOT_COUNT_MAX}——D181）"})
                if live_store is None:
                    return self._json(503, {"error": "live_store ⛔ 未注入"
                                             "（D181——universe/回合现读需要）"})
                symbols = body.get("symbols")
                if symbols is not None:
                    if (not isinstance(symbols, list) or not symbols
                            or len(symbols) > _bots.BOT_UNIVERSE_MAX
                            or not all(isinstance(s, str) and s for s in symbols)):
                        return self._json(400, {"error": "symbols ⛔ 非空字符串列表"
                                                 f" 1-{_bots.BOT_UNIVERSE_MAX}（D181）"})
                    universe = sorted(set(symbols))
                else:
                    universe = live_store.list_symbols(
                        "LIVE")[:_bots.BOT_UNIVERSE_DEFAULT]
                if not universe:
                    return self._json(400, {"error": "universe ⛔ 空（LIVE 盘无行情"
                                             "——诚实缺省 ⛔ 虚构 D10）"})
                con = _sqlite_connect(db_path)
                _ensure_schema(con)
                _gate = _season_status(con, sid)
                if _gate != "RUNNING":
                    con.close()
                    return self._json(400, {"error": f"season ⛔ {_gate}"
                                             "——入季闸门（D172/D181）"})
                import datetime as _dt
                created_at = _dt.datetime.now(_dt.timezone.utc).isoformat()
                bots_out: list = []
                idem = True
                for n in range(1, count + 1):
                    pid = _bots.bot_pid(strategy, n)
                    name = _bots.bot_display_name(strategy, n)
                    prow = con.execute("SELECT display_name FROM players"
                                       " WHERE player_id=?", (pid,)).fetchone()
                    if prow is None:
                        con.execute("INSERT INTO players (player_id, display_name,"
                                    " created_at, owner_username)"
                                    " VALUES (?,?,?,NULL)",
                                    (pid, name, created_at))   # D186：bots 档案 owner NULL（服务方档案 ⛔ 账号归属）
                        idem = False
                    elif prow[0] != name:
                        con.close()
                        return self._json(400, {"error": f"player_id ⛔ 已注册"
                                                 f"（display_name 冲突：{prow[0]}）"})
                    if con.execute("SELECT 1 FROM account_states WHERE season_id=?"
                                   " AND player_id=?", (sid, pid)).fetchone() is None:
                        from kernel.types import AccountState
                        st = AccountState(account_id=f"acct-{sid}:{pid}",
                                          season_id=sid)
                        _save_account(con, sid, st, pid)   # 初始资金（join 同源）
                        idem = False
                    if con.execute("SELECT 1 FROM bots WHERE season_id=?"
                                   " AND bot_id=?", (sid, pid)).fetchone() is None:
                        con.execute("INSERT INTO bots VALUES (?,?,?,?,?,?,?)",
                                    (sid, pid, strategy, name,
                                     json.dumps(universe), "", created_at))
                        idem = False
                    bots_out.append({"bot_id": pid, "display_name": name,
                                     "account_id": f"acct-{sid}:{pid}",
                                     "strategy": strategy})
                con.commit()
                con.close()
                return self._json(200, {"season_id": sid, "strategy": strategy,
                                        "count": count, "universe": universe,
                                        "bots": bots_out, "idempotent": idem})
            if len(parts) == 4 and parts[0] == "season" and parts[2] == "loan" \
                    and parts[3] in ("borrow", "repay"):
                # D102 一期（D96 兑现）：贷款端点 **真联动**（D98 cash 占位 bypass 收缩注记
                # 兑现——账户状态持久化 account_states 表——cash 真联动 ✓——repay 的 cash
                # 约束真生效：cash 不足 ⇒ 部分还款 min（两融语义——D97 语义在真联动下成立））；
                # ⛔ loans 表退役（D102 裁决：读写全改 account_states——⛔ 双写漂移——loans 表
                # 结构保留历史兼容 ⛔ 读写）；完整强平（含持仓变现）= 交易端点实现后（D102 注记）。
                # D186（B175 登录体系序一）：写面鉴权 = _auth_write（拍板②——
                # 闸序后移同 join：body 先解析 player_id 方可归属判定）。
                sid = parts[1]
                if not SEASON_RE.fullmatch(sid):
                    return self._json(400, {"error": "season_id ⛔ 格式（SYYYYQN）"})
                try:                                       # ⛔ len==4 分支不进 freeze 入口块
                    body = json.loads(raw_body or b"{}", parse_constant=_reject_json_constant)   #    ——自带 body 解析（B070 诊断实锤）
                except Exception:
                    return self._json(400, {"error": "body ⛔ JSON"})
                if "amount" not in body:
                    return self._json(400, {"error": "body ⛔ 缺 amount"})
                pid = str(body.get("player_id", MVP_ACCOUNT_ID))   # D173：player_id 贯穿
                if not PLAYER_RE.fullmatch(pid):
                    return self._json(400, {"error": "player_id ⛔ 格式（1-32 位字母数字_-）"})
                from kernel.loan import apply_borrow, apply_repay
                con = _sqlite_connect(db_path)
                _ensure_schema(con)
                if not self._auth_write(con, pid):
                    con.close()
                    return self._json(401, {"error": "⛔ 鉴权失败"
                                             "（secret 或账号 token 拥有该玩家——其一）"})
                with _player_lock(sid, pid):   # D238：per-player 写锁（AP-01——RMW 全程互斥）
                    if not _joined(con, sid, pid):         # D173：显式玩家须入季（隐式 MVP 免检）
                        con.close()
                        return self._json(400, {"error": f"player_id ⛔ 未入季（先 POST /season/{sid}/join）"})
                    st = _load_account(con, sid, pid)      # D102：账户状态真加载（cash 联动 ✓）
                    try:
                        if parts[3] == "borrow":
                            # D249（B243/MK-04）：borrow 带计息游标锚（as_of =
                            # 游戏日——旧窗先收再置游标 ⛔ 加借后旧窗超收；
                            # '' = 窗未起 ⛔ 假窗——首 advance 惰性起算）。
                            st2 = apply_borrow(st, body["amount"],
                                               as_of=st.last_trade_date)
                        else:
                            st2 = apply_repay(st, body["amount"])
                    except ValueError as e:
                        con.close()
                        return self._json(400, {"error": f"loan {parts[3]} ⛔ {str(e)[:120]}"})
                    _save_account(con, sid, st2, pid)      # D102：cash+loan 真联动保存（D173 pid）
                    con.commit()
                con.close()
                return self._json(200, {"season_id": sid,
                                        "action": parts[3],
                                        "cash": str(st2.cash),           # D98 收缩注记兑现
                                        "loan_principal": str(st2.loan_principal),
                                        "interest_accrued": str(st2.loan_interest_accrued)})
            if len(parts) == 4 and parts[0] == "season" and parts[2] == "trade" \
                    and parts[3] in ("buy", "sell", "short", "cover"):
                # D103 一期（四期分期——用户拍板）：市价单 MVP——成交价 = 信号日次日 bar
                # open（G019 前视防线标准语义——用户拍板——⛔ 用信号 bar close 成交）。
                # 撮合复用 kernel.step（⛔ 第二套口径——G015–G019 全继承）；价格源 =
                # live_store.read_bars("LIVE", ...) 现读（服务端权威 D71/D72/D83 同族——
                # ⛔ body 传价）；完整强平自动变现留二期（D102 注记延续）。
                # D154：short（融券卖出）/cover（买券还券）四动作扩——成交前置
                # 融券费 checkpoint 计提（_accrue_short_fees——存量空头费游标推进）。
                # D186（B175 登录体系序一）：写面鉴权 = _auth_write（拍板②——
                # 闸序后移：body 先解析 player_id 方可归属判定）。
                sid = parts[1]
                if not SEASON_RE.fullmatch(sid):
                    return self._json(400, {"error": "season_id ⛔ 格式（SYYYYQN）"})
                try:                                       # len==4 分支自带 body 解析（B070）
                    body = json.loads(raw_body or b"{}", parse_constant=_reject_json_constant)
                except Exception:
                    return self._json(400, {"error": "body ⛔ JSON"})
                for k in ("symbol_id", "qty", "trade_date"):
                    if k not in body:
                        return self._json(400, {"error": f"body ⛔ 缺 {k}"})
                if live_store is None:
                    return self._json(503, {"error": "live_store ⛔ 未注入"
                                             "（D103——成交 bar 现读需要）"})
                import datetime as _dt
                from decimal import Decimal as _D
                try:
                    sig_day = _dt.datetime.strptime(str(body["trade_date"]),
                                                    "%Y-%m-%d").date()   # ⛔ fromisoformat（3.11+ 宽松收 "20260105"——B075 咬点）
                except ValueError:
                    return self._json(400, {"error": "trade_date ⛔ 格式（YYYY-MM-DD）"})
                try:
                    qty = int(body["qty"])
                except (TypeError, ValueError):
                    return self._json(400, {"error": "qty ⛔ 非整数"})
                if qty <= 0:
                    return self._json(400, {"error": "qty ⛔ ≤ 0"})
                pid = str(body.get("player_id", MVP_ACCOUNT_ID))   # D173：player_id 贯穿
                if not PLAYER_RE.fullmatch(pid):
                    return self._json(400, {"error": "player_id ⛔ 格式（1-32 位字母数字_-）"})
                # D186：玩家写面鉴权（secret 或账号 token 拥有该玩家——拍板②；
                # 瞬态连接同 _con0 先例——主连接下文独立开）。
                _cona = _sqlite_connect(db_path)
                _ensure_schema(_cona)
                _ok = self._auth_write(_cona, pid)
                _cona.close()
                if not _ok:
                    return self._json(401, {"error": "⛔ 鉴权失败"
                                             "（secret 或账号 token 拥有该玩家——其一）"})
                symbol_id = str(body["symbol_id"])
                start = (sig_day + _dt.timedelta(days=1)).isoformat()
                # D184（B173 游戏系统续期序四）：市场事件覆写面——成交 bar 现读
                #（events_enabled=1 ⇒ EventStore read_bars 价格覆写——跳空成交
                # 语义；缺省原样透传零漂移）；旗标现读 = 瞬态连接（覆写层纯函数
                # ⛔ 持库句柄——下文主连接独立开——I2 确定性）。
                _con0 = _sqlite_connect(db_path)
                _ensure_schema(_con0)
                es = _event_store(_con0, live_store, sid)
                _con0.close()
                rows = es.read_bars("LIVE", symbol_id, start, "2999-12-31")
                if not rows:
                    # B197/F3（D103 前视禁区拒单分臂）：玩家面文案人话——全无行情 =
                    # 代码错（查无此标的）；仅缺次日 bar = 停牌/数据未更新
                    # （B197 走查实锤：「无次日 bar」黑话对填错代码玩家不可解）。
                    if not es.read_bars("LIVE", symbol_id, "1900-01-01", "2999-12-31"):
                        return self._json(400, {"error": f"⛔ {symbol_id} 查无行情数据"
                                                 "（检查代码是否输入正确——本盘无此标的或未导入行情）"})
                    return self._json(400, {"error": f"⛔ 信号日 {sig_day} 次日无行情"
                                             f"（{symbol_id} 停牌或数据未更新——换个信号日或标的试试）"})
                from kernel.matching import step as kernel_step
                from kernel.types import Bar, OrderIntent, OrderType, Side, Tif
                prof = _profile_for(symbol_id)   # D153 多市场画像路由
                r0 = rows[0]
                # D152：封板标记盘层派生（DB flag 恒 False——前收现读 + 除权参考价
                # 校正 + 板位前缀幅率）∪ DB flag——union 语义（合成桩置位仍生效）。
                # D184：前收/派生同走 es（事件季前收同比例——涨跌幅参考自洽）。
                prev_rows = es.read_bars("LIVE", symbol_id, "1900-01-01",
                                         sig_day.isoformat())
                d_lu, d_ld = _derive_seal(es, symbol_id,
                                          prev_rows[-1] if prev_rows else None, r0)
                bar = Bar(symbol_id=symbol_id, ts=str(r0["ts"]),
                          open=_D(str(r0["open"])), high=_D(str(r0["high"])),
                          low=_D(str(r0["low"])), close=_D(str(r0["close"])),
                          volume=int(r0["volume"]), halted=bool(r0["halted"]),
                          limit_up=bool(r0["limit_up"]) or d_lu,
                          limit_down=bool(r0["limit_down"]) or d_ld)
                action = parts[3]
                # B231/MK-03（D237）：显式 order_id = 幂等键（重放返回首笔回执
                # ——网络重试/双发恰一执行）；缺省派生 oid = 非幂等（每 POST =
                # 独立新单——同 bar 加仓语义既有测试零漂移）。
                oid_explicit = bool(body.get("order_id"))
                oid = str(body.get("order_id") or
                          f"{sid}:{action}:{symbol_id}:{body['trade_date']}:{qty}")
                otype_s = str(body.get("type", "MARKET")).upper()
                tif_s = str(body.get("tif", "DAY")).upper()
                if otype_s not in ("MARKET", "LIMIT", "STOP", "STOP_LIMIT"):
                    return self._json(400, {"error": f"type ⛔ {otype_s}"
                                             "（MARKET/LIMIT/STOP/STOP_LIMIT——D104）"})
                if tif_s not in ("DAY", "GTC", "IOC", "FOK"):
                    return self._json(400, {"error": f"tif ⛔ {tif_s}"
                                             "（DAY/GTC/IOC/FOK——D110：IOC/FOK 白名单兑现——kernel TIF 语义全支持实锤）"})
                limit_price = stop_price = None
                try:
                    if otype_s in ("LIMIT", "STOP_LIMIT"):
                        limit_price = _D(str(body.get("limit_price", "")))
                        # B233/AP-02（D239）：非有限拒——NaN 形原由本 except
                        # 半防线捕 400（E3 实跑——InvalidOperation 系
                        # ArithmeticError）；Infinity 形 = 真穿透：inf 有序可
                        # 比较 → ≤0 闸 False 放行 → bar.low < inf 恒 True =
                        # 无限价成交 ⇒ 现金 −∞ 落库（G135 变异③实锤）；is_finite
                        # 前置 = 归一 400 + 防半防线退化（字符串形 "nan"/
                        # "Infinity" 绕 JSON 门卫直达此处——值闸必拦）。
                        if not limit_price.is_finite() or limit_price <= 0:
                            raise ValueError
                    if otype_s in ("STOP", "STOP_LIMIT"):
                        stop_price = _D(str(body.get("stop_price", "")))
                        if not stop_price.is_finite() or stop_price <= 0:
                            raise ValueError
                except (ValueError, ArithmeticError):
                    return self._json(400, {"error": "limit_price/stop_price ⛔ 缺失、非正数或非有限（NaN/Infinity）"
                                             "（type 语义必填——D104；B233/AP-02）"})
                intent = OrderIntent(order_id=oid, symbol_id=symbol_id,
                                     side={"buy": Side.BUY, "sell": Side.SELL,
                                           "short": Side.SHORT,
                                           "cover": Side.COVER}[action],   # D154 四动作
                                     type=OrderType(otype_s), qty=qty, tif=Tif(tif_s),
                                     limit_price=limit_price, stop_price=stop_price)
                segment = ("star" if symbol_id.startswith("688")
                           else "bjb" if symbol_id.startswith(("8", "4", "92"))
                           else "main")   # O8 板别判定先例 + D114 北交所 bjb（8xx/43x/920xxx）
                con = _sqlite_connect(db_path)
                _ensure_schema(con)
                with _player_lock(sid, pid):   # D238：per-player 写锁（AP-01——RMW 全程互斥 ⛔ last-writer-wins）
                    # B231/MK-03（D237）：order_id 幂等闸——claim-first（INSERT OR
                    # IGNORE 先占键：并发双发恰一执行——后到者阻塞至先到者 commit
                    # 后取回首笔回执；claim 与回执 UPDATE 同事务原子落库——闸拒绝
                    # 路径 close 不 commit = 占键回滚 ⛔ 烧键）。
                    # B261/V-07（D267）：409 分支单进程仅崩溃残余可达（同玩家
                    # per-player RLock 上方串行化 ⇒ 后到者拿首笔回执 200；多进程
                    # 部署锁失效 ⇒ 后到者 busy_timeout 5s → OperationalError
                    # 连接重置而非 409——claim-first 409 语义依赖单进程假设）。
                    if oid_explicit:
                        _claimed = con.execute(
                            "INSERT OR IGNORE INTO trade_receipts"
                            " (season_id, player_id, order_id, response, created_at)"
                            " VALUES (?, ?, ?, NULL, ?)",
                             (sid, pid, oid,
                              _dt.datetime.now(_dt.timezone.utc).isoformat())).rowcount
                        if not _claimed:
                            _row = con.execute(
                                "SELECT response FROM trade_receipts"
                                " WHERE season_id=? AND player_id=? AND order_id=?",
                                (sid, pid, oid)).fetchone()
                            con.close()
                            if _row and _row[0] is not None:
                                return self._json(200, json.loads(_row[0]))
                            return self._json(409, {
                                "error": f"⛔ order_id {oid} 正在处理中"
                                         "（并发重复请求——稍后用同 order_id 重试取回执）"})
                    # D172：交易闸门——非 RUNNING ⛔ 交易（400 归一 D172 ③；无行 = RUNNING
                    # 向后兼容 D172 ②——既有交易证人零破坏）。
                    _gate = _season_status(con, sid)
                    if _gate != "RUNNING":
                        con.close()
                        return self._json(400, {"error": f"season ⛔ {_gate}——交易闸门（D172）"})
                    if not _joined(con, sid, pid):       # D173：显式玩家须入季（隐式 MVP 免检）
                        con.close()
                        return self._json(400, {"error": f"player_id ⛔ 未入季（先 POST /season/{sid}/join）"})
                    st = _load_account(con, sid, pid)
                    # B230/MK-02（D236）：历史重放闸——成交 bar ts ⫌ 账户游戏日
                    #（last_trade_date = 最近成交/推进 bar ts——kernel 单调锁保证
                    # 只进不退）。exec bar 早于游戏日 = 对已知历史走势重放成交
                    #（前视套利——zcode-found S1 MK-02）⇒ 400 人话拒；同 bar 续单
                    #（exec == 游戏日——加仓/减仓同价续作）⫌ 放行——多单同信号日
                    # 既有测试语义零漂移。
                    if st.last_trade_date and bar.ts < st.last_trade_date:
                        con.close()
                        return self._json(400, {"error": f"⛔ 信号日 {sig_day} 的成交日"
                                                 f"（{bar.ts}）早于账户游戏日"
                                                 f" {st.last_trade_date}"
                                                 "（历史重放 ⛔——请用游戏日当日或之后的信号日）"})
                    # B257/V-02（D263·产品拍板修法②）：跳日闸——处理日游标
                    # （last_action_date——trade/advance 每请求单调前进的处理
                    # 日锚，无成交也前进 ⛔ last_trade_date 成交锚冻结坑）已起 ⇒
                    # exec bar 须 ≤ 游标后全市场首个有 bar 交易日（相邻）；
                    # ⛔ 任选远期已知极值 bar（读面全史可见 ⇒「通关式单程最优
                    # 收割」链——V-02）。首笔前游标 '' = 无锚自由（首笔拍板
                    # 维持）；exec == 游标/游戏日（同日续单——B230 语义）与
                    # exec < 游标（B230 管辖倒拨面）不受扰；数据前沿外闸自然
                    # 放行。claim 拒绝路径不 commit = 占键回滚（B231 同族）。
                    if st.last_action_date and bar.ts > st.last_action_date:
                        _nxt_day = _next_bar_day(es, live_store,
                                                 st.last_action_date)
                        if _nxt_day and bar.ts > _nxt_day:
                            con.close()
                            return self._json(
                                400, {"error": f"⛔ 信号日 {sig_day} 的成交日（{bar.ts}）"
                                     f"超出游戏进度 {st.last_action_date} 的下一交易日"
                                     f" {_nxt_day}"
                                     "（跳日 ⛔——已知交易日不可跳过，请逐日推进后再交易）"})
                    # D147：G021 接线——(cursor, exec日] 窗口企业行动到账（成交前应用——
                    # 当日买入 ⛔ 分红 entitlement；除息日卖出仍享 = 股权登记日持有语义）。
                    # D184：行动窗口现读同走 es（read_actions 现金流透传 ⛔ 覆写）。
                    st, actions_applied = _apply_due_actions(es, st, bar.ts)
                    st = _accrue_short_fees(st, bar.ts)   # D154：融券费 checkpoint 计提
                    res = kernel_step(st, bar, (intent,), prof, segment,
                                      profile_for=_profile_for)   # D157 账户级保证金合并
                    # D153：画像按 symbol 形态路由（G010 ⛔ 第二套成本实现——E007/E008 已核费率）
                    _save_account(con, sid, res.new_state, pid)   # D173：pid 写回
                    # D183（B172 成就检测一）：赛季首笔成交（fills 非空——任意动作任意一边）
                    if res.fills:
                        _grant_achievement(con, pid, sid, "first_trade")
                    # B231/MK-03（D237）：显式 order_id ⇒ 回执落库（与 claim/账户写
                    # 同事务——commit 原子可见；重放 = 首笔回执逐键深等——完美幂等
                    # 语义：重试方拿到的就是首笔响应本身）。
                    # B251/T-02（D158·卷 21 §一）：维保比例回包刀——trade 四动作
                    # 响应顶层账户级标量；价面 = advance 强平检查同款（es 最近
                    # 收盘 ≤ bar.ts——执行日快照；卷 21 雷②「两处同函数值」）。
                    _smr = _maintenance_ratio_json(
                        res.new_state, _shorts_price_for(es, res.new_state, bar.ts))
                    payload = {
                        "season_id": sid, "action": action, "symbol_id": symbol_id,
                        "trade_date": str(body["trade_date"]), "exec_date": bar.ts,
                        # B206/C4①（费用分项 additive）+ B220/C17（全分项）：回执卡
                        # 九层逐项（7 费层 + 价差/冲击——Kernel CostBreakdown 全透传
                        # + D22 estimated_costs 估计标记）——costs_total 权威合计不变
                        # （Σ9 层 = costs_total 恒等；前端分项仅展示派生）。
                        "fills": [{"order_id": f.order_id, "qty": f.qty,
                                   "price": str(f.price),
                                   "fill_ratio": str(f.fill_ratio),   # B271/D275 additive：归因组装重建 Fill 位（旧行缺键兜底 1——报告模块 ⛔ 消费该位）
                                   "costs_total": str(f.costs.total),
                                   "commission": str(f.costs.commission),
                                   "stamp_tax": str(f.costs.stamp_tax),
                                   "transfer_fee": str(f.costs.transfer_fee),
                                   "handling_fee": str(f.costs.handling_fee),
                                   "regulatory_fee": str(f.costs.regulatory_fee),
                                   "sec_fee": str(f.costs.sec_fee),
                                   "finra_taf": str(f.costs.finra_taf),
                                   "spread_cost": str(f.costs.spread_cost),
                                   "impact_cost": str(f.costs.impact_cost),
                                   "estimated_costs": f.estimated_costs}
                                  for f in res.fills],
                        "rejects": [{"order_id": rj.order_id, "reason": rj.reason.value,
                                     "attempted_qty": rj.attempted_qty}
                                    for rj in res.rejects],
                        "actions_applied": actions_applied,      # D147 可见性
                        "pending": _pending_view(res.new_state),
                         "cash": str(res.new_state.cash), "nav": str(res.nav),
                         "debt": str(res.new_state.debt()),        # D246/NC-04 additive
                         "equity": str(res.new_state.equity()),    # D246/NC-04：净值=nav−负债（回执与 leaderboard 同口径）
                         "shorts": _shorts_view(res.new_state),   # D154 空头视图
                         "maintenance_ratio": _smr,   # B251/T-02：维保比例（空头 0 ⇒ None 透传）
                         "positions": [{"symbol_id": p.symbol_id, "qty": p.qty,
                                        "avail_qty": p.avail_qty,
                                        "cost_basis": str(p.cost_basis)}
                                       for p in res.new_state.positions]}
                    if oid_explicit:
                        con.execute(
                            "UPDATE trade_receipts SET response=?"
                            " WHERE season_id=? AND player_id=? AND order_id=?",
                            (json.dumps(payload, ensure_ascii=False),
                             sid, pid, oid))
                    con.commit()
                con.close()
                return self._json(200, payload)
            if len(parts) == 4 and parts[0] == "season" and parts[2] == "trade" \
                    and parts[3] == "advance":
                # D104 二期：时间推进端点（挂单成交机制——请求驱动：用户声明推进到
                # trade_date——对每个挂单 symbol 读该日 bar 逐 symbol 调 kernel.step
                #（orders 空——只处理 pending）——⛔ 后台自动推进（无请求不推进——
                # I4 服务端权威 + 确定性 I2：symbol 字典序）；GTC 挂单在 bar 上依
                # _trigger_price 触发；无该日 bar（停牌/无数据）⇒ 挂单保留。
                # D186（B175 登录体系序一）：写面鉴权 = _auth_write（拍板②——
                # 闸序后移：body 先解析 player_id 方可归属判定）。
                sid = parts[1]
                if not SEASON_RE.fullmatch(sid):
                    return self._json(400, {"error": "season_id ⛔ 格式（SYYYYQN）"})
                try:
                    body = json.loads(raw_body or b"{}", parse_constant=_reject_json_constant)
                except Exception:
                    return self._json(400, {"error": "body ⛔ JSON"})
                if "trade_date" not in body:
                    return self._json(400, {"error": "body ⛔ 缺 trade_date"})
                if live_store is None:
                    return self._json(503, {"error": "live_store ⛔ 未注入"
                                             "（D104——推进 bar 现读需要）"})
                import datetime as _dt
                from decimal import Decimal as _D
                try:
                    adv_day = _dt.datetime.strptime(str(body["trade_date"]),
                                                    "%Y-%m-%d").date()
                except ValueError:
                    return self._json(400, {"error": "trade_date ⛔ 格式（YYYY-MM-DD）"})
                pid = str(body.get("player_id", MVP_ACCOUNT_ID))   # D173：player_id 贯穿
                if not PLAYER_RE.fullmatch(pid):
                    return self._json(400, {"error": "player_id ⛔ 格式（1-32 位字母数字_-）"})
                from kernel.matching import step as kernel_step
                from kernel.types import Bar
                con = _sqlite_connect(db_path)
                _ensure_schema(con)
                if not self._auth_write(con, pid):
                    con.close()
                    return self._json(401, {"error": "⛔ 鉴权失败"
                                              "（secret 或账号 token 拥有该玩家——其一）"})
                # B265/NC-12（D271）：重 I/O 移锁外（原锁内逐挂单 symbol 双
                # read_bars 含全史前收扫 + 两处 _event_store 构造——同玩家写互
                # 斥窗被行情读撑大）。先例 trade :2449（_con0 瞬态连接构 es 后
                # 即关——es = 覆写层纯函数 ⛔ 持库句柄；行情库不可变无竞态）：
                # es 锁前构造锁内全程复用（锁内 :2730/:2780 两处构造删）。
                # 挂单 symbol 预读 = _load_account 纯读 peek（无行默认态 ⛔
                # raise）取 pending 面 + 逐 symbol 当日 bar/全史前收/封板派生
                # （D152 同款双读）；锁内权威 st 复读 + 预读缺席（peek→锁窗内
                # 并发加单窄窗）回退现读——每挂单 symbol 必经其一（⛔ 漏处理）。
                _con0 = _sqlite_connect(db_path)
                _ensure_schema(_con0)
                es = _event_store(_con0, live_store, sid)
                _con0.close()
                _st_peek = _load_account(con, sid, pid)
                _pref: dict = {}
                for sym in sorted({o.symbol_id for o in _st_peek.pending_orders}):
                    _rows = es.read_bars("LIVE", sym, adv_day.isoformat(),
                                         adv_day.isoformat())
                    if not _rows:
                        _pref[sym] = None    # 无该日 bar ⇒ 挂单保留（锁内同判预置）
                        continue
                    _r0 = _rows[0]
                    _prev = es.read_bars("LIVE", sym, "1900-01-01",
                                         (adv_day - _dt.timedelta(days=1)).isoformat())
                    _dlu, _dld = _derive_seal(es, sym,
                                              _prev[-1] if _prev else None, _r0)
                    _pref[sym] = Bar(symbol_id=sym, ts=str(_r0["ts"]),
                                     open=_D(str(_r0["open"])), high=_D(str(_r0["high"])),
                                     low=_D(str(_r0["low"])), close=_D(str(_r0["close"])),
                                     volume=int(_r0["volume"]), halted=bool(_r0["halted"]),
                                     limit_up=bool(_r0["limit_up"]) or _dlu,
                                     limit_down=bool(_r0["limit_down"]) or _dld)
                with _player_lock(sid, pid):   # D238：per-player 写锁（AP-01——RMW 全程互斥）
                    # D172：推进闸门——非 RUNNING ⛔ 推进（挂单成交 = 交易面同族——400 归一
                    # D172 ③；无行 = RUNNING 向后兼容 D172 ②）。
                    _gate = _season_status(con, sid)
                    if _gate != "RUNNING":
                        con.close()
                        return self._json(400, {"error": f"season ⛔ {_gate}——推进闸门（D172）"})
                    if not _joined(con, sid, pid):           # D173：显式玩家须入季（隐式 MVP 免检）
                        con.close()
                        return self._json(400, {"error": f"player_id ⛔ 未入季（先 POST /season/{sid}/join）"})
                    st = _load_account(con, sid, pid)
                    # B230/MK-02（D236）：推进重放闸——推进日 ⫌ 账户游戏日
                    #（GTC 挂单在旧日 bar 成交/触发 = 同族历史重放面——挂单可
                    # 择已知低价日触发 = 前视套利）⇒ 400 人话拒；推进日 == 游戏日
                    #（同日重复推进幂等——D181 bot 闸同族）⫌ 放行。
                    if st.last_trade_date and \
                            adv_day.isoformat() < st.last_trade_date:
                        con.close()
                        return self._json(400, {"error": f"⛔ 推进日 {adv_day} 早于账户游戏日"
                                                 f" {st.last_trade_date}"
                                                 "（历史重放 ⛔——请推进到游戏日当日或之后）"})
                    # B234/MK-05（D240/V-01）：同日重入 no-op——推进日 == 账户游戏日
                    # ⇒ 0 成交直返当前视图（⛔ 重跑该日 bar 撮合）。机理：该日 bar 的
                    # 撮合面已被本日首个动作消费（trade/advance 任一入口各跑一次
                    # kernel_step），而 matching 单 bar 无 per-(symbol, ts) 累计——
                    # participation cap/seal_quota 每次 step 重算 ⇒ 同日 N 次推进 =
                    # GTC 剩余量逐次再吃参与率配额 + 涨停封板逐次吃满封单配额
                    # （封板稀缺性击穿——V-01 实锤：G132 原同日臂只钉 200 状态码未钉
                    # 效果零漂移，状态码幂等 ≠ 效果幂等）。保留纯函数/幂等面：events
                    # 揭晓（_roll 纯函数 ⛔ 新掷——响应契约键零漂移）+ 成就检测
                    # （INSERT OR IGNORE 幂等）。
                    if st.last_trade_date and \
                            adv_day.isoformat() == st.last_trade_date:
                        _nav_p, _debt_p, _eq_p = _leaderboard_equity(st, es)   # es 锁前 hoist（B265/NC-12）
                        if _eq_p > Decimal("1000000"):
                            _grant_achievement(con, pid, sid, "first_profit")
                        # D255/AP-07（B249）：同日 no-op 分支同款贷款保证金监控
                        # （B234 分支——警告面 additive ⛔ 强平执行同主分支；
                        # G142 漏随动补刀：本分支先于 B240 落地——debt/equity
                        # NC-04 键漏加此处一并补齐）。
                        from kernel.loan import check_margin_call, margin_ratio
                        _mc = check_margin_call(st)
                        _mr = margin_ratio(st)
                        # B251/T-02（D158）：同日 no-op 面维保比例（主分支同形——
                        # es 最近收盘 ≤ 推进日；空头 0 ⇒ None 透传）。
                        _smr = _maintenance_ratio_json(
                            st, _shorts_price_for(es, st, adv_day.isoformat()))
                        from api.events import EVENTS as _EVENTS, roll_event as _roll
                        _ev_today = (_roll(sid, adv_day.isoformat(),
                                           live_store.list_symbols("LIVE"))
                                     if _events_enabled(con, sid) else None)
                        events_out = [] if _ev_today is None else [{
                            "event_id": _ev_today["event_id"],
                            "name": _EVENTS[_ev_today["event_id"]][0],
                            "description": _EVENTS[_ev_today["event_id"]][1],
                            "factor": str(_ev_today["factor"]),
                            "symbols": _ev_today["symbols"]}]
                        con.commit()
                        con.close()
                        return self._json(200, {
                            "season_id": sid, "action": "advance",
                            "trade_date": str(body["trade_date"]),
                            "fills": [], "rejects": [],
                            "actions_applied": [],
                            "liquidations": [], "bots": [],
                            "events": events_out,
                            "pending": _pending_view(st),
                            "cash": str(st.cash), "nav": str(st.nav()),
                             "debt": str(st.debt()),       # D255/G142 漏随动补刀（B249）
                             "equity": str(st.equity()),   # D255/G142：净值=nav−负债（主分支同形）
                             "margin_call": _mc,           # D255/AP-07：强平警告（同主分支）
                             "margin_ratio": str(_mr) if _mr is not None else None,   # D255：负债 0 ⇒ None ⛔ 伪比例
                              "shorts": _shorts_view(st),
                              "maintenance_ratio": _smr,   # B251/T-02：主分支同形（空头 0 ⇒ None）
                              "positions": [{"symbol_id": p.symbol_id, "qty": p.qty,
                                             "avail_qty": p.avail_qty,
                                             "cost_basis": str(p.cost_basis)}
                                            for p in st.positions]})
                    # D184（B173 游戏系统续期序四）：市场事件覆写面——推进撮合/回合/
                    # 强平/定价同源 es（events_enabled=1 ⇒ EventStore read_bars 价格
                    # 覆写——挂单触发/空头强平/回合成交/估值全链事件价；缺省原样
                    # 透传零漂移）。es 锁前构（B265/NC-12/D271——上方 hoist 块；
                    # 锁内构造删——瞬态连接先例同 trade :2449）。
                    # B257/V-02（D263·修法②）：推进跳日闸——处理日游标已起 ⇒
                    # 推进日须在 [游标, 游标后全市场首个有 bar 交易日] 窗内：
                    # ⛔ 跳过已知交易日（GTC 挂单择已知极值日触发 = V-02 收割
                    # 链 trade 面封死后的唯一剩余跳板 + 无单追赶跳传锚——
                    # 双面封死）；⛔ 重入已处理日（游标前重撮合——V-01 同族
                    # 残留面）。游标 ''（首动作前）/ 数据前沿外 = 闸自然放行；
                    # B230 倒拨（< 游戏日）与 B234 同日 no-op（== 游戏日）在前
                    # 维持。
                    if st.last_action_date:
                        _adv_iso = adv_day.isoformat()
                        if _adv_iso < st.last_action_date:
                            con.close()
                            return self._json(
                                400, {"error": f"⛔ 推进日 {adv_day} 早于游戏进度"
                                     f" {st.last_action_date}"
                                     "（已处理日 ⛔ 重入——请推进到游戏进度当日或之后）"})
                        _nxt_day = _next_bar_day(es, live_store,
                                                 st.last_action_date)
                        if _nxt_day and _adv_iso > _nxt_day:
                            con.close()
                            return self._json(
                                400, {"error": f"⛔ 推进日 {adv_day} 超出游戏进度"
                                     f" {st.last_action_date} 的下一交易日 {_nxt_day}"
                                     "（跳日 ⛔——已知交易日不可跳过，请逐日推进）"})
                    # D147：G021 接线——(cursor, adv_day] 窗口企业行动到账（挂单撮合前
                    # 应用——窗口内除权除息先落账再触发挂单）。
                    st, actions_applied = _apply_due_actions(es, st,
                                                             adv_day.isoformat())
                    st = _accrue_short_fees(st, adv_day.isoformat())   # D154：融券费 checkpoint
                    st = _accrue_loan_interest(st, adv_day.isoformat())   # D249/MK-04：贷款利息 checkpoint（计息先于撮合——shorts 先例；赛季内免息修复）
                    fills_all: list = []
                    rejects_all: list = []
                    for sym in sorted({o.symbol_id for o in st.pending_orders}):
                        # B265/NC-12/D271：bar/前收/封板派生 = 锁外预读消费（上方
                        # hoist 块 _pref——peek 挂单 symbol 面；D152 封板派生同款
                        # 双读已在预读完成）。预读缺席（peek→锁窗内并发加单窄窗）
                        # ⇒ 锁内回退现读（同 trade 端点形态）；预读判无该日 bar ⇒
                        # 挂单保留（如实）——每挂单 symbol 必经其一（⛔ 漏处理）。
                        if sym not in _pref:
                            rows = es.read_bars("LIVE", sym, adv_day.isoformat(),
                                                adv_day.isoformat())
                            if not rows:
                                continue                   # 无该日 bar ⇒ 挂单保留（如实）
                            r0 = rows[0]
                            prev_rows = es.read_bars(
                                "LIVE", sym, "1900-01-01",
                                (adv_day - _dt.timedelta(days=1)).isoformat())
                            d_lu, d_ld = _derive_seal(es, sym,
                                                      prev_rows[-1] if prev_rows else None,
                                                      r0)
                            bar = Bar(symbol_id=sym, ts=str(r0["ts"]),
                                      open=_D(str(r0["open"])), high=_D(str(r0["high"])),
                                      low=_D(str(r0["low"])), close=_D(str(r0["close"])),
                                      volume=int(r0["volume"]), halted=bool(r0["halted"]),
                                      limit_up=bool(r0["limit_up"]) or d_lu,
                                      limit_down=bool(r0["limit_down"]) or d_ld)
                        elif _pref[sym] is None:
                            continue                        # 预读判无该日 bar ⇒ 挂单保留（如实）
                        else:
                            bar = _pref[sym]                # 锁外预读 bar（含 D152 封板派生）
                        segment = ("star" if sym.startswith("688")
                                   else "bjb" if sym.startswith(("8", "4", "92"))
                                   else "main")   # O8 板别判定先例 + D114 北交所 bjb
                        # D153：逐 symbol 画像路由（CN/US 混合挂单账户）
                        # B273/D277（GP-05 归因面扩展）：撮合前挂单 side 快照
                        # （kernel Fill ⛔ side——order_id 关联补齐；GTC 挂单
                        # st.pending_orders 持有 OrderIntent 原值）。
                        _sides = {o.order_id: o.side.value
                                  for o in st.pending_orders
                                  if o.symbol_id == sym}
                        res = kernel_step(st, bar, (), _profile_for(sym), segment,
                                          profile_for=_profile_for)   # D157 账户级保证金合并
                        st = res.new_state
                        # B206/C4①（费用分项 additive——同 trade 端点）+ B220/C17
                        # （全分项）：advance 撮合成交同出九键 + 估计标记（回执卡消费）。
                        fills_all.extend({"order_id": f.order_id, "qty": f.qty,
                                          "price": str(f.price),
                                          "costs_total": str(f.costs.total),
                                          "commission": str(f.costs.commission),
                                          "stamp_tax": str(f.costs.stamp_tax),
                                          "transfer_fee": str(f.costs.transfer_fee),
                                          "handling_fee": str(f.costs.handling_fee),
                                          "regulatory_fee": str(f.costs.regulatory_fee),
                                          "sec_fee": str(f.costs.sec_fee),
                                          "finra_taf": str(f.costs.finra_taf),
                                          "spread_cost": str(f.costs.spread_cost),
                                          "impact_cost": str(f.costs.impact_cost),
                                           "estimated_costs": f.estimated_costs,
                                           "symbol_id": sym} for f in res.fills)
                        # B273/D277（GP-05 归因面扩展）：advance 成交持久面
                        # （advance_fills 新表——D267 回执保留语义零改：⛔ 写
                        # trade_receipts；响应即弃历史收口——归因面并源前提）。
                        # 同事务原子（con 全块存活——与 _save_account 同
                        # commit）；强平 liquidations ⛔ 入面（无九费层——瀑布
                        # 对账破面）；bot 回合成交 ⛔ 入面（本 handler 玩家面，
                        # bots_turn 另径）。
                        for f in res.fills:
                            con.execute(
                                "INSERT OR IGNORE INTO advance_fills VALUES"
                                " (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                                (sid, pid, adv_day.isoformat(), f.order_id, sym,
                                 _sides.get(f.order_id, ""), int(f.qty),
                                 str(f.price), str(f.fill_ratio),
                                 str(f.costs.total),
                                 str(f.costs.commission), str(f.costs.stamp_tax),
                                 str(f.costs.transfer_fee), str(f.costs.handling_fee),
                                 str(f.costs.regulatory_fee), str(f.costs.sec_fee),
                                 str(f.costs.finra_taf), str(f.costs.spread_cost),
                                 str(f.costs.impact_cost),
                                 int(f.estimated_costs)))
                        rejects_all.extend({"order_id": rj.order_id,
                                            "reason": rj.reason.value,
                                            "attempted_qty": rj.attempted_qty}
                                           for rj in res.rejects)
                    # D158：自动强平空头（advance 唯一 checkpoint——计提/撮合后
                    # 存账前——loan.check_margin_call 边界对称的账户级风控新增面）。
                    # D184：强平定价同走 es（事件季强平价 = 事件价——全链一致）。
                    # B251/T-02（D158·卷 21 雷②）：价面单源——强平检查与响应
                    # maintenance_ratio 键同闭包同 cache 一次取价（「检查后未变/
                    # 变了都如实」；强平后空头 0 ⇒ None + liquidations 回执交代）。
                    _pf_liq = _shorts_price_for(es, st, adv_day.isoformat())
                    st, liquidations = _maybe_liquidate_shorts(
                        es, st, adv_day.isoformat(), _pf_liq)
                    # D255/AP-07（B249）：advance 面贷款保证金监控接线（「杠杆无
                    # 监控」另根收口——advance 响应原零贷款监控键：计息 checkpoint
                    # （D249）只管账、settle 面（D98 检查/D104 强平）管执行、
                    # /account 面（D106）管权威展示——推进回执 = 玩家主行动面却
                    # 无监控）。警告面 additive ⛔ 强平执行（D97/D104 强平职权 =
                    # settle——设计不变更）；kernel 单源（settle :717 /
                    # account :1342 同源）。
                    from kernel.loan import check_margin_call, margin_ratio
                    _mc = check_margin_call(st)
                    _mr = margin_ratio(st)
                    _smr = _maintenance_ratio_json(st, _pf_liq)   # B251/T-02：强平检查同闭包
                    _save_account(con, sid, st, pid)         # D173：pid 写回
                    bots_turn = _bots_turn(con, es, sid, adv_day)   # D181 回合（D184 事件价）
                    # D183（B172 成就检测二）：赛季首次盈利（equity = nav − 负债
                    # > 初始资金 100 万——_leaderboard_equity 现读口径同源 ⛔ 第二套
                    # equity；es 定价 last_price 刷新仅检测用——不落账）。
                    _nav_p, _debt_p, _eq_p = _leaderboard_equity(st, es)
                    if _eq_p > Decimal("1000000"):
                        _grant_achievement(con, pid, sid, "first_profit")
                    # D184（B173 序四）：市场事件揭晓面——advance 响应 events 键
                    #（additive——事件 (sid, adv_day) 纯函数先在，本请求只揭晓
                    # ⛔ 新掷；禁用季恒空列表；名称/描述 = api.events.EVENTS 注册表
                    # 单源 ⛔ 第二套文案）。
                    from api.events import EVENTS as _EVENTS, roll_event as _roll
                    _ev_today = (_roll(sid, adv_day.isoformat(),
                                       live_store.list_symbols("LIVE"))
                                 if _events_enabled(con, sid) else None)
                    events_out = [] if _ev_today is None else [{
                        "event_id": _ev_today["event_id"],
                        "name": _EVENTS[_ev_today["event_id"]][0],
                        "description": _EVENTS[_ev_today["event_id"]][1],
                        "factor": str(_ev_today["factor"]),
                        "symbols": _ev_today["symbols"]}]
                    con.commit()
                con.close()
                return self._json(200, {
                    "season_id": sid, "action": "advance",
                    "trade_date": str(body["trade_date"]),
                    "fills": fills_all, "rejects": rejects_all,
                    "actions_applied": actions_applied,      # D147 可见性
                    "liquidations": [{"symbol_id": e.symbol_id, "qty": e.qty,
                                      "price": str(e.price),
                                      "costs_total": str(e.costs_total)}
                                     for e in liquidations],   # D158 可见性
                    "bots": bots_turn,                        # D181 bot 回合（advance = 全场回合）
                    "events": events_out,                     # D184 揭晓面（additive）
                    "pending": _pending_view(st),
                    "cash": str(st.cash), "nav": str(st.nav()),
                    "debt": str(st.debt()),        # D246/NC-04 additive
                    "equity": str(st.equity()),    # D246/NC-04：净值=nav−负债（与 leaderboard 同口径）
                    "margin_call": _mc,            # D255/AP-07：强平警告（服务端权威——⛔ 前端重算）
                    "margin_ratio": str(_mr) if _mr is not None else None,   # D255：/account :1342 同形（负债 0 ⇒ None ⛔ 伪比例）
                    "shorts": _shorts_view(st),               # D154 空头视图
                    "maintenance_ratio": _smr,   # B251/T-02：强平检查同闭包（卷 21 雷②；空头 0 ⇒ None）
                    "positions": [{"symbol_id": p.symbol_id, "qty": p.qty,
                                   "avail_qty": p.avail_qty,
                                   "cost_basis": str(p.cost_basis)}
                                   for p in st.positions]})
            if len(parts) == 3 and parts[0] == "season" and parts[2] == "backtest":
                # B147/D167 二期（dsl.py 分期注记兑现）：T1 积木 DSL 回测端点。
                # 数据源 = SYNTH 快照（玩家实验在合成盘——说明书/manual 端点同源；
                # ⛔ BLIND/LIVE 面接触）；成交语义 = t 收盘仓位吃 t→t+1 段收益
                # （G019 前视防线标准语义——runner.run_backtest）；
                # 记账 = ExperimentLedger（G036——每次回测落 Experiment，
                # N 服务端记账 ⛔ 重置/⛔ 客户端传）；metrics = experiment.metrics
                # 物理单源（D164）。输入校验拒（validate_dsl）⇒ 400；
                # 数据面坏（缺格/非正价）⇒ 503（D71 同族归一）。
                # D193（B188）：鉴权 = secret 或注册账户 token（D13 免口令——
                # 「按开户账户而非口令」）；游客仍 401。
                # B280/C26④ 刀一：响应 +boards 三盘对照只读臂（LIVE/SYNTH/BLIND
                # 同树对照——⛔ 记账/⛔ 成绩/⛔ 折算，GP-02 a 不做；缺席诚实注明）。
                if not self._auth_progression():
                    return self._json(401, {"error": "⛔ 回测需注册账户登录或管理口令"})
                sid = parts[1]
                if not SEASON_RE.fullmatch(sid):
                    return self._json(400, {"error": "season_id ⛔ 格式（SYYYYQN）"})
                try:                                       # 平级分支自带 body 解析（B070）
                    body = json.loads(raw_body or b"{}", parse_constant=_reject_json_constant)
                except Exception:
                    return self._json(400, {"error": "body ⛔ JSON"})
                if "dsl" not in body:
                    return self._json(400, {"error": "body ⛔ 缺 dsl"})
                from experiment.dsl import validate_dsl
                try:
                    validate_dsl(body["dsl"])
                except ValueError as e:
                    return self._json(400, {"error": f"dsl ⛔ {str(e)[:160]}"})
                try:
                    snap = _load_synth_snapshot(Path(probes_root), sid)
                except LookupError as e:
                    return self._json(404, {"error": str(e)})
                except ValueError as e:
                    return self._json(404, {"error": str(e)})
                from experiment.ledger import ExperimentLedger, SPLIT_PURGED_EMBARGO
                from experiment.runner import run_backtest
                try:
                    res = run_backtest(body["dsl"], snap["synth_bars"])
                except ValueError as e:
                    return self._json(503, {"error": f"synth 快照 ⛔ {str(e)[:160]}"})
                import datetime as dt
                # D186：hashlib 模块级 import（login 分支 hashlib.compare_digest
                # 先行引用——局部 import 令 do_POST 全作用域遮蔽 ⇒ UnboundLocalError
                # ——B070 同族作用域坑；此处删局部 import 复用模块级）。
                canon = json.dumps(body["dsl"], sort_keys=True,
                                   separators=(",", ":"), ensure_ascii=False)
                tree_hash = hashlib.sha256(canon.encode("utf-8")).hexdigest()
                m = res["metrics"]
                metrics_wire = {"sharpe": str(m["sharpe"]),
                                "cum_ret": str(m["cum_ret"]),
                                "max_dd": str(m["max_dd"])}
                window = f"SYNTH:{res['window'][0]}..{res['window'][1]}"
                led = ExperimentLedger(_experiments_path)
                try:
                    experiment_N = led.record(
                        account_id=MVP_ACCOUNT_ID, season_id=sid,
                        strategy_hash=tree_hash,
                        params_hash=tree_hash,   # DSL 无独立超参面——树即参数（同源双记）
                        train_window=window, valid_window=window,   # MVP 全窗回测（切分实验留后续）
                        split=SPLIT_PURGED_EMBARGO,                # 平台唯一合法切分（D28）
                        metrics=metrics_wire,
                        created_at=dt.datetime.now(dt.timezone.utc).isoformat())   # I4 服务端权威
                finally:
                    led.close()
                boards = _backtest_board_arms(body["dsl"], sid, probes_root,
                                              live_store, res)
                return self._json(200, {
                    "season_id": sid,
                    "experiment_N": experiment_N,
                    "metrics": metrics_wire,
                    "n_ts": res["n_ts"], "n_symbols": res["n_symbols"],
                    "window": window,
                    "boards": boards})
            if len(parts) == 3 and parts[0] == "season" and parts[2] == "shadow":
                # B281/C26④ 刀二（方案 A）：影子注册/换树端点（写面）。
                # 注册策略 → 上场影子：评估窗 = [扫描窗起, min(窗末, 游戏日)]，
                # 推进 ⇒ 窗口伸长（W10——_shadow_view 读时重算）；一玩家一影子
                # ——重注册 = 换树覆写（INSERT OR REPLACE——registered_at 现时
                # 重置）；撤销走 /shadow/unregister。闸序：sid(400) → body/
                # dsl(400——validate_dsl B147 同族) → player_id(400) → _auth_write
                # (401) → RUNNING(400——D172 联动，SETTLED 后 ⛔ 挂影) → _joined
                # (400)。dsl_json = canonical 树文本 + tree_hash = sha256(canon)
                # （backtest 端点同式）。⛔ 记账（ExperimentLedger 零涉）/⛔ 成绩
                # /⛔ 折算（GP-02 a 不做）。响应 = 注册后现读视图（_shadow_view）。
                sid = parts[1]
                if not SEASON_RE.fullmatch(sid):
                    return self._json(400, {"error": "season_id ⛔ 格式（SYYYYQN）"})
                try:
                    body = json.loads(raw_body or b"{}", parse_constant=_reject_json_constant)
                except Exception:
                    return self._json(400, {"error": "body ⛔ JSON"})
                if "dsl" not in body:
                    return self._json(400, {"error": "body ⛔ 缺 dsl"})
                from experiment.dsl import validate_dsl
                try:
                    validate_dsl(body["dsl"])
                except ValueError as e:
                    return self._json(400, {"error": f"dsl ⛔ {str(e)[:160]}"})
                pid = str(body.get("player_id", MVP_ACCOUNT_ID))
                if not PLAYER_RE.fullmatch(pid):
                    return self._json(400, {"error": "player_id ⛔ 格式（1-32 位字母数字_-）"})
                con = _sqlite_connect(db_path)
                _ensure_schema(con)
                if not self._auth_write(con, pid):
                    con.close()
                    return self._json(401, {"error": "⛔ 鉴权失败"
                                              "（secret 或账号 token 拥有该玩家——其一）"})
                _gate = _season_status(con, sid)
                if _gate != "RUNNING":
                    con.close()
                    return self._json(400, {"error": f"season ⛔ {_gate}——影子注册闸门（D172）"})
                if not _joined(con, sid, pid):
                    con.close()
                    return self._json(400, {"error": f"player_id ⛔ 未入季（先 POST /season/{sid}/join）"})
                import datetime as _dt
                canon = json.dumps(body["dsl"], sort_keys=True,
                                   separators=(",", ":"), ensure_ascii=False)
                tree_hash = hashlib.sha256(canon.encode("utf-8")).hexdigest()
                con.execute("INSERT OR REPLACE INTO shadow_registrations"
                            " (season_id, player_id, dsl_json, tree_hash,"
                            " registered_at) VALUES (?,?,?,?,?)",
                            (sid, pid, canon, tree_hash,
                             _dt.datetime.now(_dt.timezone.utc).isoformat()))
                con.commit()
                v = _shadow_view(con, sid, pid, live_store, probes_root)
                con.close()
                return self._json(200, v)
            if len(parts) == 4 and parts[0] == "season" and parts[2] == "shadow" \
                    and parts[3] == "unregister":
                # B281/C26④ 刀二（方案 A）：影子撤销端点（写面；幂等——无注册行
                # ⇒ 200 none 视图同形 ⛔ 报错，auth/logout 同族；RUNNING ⛔ 闸
                # ——撤销 = 移除面非挂影面，settle 后仍可撤）。闸序：sid(400) →
                # body/player_id(400) → _auth_write(401)。响应 = 撤销后现读视图。
                sid = parts[1]
                if not SEASON_RE.fullmatch(sid):
                    return self._json(400, {"error": "season_id ⛔ 格式（SYYYYQN）"})
                try:
                    body = json.loads(raw_body or b"{}", parse_constant=_reject_json_constant)
                except Exception:
                    return self._json(400, {"error": "body ⛔ JSON"})
                pid = str(body.get("player_id", MVP_ACCOUNT_ID))
                if not PLAYER_RE.fullmatch(pid):
                    return self._json(400, {"error": "player_id ⛔ 格式（1-32 位字母数字_-）"})
                con = _sqlite_connect(db_path)
                _ensure_schema(con)
                if not self._auth_write(con, pid):
                    con.close()
                    return self._json(401, {"error": "⛔ 鉴权失败"
                                              "（secret 或账号 token 拥有该玩家——其一）"})
                con.execute("DELETE FROM shadow_registrations"
                            " WHERE season_id=? AND player_id=?", (sid, pid))
                con.commit()
                v = _shadow_view(con, sid, pid, live_store, probes_root)
                con.close()
                return self._json(200, v)
            if len(parts) == 4 and parts[0] == "season" and parts[2] == "ml" \
                    and parts[3] == "experiment":
                # B179（T2 Pyodide 档）：ML 实验提交端点（docs/07 §一 I4 + §六）。
                # 玩家浏览器 Pyodide 训练（服务端 ⛔ 执行用户 Python）⇒ 提交
                # {code, weights, eval_from?, eval_to?}——weights = 模型输出信号
                # （目标仓位——I4 信号-only ⛔ 输出成交价）；闸序：auth(401) →
                # sid(400) → body(400) → AST 泄漏扫描(400——成绩作废 ⛔ 记账) →
                # SYNTH 快照(404) → 数据面预检(503——D71 归一) → weights 校验+权威重跑
                # (400/200) → ExperimentLedger 记账 N 递增（G036）；
                # metrics = experiment.metrics 物理单源（D164）⛔ 第二套口径；
                # W·R 语义 = runner G019 同款（t 收盘仓位吃 t→t+1 段收益）；
                # D200（B195）：鉴权 = secret 或注册账户 token（D13 免口令延伸
                # 拍板「同免口令：登录 token 也可用」）——游客/伪 token 仍 401。
                if not self._auth_progression():
                    return self._json(401, {"error": "⛔ 实验提交需注册账户登录或管理口令"})
                sid = parts[1]
                if not SEASON_RE.fullmatch(sid):
                    return self._json(400, {"error": "season_id ⛔ 格式（SYYYYQN）"})
                try:
                    body = json.loads(raw_body or b"{}", parse_constant=_reject_json_constant)
                except Exception:
                    return self._json(400, {"error": "body ⛔ JSON"})
                if "code" not in body or "weights" not in body:
                    return self._json(400, {"error": "body ⛔ 缺 code/weights"})
                eval_from = body.get("eval_from")
                eval_to = body.get("eval_to")
                for k, v in (("eval_from", eval_from), ("eval_to", eval_to)):
                    if v is not None and not isinstance(v, str):
                        return self._json(400, {"error": f"{k} ⛔ 须为 ts 字符串或省略"})
                from api.ml_lab import (build_ml_dataset, scan_code_leaks,
                                        run_weights_experiment, weights_canon_hash)
                leak = scan_code_leaks(body["code"])
                if leak is not None:
                    return self._json(400, {"error": f"code ⛔ {leak}"})
                try:
                    snap = _load_synth_snapshot(Path(probes_root), sid)
                except LookupError as e:
                    return self._json(404, {"error": str(e)})
                except ValueError as e:
                    return self._json(404, {"error": str(e)})
                try:
                    build_ml_dataset(snap["synth_bars"])   # 数据面前置预检（缺格/空窗 → 503）
                except ValueError as e:
                    return self._json(503, {"error": f"synth 快照 ⛔ {str(e)[:160]}"})
                try:
                    res = run_weights_experiment(body["weights"], snap["synth_bars"],
                                                 eval_from=eval_from, eval_to=eval_to)
                except ValueError as e:
                    return self._json(400, {"error": f"weights ⛔ {str(e)[:160]}"})
                import datetime as dt
                from experiment.ledger import ExperimentLedger, SPLIT_PURGED_EMBARGO
                code_hash = hashlib.sha256(
                    str(body["code"]).encode("utf-8")).hexdigest()
                m = res["metrics"]
                metrics_wire = {"sharpe": str(m["sharpe"]),
                                "cum_ret": str(m["cum_ret"]),
                                "max_dd": str(m["max_dd"])}
                window = f"SYNTH:{res['window'][0]}..{res['window'][1]}"
                eval_window = f"SYNTH:{res['eval_window'][0]}..{res['eval_window'][1]}"
                led = ExperimentLedger(_experiments_path)
                try:
                    experiment_N = led.record(
                        account_id=MVP_ACCOUNT_ID, season_id=sid,
                        strategy_hash=code_hash,          # 源码面（T2 两面：code/信号分记）
                        params_hash=weights_canon_hash(   # 信号面（weights+eval 窗 canonical）
                            body["weights"], eval_from, eval_to),
                        train_window=window, valid_window=eval_window,
                        split=SPLIT_PURGED_EMBARGO,       # 平台唯一合法切分（D28）
                        metrics=metrics_wire,
                        created_at=dt.datetime.now(dt.timezone.utc).isoformat())   # I4 服务端权威
                finally:
                    led.close()
                return self._json(200, {
                    "season_id": sid,
                    "experiment_N": experiment_N,
                    "metrics": metrics_wire,
                    "n_ts": res["n_ts"], "n_symbols": res["n_symbols"],
                    "window": window, "eval_window": eval_window})
            if len(parts) == 3 and parts[0] == "season" and parts[2] == "settle":
                # B165（差距②重构）：前置闸自持（原 1089 三合一匹配段 fallthrough 拆除——
                #      闸序同构：secret(401) → sid(400) → body(400)——功能零漂移）。
                if not self._check_secret():
                    return self._json(401, {"error": "⛔ secret 校验失败"})   # ⛔回显 secret 值
                sid = parts[1]
                if not SEASON_RE.fullmatch(sid):
                    return self._json(400, {"error": "season_id ⛔ 格式（SYYYYQN）"})
                try:
                    body = json.loads(raw_body or b"{}", parse_constant=_reject_json_constant)
                except Exception:
                    return self._json(400, {"error": "body ⛔ JSON"})
                # D71：**server_rerun = 服务端重算**（B040 的 body 传 server_rerun 口径废止——
                #      D39 float 污染教训 + I4 服务端权威；数据源 = BLIND 快照，I6 服务面）
                # D172：结算闸门前置——非 RUNNING ⛔ 结算（已结算赛季重结算 = 400 归一
                #      D172 ③——G055 二连 settle 语义随动改判：幂等 noop → 闸门拒
                #      （双发防线升级——settle() 内核幂等语义仍留）；无行 = RUNNING
                #      向后兼容 D172 ②——既有单结算证人零破坏）。
                con = _sqlite_connect(db_path)
                _ensure_schema(con)
                _pre_status = _season_status(con, sid)
                con.close()
                if _pre_status != "RUNNING":
                    return self._json(400, {"error": f"season ⛔ {_pre_status}——结算闸门（D172）"})
                from season.settlement import settle
                if "client_claim" not in body or not isinstance(body["client_claim"], dict):
                    return self._json(400, {"error": "body ⛔ 缺 client_claim（dict）"})
                try:
                    snap = _load_snapshot(Path(probes_root), sid)
                except LookupError as e:
                    return self._json(404, {"error": str(e)})
                except ValueError as e:
                    return self._json(503, {"error": str(e)})
                try:
                    server_rerun = _recompute_metrics(snap["blind_bars"])
                    r = settle(body["client_claim"], server_rerun)
                except Exception as e:
                    return self._json(400, {"error": f"settle ⛔ {str(e)[:120]}"})
                # D98 二期：settle 贷款利息结算接线（服务端权威计息——D71/D72/D83 同族——
                #      ⛔ body 传利息；强平检查 = check_margin_call 需完整 AccountState nav
                #      上下文（持仓/价格）——负债账本无持仓——留三期/四期账户状态整合
                #      （D98 范围收缩注记 ⛔ 假接线））。
                # D102：settle 贷款利息结算接线（服务端权威计息——D71/D72/D83 同族——
                #      ⛔ body 传利息；**强平检查接线**（D98 收缩注记兑现——check_margin_call
                #      基于持久化 AccountState——positions 空态下 nav = cash——**完整强平
                #      （含持仓变现）= 交易端点实现后**（D102 注记）——margin_call = 警告
                #      字段 ⛔ 自动强平执行）。
                # D174（B153 一期刀三）：settle 按玩家混合形态（question 三拍板②）：
                #   body 带 player_id = 单结算指定玩家（PLAYER_RE/_joined 闸；
                #     ⛔ 状态转移——RUNNING 维持——其余玩家续结算；全员收口走批量）；
                #   body 不带 = 批量全员（该季 account_states 全行含 MVP 逐账户
                #     跑完整管线 _settle_account + 尾部 RUNNING→SETTLED 转移
                #     ——D172 维持——赛季结算语义）。
                # 顶层字段 = 主账户结果（批量 = MVP 缺省账户——既有证人零破坏；
                # 单结算 = 指定玩家）；players 键 additive 按 player_id 分组。
                pid = body.get("player_id")
                if pid is not None and not isinstance(pid, str):
                    return self._json(400, {"error": "player_id ⛔ 非 str"})
                con = _sqlite_connect(db_path)
                _ensure_schema(con)
                # D184（B173 序四）：结算定版面事件覆写（_settle_account 强平/
                # 定版 _leaderboard_equity 同源 es——events_enabled=1 ⇒
                # EventStore；缺省原样透传零漂移；live_store None ⇒ None 透传
                # ——D175 兜底语义不变）。
                es = _event_store(con, live_store, sid)
                players_out: dict = {}
                if pid is None:                             # 批量全员 + 赛季收口
                    # NC-02（B242/D248）：批量结算改持全锁序——本季全部玩家锁
                    # 按 player_id 字典序一次抢占（排序 = ⛔ 死锁；单锁持有者
                    # trade/advance ⛔ 成环），settle + 尾部定版写全程锁内、
                    # commit 后才放锁。旧形「逐玩家取放锁 + 尾部 :2980 锁外
                    # commit」⇒ 竞态窗：settle 释放玩家锁后未提交，并发 trade
                    # 读旧值覆写已结算行（计息/强平回退——卷 10 :20-26）。
                    import contextlib as _cl
                    _pids = [p_ for (p_,) in con.execute(
                        "SELECT player_id FROM account_states"
                        " WHERE season_id=? ORDER BY player_id",
                        (sid,)).fetchall() if not _is_guest(p_)]   # B295：游客 ⛔ 入批量结算
                    with _cl.ExitStack() as _locks:
                        for p_ in _pids:
                            _locks.enter_context(_player_lock(sid, p_))
                        for p_ in _pids:
                            players_out[p_] = _settle_account(
                                con, es, liq_config_path, snap, sid, p_)
                        # D172：结算尾部状态转移——RUNNING → SETTLED（settled_at 服务端权威 I4；
                        # 无行 = RUNNING ⇒ 直接落 SETTLED 行——显式受状态机管：此后本季
                        # trade/advance/settle 全闸拒）。
                        import datetime as _dt
                        _settled_at = _dt.datetime.now(_dt.timezone.utc).isoformat()
                        if con.execute("SELECT 1 FROM seasons WHERE season_id=?",
                                       (sid,)).fetchone() is not None:
                            con.execute("UPDATE seasons SET status='SETTLED', settled_at=?"
                                        " WHERE season_id=?", (_settled_at, sid))
                        else:
                            con.execute("INSERT INTO seasons"
                                        " (season_id, status, opened_at, settled_at,"
                                        " archived_at) VALUES (?,?,?,?,?)",
                                        (sid, "SETTLED", None, _settled_at, None))
                        # D175（B154 二期刀一）：批量结算尾部战绩定版落表（question 拍板③）
                        # ——leaderboard 定版镜像（players ⋈ account_states 内连——
                        # mvp-player ⛔ 列；排序 equity 降序 + 平局 player_id 字典序
                        # I2 同构 D174）；定版存档面 = 历史可查 ⛔ live_store 依赖
                        # （None ⇒ nav() 持久化价/成本估兜底——_leaderboard_equity
                        # D175 容忍）；created_at = settled_at 同刻（I4 服务端权威）；
                        # 运行时现算 leaderboard 语义 D174 不变（两语义有意并行）；
                        # INSERT OR REPLACE = 定版幂等重写（闸门后单次落——双发防线
                        # = D172 结算闸门兜底——G055 同族）。
                        # B272/D276（GP-06 刀）：定版池排除系统 bot（08 卷 GP-06
                        # 首选一刀——bots.is_system_bot 单源判别，reopen 承接排除
                        # 同族先例）：bot 有 players 行（D181）+ account_states 行
                        # ⇒ 原样入池——固定策略霸榜挤占人类名次/奖牌/成就
                        # （survivor/medalist/tier_legend）。bot 结算照走（players_out
                        # 计息/强平诚实），仅定版名次/段位/奖牌/成就面退出人类池。
                        from api import bots as _bots
                        _pool = [row for row in con.execute(
                            "SELECT a.player_id FROM account_states a"
                            " JOIN players p ON p.player_id = a.player_id"
                            " WHERE a.season_id=? ORDER BY a.player_id",
                            (sid,)).fetchall()
                            if not _bots.is_system_bot(row[0])
                            and not _is_guest(row[0])]   # B295：游客 ⛔ 定版池
                        _frozen = []
                        for (p_,) in _pool:
                            _nav, _debt, _eq = _leaderboard_equity(
                                _load_account(con, sid, p_), es)   # D184 事件价定版
                            _frozen.append((p_, _eq))
                        _frozen.sort(key=lambda e: (-e[1], e[0]))
                        for _i, (p_, _eq) in enumerate(_frozen):
                            _tier = _tier_for(_eq)
                            _medal = _medal_for(_i + 1)
                            con.execute(
                                "INSERT OR REPLACE INTO season_results"
                                " (season_id, player_id, final_rank, equity, tier,"
                                " medal, created_at) VALUES (?,?,?,?,?,?,?)",
                                (sid, p_, _i + 1, str(_eq), _tier,
                                 _medal, _settled_at))
                            # D183（B172 成就检测三）：定版三成就——赛季完成（定版
                            # 参与者）/奖牌得主（final_rank ≤ 3——金/银/铜 D176）/
                            # 传奇段位（return ≥ +10% LEGEND D176 四档绝对收益）。
                            _grant_achievement(con, p_, sid, "survivor")
                            if _medal is not None:
                                _grant_achievement(con, p_, sid, "medalist")
                            if _tier == "LEGEND":
                                _grant_achievement(con, p_, sid, "tier_legend")
                        con.commit()   # NC-02：锁内提交——放锁后 ⛔ 未提交窗
                else:                                       # 单结算指定玩家
                    if not PLAYER_RE.fullmatch(pid):
                        con.close()
                        return self._json(400, {"error": "player_id ⛔ 格式（1-32 位字母数字_-）"})
                    if pid != MVP_ACCOUNT_ID and not _joined(con, sid, pid):
                        con.close()
                        return self._json(400, {"error": f"player_id ⛔ 未入季（先 POST /season/{sid}/join）"})
                    with _player_lock(sid, pid):   # D238：per-player 写锁（AP-01——RMW 互斥）
                        players_out[pid] = _settle_account(
                            con, es, liq_config_path, snap, sid, pid)   # D184 事件价
                        con.commit()   # NC-02（B242/D248）：commit 移入玩家锁内——放锁后 ⛔ 未提交窗（并发 trade 读旧值覆写已结算行）
                top = players_out.get(MVP_ACCOUNT_ID if pid is None else pid,
                                      {"actions_applied": [], "loan": None,
                                       "margin_call": None, "liquidation": None})
                con.commit()
                con.close()
                return self._json(200, {"official": {k2: str(v2) for k2, v2 in r["official"].items()},
                                        "divergence": r["divergence"],
                                        "diverged": r["diverged"],
                                        "actions_applied": top["actions_applied"],   # D150 可见性
                                        "loan": top["loan"],
                                        "margin_call": top["margin_call"],
                                        "liquidation": top["liquidation"],
                                        "players": players_out,   # D174：per-账户分组（additive）
                                        "recompute": "server-side（D71——快照等权组合）"})
            if len(parts) == 3 and parts[0] == "season" and parts[2] == "rank":
                # B165（差距②重构）：前置闸自持（rank ⛔ 读 body 但解析即校验：
                #      坏 body 400 现语义保持——闸序同构零漂移）。
                # D193（B188）：鉴权 = secret 或注册账户 token（D13 免口令——
                # 「按开户账户而非口令」）；游客仍 401（⛔回显 secret 值）。
                if not self._auth_progression():
                    return self._json(401, {"error": "⛔ 查询分位需注册账户登录或管理口令"})
                sid = parts[1]
                if not SEASON_RE.fullmatch(sid):
                    return self._json(400, {"error": "season_id ⛔ 格式（SYYYYQN）"})
                # D209（B203）：缓存命中即时返回（鉴权闸后——⛔ 缓存旁路权限；
                # 分位与玩家无关——同季所有玩家同值，G105 一致性臂）。
                if sid in _rank_cache:
                    return self._json(200, {**_rank_cache[sid], "cache_hit": True})
                try:
                    body = json.loads(raw_body or b"{}", parse_constant=_reject_json_constant)   # 解析即校验（rank ⛔ 使用）
                except Exception:
                    return self._json(400, {"error": "body ⛔ JSON"})
                # D72：blind_percentile = 服务端重算（B040 的 body 传 percentile 口径废止）；
                # D83：**synth/live α = 服务端重算**（B045 注记的 body ⛔ 演示口径废止——
                #      口径 = 各盘等权组合 sharpe（_recompute_metrics 同构复用 ⛔ 另立第二套）；
                #      数据源 = probes 注册口径：synth_snapshot.json（合成盘 bars）+
                #      live_scan.json（LIVE 盘窗口注册）+ live_store 只读现读重算）。
                from season.rank import assert_rank_purity, official_rank
                try:
                    snap = _load_snapshot(Path(probes_root), sid)
                except LookupError as e:
                    return self._json(404, {"error": str(e)})
                except ValueError as e:
                    return self._json(503, {"error": str(e)})
                try:
                    synth_snap = _load_synth_snapshot(Path(probes_root), sid)
                except LookupError as e:
                    return self._json(404, {"error": str(e)})
                except ValueError as e:
                    return self._json(503, {"error": str(e)})
                try:
                    scan = _load_live_scan(Path(probes_root), sid)
                except LookupError as e:
                    return self._json(404, {"error": str(e)})
                except ValueError as e:
                    return self._json(503, {"error": str(e)})
                if live_store is None:
                    return self._json(503, {"error": "live_store ⛔ 未注入"
                                             "（D83——live_alpha 服务端重算需要）"})
                try:
                    pct = _recompute_percentile(snap["blind_bars"])
                    sa = _recompute_metrics(synth_snap["synth_bars"])["sharpe"]
                    # B291/ENG：live_scan 517 标逐标读 → 单条 IN 查询（首查 9.0s → 实测收口）
                    rows = live_store.read_bars_many(
                        "LIVE", scan["symbols"], scan["window"][0], scan["window"][1])
                    # B282/D286：共用 LIVE 物化层（潜伏缺格-400 根除——生产
                    # 517 标的缺格面照算 + 注记；全格面恒等零影响）
                    la_bars, _la_note = _live_materialize(rows, scan["symbols"])
                    if not la_bars:
                        raise ValueError("LIVE 面窗内不足 2 个交易日（物化后仍空）")
                    la = _recompute_metrics(la_bars)["sharpe"]
                    r = official_rank(pct, sa, la)
                    assert_rank_purity(r)                    # G047 purity 服务面复验
                except ValueError as e:
                    return self._json(400, {"error": str(e)})
                _rb = {"official": {"value": str(r["official"]["value"]),
                                    "source": r["official"]["source"]},
                       "diagnostics": {k2: str(v2) for k2, v2
                                       in r["diagnostics"].items()},
                       "recompute": "server-side（D72——BLIND 演示池分位；"
                                    "D83——SYNTH/LIVE 盘等权 sharpe）"}
                _rank_cache[sid] = _rb          # D209：赛季静态面——落缓存
                return self._json(200, {**_rb, "cache_hit": False})
            return self._json(404, {"error": "not found"})

    return Handler


def make_server(*, probes_root: Path, db_path: Path, secret: str,
                host: str = "127.0.0.1", tls_cert: str | None = None,
                tls_key: str | None = None, live_store=None, liq_config_path=None,
                experiments_path=None):
    """D67 绑定口径：⛔ 非 127.0.0.1 绑定 ⛔ 无 TLS（生产防线）——TLS 证书经参数/env 注入。
    liq_config_path 透传 make_handler（D104——强平 auto_repay 开关配置）；
    experiments_path 透传（B147——G036 回测记账账本路径）。"""
    handler = make_handler(probes_root=probes_root, db_path=db_path, secret=secret,
                           live_store=live_store, liq_config_path=liq_config_path,
                           experiments_path=experiments_path)
    srv = ThreadingHTTPServer((host, 0), handler)
    if tls_cert and tls_key:
        import ssl
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(tls_cert, tls_key)
        srv.socket = ctx.wrap_socket(srv.socket, server_side=True)
    elif host != "127.0.0.1":
        srv.server_close()
        raise ValueError(
            f"⛔ 绑定 {host} ⛔ 无 TLS（D67 生产防线——MARKETTWIN_TLS_CERT/KEY 注入或回退 127.0.0.1）")
    return srv


def main():
    sec = server_secret()                                # ⛔ env 缺失即拒起（D55）
    root = Path(__file__).resolve().parents[2]
    sys.path.insert(0, str(root / "packages"))           # 直跑场景 ⛔ 假设 path（B055）
    from store import Store
    live = Store(root / "data" / "market.duckdb")        # D83：live_alpha 数据源（只读实底）
    cert = os.environ.get("MARKETTWIN_TLS_CERT") or None
    key = os.environ.get("MARKETTWIN_TLS_KEY") or None
    srv = make_server(probes_root=root / "probes",
                      db_path=root / "data" / "api_models.db", secret=sec,
                      host=os.environ.get("MARKETTWIN_BIND", "127.0.0.1"),
                      tls_cert=cert, tls_key=key, live_store=live)
    port = srv.server_address[1]
    scheme = "https" if (cert and key) else "http"
    print(f"markettwin-api MVP listening on {scheme}://127.0.0.1:{port}（D67——"
          f"TLS {'ON' if scheme == 'https' else 'OFF（⛔ 仅 127.0.0.1）'}；生产部署口径随 M4）",
          flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()