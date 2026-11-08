# packages/profiles —— 市场画像数据（规范主人 = work/01 §6，实测态 M0-P4/P5）
# ⛔ 硬编码进内核（I1：内核只吃画像）。本包只有数据，无逻辑。
from .cn_a import cn_a_profile
from .us_eq import us_eq_profile

__all__ = ["cn_a_profile", "us_eq_profile"]
