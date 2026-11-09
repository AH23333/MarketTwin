# 一次性：baostock query_all_stock 真行形 dump（备源 universe 取法定形，⛔ 凭记忆）
import baostock as bs

lg = bs.login()
print("login:", lg.error_code, lg.error_msg)
rs = bs.query_all_stock(day="2026-11-06")
print("fields attr:", rs.fields)
rows = []
while rs.error_code == "0" and rs.next():
    rows.append(rs.get_row_data())
print("rows:", len(rows))
for r in rows[:6]:
    print("sample:", r)
sh = [r for r in rows if str(r[0]).startswith("1.")]
sz = [r for r in rows if str(r[0]).startswith("0.")]
print("prefix1(sh):", len(sh), " prefix0(sz):", len(sz))
bs.logout()
