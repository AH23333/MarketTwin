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
  // B254/T-06（卷 24 L-02）：交易闸门工程词上屏翻译——服务端 400「season ⛔
  // SETTLED——交易闸门（D172）」语法正确、玩家读不懂；卷 17 术语双轨 SETTLED→放榜。
  // 成品句逐字取卷 24（调用方前缀「下单失败：」合成完整句——SETTLED/ARCHIVED 同译）。
  if (/交易闸门/.test(msg)) {
    return "本赛季已放榜，交易通道已关闭——想开新战局请切到进行中的赛季（顶栏可点）";
  }
  // B277/走查观察项①（D281）：未入季报错玩家语化——服务端 400「player_id ⛔
  // 未入季（先 POST /season/{sid}/join）」是 API 文档语（走查实锤：刚注册玩家
  // 满怀期待下第一单，看到的是 HTTP 端点指引）；玩家面译成「发生了什么 + 下
  // 一步」（B254/T-06 交易闸门同族修法——交易/推进/借贷三路径 errText 单点全覆盖）。
  if (/未入季/.test(msg)) {
    return "还没入季——先到「我的·账号」点「当前玩家入季」（领 100 万初始资金），入季后即可交易/借款";
  }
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

// ============================================================
// B250/T-03（loomy-found 卷 19/26）：拒单原因翻译表——玩家每次被拒单
// 都在看裸枚举（LIMIT_UP_NO_FILL 类），本表把 15 条拒因码译成「发生了什么 +
// 为什么 + 下一步」。文案逐字取自卷 19 成品（与 kernel RejectReason 枚举一一对
// 应——服务端新增枚举时本表须随动，tests/api/test_g152 ①臂守门「表 ⊇ 枚举」）。
// 措辞纪律（卷 19 注记 ④）：第一人称对玩家说话；工程词（引擎/服务端/画像/闸）
// ⛔ 入表——工程面留本注释。
// ============================================================

export interface RejectLesson {
  level: number;   // 知识角关号（panels-teach focusTeachLevel 跳转目标）
  label: string;   // 按钮文案（含实际关题——tests/api/test_g152 ⑥臂对拍 teaching.py）
}

export interface RejectCopy {
  title: string;        // 一句话：发生了什么
  why: string;          // 为什么会这样
  next: string;         // 下一步
  lesson?: RejectLesson;  // 关联课跳转（卷 19 注记 ②原「新关 16/17 落地前该四条先隐藏」——B252/T-01 关 16/17 落地后融券四条解封指向 16/17）
}

export const REJECT_COPY: Record<string, RejectCopy> = {
  "T1_RESTRICT": {
    title: "今天买的，今天不能卖",
    why: "A 股 T+1 制度：当日买入的仓位要到下一个交易日才解锁卖出。这是市场的规矩，不是 bug。",
    next: "等一天再卖——推进后持仓的「可卖」列会自动解锁",
    lesson: { level: 2, label: "关 2「T+1 锁定」" },
  },
  "LIMIT_UP_NO_FILL": {
    title: "涨停了，没人卖给你",
    why: "封板价上卖盘稀薄——想买的人排长队，卖的人一个没有。交易所不允许价格超过涨停价，你的买单只能排队等。",
    next: "挂 GTC 限价单等它打开，或换一只",
    lesson: { level: 1, label: "关 1「涨停买不进」" },
  },
  "LIMIT_DOWN_NO_FILL": {
    title: "跌停了，没人接你的货",
    why: "涨停的镜像：跌停价上买盘稀薄，卖单排队没人吃。",
    next: "挂 GTC 等开板；接受\"跌停卖不掉\"就是这一课",
    lesson: { level: 1, label: "关 1 镜像「涨停买不进」" },
  },
  "HALTED_PENDING": {
    title: "停牌了——市场关门",
    why: "该股票暂停交易（数据缺失 ≠ 价格没变，是交易所按下了暂停键）。",
    next: "等复牌；你的 GTC 挂单会保留，复牌后继续撮合",
    lesson: { level: 4, label: "关 4「停牌挂起」" },
  },
  "INSUFFICIENT_CASH": {
    title: "现金不够",
    why: "这笔单的钱 + 手续费超过了你的现金。小提醒：低于 2 万的单，5 元最低佣金会把实际费率抬高不少。",
    next: "减少数量；或去「两融借款」借一笔（利息看借贷页的每季口径）",
    lesson: { level: 13, label: "关 13「成本侵蚀」" },
  },
  "INSUFFICIENT_POSITION": {
    title: "你手里没有这么多",
    why: "卖出数量超过了持仓——注意「可卖」列：今天买入的部分被 T+1 锁着。",
    next: "按「可卖」列的数量卖，或等明天解锁",
    lesson: { level: 2, label: "关 2「T+1 锁定」" },
  },
  "LOT_SIZE": {
    title: "A 股按\"手\"买卖",
    why: "A 股买入数量必须是 100 股（1 手）的整数倍——这是报价单位的规矩。",
    next: "把数量改成 100 的整数倍",
  },
  "EXPIRED_DAY": {
    title: "收盘了，这张单到期作废",
    why: "你选的是「当日单（DAY）」——只在信号日有效，收盘未成交就自动作废。这是正常语义，不是故障。",
    next: "想让挂单跨天存活，下单时选「长单有效（GTC）」",
  },
  "NO_TRIGGER": {
    title: "价格一直没碰到你设的线",
    why: "限价/止损单的触发价在推进窗口内没有被触及——单子还挂着，什么都没发生（这不是错误）。",
    next: "让限价更接近现价，或再等几天",
  },
  "NOT_FOK": {
    title: "要全成，市场只吃得下一半",
    why: "FOK（全成交否则撤单）要求立刻全部成交；市场容量不够时整单撤销，一股都不成交。",
    next: "接受部分成交就改用 DAY/GTC",
    lesson: { level: 6, label: "关 6「大单冲击（容量）」" },
  },
  "NOT_IOC_REMAINDER": {
    title: "成交了一部分，剩下的自动撤了",
    why: "IOC（立即成交余量撤销）只吃不立即能成交的量，余量不留——部分成交是它的正常语义。",
    next: "想让余量挂着等，改用 GTC",
    lesson: { level: 6, label: "关 6「大单冲击（容量）」" },
  },
  // 注记 ④ 适配：卷 19 原格「融券功能按市场画像开关」的「画像」为工程词 ⛔ 玩家面——
  // 改「不是每个盘都开」（语义等价——开关逻辑在盘层配置，玩家不需要知道词）。
  "SHORTING_DISABLED": {
    title: "这个盘不开融券做空",
    why: "融券不是每个盘都开——当前这个盘（造境盘/面具盘）没有券源可借。",
    next: "做空去「真市」",
    lesson: { level: 16, label: "关 16「先卖后买：倒着做一把」" },
  },
  "INSUFFICIENT_SHORT": {
    title: "还的比借的多",
    why: "买券还券的数量超过了你当前的空头持仓——没借来的券还不了。",
    next: "查空头台账的数量，按 ≤ 持仓量还券",
    lesson: { level: 16, label: "关 16「先卖后买：倒着做一把」" },
  },
  "INSUFFICIENT_MARGIN": {
    title: "做空要交押金",
    why: "融券开仓需要保证金；你的可用保证金不足（真市规则：借券不是免费的）。",
    next: "减少做空数量，或先还一部分券释放保证金",
    lesson: { level: 17, label: "关 17「130%：倒着做的安全绳」" },
  },
  "INSUFFICIENT_BORROW": {
    title: "可借的券被借光了",
    why: "每只票的可借池有容量上限——你的借券请求超过了剩余容量。热门做空标的经常发生。",
    next: "减少借券量，或换一只票",
    lesson: { level: 16, label: "关 16「先卖后买：倒着做一把」" },
  },
};

// 查表出口：未匹配 ⇒ undefined（调用方保持现状透传原始码——⛔ 白屏兜底，
// 服务端新增枚举而表未随动时玩家仍能看到码而非空白）。
export function rejectCopy(reason: string): RejectCopy | undefined {
  return REJECT_COPY[reason];
}
