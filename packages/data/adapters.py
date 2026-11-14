# 真实源 adapter：baostock / akshare（零 key 主通路，D19/E005/E006/E018 实测口径）
# 本模块是 ⛔ 单测联网 的边界：证人用 FakeProvider，真网络只在 pipeline 集成/生产。
from __future__ import annotations

from decimal import Decimal, InvalidOperation

from .capabilities import Capabilities, FeedKind
from .provider import RawAction, RawBar


def _dec(x) -> Decimal | None:
    try:
        return Decimal(str(x))
    except (InvalidOperation, TypeError, ValueError):
        return None


class BaostockProvider:
    """A股历史回填 + 复权因子 + 分红 + 日历（E006/E018 实测端点）。"""

    id = "baostock"

    def capabilities(self) -> Capabilities:
        return Capabilities(bars_eod=True, adj_factor=True, dividends=True,
                            splits=True, calendar=True, feed_kind=FeedKind.EOD,
                            markets=("CN_A",))

    def health(self) -> str:
        return "OK"

    def fetch_bars(self, symbols, start, end):
        import baostock as bs
        bs.login()
        out = []
        try:
            for sym in symbols:
                code = sym if sym.startswith(("sh.", "sz.")) else _to_bs_code(sym)
                rs = bs.query_history_k_data_plus(
                    code, "date,open,high,low,close,volume,amount,turn,pctChg",
                    start_date=start, end_date=end, frequency="d", adjustflag="3")
                while rs.error_code == "0" and rs.next():
                    d = rs.get_row_data()
                    # ⛔ 字段序钉（B042 事故：位置索引曾 high←d[3]/low←d[4]/close←d[2] 三字段
                    #    错位（B011 列名取数教训未延伸到 baostock）⇒ gate suspect 99.5% 暴露后修）。
                    #    fields = date,open,high,low,close,volume,amount,turn,pctChg
                    #    ⇒ d[0]=date d[1]=open d[2]=high d[3]=low d[4]=close d[5]=volume d[6]=amount
                    out.append(RawBar(symbol_id=sym, ts=d[0], open=_dec(d[1]),
                                      high=_dec(d[2]), low=_dec(d[3]),
                                      close=_dec(d[4]), volume=int(float(d[5] or 0)),
                                      amount=_dec(d[6])))
        finally:
            bs.logout()
        return out

    def fetch_st_status(self, symbols, start, end):
        """D155：ST 风险警示逐日状态（query_history_k_data_plus isST 字段——E006/E018 端点）。
        返回正行 [(symbol_id, ts)]（isST=='1' 的日 only——ST 稀疏正行存储，缺 ⇒ 非 ST）。"""
        import baostock as bs
        bs.login()
        out = []
        try:
            for sym in symbols:
                code = sym if sym.startswith(("sh.", "sz.")) else _to_bs_code(sym)
                rs = bs.query_history_k_data_plus(
                    code, "date,isST", start_date=start, end_date=end,
                    frequency="d", adjustflag="3")
                while rs.error_code == "0" and rs.next():
                    d = rs.get_row_data()
                    # ⛔ 字段序钉（B042 家族）：fields = date,isST ⇒ d[0]=date d[1]=isST
                    if d[1] == "1":
                        out.append((sym, d[0]))
        finally:
            bs.logout()
        return out

    def fetch_corporate_actions(self, symbols, start, end):
        import baostock as bs
        bs.login()
        out = []
        try:
            for sym in symbols:
                code = sym if sym.startswith(("sh.", "sz.")) else _to_bs_code(sym)
                year = start[:4]
                rs = bs.query_dividend_data(code=code, year=year, yearType="report")
                while rs.error_code == "0" and rs.next():
                    d = dict(zip(rs.fields, rs.get_row_data()))
                    op_date = d.get("dividOperateDate")
                    if not op_date or not (start <= op_date <= end):
                        continue
                    cash = _dec(d.get("dividCashPsBeforeTax"))
                    stocks = _dec(d.get("dividStocksPs"))
                    if cash and cash > 0:
                        out.append(RawAction(sym, op_date, "DIVIDEND",
                                             per_share_cash=cash))
                    if stocks and stocks > 0:
                        out.append(RawAction(sym, op_date, "SPLIT",
                                             split_ratio=None))  # 比例语义 M2 精化，先记事件
        finally:
            bs.logout()
        return out


def _to_bs_code(sym: str) -> str:
    return ("sh." if sym.startswith(("6", "9")) else "sz.") + sym


class AkshareProvider:
    """A股+美股 daily EOD + 日历 + 分红（E005/E018 实测端点；东财/新浪）。"""

    id = "akshare"

    def capabilities(self) -> Capabilities:
        return Capabilities(bars_eod=True, adj_factor=True, dividends=True,
                            calendar=True, feed_kind=FeedKind.EOD,
                            markets=("CN_A", "US_EQ"))

    def health(self) -> str:
        return "OK"

    def fetch_bars(self, symbols, start, end):
        import akshare as ak
        out = []
        for sym in symbols:
            df = ak.stock_zh_a_hist(symbol=sym, period="daily",
                                     start_date=start.replace("-", ""),
                                     end_date=end.replace("-", ""), adjust="")
            # ⛔ 位置列索引（B011 试点教训：真列序含"股票代码"列致整体错位 1，
            #    位置取数把 code 当开盘价灌进库，质量闸门全 suspect 才暴露）⇒ 按列名取数。
            for _, r in df.iterrows():
                d = r.to_dict()
                out.append(RawBar(symbol_id=sym, ts=str(d["日期"]),
                                  open=_dec(d["开盘"]), high=_dec(d["最高"]),
                                  low=_dec(d["最低"]), close=_dec(d["收盘"]),
                                  volume=int(float(d["成交量"] or 0)),
                                  amount=_dec(d["成交额"])))
        return out

    def fetch_corporate_actions(self, symbols, start, end):
        import akshare as ak
        out = []
        for sym in symbols:
            df = ak.stock_dividend_cninfo(symbol=sym)
            # ⛔ 位置索引（B011 教训同批修）：按列名取数，列序 E018 现读在册
            for _, r in df.iterrows():
                d = r.to_dict()
                raw_ex = d.get("除权日")
                ex_date = str(raw_ex) if raw_ex else None
                if not ex_date or ex_date == "NaT" or not (start <= ex_date <= end):
                    continue
                ratio = _dec(d.get("派息比例"))          # 每 10 股派息（元）
                if ratio and ratio > 0:
                    out.append(RawAction(sym, ex_date, "DIVIDEND",
                                         per_share_cash=ratio / Decimal(10)))
        return out
