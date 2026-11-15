// src/api.ts —— 数据接入层（D68 数据源参数化 + B087 面板化重组后的单点出口）。
// file 模式 = 运行时拷贝 ./snapshot.json + ./audit.json（⛔ 交互端点——「⛔ 假交互」纪律延续）；
// api 模式 = http://127.0.0.1:{port} 直连 packages/api/server.py（⛔ 发明端点/参数）。
// secret 纪律（D55/D100）：env 真值只在服务端；前端用户自输、sessionStorage 本会话态、⛔ 进 URL/localStorage。

import type {
  Snapshot, DemoAudit, AccountStateView, LoanState, TradeResult, SettleResult,
  RankResult, RevealResult, LoanActionResult, GeneratorManualView, BacktestResultView,
} from "./types.js";

const params = new URLSearchParams(location.search);

export const SRC: "api" | "file" = params.get("src") === "api" ? "api" : "file";
export const PORT: string = params.get("port") ?? "8765";
export const SEASON: string = params.get("season") ?? "S2026Q1";
export const API_BASE: string = SRC === "api" ? `http://127.0.0.1:${PORT}` : ".";

// file 模式拷贝映射（D68 同构消费——两源同一组路径键）
// manual.json = 生成器说明书运行时拷贝（B145/D166——snapshot/audit 同口径 gitignored）
const FILE_MAP: Record<string, string> = {
  [`/season/${SEASON}/snapshot`]: "./snapshot.json",
  [`/season/${SEASON}/manual`]: "./manual.json",
  "/probes/teaching-demo": "./audit.json",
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

async function request<T>(apiPath: string, init?: RequestInit): Promise<T> {
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), 15000);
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

function getJSON<T>(path: string): Promise<T> {
  return request<T>(path);
}

export function postJSON<T>(path: string, body: unknown): Promise<T> {
  if (SRC !== "api") {
    return Promise.reject(new ApiError(0, "file 模式 ⛔ 假交互——以 ?src=api&port=NNNN 打开后操作"));
  }
  return request<T>(path, {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-Server-Secret": getSecret() },
    body: JSON.stringify(body),
  });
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

// ---------------- 端点词汇表（唯一出处 = server.py 现读） ----------------
export const api = {
  health(): Promise<{ ok: boolean; service: string; mvp: boolean }> {
    return getJSON("/health");
  },
  snapshot(): Promise<Snapshot> {
    return getJSON(`/season/${SEASON}/snapshot`);
  },
  teaching(): Promise<DemoAudit> {
    return getJSON("/probes/teaching-demo");
  },
  account(): Promise<AccountStateView> {
    return getJSON(`/season/${SEASON}/account`);
  },
  loan(): Promise<LoanState> {
    return getJSON(`/season/${SEASON}/loan`);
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
  advance(tradeDate: string): Promise<TradeResult> {
    return postJSON(`/season/${SEASON}/trade/advance`, { trade_date: tradeDate });
  },
  borrow(amount: string): Promise<LoanActionResult> {
    return postJSON(`/season/${SEASON}/loan/borrow`, { amount });
  },
  repay(amount: string): Promise<LoanActionResult> {
    return postJSON(`/season/${SEASON}/loan/repay`, { amount });
  },
  // ⚠ server.py 该分支要求 body 含 client_claim(dict)；前端无「自报真值」语义 ⇒ 显式传空申报
  settle(clientClaim: Record<string, unknown>): Promise<SettleResult> {
    return postJSON(`/season/${SEASON}/settle`, { client_claim: clientClaim });
  },
  // ⚠ server settle/rank 为写面（secret 校验）——rank 亦 POST 分支（现读 399/750）
  rank(): Promise<RankResult> {
    return postJSON(`/season/${SEASON}/rank`, {});
  },
  // GET /season/{sid}/manual——生成器说明书（屏 9，D165/D166）：404 = 前置未跑（SYNTH 快照/audit 读数缺）
  manual(): Promise<GeneratorManualView> {
    return getJSON(`/season/${SEASON}/manual`);
  },
  // POST /season/{sid}/backtest——T1 积木 DSL 回测（P10 工作台，D168/G077）：
  // body { dsl }（JSON IR 算子树——根必须 top_k）；数据面 = SYNTH 快照（⛔ BLIND/LIVE）；
  // 401 secret / 400 validate_dsl / 404 SYNTH 快照缺 / 503 数据面（D71 归一）
  backtest(dsl: unknown): Promise<BacktestResultView> {
    return postJSON(`/season/${SEASON}/backtest`, { dsl });
  },
  freeze(body: Record<string, unknown>): Promise<{ idempotent?: boolean; experiment_N?: number; frozen_at?: string; season_id?: string }> {
    return postJSON(`/season/${SEASON}/freeze`, body);
  },
};
