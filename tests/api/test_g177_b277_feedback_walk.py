# tests/api/test_g177_b277_feedback_walk.py —— G177
# B277/D281（游戏感/反馈链/仪式感第二轮 UX 走查）：B275 走查开面后游戏感维度
# 深挖——四腿走查（游客首单反馈/注册-入季-成就仪式链/知识角通关/settle→SETTLED
# 放榜仪式）+ recognize 视觉细审。仪式面全 PASS（入季 toast「初始资金 1000000
# 到账」/🏆 成就横幅 + 琶音排队逐枚/毕业链 toast「第一局任务链毕业——去「排行」
# 看排行榜」/教学 ✗ 再试一次（判定+解释+引擎证据）+ ✓ 通关 + 下一关/终榜定版
# + 我的名次卡 + MVP 卡 + 影子行 + （你）标记 + 回看横幅 + 引导封存——记录在案
# E124/probes 落档）。主刀①：未入季报错 = API 文档语——走查实锤「下单失败：
# player_id 未入季（先 POST /season/S2026Q1/join）」怼玩家脸（刚注册满怀期待
# 下第一单，看到的是 HTTP 端点指引）；修法 = copy.ts errText 加未入季玩家语
# 映射（B254/T-06 交易闸门同族先例——服务端契约零改，errText 单点全覆盖交易/
# 推进/借贷三路径）。
# 判据四臂：① copy.ts 映射锚（未入季玩家语 + 交易闸门映射保留）② server 契约
# 锚（server.py 未入季报错三处原样——⛔ 契约漂移）③ panels-trade 单源锚
# （act/adv catch 走 errText——G097 玩家面错误唯一出口）④ js 产物 local 臂
# （缺场 skip）。
# 变异候选（记录在案 ⛔ 本轮全跑——用户方向令轻过程）：MA copy.ts 撤未入季
# 映射 ⇒ ①红 + 复放 not_joined_friendly_error 红；MB copy.ts 撤交易闸门映射
# （回透传）⇒ ①红；MC server 改未入季文案 ⇒ ②红（契约闸）；MD panels-trade
# act catch 改 String(e) ⇒ ③红（G097 族）。
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "apps" / "web" / "src"
SERVER = ROOT / "packages" / "api" / "server.py"
WEBDBG = ROOT / "apps" / "web" / "copy.js"

FRIENDLY = "还没入季——先到「我的·账号」点「当前玩家入季」（领 100 万初始资金），入季后即可交易/借款"


def test_g177_1_copy_mapping_anchor() -> None:
    """① copy.ts 映射锚：未入季玩家语在场 + 交易闸门映射保留（同族先例零漂移）。"""
    copy = (SRC / "copy.ts").read_text(encoding="utf-8")
    assert "if (/未入季/.test(msg)) {" in copy, "未入季映射判定（B277/走查观察项①——服务端 400 玩家语化）"
    assert FRIENDLY in copy, "未入季玩家语文案（发生了什么 + 下一步）"
    # 映射位置：stripLedger 之后、switch 之前（⛔ 未入季 400 落 default 透传漏网）
    m_map = copy.index("if (/未入季/.test(msg)) {")
    m_strip = copy.index("msg = stripLedger(msg);")
    m_switch = copy.index("switch (code) {")
    assert m_strip < m_map < m_switch, "未入季映射在 stripLedger 后、switch 前（400 透传前拦截）"
    # 交易闸门映射保留（B254/T-06 同族先例零漂移）
    assert "if (/交易闸门/.test(msg)) {" in copy
    assert "本赛季已放榜，交易通道已关闭——想开新战局请切到进行中的赛季（顶栏可点）" in copy


def test_g177_2_server_contract_anchor() -> None:
    """② server 契约锚：服务端未入季报错三处原样（⛔ 契约漂移——FE 映射不改服务端）。"""
    sv = SERVER.read_text(encoding="utf-8")
    pat = re.compile(r'f"player_id ⛔ 未入季（先 POST /season/\{sid\}/join）"')
    hits = pat.findall(sv)
    assert len(hits) >= 3, f"server.py 未入季报错原样 ≥3 处（现 {len(hits)}——buy/advance/loan 三闸）"


def test_g177_3_trade_single_source_anchor() -> None:
    """③ panels-trade 单源锚：act/adv catch 走 errText（G097 玩家面错误唯一出口）。"""
    pt = (SRC / "panels-trade.ts").read_text(encoding="utf-8")
    assert "status.textContent = `下单失败：${errText(e)}`;" in pt, \
        "act() catch 走 errText（未入季玩家语经此出——⛔ String(e) 直显）"
    assert "status.textContent = `推进失败：${errText(e)}`;" in pt, \
        "adv() catch 走 errText（推进同路径）"
    # G097 族证人：panels-trade 无 String(e) 直显上屏
    assert not re.search(r"textContent\s*=\s*String\(", pt), "G097：⛔ String(e) 直显"


@pytest.mark.skipif(not WEBDBG.exists(), reason="js 产物缺场（tsc emit 后重跑——local 臂 ⛔ CI 假红）")
def test_g177_4_js_product_local_arm() -> None:
    """④ js 产物 local 臂：编译产物含未入季玩家语（缺场 skip）。"""
    js = WEBDBG.read_text(encoding="utf-8")
    assert "还没入季——先到「我的·账号」点「当前玩家入季」" in js, \
        "js 产物未入季玩家语在场（copy.ts 映射编译后）"
    assert "本赛季已放榜，交易通道已关闭" in js, "交易闸门映射编译在场（同族先例零漂移）"
