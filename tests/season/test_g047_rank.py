# G047 证人：排名口径（D47）——主分 = BLIND 盲测百分位；SYNTH/LIVE α ⛔ 计正式。
# 正件：official = {value: percentile, source: "BLIND"} + diagnostics 含 synth/live。
# 变异臂：假实现 official.source="SYNTH" / 缺 source / 缺 value / percentile 越界 ⇒ 各自 raise。
from decimal import Decimal

import pytest

from season.rank import assert_rank_purity, official_rank