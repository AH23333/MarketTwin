// src/api.ts —— 数据接入层（D68 数据源参数化 + B087 面板化重组后的单点出口）。
// file 模式 = 运行时拷贝 ./snapshot.json + ./audit.json（⛔ 交互端点——「⛔ 假交互」纪律延续）；
// api 模式 = http://127.0.0.1:{port} 直连 packages/api/server.py（⛔ 发明端点/参数）。
// secret 纪律（D55/D100）：env 真值只在服务端；前端用户自输、sessionStorage 本会话态、⛔ 进 URL/localStorage。
// 登录 token 例外（D194/B189 开局页配套）：localStorage 本机持久——「继续游戏」一键续玩；
// 7 天 TTL 服务端权威裁决，/auth/me 校验失败即清态回开局面；secret 仍 sessionStorage 不动。

import type {
  Snapshot, DemoAudit, AccountStateView, LoanState, TradeResult, SettleResult,
  RankResult, RevealResult, LoanActionResult, GeneratorManualView, BacktestResultView,
  SeasonStatusView, SeasonPlayersView, LeaderboardView, ReportView, SeasonsView,
  SeasonDefaultView, AttributionView,
  PlayerProfileView, OpenResultView, ArchiveResultView, ReopenResultView, RegisterResultView, JoinResultView,
  GuestSessionView,
  BotsSpawnResultView,
  DataHealthView, AuthRegisterResultView, AuthLoginResultView, AuthMeView,
  TeachingLevelMeta, TeachingLevelPayload, TeachingAttempt, TutorialQuestStatus,
  MlDatasetView, MlWeight, MlExperimentResultView, QuotesView, BarsView, DataIndexView,
  ShadowAccountView,
} from "./types.js";

const params = new URLSearchParams(location.search);

export const SRC: "api" | "file" = params.get("src") === "api" ? "api" : "file";
export const PORT: string = params.get("port") ?? "8765";
// D200（B195/D14 选项 c）：SEASON 可变——api 模式无 ?season= 显式参数时初值空串，
// boot 首步 resolveSeason() 以 GET /season/default 服务端权威解析填充；file 模式
// 维持 S2026Q1 缺省（FILE_MAP 键模块加载期求值依赖——⛔ 空串键）。
export let SEASON: string = params.get("season")
  ?? (SRC === "api" ? "" : "S2026Q1");
export const API_BASE: string = SRC === "api" ? `http://127.0.0.1:${PORT}` : ".";

// file 模式拷贝映射（D68 同构消费——两源同一组路径键）
// manual.json = 生成器说明书运行时拷贝（B145/D166——snapshot/audit 同口径 gitignored）
const FILE_MAP: Record<string, string> = {
  [`/season/${SEASON}/snapshot`]: "./snapshot.json",
  [`/season/${SEASON}/manual`]: "./manual.json",
  "/probes/teaching-demo": "./audit.json",
  "/data/health": "./data-health.json",   // B167（差距③序二刀二）：数据健康运行时拷贝（snapshot/manual 同口径 gitignored）
};

export class ApiError extends Error {
  code: number;
  constructor(code: number, message: string) {
    super(message);
    this.name = "ApiError";
    this.code = code;
  }
}

function resolvePath(apiPath: string): string {
  if (SRC === "api") return API_BASE + apiPath;
  const mapped = FILE_MAP[apiPath];
  if (!mapped) {
    throw new ApiError(0, `file 模式无此数据拷贝（${apiPath}）——交互/扩展面请走 ?src=api&port=NNNN`);
  }
  return mapped;
}

async function request<T>(apiPath: string, init?: RequestInit, timeoutMs = 15000): Promise<T> {
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), timeoutMs);
  try {
    const url = resolvePath(apiPath);
    const resp = await fetch(url, { ...init, signal: ctrl.signal });
    const text = await resp.text();
    let obj: unknown;
    try {
      obj = JSON.parse(text);
    } catch {
      throw new ApiError(resp.status, `HTTP ${resp.status} 非 JSON 响应（${apiPath}）`);
    }
    if (!resp.ok) {
      const msg = obj && typeof obj === "object" && "error" in obj
        ? String((obj as Record<string, unknown>).error)
        : `HTTP ${resp.status}（${apiPath}）`;
      throw new ApiError(resp.status, msg);
    }
    return obj as T;
  } catch (e) {
    if (e instanceof ApiError) throw e;
    if (e instanceof Error && e.name === "AbortError") {
      throw new ApiError(0, `请求超时：${apiPath}——api 模式先确认 server 已起 + port 正确`);
    }
    throw new ApiError(0, `${String(e)}`);
  } finally {
    clearTimeout(timer);
  }
}

function getJSON<T>(path: string, timeoutMs = 15000): Promise<T> {
  return request<T>(path, undefined, timeoutMs);
}

export function postJSON<T>(path: string, body: unknown, timeoutMs = 15000): Promise<T> {
  if (SRC !== "api") {
    return Promise.reject(new ApiError(0, "file 模式不支持此操作——以 ?src=api&port=NNNN 打开后操作"));
  }
  // D186（B175 登录体系序一）：登录态 token 并行注入（X-Auth-Token——服务端
  // _auth_write 双鉴权：secret 或 token 拥有该玩家——玩家操作免 secret 拍板②；
  // ⛔ 依赖 token 替代 secret：管理面（开赛/结算/归档/bots）仍校验 secret）。
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    "X-Server-Secret": getSecret(),
  };
  const tok = getAuthToken();
  if (tok) headers["X-Auth-Token"] = tok;
  // B295/D295：游客会话令牌并行注入（服务端 _auth_write 第三路——仅本人 pid；
  // 跨游客/伪造/过期 ⇒ 401）。登录态与游客态互斥（setAuthToken 非空清游客）。
  const gtok = getGuestToken();
  if (gtok) headers["X-Guest-Token"] = gtok;
  return request<T>(path, {
    method: "POST",
    headers,
    body: JSON.stringify(body),
  }, timeoutMs);
}

// ---------------- secret（本会话内存态——D100 注记义务） ----------------
export function getSecret(): string {
  try {
    return sessionStorage.getItem("markettwin.secret") ?? "";
  } catch {
    return "";   // 沙箱拒绝 sessionStorage ⇒ 空（各写面自然 401 显式暴露，⛔ 假成功）
  }
}
export function setSecret(v: string): void {
  try {
    if (v) sessionStorage.setItem("markettwin.secret", v);
    else sessionStorage.removeItem("markettwin.secret");
  } catch { /* 存不上不阻塞演示——每次操作需在请求头现给 */ }
}

// ---------------- 当前玩家（D196/B191 翻 D177 拍板②：localStorage 本机持久——LF3-01 身份断链修复配套） ----------------
// 翻案理由：player_id 是身份指针非凭据（secret/token 才受持久化红线约束——D100/D55 面不动）；
// 「注册→刷新→还是我」是游戏基本体验（loomy-found 卷 04 LF-UX-05/卷 10 LF3-01 实证：
// sessionStorage 玩家态使开局页登录闭环名存实亡——token 持久而玩家丢回演示账户）。
export function getPlayerId(): string {
  // B295/D295：游客会话优先——会话级账户（sessionStorage）在本次标签页内覆盖本机
  // 记住的注册档案；登出/注册即清游客态（setPlayerId/setAuthToken 单点）。
  const gp = getGuestPid();
  if (gp && getGuestToken()) return gp;
  try {
    return localStorage.getItem("markettwin.player") ?? "";
  } catch {
    return "";   // 沙箱拒绝 localStorage ⇒ 空（未设玩家态——各操作按需现输）
  }
}
export function setPlayerId(v: string): void {
  clearGuestSession();   // B295：切换/清除玩家 = 离开游客会话（⛔ 游客态残留遮蔽新身份）
  try {
    if (v) localStorage.setItem("markettwin.player", v);
    else localStorage.removeItem("markettwin.player");
  } catch { /* 存不上不阻塞演示——操作时需现输 */ }
}

// ---------------- 游客会话（B295/D295——per-session 专属体验账户） ----------------
// 存 sessionStorage（⛔ localStorage）：关标签页即释放 = 「可重开一局」的边界；
// token = 游客账户写面凭证（本人 pid 专用——⛔ 账号档案凭证）。
export function getGuestToken(): string {
  try {
    return sessionStorage.getItem("markettwin.guest.token") ?? "";
  } catch {
    return "";
  }
}
export function getGuestPid(): string {
  try {
    return sessionStorage.getItem("markettwin.guest.player") ?? "";
  } catch {
    return "";
  }
}
export function setGuestSession(token: string, pid: string): void {
  try {
    sessionStorage.setItem("markettwin.guest.token", token);
    sessionStorage.setItem("markettwin.guest.player", pid);
  } catch { /* 存不上 ⇒ 本次操作已按游客 pid 发出；刷新回落公共演示账户（诚实降级） */ }
}
export function clearGuestSession(): void {
  try {
    sessionStorage.removeItem("markettwin.guest.token");
    sessionStorage.removeItem("markettwin.guest.player");
  } catch { /* 同上 */ }
}
export function isGuestPlayer(): boolean {
  return !!getGuestToken() && !!getGuestPid();
}

// ---------------- 账号登录态（D194/B189 翻 D186 拍板②：localStorage 本机持久——开局页「继续游戏」配套） ----------------
export function getAuthToken(): string {
  try {
    return localStorage.getItem("markettwin.token") ?? "";
  } catch {
    return "";   // 沙箱拒绝 localStorage ⇒ 空（未登录态——auth 端点自然 401 显式暴露）
  }
}
export function setAuthToken(v: string): void {
  if (v) clearGuestSession();   // B295：登录 = 离开游客会话（游客操作 ⛔ 带入账号档案）
  try {
    if (v) localStorage.setItem("markettwin.token", v);
    else localStorage.removeItem("markettwin.token");
  } catch { /* 存不上不阻塞——开局页/账号页每次现登 */ }
}

// ---------------- 端点词汇表（唯一出处 = server.py 现读） ----------------
export const api = {
  health(): Promise<{ ok: boolean; service: string; mvp: boolean }> {
    return getJSON("/health");
  },
  // GET /data/health——数据健康（B166/差距③序二刀一/G083）：每源 source_id × board
  // 两键分组聚合（条数/标的数/min-max ts + freshness 三值分布）——⛔ secret 公开读面
  dataHealth(): Promise<DataHealthView> {
    return getJSON("/data/health");
  },
  // GET /data/quotes——LIVE 可交易标的最新行情（B190/D195 游戏外壳批二·交易台
  // 标的点选：点选列表实底；⛔ secret 公开读面。file 模式 ⛔ JSON 映射——
  // renderTrade api-only 交互面，file 假交互纪律延续）。
  dataQuotes(): Promise<QuotesView> {
    return getJSON("/data/quotes");
  },
  // GET /data/bars/{sym}/{days}——单标的最近 N 根 bar（B193/D198 游戏外壳批三·
  // 核心循环一屏：交易台行情速览卡迷你 K 线实底；⛔ secret 公开读面；days 纯
  // 路径段（⛔ query）；file 模式 ⛔ JSON 映射——renderTrade api-only 纪律延续）。
  dataBars(symbolId: string, days: number): Promise<BarsView> {
    return getJSON(`/data/bars/${encodeURIComponent(symbolId)}/${days}`);
  },
  dataIndex(board: "LIVE" | "SYNTH" | "BLIND", days: number): Promise<DataIndexView> {
    return getJSON(`/data/index/${board}/${days}`);
  },
  snapshot(): Promise<Snapshot> {
    return getJSON(`/season/${SEASON}/snapshot`);
  },
  teaching(): Promise<DemoAudit> {
    return getJSON("/probes/teaching-demo");
  },
  // B178/D188 教学互动化：三端点（公开面——进度 localStorage 客户端管；file 模式 ⛔ 互动降级只读）
  teachingLevels(): Promise<{ levels: TeachingLevelMeta[] }> {
    return getJSON("/teaching/levels");
  },
  teachingLevel(n: number): Promise<TeachingLevelPayload> {
    return getJSON(`/teaching/level/${n}`);
  },
  teachingAttempt(n: number, answer: string): Promise<TeachingAttempt> {
    return postJSON(`/teaching/level/${n}/attempt`, { answer });
  },
  // D190（B181）第一局任务链：真实流程引导状态现读（公开面——完成态 = 真实库
  // 派生 ⛔ 打卡制；未注册/未入季 = 全未完成事实如实返回）
  tutorialQuest(season: string, player: string): Promise<TutorialQuestStatus> {
    return getJSON(`/teaching/quest/${season}/${player}`);
  },
  // D178（B157）：玩家上下文贯穿——pid 非空走 D173 路径形（len==4），空 = MVP 缺省账户
  // （additive 拍板②：未选玩家维持既有语义零漂移）；未入季玩家读面 = 默认初始态（服务端 ⛔ 闸）。
  // 超时放宽 25s（B282 实收）：真实数据面推进/回测挤占 sqlite 写锁时 account 曾
  // 15s abort（验收实锤 ×2）——顶栏/总览骨干读面放宽优先于报错。
  account(pid: string = getPlayerId()): Promise<AccountStateView> {
    return getJSON(pid
      ? `/season/${SEASON}/account/${encodeURIComponent(pid)}`
      : `/season/${SEASON}/account`, 25000);
  },
  loan(pid: string = getPlayerId()): Promise<LoanState> {
    return getJSON(pid
      ? `/season/${SEASON}/loan/${encodeURIComponent(pid)}`
      : `/season/${SEASON}/loan`);
  },
  // B271/D275（GP-01 归因上桌第一刀）：玩家季内归因面（成本瀑布 + 行为指标
  // ——服务端 report 模块单源；⛔ secret 公开读面——account 同款语义；
  // pid 形 = D173 路径形，空 = MVP 缺省账户向后兼容）。
  attribution(pid: string = getPlayerId()): Promise<AttributionView> {
    return getJSON(pid
      ? `/season/${SEASON}/attribution/${encodeURIComponent(pid)}`
      : `/season/${SEASON}/attribution`);
  },
  reveal(nDays: number): Promise<RevealResult> {
    return getJSON(`/season/${SEASON}/reveal/${nDays}`);
  },
  buy(body: Record<string, string>): Promise<TradeResult> {
    return postJSON(`/season/${SEASON}/trade/buy`, body);
  },
  sell(body: Record<string, string>): Promise<TradeResult> {
    return postJSON(`/season/${SEASON}/trade/sell`, body);
  },
  // B224/D154：做空四动作后两动作（G059–G068 服务端全链路已就绪——本批前端接线）；
  // body 形与 buy/sell 同构（symbol_id/qty/trade_date 必填 + 订单类型/有效期可选）。
  short(body: Record<string, string>): Promise<TradeResult> {
    return postJSON(`/season/${SEASON}/trade/short`, body);
  },
  cover(body: Record<string, string>): Promise<TradeResult> {
    return postJSON(`/season/${SEASON}/trade/cover`, body);
  },
  // 超时放宽 35s（B282 实收）：真实数据面 advance 服务端 = 挂单撮合 + 全池排行重算
  // （12 人 × LIVE 窗）实测 >15s——15s abort 曾致「推进挂单」静默失败而游戏日
  // 实已推进（服务端孤儿线程收尾、前端 HTTP 0 假错）；rank D209 同族同治。
  advance(tradeDate: string, pid: string = getPlayerId()): Promise<TradeResult> {
    const body: Record<string, string> = { trade_date: tradeDate };
    if (pid) body.player_id = pid;   // D178（B157）：玩家上下文贯穿（D173 body 可选键——空 = MVP 缺省）
    return postJSON(`/season/${SEASON}/trade/advance`, body, 35000);
  },
  borrow(amount: string, pid: string = getPlayerId()): Promise<LoanActionResult> {
    const body: Record<string, string> = { amount };
    if (pid) body.player_id = pid;   // D178：同上（写面未入季 = 400 引导先入季）
    return postJSON(`/season/${SEASON}/loan/borrow`, body);
  },
  repay(amount: string, pid: string = getPlayerId()): Promise<LoanActionResult> {
    const body: Record<string, string> = { amount };
    if (pid) body.player_id = pid;
    return postJSON(`/season/${SEASON}/loan/repay`, body);
  },
  // ⚠ server.py 该分支要求 body 含 client_claim(dict)；前端无「自报真值」语义 ⇒ 显式传空申报
  // D177（B156 四期刀一）：settle 混合形态（D174）——可选 playerId/sid：
  //   缺省 playerId = 批量全员 + 赛季收口（RUNNING→SETTLED + 定版落表 D175/D176）；
  //   带 playerId = 单结算指定玩家（⛔ 状态转移——RUNNING 维持——其余玩家续结算）；
  //   缺省 sid = URL SEASON（P11 主控台传任意 sid——⛔ 钉死）。
  settle(clientClaim: Record<string, unknown>, playerId?: string, sid: string = SEASON): Promise<SettleResult> {
    const body: Record<string, unknown> = { client_claim: clientClaim };
    if (playerId !== undefined) body.player_id = playerId;
    return postJSON(`/season/${sid}/settle`, body);
  },
  // ⚠ server settle/rank 为写面（secret 校验）——rank 亦 POST 分支（现读 399/750）
  // D209（B203）：rank 超时放宽 35s——首查全量重算实测 13-14.5s（15s abort 多数静默失败
  // =W2 根因）；服务端按季缓存后复查即时（cache_hit 键 additive）。
  rank(): Promise<RankResult> {
    return postJSON(`/season/${SEASON}/rank`, {}, 35000);
  },
  // GET /season/{sid}/manual——生成器说明书（屏 9，D165/D166）：404 = 前置未跑（SYNTH 快照/audit 读数缺）
  manual(): Promise<GeneratorManualView> {
    return getJSON(`/season/${SEASON}/manual`);
  },
  // POST /season/{sid}/backtest——T1 积木 DSL 回测（P10 工作台，D168/G077）：
  // body { dsl }（JSON IR 算子树——根必须 top_k）；数据面 = SYNTH 快照（⛔ BLIND/LIVE）；
  // 401 secret / 400 validate_dsl / 404 SYNTH 快照缺 / 503 数据面（D71 归一）
  // 超时放宽 120s（B282 实收）：真实数据三盘对照（LIVE/SYNTH/BLIND 三臂 × 901 标的）
  // 实测 >15s——统一 15s abort 曾致「回测被拒（HTTP 0）」假错（rank D209 同病）。
  backtest(dsl: unknown): Promise<BacktestResultView> {
    return postJSON(`/season/${SEASON}/backtest`, { dsl }, 120000);
  },
  // ---- B281/C26④ 刀二（方案 A 拍板）：LIVE 影子账户三方法（游戏日同步）----
  // 注册策略挂上场影子：评估窗 = [扫描窗起, min(窗末, 游戏日)]——推进 ⇒ 窗口
  // 伸长（W10 推进可见变化）；GET = 公开读面（account 同款 D173 路径形——空
  // pid = MVP 缺省向后兼容）；register = 换树覆写（一玩家一影子）；unregister
  // = 幂等撤销；⛔ 记账/⛔ 成绩/⛔ 折算（GP-02 a 不做）。
  shadowGet(pid: string = getPlayerId()): Promise<ShadowAccountView> {
    return getJSON(pid
      ? `/season/${SEASON}/shadow/${encodeURIComponent(pid)}`
      : `/season/${SEASON}/shadow`);
  },
  shadowRegister(dsl: unknown, pid: string = getPlayerId()): Promise<ShadowAccountView> {
    const body: Record<string, unknown> = { dsl };
    if (pid) body.player_id = pid;
    return postJSON(`/season/${SEASON}/shadow`, body);
  },
  shadowUnregister(pid: string = getPlayerId()): Promise<ShadowAccountView> {
    const body: Record<string, string> = {};
    if (pid) body.player_id = pid;
    return postJSON(`/season/${SEASON}/shadow/unregister`, body);
  },
  // ---- B179 T2 Pyodide 档（ML 实验室）：dataset 公开读面 + experiment 写面 ----
  // dataset 行含中性名陷阱列 f_aux_07（误用即未来信息——成绩作废）；
  // experiment = 服务端权威重跑（模型只交信号——I4）+ AST 泄漏扫描 + 记账 N 递增。
  mlDataset(): Promise<MlDatasetView> {
    return getJSON(`/season/${SEASON}/ml/dataset`);
  },
  mlExperiment(code: string, weights: MlWeight[], evalFrom?: string, evalTo?: string): Promise<MlExperimentResultView> {
    const body: Record<string, unknown> = { code, weights };
    if (evalFrom !== undefined && evalTo !== undefined) {
      body.eval_from = evalFrom;
      body.eval_to = evalTo;
    }
    return postJSON(`/season/${SEASON}/ml/experiment`, body);
   },
   // ---------------- P11 游戏主控台（D177/B156——D171 四期；game 面 11 端点，唯一出处 = server.py 现读） ----------------
  // 读面 6：status/players/leaderboard/report/seasons/player（⛔ secret 公开语义）；
  // 写面 5：open/settle(混合)/archive/register/join（secret 校验）。
  // sid 由调用方传（P11 操作任意赛季——⛔ 钉死 SEASON）。
  seasonStatus(sid: string): Promise<SeasonStatusView> {
    return getJSON(`/season/${sid}/status`);
  },
  seasonPlayers(sid: string): Promise<SeasonPlayersView> {
    return getJSON(`/season/${sid}/players`);
  },
  leaderboard(sid: string): Promise<LeaderboardView> {
    return getJSON(`/season/${sid}/leaderboard`);
  },
  report(sid: string): Promise<ReportView> {
    return getJSON(`/season/${sid}/report`);
  },
  seasons(): Promise<SeasonsView> {
    return getJSON("/seasons");
  },
  // GET /season/default——缺省赛季服务端权威推导（D200/B195/D14 选项 c）：
  // RUNNING 最新（opened_at DESC）→ 任意态最新 → 空表 404；⛔ secret 公开读面
  seasonDefault(): Promise<SeasonDefaultView> {
    return getJSON("/season/default");
  },
  player(pid: string): Promise<PlayerProfileView> {
    return getJSON(`/player/${encodeURIComponent(pid)}`);
  },
  openSeason(sid: string, opts?: { eventsEnabled?: boolean }): Promise<OpenResultView> {
    // B216/D223：开赛可选启用市场事件（G088 open body additive——opt-in 闸服务端权威）
    return postJSON(`/season/${sid}/open`, opts?.eventsEnabled ? { events_enabled: true } : {});
  },
  archiveSeason(sid: string): Promise<ArchiveResultView> {
    return postJSON(`/season/${sid}/archive`, {});
  },
  // B272/D276（GP-05 回流链）：赛季续开——POST /season/{sid}/reopen（secret
  // 校验；老季仅 SETTLED/ARCHIVED 可续开）；老季 → 新季季度自动推导 + open +
  // 真玩家批量承接（系统 bot 不承接——服务端权威）。此前服务端完整、前端零接线
  // （08 卷 GP-05：long-term loop 在 UI 层断链）。
  reopenSeason(sid: string): Promise<ReopenResultView> {
    return postJSON(`/season/${sid}/reopen`, {});
  },
  register(playerId: string, displayName: string): Promise<RegisterResultView> {
    return postJSON("/player/register", { player_id: playerId, display_name: displayName });
  },
  join(sid: string, playerId: string): Promise<JoinResultView> {
    return postJSON(`/season/${sid}/join`, { player_id: playerId });
  },
  // B295/D295：游客会话签发（公开本地面——⛔ secret）；带 sessionStorage 现存
  // token 重取同 pid（幂等——⛔ 双发账户/资金）。
  guestSession(sid: string = SEASON, reset = false): Promise<GuestSessionView> {
    const body: Record<string, unknown> = sid ? { season_id: sid } : {};
    if (reset) body.reset = true;   // B296：吊销旧会话并签发全新游客账户
    return postJSON("/guest/session", body);
  },
  // B185：AI 对手 spawn——POST /season/{sid}/bots（D181/B170 服务面已就绪）；
  // 管理口令门（服务端 _check_secret 独立闸——token ⛔ 管理权）；universe 缺省
  // LIVE 盘字典序前 8（服务端 list_symbols）；同策略重发幂等（初始资金不双发）。
  spawnBots(sid: string, strategy: string, count: number, symbols?: string[]): Promise<BotsSpawnResultView> {
    const body: Record<string, unknown> = { strategy, count };
    if (symbols !== undefined) body.symbols = symbols;
    return postJSON(`/season/${sid}/bots`, body);
  },
  // ---------------- D186（B175 登录体系序一）：账号鉴权四端点（唯一出处 = server.py 现读） ----------------
  authRegister(username: string, password: string): Promise<AuthRegisterResultView> {
    return postJSON("/auth/register", { username, password });
  },
  authLogin(username: string, password: string): Promise<AuthLoginResultView> {
    return postJSON("/auth/login", { username, password });
  },
  authLogout(): Promise<{ ok: boolean }> {
    return postJSON("/auth/logout", {});
  },
  authMe(): Promise<AuthMeView> {
    // GET /auth/me——X-Auth-Token 闸（GET 默认无头——显式注入；401 = 未登录/过期）
    if (SRC !== "api") {
      return Promise.reject(new ApiError(0, "file 模式不支持账号功能——以 ?src=api&port=NNNN 打开后使用"));
    }
    return request<AuthMeView>("/auth/me", {
      headers: { "X-Auth-Token": getAuthToken() },
    });
  },
};

// ---------------- D196（B191）：登录后的玩家上下文解析单点（LF3-01 身份断链修复） ----------------
// 登录/注册/继续游戏三路径共用——此前 doEntryLogin 只存 token 不激活玩家，
// 注册账号在游戏世界零效果（loomy-found 卷 10 实测实锤）。解析序：
//   1) localStorage 记忆的玩家 ∈ 本账号 profiles ⇒ 沿用（跨账号残留自动被 2/3 覆盖）；
//   2) 本账号已有档案 ⇒ 取首个激活（字典序服务端现读）；
//   3) 无档案 ⇒ 以用户名自动建默认档案（token 归属注册——renderLoggedIn 同路径先例，
//      USERNAME_RE 3-32 ⊂ PLAYER_RE 1-32 字符面兼容）并激活。
// 幂等轻调用（authMe 一次往返）；失败上抛由调用方降级（⛔ 假成功——登录本身已成才到这里）。
export async function ensurePlayerContext(): Promise<string> {
  const me = await api.authMe();
  const last = getPlayerId();
  if (last && me.profiles.some((p) => p.player_id === last)) return last;
  if (me.profiles.length > 0) {
    setPlayerId(me.profiles[0].player_id);
    return me.profiles[0].player_id;
  }
  await api.register(me.username, me.username);   // 默认档案 = 用户名（display_name 同值——服务端幂等权威）
  setPlayerId(me.username);
  return me.username;
}

// ---------------- B295/D295：游客会话解析单点（per-session 专属体验账户） ----------------
// 点「游客直接玩」时调用：已有有效会话 ⇒ 复用（同标签页刷新不换人）；否则签发。
// 失败上抛由调用方回落公共演示账户（D191 免注册可玩不翻案——⛔ 卡死开局页）。
// 并发去重（双击/重复点击）：同一时刻只飞一个签发请求。
let guestInflight: Promise<string> | null = null;
export async function ensureGuestContext(reset = false): Promise<string> {
  if (guestInflight) return guestInflight;
  // 恒走服务端（带现存 token 重取即幂等复用；过期/失效 ⇒ 服务端换新会话——
  // ⛔ 客户端凭 sessionStorage 字节判断会话有效）。reset=true 时服务端先吊销
  // 旧令牌再签发（B296 显式重开）。
  guestInflight = (async () => {
    const r = await api.guestSession(SEASON, reset);
    setGuestSession(r.guest_token, r.player_id);
    return r.player_id;
  })();
  try {
    return await guestInflight;
  } finally {
    guestInflight = null;
  }
}

// ---------------- D200（B195）：缺省赛季服务端权威解析（D14 选项 c 拍板） ----------------
// api 模式无 ?season= 显式参数时由 boot 首步调用：GET /season/default（服务端
// 推导——RUNNING 最新 → 任意态最新 → 空表 404 诚实）；失败回退 S2026Q1（连接
// 拒绝即时失败——127.0.0.1 无超时悬挂面；快照读不通自然 404 显式暴露 ⛔ 假成功）。
// file 模式 / 显式 ?season= 直通零动（FILE_MAP 键模块加载期已求值——file 缺省
// S2026Q1 ⛔ 漂移）。
export const SEASON_EXPLICIT: boolean = params.get("season") !== null;

export function setSeason(sid: string): void {
  SEASON = sid;
}

export async function resolveSeason(): Promise<void> {
  if (SEASON_EXPLICIT || SRC !== "api") return;
  try {
    const d = await api.seasonDefault();
    SEASON = d.season_id;
  } catch {
    SEASON = "S2026Q1";   // 服务端不可达/赛季表空——诚实缺省回退（后续读面自然暴露真实状态）
  }
}
