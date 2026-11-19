# probes/b207-tab-groups —— B207 tab 归组批走查留档（C14+W8/D214/G110）

- 树：`b207_serve.py`（temp deveco 留盘可复用——合成 LIVE 两标的 × 5 日 + 开季 S2026Q1 + 静态 web 随机口；ports.json 动态读 ⛔ 硬编端口）
- 走查：`b207_walk.py` fresh context 零凭证——**11 检全 PASS**（walk_b207.txt）：
  1. 六组组标序 `[玩/盘面/赛季/研究/学习/系统]`（.tab-group 文本序全对）
  2-6. 跨组切换五检（p-trade/p-market/p-settle/p-teach/p-auth 皆 visible + aria-selected=true——玩→盘面→赛季→学习→系统）
  7. 键盘 ArrowRight：账号(p-auth) → 数据健康(p-health)（aria-selected=true）
  8. 窄口 720px 溢出（scrollWidth > clientWidth）
  9. 溢出时渐隐在（#tabs-wrap 无 at-end 类——右缘渐隐常驻）
  10. 滚到尾 at-end=True（渐隐淡出）
  11. 零 pageerror
- shots×3：b207_nav_groups.png（1280 全宽分组全貌）/ b207_nav_overflow.png（720px 溢出+渐隐）/ b207_nav_at_end.png（滚到尾淡出）
- 走查坑（本批新记）：
  1. **B199 spotlight 挖孔遮罩设计内拦截点击**——游客进场后引导轨亮步（guest-first/quest-N），遮罩孔外拦截 tab 点击致走查点击超时；走查进场后先 `Escape` 散步（按步记忆）再点 `.guide-close` 收轨（guideDismissed 定死）——后续切换零干扰。
  2. **`$pid` 系 PowerShell 只读自动变量**——杀树脚本取 pid.txt 后须换名（`$treePid`），否则赋值报错。
- 本会话视觉核验通道不可用（主模型无图像输入 + 多模态识别 403 模型退役）——以 11 项程序断言为准，截图留档备后验。
