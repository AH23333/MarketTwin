# 舆情开关（D101 设置驱动 → D107 按季差异化——用户拍板「季文件覆盖 + 全局缺省」）。
# 配置形态（gitignored——用户设置——真配置 ⛔ 进版本库）：
#   全局：data/sentiment_config.json {"enabled": bool}（D101 形态延续——零破坏）
#   按季：data/sentiment_config_{season_id}.json {"enabled": bool}（D107 新增——季覆盖）
# 读取优先级：季文件存在 ⇒ 读季文件；季文件不存在 ⇒ 回退全局（D101 零破坏）；
# 两级都不存在 ⇒ False 缺省。读到的文件解析失败/形态非 bool ⇒ raise（⛔ 静默照收——
# K016/D101 家族：配置错误显式暴露——⛔ 假配置静默）。
# season_id 参数 = 真实现（D89/D101 预留兑现——⛔ 假接参漂移终结）——形态校验
# ^S\d{4}Q[1-4]$（server.py SEASON_RE 同款——⛔ 路径穿越——季文件名注入防线）。
# 快照/账本记录开关状态（blind_snapshot 接线）；消费方：sentiment/blind.py abstract_for_blind 门控。
# ⛔ 前视红线：舆情信号 ⛔ 使用 t 时刻之后的信息（G031 同款防线——不变）。
# config_path 参数 = 可测性（证人 tmp 注入 ⛔ 全局副作用——默认 None → DEFAULT_CONFIG_PATH；
#   季文件同目录派生——单参数两级注入）。
import json
import re
from pathlib import Path

DEFAULT_CONFIG_PATH = Path(__file__).resolve().parents[2] / "data" / "sentiment_config.json"

SEASON_RE = re.compile(r"^S\d{4}Q[1-4]$")


def sentiment_enabled(season_id: str, config_path=None) -> bool:
    """舆情开关（D101 设置驱动 → D107 按季差异化——用户拍板「季文件覆盖 + 全局缺省」）：
    ① 季文件 data/sentiment_config_{season_id}.json 存在 ⇒ 读季文件（按季覆盖——D107）；
    ② 季文件不存在 ⇒ 回退全局 data/sentiment_config.json（D101 形态延续——零破坏）；
    ③ 两级都不存在 ⇒ False 缺省（D89 现状语义零破坏延续）。
    读到的文件解析失败/形态非 bool ⇒ raise（⛔ 静默照收——K016/D101 家族：配置错误
    显式暴露——⛔ 假配置静默）。
    season_id = 按季差异化（D89/D101 预留真实现——⛔ 假接参漂移终结）——形态校验
    ^S\d{4}Q[1-4]$（⛔ 路径穿越——季文件名注入防线——server.py SEASON_RE 同款）。
    config_path = 可测性参数（全局文件路径——季文件同目录派生——证人 tmp 注入
    ⛔ 全局副作用——默认 DEFAULT_CONFIG_PATH）。"""
    path = Path(config_path) if config_path is not None else DEFAULT_CONFIG_PATH
    if not SEASON_RE.fullmatch(str(season_id)):
        raise ValueError(f"season_id ⛔ 格式（SYYYYQN——{season_id}——季文件名注入防线）")
    season_path = path.parent / f"sentiment_config_{season_id}.json"
    target = season_path if season_path.exists() else path   # 季覆盖 → 全局回退（D107）
    if not target.exists():
        return False                    # 未设置 = 缺省 False（现状语义零破坏——D89 延续）
    cfg = json.loads(target.read_text(encoding="utf-8"))   # ⛔ 解析失败 raise（K016 家族）
    if not isinstance(cfg, dict) or not isinstance(cfg.get("enabled"), bool):
        raise ValueError(f"舆情开关配置形态 ⛔ 非字典或 enabled 非 bool（{target}——形态钉）")
    return cfg["enabled"]