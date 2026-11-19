// src/copy.ts —— 玩家文案层（B192/D197——loomy-found 卷 05 LF-文案-06 修复：错误消息 = 异常转储
// 终结）。errText() 是玩家面错误显示的**唯一出口**（G097 棘轮证人：panels/main 的 String(e) 直显 = 0）。
// 翻译原则：① 服务端 400 消息多为规则人话（「信号日 X 无次日 bar」）——透传但剥内部编号（D103/B188 类
// 账本引用 ⛔ 上屏）；② 401/404/503/0 按码映射到「发生了什么 + 下一步」；③ 未知异常截断兜底（⛔ 长堆栈糊脸）。
// ⛔ 在本文件之外新增 `String(e)` 直显——加文案改这里或走 errText 兜底。

export function errText(e: unknown): string {
  const code = e !== null && typeof e === "object" && "code" in e
    ? Number((e as { code: unknown }).code) : -1;
  let msg = e instanceof Error ? e.message : String(e ?? "");
  msg = msg.replace(/^ApiError:\s*/i, "");
  msg = stripLedger(msg);
  switch (code) {
    case 401:
      // 登录/改密失败的服务端消息本身已是人话（「用户名/密码 不符」）——透传；
      // 其余 401（未登录/会话过期/管理口令）走通用指引。
      return /密码|不符/.test(msg) ? cut(msg)
        : "这一步需要登录或管理口令——先到「我的·账号」登录（开局页也能登录），管理口令在「游戏主控台」输入";
    case 403:
      return "当前身份没有这个操作的权限";
    case 404:
      return /not found/i.test(msg)
        ? "这部分数据还没生成——需要先跑对应的数据管道（或稍后点顶栏「⟳ 刷新」重试）"
        : cut(msg) || "要找的内容不存在";
    case 503:
      // 503 消息恒为基建话术（live_store 未注入类）——玩家面弃透传走通用语（卷 11 §38 注记）
      return "服务暂时不可用——稍后重试；若持续出现，请重启服务端后刷新";
    case 400:
      return cut(msg) || "填写不符合规则——按字段下的提示修改后再试";
    case 0:
      // file 模式映射缺失 / 网络不可达 / 超时——fetch 族转人话，其余运维人话面透传截断。
      // B200/W4：单次请求超时 ≠ 服务端没起——rank 重算 13s+ 期间瞬断也走此臂，
      // 旧文案「确认它已启动」对服务端正忙情境误导（走查实锤）——分情境合并为「可能」语 + 重试指引
      return /fetch|network|ERR_/i.test(msg) || !msg
        ? "请求没能送达服务端（可能未启动，也可能正忙于重算）——稍候重试；若持续失败，检查服务端是否已运行"
        : cut(msg) || "请求没能送达服务端（可能未启动，也可能正忙于重算）——稍候重试；若持续失败，检查服务端是否已运行";
    default:
      return cut(msg) || "出了点意外——可点顶栏「⟳ 刷新」重试；持续出现请看「玩法与模式」";
  }
}

// 剥账本引用与治理符号（「—— D103」「（B188 旧树）」类内部编号尾巴 + ⛔ 治理记号
// + 编号剥除后的悬空尾划线——治理面留代码注释 ⛔ 上屏）
function stripLedger(s: string): string {
  return s
    .replace(/[（(]\s*[DBGKQE]\d{2,4}\s*[）)]/g, "")   // 整组仅含编号的括号组 → 整组剥
    .replace(/\b[DBGKQE]\d{2,4}\b/g, "")               // 裸编号剥（⛔ 连尾随括号一起吞——「（…——编号）」剥成残括号，B197 走查实锤）
    .replace(/⛔/g, "")
    .replace(/——\s*[）)]/g, "）")
    .replace(/[—-]\s*(?=[—-]|$)/g, "")
    .replace(/\s{2,}/g, " ")
    .trim();
}

function cut(s: string): string {
  return s.length > 90 ? s.slice(0, 90) + "…" : s;
}
