# packages/data —— Provider 适配 / 配额治理 / 故障转移 / 新鲜度 / 质量闸门（docs/04 §2–§7）
# 有 I/O 层：⛔ 被 kernel import（I2）；⛔ 绕过 Store 直连 duckdb（I3）。
from .capabilities import Capabilities, FeedKind
from .provider import ProviderAdapter, RawBar, RawAction, FakeProvider
from .quota import QuotaLedger
from .ingest import IngestPipeline, IngestResult, QualityReport, gate_bars, classify_freshness
from .adapters import AkshareProvider, BaostockProvider

__all__ = ["Capabilities", "FeedKind", "ProviderAdapter", "RawBar", "RawAction",
           "FakeProvider", "QuotaLedger", "IngestPipeline", "IngestResult",
           "QualityReport", "gate_bars", "classify_freshness",
           "AkshareProvider", "BaostockProvider"]
