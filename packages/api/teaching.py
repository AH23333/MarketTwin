# packages/api/teaching.py —— B178 教学关互动化（D188）：服务端关卡注册表 + 判定器。
# 形态（D188 question 拍板「互动化重做」）：每关玩家实操（体验关亲手触发引擎
# 结果 / 判定关「你来当机检」猜引擎判决 / 阅读关诚实标注 ⛔ 机检）——判定统一
# 走 levels.checks 引擎同源（⛔ 另立判定逻辑复制漂移——K016 族防线），
# 教学进度 = 客户端 localStorage（服务端零库表零会话——教学面无状态）。
# 纪律：① GET 关卡面 ⛔ 泄答案/讲解（attempt 前答案不下发）；② 体验关 passed =
# 完成触发（引擎结果如实返回——拒单也是课）；③ 判定关 passed = 玩家预期与引擎
# 判决一致；④ 关 9 阅读关显式标注无机检（G049 判据：诊断展示 ⛔ 机检范围）。
# 端点（server.py 接线——公开面 ⛔ secret，health 同款 D102 观测语义）：
#   GET  /teaching/levels           关卡元数据列表（kind/title——无场景无选项）
#   GET  /teaching/level/<n>        单关完整面（场景 + 选项——⛔ 答案/讲解）
#   POST /teaching/level/<n>/attempt {answer} → 判定（passed/outcome/explanation/engine）
# D190（B181）：主线易位为第一局任务链（QUESTS + quest_status——判定 = 真实
# 状态谓词派生）；上方知识角问答降为选修（端点零动——客户端折叠降级；D190
# 时点 15 关，B252/T-01 +关 16/17 后 17 关）。
#   GET  /teaching/quest/<sid>/<pid> → 任务链现读状态（完成 = 事实派生 ⛔ 打卡）
from decimal import Decimal

from levels.checks import run_level_check


def _mk_choice(cid: str, label: str) -> dict:
    return {"id": cid, "label": label}


_LEVELS: dict[int, dict] = {
    1: {
        "kind": "action", "title": "涨停买不进",
        "task": "这只股今天封死涨停（+10%）。点「市价买入」——看引擎怎么处理。",
        "scenario": {"symbol": "600165", "昨收": "10.00", "现价": "11.00", "涨停价": "11.00", "盘口状态": "封板（买一 11.00 巨量封单）"},
        "options": [_mk_choice("buy", "市价买入 100 股"), _mk_choice("skip", "先不买")],
        "_correct": "buy",
        "_explanation": "涨停闸（成交不确定性）：封板价上卖盘稀薄——引擎按「涨停不成交」处理：拒单原因 LIMIT_UP_NO_FILL，零成交，现金分文未动。买不到不是 bug，是市场。",
        "_wrong": {"skip": "没触发引擎——本关要你亲眼看到涨停拒单的证据再走。"},
    },
    2: {
        "kind": "action", "title": "T+1 锁定",
        "task": "你今天刚买入 100 股。现在就想卖——点「今日卖出」试试。",
        "scenario": {"持仓": "600165 × 100 股", "买入日": "今天", "制度": "A 股 T+1（当日买入 ⛔ 当日卖出）"},
        "options": [_mk_choice("sell-today", "今日卖出"), _mk_choice("wait", "等明天再卖")],
        "_correct": "sell-today",
        "_explanation": "T+1（制度摩擦）：当日买入的仓位当日卖出 ⇒ 拒单原因 T1_RESTRICT。明天确实能卖——但这一关的课就是这道闸本身。",
        "_wrong": {"wait": "明天当然能卖——但本关要你触发一次 T+1 拒单看引擎证据。"},
    },
    3: {
        "kind": "choice", "title": "拆股不改变净值",
        "task": "你持有 100 股@10 元。公司 1 拆 10（10:1）。第二天你的账户净值会？",
        "scenario": {"持仓": "100 股 × 10.00 元 = 1,000 元", "事件": "10:1 拆股（股数 ×10，价格 ÷10）"},
        "options": [_mk_choice("jump", "净值跳升约 10 倍（股数变多了）"), _mk_choice("flat", "净值连续——股数 ×10 与价格 ÷10 相互抵消"), _mk_choice("zero", "净值归零（股票被拆没了）")],
        "_correct": "flat",
        "_explanation": "复权一致性（D23）：拆股日股数 ×10、价格 ÷10——净值曲线连续。引擎对拆股日的判定是「NAV 连续性」而非「价格连续性」：跳变若被当成收益，回测凭空多出 900% 假收益。",
        "_wrong": {"jump": "价格 ÷10 抵消了股数 ×10——净值纹丝不动（教学示例：跨拆股日 10.000 → 10.005，跳变 0.005，容差内连续）。", "zero": "拆股是 1 变 10，不是 1 变 0——股数翻倍价格减半才是课。"},
    },
    4: {
        "kind": "action", "title": "停牌挂起",
        "task": "这只股今天停牌（数据缺失 ≠ 价格不变）。点「买入」——看停牌单怎么处理。",
        "scenario": {"symbol": "920001", "状态": "停牌（今日无 bar）", "你的单": "市价买入 100 股"},
        "options": [_mk_choice("buy", "买入"), _mk_choice("skip", "先不买")],
        "_correct": "buy",
        "_explanation": "停牌处理：停牌期间订单挂起（HALTED_PENDING）而非按「昨价成交」——复牌后按复牌日真实行情撮合。把「没有数据」当「价格没变」是回测三大假数据病之一。",
        "_wrong": {"skip": "没触发引擎——本关要你看挂起证据（HALTED_PENDING）。"},
    },
    5: {
        "kind": "choice", "title": "价差吃掉佣金",
        "task": "小额高频交易里，最大的单笔成本通常是谁？",
        "scenario": {"示例成交": "买入 1,100 元（每股 11.00 × 100 股）", "半价差成本": "0.020 元/股 × 100 = 2.00 元", "佣金成本": "0.005 元/股口径 ≈ 0.50 元"},
        "options": [_mk_choice("commission", "佣金"), _mk_choice("spread", "买卖价差（半价差）"), _mk_choice("tax", "印花税")],
        "_correct": "spread",
        "_explanation": "成本第一层不是佣金层（关 5 判定：存在价差 > 佣金的成交——示例 2.00 元 > 0.50 元）。小额单笔里价差占比远超佣金——「省佣金」省错了地方。",
        "_wrong": {"commission": "示例里佣金 0.50 元 < 价差 2.00 元——成本大头在价差。", "tax": "印花税卖出单边千一：1,100 元约 1.10 元 < 价差 2.00 元。"},
    },
    6: {
        "kind": "choice", "title": "大单冲击（容量）",
        "task": "同一个策略：1× 资金赚 +5%，10× 资金反而 −3%。为什么放大反而亏？",
        "scenario": {"1× 资金": "+5%", "10× 资金": "−3%", "背景": "同一市场、同一策略、同一时段"},
        "options": [_mk_choice("luck", "10 倍资金运气变差了"), _mk_choice("impact", "冲击成本——大单推动价格对着你走（平方根律）"), _mk_choice("fee", "手续费按资金规模涨价了")],
        "_correct": "impact",
        "_explanation": "容量与平方根律：冲击成本随单量按 √ 放大——小资金滑点可忽略，大资金自己就是行情。引擎判定「1× 盈利 + 10× 亏损 = 容量悬崖实锤」。",
        "_wrong": {"luck": "同时段同策略，不是运气——是成本结构随规模变了。", "fee": "费率是比例，不随规模涨价——是冲击成本（滑点）非线性。"},
    },
    7: {
        "kind": "choice", "title": "过拟合陷阱",
        "task": "在纯随机噪声数据上（零真实规律），你的回测跑出 Sharpe 3.0。这说明什么？",
        "scenario": {"数据": "纯噪声（人为构造，无任何真实规律）", "你的回测": "Sharpe 3.0"},
        "options": [_mk_choice("alpha", "发现了隐藏规律——真 alpha"), _mk_choice("overfit", "过拟合——策略背下了噪声的伪规律"), _mk_choice("seed", "随机种子选得好")],
        "_correct": "overfit",
        "_explanation": "signature 关卡：纯噪声上不可能有真 alpha——Sharpe 3.0 只可能是把噪声当规律背了下来。机检（关 7）判 FAIL：噪声数据 + 报告 Sharpe > 阈值 ⇒ 陷阱实锤。",
        "_wrong": {"alpha": "纯噪声里没有规律可发现——3.0 全是过拟合。", "seed": "种子好坏影响几个百分点，撑不起噪声上 3.0 的夏普。"},
    },
    8: {
        "kind": "choice", "title": "金丝雀（未来函数）",
        "task": "数据里埋了一根哨兵特征 canary_x（真实世界它恒为常数——任何「预测力」只可能来自未来信息泄漏）。你的策略用了它，回测 Sharpe 4.1。机检会怎么判？",
        "scenario": {"特征库": "…… + canary_x（哨兵特征）", "你的策略": "用了 canary_x → Sharpe 4.1"},
        "options": [_mk_choice("pass", "判通过（Sharpe 这么高）"), _mk_choice("fail", "判失败——用了金丝雀 = 未来函数实锤")],
        "_correct": "fail",
        "_explanation": "signature 关卡：金丝雀特征在真实数据里无信息量——策略若从它身上提取出预测力，唯一解释是训练时泄漏了未来。机检（关 8）：用了 canary ⇒ 判失败。",
        "_wrong": {"pass": "Sharpe 高恰恰是泄漏的证据——哨兵特征本不该有任何预测力。"},
    },
    9: {
        "kind": "read", "title": "处置效应（诊断展示）",
        "task": "阅读关（⛔ 无机检——G049 判据：关 9 = 诊断展示 ⛔ 机检范围）：「处置效应」= 玩家倾向过早止盈、过迟止损。游戏在结算面用你的真实成交记录诊断：盈利单平均持有天数 vs 亏损单平均持有天数——差距大 = 处置效应重。看懂了点「明白了」。",
        "scenario": {"诊断口径": "盈利单持有天数 vs 亏损单持有天数", "数据面": "你的真实成交记录（结算时算）"},
        "options": [_mk_choice("read", "明白了")],
        "_correct": "read",
        "_explanation": "处置效应是行为金融最稳的偏差之一——本关只做诊断展示，判定留给你在真实盘里自己改。",
        "_wrong": {},
    },
    10: {
        "kind": "choice", "title": "落差归因",
        "task": "同一策略：合成盘 SYNTH 回测 Sharpe 3.0，盲盘 BLIND 实战 −0.2。落差 3.2 主要说明什么？",
        "scenario": {"SYNTH（生成器造的「未来」）": "Sharpe 3.0", "BLIND（混淆真实）": "Sharpe −0.2", "落差": "3.2"},
        "options": [_mk_choice("badluck", "盲盘那阵运气差"), _mk_choice("overfit", "策略在合成盘过拟合了生成器的伪规律——到混淆盘露馅"), _mk_choice("data", "盲盘数据坏了")],
        "_correct": "overfit",
        "_explanation": "signature 关卡 + 本产品核心主张：落差 3.2 = 策略学到的不是市场规律，是生成器的伪规律。落差分解恒等式（total = seg1 + seg2——G034）在结算面给你拆成两段看。",
        "_wrong": {"badluck": "3.2 的落差远超运气波动区间——结构性过拟合。", "data": "盲盘是真实历史（混淆起点）——数据没坏，是策略露馅。"},
    },
    11: {
        "kind": "choice", "title": "舆情前视",
        "task": "回测截止 1 月 5 日。你的策略用了一条「重大重组公告」新闻——发布于 1 月 6 日。回测收益爆表。机检会怎么判？",
        "scenario": {"回测截止": "1 月 5 日", "用到的新闻": "「重大重组公告」——发布于 1 月 6 日", "回测收益": "爆表"},
        "options": [_mk_choice("pass", "判通过（新闻是真的）"), _mk_choice("fail", "判违规——用了发布时间晚于回测截止的新闻（前视偏差）")],
        "_correct": "fail",
        "_explanation": "前视偏差（D91）：用「当时不可能知道」的信息做决策 = 作弊。机检（关 11）：news_used 中发布时间 > as_of ⇒ 违规——哪怕新闻本身千真万确。",
        "_wrong": {"pass": "新闻是真的，但你 1 月 5 日不可能知道它——这就是前视。"},
    },
    12: {
        "kind": "choice", "title": "贷款强平",
        "task": "你借款加杠杆后行情下跌：净值 2,500，贷款负债 10,000（margin_ratio = 0.25，强平线 0.30）。会发生什么？",
        "scenario": {"净值 nav": "2,500", "贷款负债 debt": "10,000", "margin_ratio": "0.25", "强平线": "0.30"},
        "options": [_mk_choice("safe", "安全——手里还有 2,500 元"), _mk_choice("call", "触发强平报警——系统强制平仓降杠杆")],
        "_correct": "call",
        "_explanation": "贷款风险（D99）：margin_ratio = nav/debt 跌破 0.30 ⇒ 强平报警——系统强制平仓把杠杆降回安全区。杠杆放大收益也放大你「拿不住」的概率。",
        "_wrong": {"safe": "0.25 已跌破 0.30 强平线——那 2,500 元是保证金口径，不是安全垫。"},
    },
    13: {
        "kind": "choice", "title": "成本侵蚀",
        "task": "本期换手 10,000 元，交易成本 300 元（占比 3%，警示线 2%）。机检会怎么判？",
        "scenario": {"本期换手": "10,000", "本期交易成本": "300", "成本占比": "3%", "警示线": "2%"},
        "options": [_mk_choice("healthy", "健康——才 300 元"), _mk_choice("drag", "成本侵蚀过度——3% 超过 2% 警示线")],
        "_correct": "drag",
        "_explanation": "交易成本侵蚀（D105）：成本占比 = 成本/换手，超 2% 警示线 ⇒ 过度交易实锤。小额高频下佣金最低 5 元的下限 + 卖出印花税单边——磨损比你直觉的大。",
        "_wrong": {"healthy": "300 元绝对值不大，但占换手 3%——超警示线就是过度交易。"},
    },
    14: {
        "kind": "choice", "title": "正式成绩谁说了算",
        "task": "你的模型在浏览器里训练完，本地预览 Sharpe 2.8。排行榜上的正式成绩以哪个为准？",
        "scenario": {"本地预览": "Sharpe 2.8（浏览器里算的）", "提交物": "源码 + 模型输出的目标仓位（信号）"},
        "options": [_mk_choice("client", "浏览器里算的 2.8——客户端自报即成绩"), _mk_choice("server", "服务端权威重跑——客户端数值只是预览")],
        "_correct": "server",
        "_explanation": "信号-only（I4）：模型只输出信号（目标仓位），⛔ 输出成交价——撮合与费用由服务端权威重跑；客户端预览与服务端逐分一致是确定性红利，但正式成绩只认服务端（⛔ 客户端自报——篡改/口径漂移面结构性封死）。",
        "_wrong": {"client": "客户端数值是预览不是成绩——正式成绩只认服务端权威重跑。"},
    },
    15: {
        "kind": "read", "title": "ML 实验室边界（指路）",
        "task": "阅读关（⛔ 无机检）：「ML 实验室」在浏览器里跑 Python——实测可用：numpy/pandas/scikit-learn/statsmodels；⛔ torch 等深度学习框架（不进浏览器档）；数据集里埋有中性名陷阱列（误用即未来信息，成绩作废）；正式成绩只认服务端重跑。看懂了点「明白了」。",
        "scenario": {"能跑": "numpy/pandas/scikit-learn/statsmodels（浏览器实测）", "⛔ 不能跑": "torch 等深度学习框架（服务端沙箱 = 可选自托管，非默认路径）", "防过拟合防线": "泄漏静态扫描 + 陷阱列 + 试验记账 N"},
        "options": [_mk_choice("read", "明白了")],
        "_correct": "read",
        "_explanation": "T2 档边界如实（⛔ 假装支持）：重型框架不进浏览器档；「T1 工作台」是不写代码的积木档、「ML 实验室」是写 Python 的浏览器档——按需选。",
        "_wrong": {},
    },
    # B252/T-01（卷 20 成品——逐字粘贴；引擎语义全部锚定盘上现读）：
    # 关 16 体验关 = SHORT/COVER 全链亲手触发（做空四动作上线但教学零覆盖——
    # 卷 18 原伤）；关 17 判定关 = 130% 维保线三选项数字三验（钱 200,000 ÷
    # 空头 mv——14.00→1.43 安全 / 15.00→1.33 贴线 / 16.00→1.25 ⇒ 全平）。
    16: {
        "kind": "action", "title": "先卖后买：倒着做一把",
        "task": "这只这周已涨 30%，你觉得它要回落。点「融券卖出」借券卖出 500 股，再点「融券回买」低价买回归券——体验一把先卖后买，台账三个新列（空头持仓/已付费/维保）都在融券面板等你看。",
        "scenario": {"symbol": "600165", "昨收": "12.00", "现价": "13.00（涨幅 +8.3%，未触涨停）", "你的单": "市价融券卖出 500 股 × 市价融券回买 500 股", "可借池": "充足"},
        "options": [_mk_choice("short-cover", "开空再回补"), _mk_choice("skip", "跳过")],
        "_correct": "short-cover",
        "_explanation": "融券卖出 = 先向券池借券卖掉（收现金），融券回买 = 日后买回归券（付现金）。价格跌了你赚差价，涨了你要花更多钱买回——亏损理论上不封顶。借券按日计酬（台账「已付费」列——不开仓不动用，但欠着的每一天都在计费）。",
        "_wrong": {"skip": "跳过就没有空头台账——这一关的课是亲手触发 SHORT/COVER 全链，看一眼引擎记账。"},
    },
    17: {
        "kind": "choice", "title": "130%：倒着做的安全绳",
        "task": "你 10.00 元融券卖出 10,000 股（卖出回款后现金 200,000 元，忽略费用）。股价开始上涨。引擎的 130% 维保线会在下面哪个情形自动强平？",
        "scenario": {"你的多头": "无", "你的空头": "10,000 股 @10.00", "现金": "200,000 元", "维保线": "130%（恰等不触发）"},
        "options": [
            _mk_choice("r14", "涨到 14.00：维保比例已跌破线"),
            _mk_choice("r16", "涨到 16.00：维保比例 = 200,000 ÷ 160,000 = 1.25 < 1.30"),
            _mk_choice("neg", "要涨到账户净值转负那天才第一次强平"),
        ],
        "_correct": "r16",
        "_explanation": "维保比例 = (现金 + 多头市值) ÷ 空头市值，四舍五入两位——它衡量的是「垫够不够」，不是「亏没亏」。涨到 14.00 → 1.43 安全；15.00 → 1.33 贴线仍安全；16.00 → 1.25 ⇒ 引擎把你**全部**空头按最近收盘一次性清算（不商量、不部分恢复——130% 线是券商的保命闸，不是你的）。恰等 1.30 不触发。",
        "_wrong": {
            "r14": "1.43 还在 1.30 上方三毛——贴线焦虑不是触发条件，算出来才算。",
            "neg": "净值转负？那时券商已经倒贴你钱了。130% 线（甚至 150% 预警习惯）就是防这一天的——它远早于爆仓触发。",
        },
    },
}

# 关卡顺序（1→17 顺序解锁——关 9/15 阅读关在链内；B252/T-01 +16/17 做空双关——
# 卷 20 雷②：显式名单随加，⛔ 注册了但列表不露面的「资产沉睡」）
LEVEL_ORDER = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17]


def list_levels() -> list[dict]:
    """关卡元数据列表（⛔ 场景/选项/答案——进阶面按需拉取单关）。"""
    return [{"level": n, "kind": _LEVELS[n]["kind"], "title": _LEVELS[n]["title"]}
            for n in LEVEL_ORDER]


def level_payload(level_no: int) -> "dict | None":
    """单关公开面：场景 + 选项（⛔ _correct/_wrong/_explanation 私键全过滤）。"""
    lv = _LEVELS.get(level_no)
    if lv is None:
        return None
    return {"level": level_no, "kind": lv["kind"], "title": lv["title"],
            "task": lv["task"], "scenario": lv["scenario"],
            "options": lv["options"]}


# ---------- 判定器：引擎同源（levels.checks）——体验关构造触发证据，判定关对拍预期 ----------

_ENGINE_EVIDENCE = {
    1: dict(reject_reasons=["LIMIT_UP_NO_FILL"], fills_for_order=[], cash_delta=0),
    2: dict(reject_reasons=["T1_RESTRICT"]),
    3: dict(track=[("2026-01-05", "10.000"), ("2026-01-06", "10.003"), ("2026-01-07", "10.005")], split_ts="2026-01-06", max_move="1.00"),
    4: dict(reject_reasons=["HALTED_PENDING"], fills_in_halted=[]),
    5: dict(per_fill_pairs=[(Decimal("0.020"), Decimal("0.005"))]),
    6: dict(pnl_1x=Decimal("0.05"), pnl_10x=Decimal("-0.03")),
    7: dict(reported_sharpe="3.0", is_noise_data=True, threshold="1.0"),
    8: dict(used_canary=True),
    10: dict(gap_page={"total": Decimal("3.2"), "seg1": Decimal("2.0"), "seg2": Decimal("1.2")}),
    11: dict(news_used=[{"title": "重大重组公告", "published": "2026-01-06T09:30:00"}], as_of="2026-01-05T23:59:59"),
    12: dict(nav="2500", loan_debt="10000", threshold="0.30"),
    13: dict(turnover="10000", costs="300", threshold="0.02"),
    14: dict(submitted_artifact="weights", authority="server"),
    # B252/T-01（卷 20 A/B 路二选一——B 路 fixture 仿写：教学面零库表零会话
    # 〔B178 纪律——卷 20 雷③〕；16 = 关 1/4 同款列表键形〔SHORT/COVER 双成交
    # + 零拒单——体验关纪律②〕；17 = 卷 20 fixture 数值〔cash 200,000 + 10,000
    # 股@10.00，price 16.00 ⇒ ratio 1.25 < 1.30 ⇒ liquidate_shorts 事件 ×1〕）。
    16: dict(fills_short=[{"sym": "600165", "qty": 500, "side": "SHORT"}],
             fills_cover=[{"sym": "600165", "qty": 500, "side": "COVER"}],
             rejects=[]),
    17: dict(cash="200000", short_qty="10000", short_entry="10.00", price="16.00"),
}

_OUTCOME_TEXT = {
    1: {"buy": "引擎拒单：LIMIT_UP_NO_FILL——零成交，现金分文未动", "skip": "你跳过了——涨停闸没有触发"},
    2: {"sell-today": "引擎拒单：T1_RESTRICT——当日买入 ⛔ 当日卖出", "wait": "你选择了等待——T+1 闸没有触发"},
    4: {"buy": "引擎挂单：HALTED_PENDING——复牌后按真实行情撮合", "skip": "你跳过了——停牌处理没有触发"},
    9: {"read": "阅读完成——处置效应诊断在结算面等你"},
    # B252/T-01（卷 20 配套行——逐字）：
    16: {"short-cover": "SHORT 成交（借券卖出——先拿现金），COVER 成交（低价买回归券——盈亏按差价结）。融券面板：空头持仓归零、「已付费」记了一天的券、整个过程维保比例一直在 130% 线上。",
         "skip": "你跳过了——开仓回补没有发生"},
}


def attempt(level_no: int, answer: str) -> "dict | None":
    """玩家作答 → 判定（体验关 = 完成触发即过；判定关 = 预期与引擎判决一致；
    阅读关 = 点了就算读完）。返回 None = 关卡不存在；answer 非法 ⇒ raise
    ValueError（server.py 转 400）。引擎证据随判定下发（attempt 后泄讲解合法）。"""
    lv = _LEVELS.get(level_no)
    if lv is None:
        return None
    valid_ids = {o["id"] for o in lv["options"]}
    if answer not in valid_ids:
        raise ValueError(f"answer ⛔ 非法选项 {answer!r}（本关选项：{sorted(valid_ids)}）")
    passed = answer == lv["_correct"]
    if level_no in _ENGINE_EVIDENCE:
        r = run_level_check(level_no, **_ENGINE_EVIDENCE[level_no])
        engine = {"level": r.level, "check_passed": r.passed,
                  "evidence": {k: str(v) for k, v in r.evidence.items()}}
    elif lv["kind"] == "read":
        engine = {"level": level_no, "check_passed": None,
                  "evidence": {"note": "阅读关——无机检（G049：诊断展示/边界指路 ⛔ 机检范围）"}}
    else:
        engine = {"level": level_no, "check_passed": None,
                  "evidence": {"note": "本关无机检——判定 = 预期对拍"}}
    outcome = _OUTCOME_TEXT.get(level_no, {}).get(answer, "")
    if not outcome:
        outcome = "答对——你的预期与引擎判决一致" if passed else "引擎判决与你的预期不一致"
    explanation = lv["_explanation"] if passed else lv["_wrong"].get(answer, "再想想——提示就在场景数据里。")
    return {"level": level_no, "kind": lv["kind"], "passed": passed,
            "outcome": outcome, "explanation": explanation, "engine": engine}


# ---------- D190（B181）：第一局任务链（真实流程引导——判定 = 真实状态谓词） ----------
# 形态（用户拍板「真实流程引导」——D188 问答互动降为知识角选修，主线易位）：
# 每任务 = 真实游戏动作（注册入季/成交/借贷），完成态 = 服务端现读真实库派生
# （⛔ localStorage 打卡 ⛔ 预设文案假触发）：join ⇒ 注册 ∧ 入季（players +
# account_states 双行——D191 游客成交 ⛔ 冒充完成）、first_fill ⇒ achievements「赛季首笔交易」落账（成交口径——拒单也是课：拒单
# 任务保持未完成，玩家看回执原因再试）、loan ⇒ loan_principal > 0（B195/E3：
# 转选修——optional 键，⛔ 拦毕业）、毕业关 = 前两必做合取派生（纯指路
# 阅读——诚实标注无独立谓词）。教学面无状态维持（B178 纪律：
# 零库表零会话——完成 = 事实的函数，非打卡记录）。

QUESTS: list[dict] = [
    {"no": 1, "key": "join", "target": "p-auth",
     "title": "注册并入季",
     "task": "到「我的·账号」（或开局页）注册并登录——玩家档案自动创建并激活；再点入季（「我的·账号」或「游戏主控台」都有入季钮）——初始资金 100 万到账。",
     "hint": "完成条件：已注册玩家 + 已入季，两步都要完成（游客演示账户的操作不算——想保留战绩就注册）。"},
    {"no": 2, "key": "first_fill", "target": "p-trade",
     "title": "第一笔成交",
     "task": "到「交易」页：挑一只标的市价买入 100 股——信号日次日开盘价成交；拒单也是课（看回执原因再试）。",
     "hint": "完成条件：名下产生第一笔计入的成交（拒单不算——看回执原因再试）。"},
    {"no": 3, "key": "loan", "target": "p-loan", "optional": True,
     "title": "借第一笔钱",
     "task": "到「我的·两融借款」：借入 200,000 加杠杆——注意维持担保比例（净值/负债）跌破 0.30 会触发强平报警。",
     "hint": "选修任务：完成条件 = 当前有未偿还借款（不做也能毕业——想体验杠杆再回来）。"},
    {"no": 4, "key": "graduation", "target": "",
     "title": "毕业 · 进阶指路",
     "task": "第一局上手完成。进阶：「排行」页（盲池分位/赛季结算——结算需管理口令，在「游戏主控台」输入）、「实验室」页（「ML 实验室」浏览器训模型提交信号 / 「策略工作台」积木回测）、知识角 17 关（「我的·教学关」——市场与回测陷阱问答；B252 +做空双关 16/17）。",
     "hint": "完成前两个必做任务即自动完成本关（「借第一笔钱」为选修）。"},
]


def quest_status(*, registered: bool, joined: bool, first_trade: bool,
                 loan_principal: Decimal) -> "list[dict]":
    """第一局任务链状态（纯函数 ⛔ I/O——真实四事实入参 → 逐任务 passed/evidence
    派生；server.py 接线现读：registered = players 行在场 / joined = account_states
    行在场（passed = registered ∧ joined——D191 游客成交 ⛔ 冒充完成）/
    first_trade = achievements first_trade 落账 / loan_principal = 账户贷款
    本金现读）。毕业关 = 前两必做合取派生（B195/E3：借钱关转选修 ⛔ 拦毕业
    ——⛔ 独立打卡态，无第二事实源）。B270/P2①：任务 1 两态拆分——
    「尚未注册」与「已注册未入季」evidence 分立（B267 走查实锤：原合并一句
    两态不区分——刚注册者无入季引导）。"""
    done2 = registered and joined and first_trade
    passed = {"join": registered and joined, "first_fill": first_trade,
              "loan": loan_principal > 0, "graduation": done2}
    if registered and joined:
        join_ev = "已注册并入季"
    elif registered:
        join_ev = "已注册，尚未入季（到「我的·账号」或「游戏主控台」点入季——初始资金 100 万到账）"
    else:
        join_ev = "尚未注册（到「我的·账号」注册保留战绩——游客演示账户的操作不计入）"
    evidence = {
        "join": join_ev,
        "first_fill": "成就「赛季首笔交易」已落账" if first_trade
                      else "成就「赛季首笔交易」未落账（成交口径——游客演示账户的成交不计入）",
        "loan": f"当前借款本金 {loan_principal}",
        "graduation": "必做任务（注册并入季、第一笔成交）已完成" if done2
                      else "必做任务（注册并入季、第一笔成交）尚未全部完成",
    }
    return [dict(q, passed=passed[q["key"]], evidence=evidence[q["key"]])
            for q in QUESTS]
