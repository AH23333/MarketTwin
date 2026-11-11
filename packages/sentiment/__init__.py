# 舆情开关（D101 设置驱动——D94 用户拍板「交由用户在设置中选择」兑现——D89 false-only 演进）。
# 设置形态：data/sentiment_config.json（gitignored——用户设置——真配置 ⛔ 进版本库）：
#   {"enabled": true|false}——文件不存在 ⇒ False（缺省——现状语义零破坏——D89 延续）；
#   文件存在但 JSON 解析失败/形态非 {"enabled": bool} ⇒ raise（⛔ 静默照收——K016 家族：
#   配置错误显式暴露——⛔ 假配置静默）。
# season_id 参数 = 按季差异化预留（D89 注记延续——一期全局布尔 ⛔ 假接参漂移）。
# 快照/账本记录开关状态（blind_snapshot 接线）；消费方：sentiment/blind.py abstract_for_blind 门控。
# ⛔ 前视红线：舆情信号 ⛔ 使用 t 时刻之后的信息（G031 同款防线——不变）。
# config_path 参数 = 可测性（证人 tmp 注入 ⛔ 全局副作用——默认 None → DEFAULT_CONFIG_PATH）。
import json
from pathlib import Path

DEFAULT_CONFIG_PATH = Path(__file__).resolve().parents[2] / "data" / "sentiment_config.json"


def sentiment_enabled(season_id: str, config_path=None) -> bool:
    """舆情开关（D101 设置驱动——用户设置 data/sentiment_config.json {"enabled": bool}）：
    缺省（文件不存在）= False（D89 现状语义零破坏）；文件存在但解析失败/形态非 bool
    ⇒ raise（⛔ 静默照收——K016 家族：配置错误显式暴露——⛔ 假配置静默）。
    season_id 参数 = 按季差异化预留（D89 注记——一期全局布尔 ⛔ 假接参漂移）。
    config_path = 可测性参数（证人 tmp 注入 ⛔ 全局副作用——默认 DEFAULT_CONFIG_PATH）。"""
    path = Path(config_path) if config_path is not None else DEFAULT_CONFIG_PATH
    if not path.exists():
        return False                    # 未设置 = 缺省 False（现状语义零破坏——D89 延续）
    cfg = json.loads(path.read_text(encoding="utf-8"))   # ⛔ 解析失败 raise（K016 家族）
    if not isinstance(cfg, dict) or not isinstance(cfg.get("enabled"), bool):
        raise ValueError(f"舆情开关配置形态 ⛔ 非字典或 enabled 非 bool（{path}——形态钉）")
    return cfg["enabled"]