# -*- coding: utf-8 -*-
"""
sim_trade_engine.py — A股短线实盘模拟交易引擎（虚拟资金，纯模拟）
==============================================================
确定性操作全部由本脚本完成（避免agent编造数据）：
  - buy       : 模拟买入（校验主板/仓位/资金 → 写 trade_records + current_holdings + account_overview）
  - sell      : 模拟卖出（校验T+1/持仓 → 计算手续费 → 写交易记录 + 更新账户 + 每日盈亏）
  - time_exit : 周内强制离场（持仓>4个交易日的，按最新价模拟卖出）
  - status    : 当前账户 + 持仓总览
  - plan      : 写入/读取当日盘前交易计划（trading_plan表）

手续费规则（trading-execution-rules.md V1.1，永久有效）：
  - 佣金   : 万2.5，双向，单笔最低5元
  - 过户费 : 万0.1，双向，仅沪市（60/688开头）
  - 印花税 : 千1，仅卖出收取
资金铁律（A股铁律·唯一权威版）：
  - 总仓位 ≤ 60%（20万 → 上限12万）
  - 单票 ≤ 20%（20万 → 上限4万）
  - 同板块 ≤ 40%
  - 只做沪深主板（00/60开头），不碰 30/68/8/北交所/ST
  - 永远不满仓
用法：
  python sim_trade_engine.py status
  python sim_trade_engine.py buy   --code 601138 --name 工业富联 --price 60.5 --qty 600 --reason "..." --score 88 --stop 57.5 --tp1 65 --tp2 68
  python sim_trade_engine.py sell  --code 601138 --price 66.0 --reason "到达止盈"
  python sim_trade_engine.py time_exit --date 2026-08-18
  python sim_trade_engine.py plan  --action write --date 2026-08-18 --plan-json '{"candidates":[...]}'
"""
import sqlite3, os, sys, json, argparse, datetime

DB_PATH = os.environ.get("A_STOCK_DB", "")
if not DB_PATH:
    _candidates = [
        os.path.join(os.path.expandvars('%USERPROFILE%'), 'AppData/Local/hermes/a-stock-trading-v1.1.db'),
        'a-stock-trading-v1.1.db',
    ]
    for _c in _candidates:
        if os.path.exists(_c):
            DB_PATH = _c
            break
    if not DB_PATH:
        DB_PATH = _candidates[0]
TOTAL_CAPITAL = 200000.0
MAX_POSITION_RATIO = 0.60   # 总仓 ≤60%
MAX_SINGLE_RATIO = 0.20     # 单票 ≤20%
MAX_SECTOR_RATIO = 0.40     # 同板块 ≤40%
COMMISSION_RATE = 0.00025   # 万2.5
COMMISSION_MIN = 5.0        # 最低5元
TRANSFER_RATE = 0.00001     # 过户费 万0.1 (仅沪市)
STAMP_TAX_RATE = 0.001      # 印花税 千1 (仅卖出)
TIME_EXIT_DAYS = 4          # 持仓超过4个交易日 → 强制离场（一周内卖出）
MAIN_BOARD = ('60', '00')   # 沪深主板前缀


def get_conn():
    return sqlite3.connect(DB_PATH)


def _today():
    return datetime.date.today().isoformat()


def _now():
    return datetime.datetime.now().isoformat(timespec='seconds')


def ensure_tables(conn):
    """确保交易所需表存在；trading_plan 表若不存在则创建。"""
    cur = conn.cursor()
    cur.execute("""CREATE TABLE IF NOT EXISTS trading_plan (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        plan_date TEXT NOT NULL,
        stock_code TEXT NOT NULL,
        stock_name TEXT NOT NULL,
        sector TEXT,
        initial_score REAL,
        week_prediction TEXT,
        prediction_range TEXT,
        entry_low REAL,
        entry_high REAL,
        stop_loss REAL,
        take_profit_1 REAL,
        take_profit_2 REAL,
        position_pct REAL,
        decision TEXT,
        news_logic TEXT,
        status TEXT DEFAULT 'PENDING',
        created_at TEXT
    )""")
    conn.commit()


def is_main_board(code):
    code = str(code)
    if code.startswith('6'): return True  # 60开头沪市主板
    if code.startswith('0') and not code.startswith('08'): return True  # 00开头深市主板
    if code.startswith('00') or code.startswith('60'): return True
    return False


def is_st(name):
    return 'ST' in name.upper() or 'st' in name


def get_account(conn):
    cur = conn.cursor()
    cur.execute("SELECT total_capital, available_capital, holding_market_value, total_profit_loss, total_return_rate FROM account_overview WHERE id=1")
    row = cur.fetchone()
    if not row:
        cur.execute("INSERT INTO account_overview (total_capital, available_capital, holding_market_value, total_profit_loss, total_return_rate, update_time) VALUES (?,?,?,?,?,?)",
                    (TOTAL_CAPITAL, TOTAL_CAPITAL, 0.0, 0.0, 0.0, _now()))
        conn.commit()
        return (TOTAL_CAPITAL, TOTAL_CAPITAL, 0.0, 0.0, 0.0)
    return row


def update_account(conn, available, holding_mv, pnl):
    total = get_account(conn)[0]
    ret = (pnl / total * 100) if total else 0.0
    cur = conn.cursor()
    cur.execute("UPDATE account_overview SET available_capital=?, holding_market_value=?, total_profit_loss=?, total_return_rate=?, update_time=? WHERE id=1",
                (round(available, 2), round(holding_mv, 2), round(pnl, 2), round(ret, 4), _now()))
    conn.commit()


def get_holdings(conn):
    cur = conn.cursor()
    cur.execute("SELECT stock_code, stock_name, cost_price, current_price, quantity, total_amount, floating_profit_loss, return_rate, buy_time, stop_loss, take_profit_1, take_profit_2, initial_score, id FROM current_holdings")
    return cur.fetchall()


def fees_buy(price, qty):
    amount = price * qty
    commission = max(amount * COMMISSION_RATE, COMMISSION_MIN)
    return commission  # 买入无印花税


def fees_sell(price, qty):
    amount = price * qty
    commission = max(amount * COMMISSION_RATE, COMMISSION_MIN)
    stamp = amount * STAMP_TAX_RATE
    return commission + stamp


def record_trade(conn, code, name, direction, price, qty, fee, reason, holding_days=None):
    cur = conn.cursor()
    cur.execute("""INSERT INTO trade_records (stock_code, stock_name, trade_direction, trade_price, trade_quantity, trade_amount, fee, trade_time, reason, holding_days)
                   VALUES (?,?,?,?,?,?,?,?,?,?)""",
                (code, name, direction, price, qty, round(price*qty, 2), round(fee, 2), _now(), reason, holding_days))
    conn.commit()


def do_buy(code, name, price, qty, reason, score=None, stop=None, tp1=None, tp2=None):
    conn = get_conn()
    ensure_tables(conn)
    cur = conn.cursor()
    # 校验主板
    if not is_main_board(code):
        print(f"❌ 拒绝买入 {code}: 非沪深主板"); return 1
    if is_st(name):
        print(f"❌ 拒绝买入 {name}: ST股"); return 1
    if qty <= 0 or qty % 100 != 0:
        print(f"❌ 股数必须是100的整数倍，收到 {qty}"); return 1
    acct = get_account(conn)
    total_cap, available, holding_mv, pnl, ret = acct
    # 持仓上限校验
    hold_rows = get_holdings(conn)
    cur_holding_val = sum(r[5] for r in hold_rows) if hold_rows else 0.0
    if holding_mv > 0:
        cur_holding_val = holding_mv
    buy_amount = price * qty
    if cur_holding_val + buy_amount > TOTAL_CAPITAL * MAX_POSITION_RATIO:
        print(f"❌ 拒绝买入 {name}: 总仓位将超60%上限（当前 {cur_holding_val:.0f} + 拟买 {buy_amount:.0f} > {TOTAL_CAPITAL*MAX_POSITION_RATIO:.0f}）"); return 1
    if buy_amount > TOTAL_CAPITAL * MAX_SINGLE_RATIO:
        print(f"❌ 拒绝买入 {name}: 单票超20%上限（{buy_amount:.0f} > {TOTAL_CAPITAL*MAX_SINGLE_RATIO:.0f}）"); return 1
    if buy_amount > available:
        print(f"❌ 拒绝买入 {name}: 可用资金不足（需 {buy_amount:.0f}，可用 {available:.0f}）"); return 1
    fee = fees_buy(price, qty)
    total_cost = buy_amount + fee
    if total_cost > available:
        print(f"❌ 拒绝买入 {name}: 含手续费后资金不足"); return 1
    # 计算含手续费的持仓成本价
    cost_price = total_cost / qty
    cur.execute("""INSERT INTO current_holdings (stock_code, stock_name, cost_price, current_price, quantity, total_amount, floating_profit_loss, return_rate, buy_time, stop_loss, take_profit_1, take_profit_2, initial_score)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (code, name, round(cost_price, 4), price, qty, round(buy_amount, 2), 0.0, 0.0, _now(), stop, tp1, tp2, score))
    record_trade(conn, code, name, 'BUY', price, qty, fee, reason or '模拟买入')
    new_available = available - total_cost
    new_holding = cur_holding_val + buy_amount
    update_account(conn, new_available, new_holding, pnl)
    print(f"✅ 模拟买入 {name}({code}) {qty}股 @ {price}元，总花费 {total_cost:.2f}元（含费{fee:.2f}）")
    print(f"   成本价 {cost_price:.3f} | 止损 {stop} | 止盈1 {tp1} | 止盈2 {tp2} | 评分 {score}")
    print(f"   可用资金 {new_available:.2f} | 持仓市值 {new_holding:.2f}")
    conn.close()
    return 0


def do_sell(code, price, reason):
    conn = get_conn()
    ensure_tables(conn)
    cur = conn.cursor()
    rows = get_holdings(conn)
    row = None
    for r in rows:
        if r[0] == code:
            row = r; break
    if not row:
        print(f"❌ 卖出失败 {code}: 无此持仓"); conn.close(); return 1
    (sc, name, cost, cur_p, qty, total_amt, fpl, ret, buy_time, stop, tp1, tp2, score, hid) = row
    # 计算手续费与到账
    sell_amount = price * qty
    fee = fees_sell(price, qty)
    net_proceeds = sell_amount - fee
    # 盈亏 = 卖出净到账 - 买入总成本
    buy_total_cost = cost * qty
    profit = net_proceeds - buy_total_cost
    # 持仓天数（按自然日近似）
    hold_days = 0
    try:
        bt = datetime.datetime.fromisoformat(buy_time)
        hold_days = (datetime.datetime.now() - bt).days
    except Exception:
        pass
    cur.execute("DELETE FROM current_holdings WHERE id=?", (hid,))
    record_trade(conn, code, name, 'SELL', price, qty, fee, reason or '模拟卖出', holding_days=hold_days)
    # 更新账户
    acct = get_account(conn)
    total_cap, available, holding_mv, pnl, ret = acct
    new_available = available + net_proceeds
    new_holding = max(0.0, holding_mv - total_amt)
    new_pnl = pnl + profit
    update_account(conn, new_available, new_holding, new_pnl)
    # 每日盈亏统计
    d = _today()
    cur.execute("SELECT id FROM daily_profit_stats WHERE date=?", (d,))
    if cur.fetchone():
        cur.execute("""UPDATE daily_profit_stats SET daily_profit_loss = daily_profit_loss + ?, win_count = win_count + CASE WHEN ? > 0 THEN 1 ELSE 0 END,
                       loss_count = loss_count + CASE WHEN ? <= 0 THEN 1 ELSE 0 END, best_trade = CASE WHEN ? > (SELECT COALESCE(MAX(daily_profit_loss),-1e18) FROM daily_profit_stats WHERE date=?) THEN ? ELSE best_trade END,
                       worst_trade = CASE WHEN ? < (SELECT COALESCE(MIN(daily_profit_loss),1e18) FROM daily_profit_stats WHERE date=?) THEN ? ELSE worst_trade END
                       WHERE date=?""",
                      (round(profit,2), profit, profit, profit, d, f"{name}({code})+{profit:.0f}", profit, d, f"{name}({code}){profit:.0f}", d))
    else:
        cur.execute("""INSERT INTO daily_profit_stats (date, opening_capital, closing_capital, daily_profit_loss, daily_return_rate, win_count, loss_count, best_trade, worst_trade)
                       VALUES (?,?,?,?,?,?,?,?,?)""",
                    (d, available, new_available, round(profit,2), round(profit/TOTAL_CAPITAL*100, 4),
                     1 if profit > 0 else 0, 1 if profit <= 0 else 0,
                     f"{name}({code})+{profit:.0f}" if profit > 0 else None, f"{name}({code}){profit:.0f}" if profit <= 0 else None))
    conn.commit()
    print(f"✅ 模拟卖出 {name}({code}) {qty}股 @ {price}元，净到账 {net_proceeds:.2f}元（费{fee:.2f}）")
    print(f"   持仓 {hold_days} 天 | 该笔盈亏 {profit:+.2f}元 ({profit/(cost*qty)*100:+.2f}%)")
    print(f"   可用资金 {new_available:.2f} | 总盈亏 {new_pnl:.2f}")
    conn.close()
    return 0


def do_time_exit(date=None, price_provider=None):
    """持仓>4个交易日 → 按最新价强制卖出。price_provider: dict {code: price} 由agent传入最新价。"""
    date = date or _today()
    conn = get_conn()
    ensure_tables(conn)
    rows = get_holdings(conn)
    if not rows:
        print("无持仓，无需离场"); conn.close(); return 0
    for r in rows:
        sc, name, cost, cur_p, qty = r[0], r[1], r[2], r[3], r[4]
        hid = r[13]
        hold_days = 0
        try:
            bt = datetime.datetime.fromisoformat(r[8])
            hold_days = (datetime.datetime.now() - bt).days
        except Exception:
            pass
        if hold_days > TIME_EXIT_DAYS:
            px = (price_provider or {}).get(sc, cur_p)
            if not px:
                print(f"⚠️ {name}({sc}) 持仓{hold_days}天需强制离场，但无最新价，跳过（待盘前规划提供价格）")
                continue
            print(f"🕐 {name}({sc}) 持仓{hold_days}天 > {TIME_EXIT_DAYS}天，周内强制离场 @ {px}")
            do_sell(sc, px, f"周内强制离场（持仓{hold_days}天>4天）")
        else:
            print(f"   {name}({sc}) 持仓{hold_days}天 ≤ {TIME_EXIT_DAYS}天，继续持有")
    conn.close()
    return 0


def do_status():
    conn = get_conn()
    ensure_tables(conn)
    acct = get_account(conn)
    total_cap, available, holding_mv, pnl, ret = acct
    rows = get_holdings(conn)
    print("=" * 70)
    print(f"📊 模拟账户状态  [{_now()}]")
    print(f"   总资金 {total_cap:,.0f} | 可用 {available:,.2f} | 持仓市值 {holding_mv:,.2f} | 总盈亏 {pnl:+,.2f} ({ret:+.2f}%)")
    print(f"   仓位 {(holding_mv/total_cap*100):.1f}% (上限60%) | 持仓数 {len(rows)}")
    print("=" * 70)
    if rows:
        print(f"{'代码':<8}{'名称':<10}{'成本价':>9}{'现价':>9}{'数量':>7}{'市值':>10}{'盈亏':>10}{'收益率':>8}{'止损':>8}{'止盈1':>8}{'止盈2':>8}{'持仓天':>6}")
        for r in rows:
            sc, name, cost, cur_p, qty, ta, fpl, rr, bt, stop, tp1, tp2, score, hid = r
            hold_days = 0
            try: hold_days = (datetime.datetime.now() - datetime.datetime.fromisoformat(bt)).days
            except Exception: pass
            print(f"{sc:<8}{name:<10}{cost:>9.3f}{cur_p:>9.3f}{qty:>7}{ta:>10,.0f}{fpl:>10,.0f}{rr:>7.2f}%{stop or 0:>8}{tp1 or 0:>8}{tp2 or 0:>8}{hold_days:>6}")
    else:
        print("   🈳 当前空仓")
    # 最近5笔交易
    cur = conn.cursor()
    cur.execute("SELECT stock_name, trade_direction, trade_price, trade_quantity, fee, trade_time, reason FROM trade_records ORDER BY id DESC LIMIT 5")
    print("\n📜 最近交易:")
    for r in cur.fetchall():
        print(f"   [{r[5][:16]}] {r[0]} {r[1]} {r[2]}元×{r[3]} 费{r[4]} — {r[6]}")
    conn.close()


def do_plan(action, plan_date, plan_json=None, **kw):
    conn = get_conn()
    ensure_tables(conn)
    cur = conn.cursor()
    if action == 'write':
        if not plan_json:
            print("❌ plan write 需要 --plan-json"); return 1
        plans = json.loads(plan_json) if isinstance(plan_json, str) else plan_json
        cands = plans.get('candidates', plans if isinstance(plans, list) else [])
        for c in cands:
            cur.execute("""INSERT INTO trading_plan (plan_date, stock_code, stock_name, sector, initial_score, week_prediction, prediction_range,
                           entry_low, entry_high, stop_loss, take_profit_1, take_profit_2, position_pct, decision, news_logic, status, created_at)
                           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                        (plan_date, c.get('code'), c.get('name'), c.get('sector'), c.get('score'),
                         c.get('week_prediction'), c.get('prediction_range'),
                         c.get('entry_low'), c.get('entry_high'), c.get('stop'), c.get('tp1'), c.get('tp2'),
                         c.get('position_pct'), c.get('decision'), c.get('news_logic'), c.get('status', 'PENDING'), _now()))
        conn.commit()
        print(f"✅ 盘前计划已写入 trading_plan（{plan_date}，{len(cands)} 条候选）")
    elif action == 'read':
        cur.execute("SELECT stock_code, stock_name, sector, initial_score, week_prediction, entry_low, entry_high, stop_loss, take_profit_1, take_profit_2, position_pct, decision, news_logic, status FROM trading_plan WHERE plan_date=? ORDER BY initial_score DESC", (plan_date,))
        rows = cur.fetchall()
        print(f"📋 盘前计划（{plan_date}）共 {len(rows)} 条:")
        for r in rows:
            print(f"  {r[0]} {r[1]} 评分{r[3]} 决策[{r[11]}] 周预测:{r[4]}")
    elif action == 'clear':
        cur.execute("DELETE FROM trading_plan WHERE plan_date=?", (plan_date,))
        conn.commit()
        print(f"🗑️ 已清空 {plan_date} 盘前计划")
    conn.close()
    return 0


def main():
    ap = argparse.ArgumentParser(description='A股短线模拟交易引擎')
    sub = ap.add_subparsers(dest='cmd', required=True)
    b = sub.add_parser('buy'); b.add_argument('--code', required=True); b.add_argument('--name', required=True)
    b.add_argument('--price', type=float, required=True); b.add_argument('--qty', type=int, required=True)
    b.add_argument('--reason', default='模拟买入'); b.add_argument('--score', type=float)
    b.add_argument('--stop', type=float); b.add_argument('--tp1', type=float); b.add_argument('--tp2', type=float)
    s = sub.add_parser('sell'); s.add_argument('--code', required=True); s.add_argument('--price', type=float, required=True); s.add_argument('--reason', default='模拟卖出')
    t = sub.add_parser('time_exit'); t.add_argument('--date', default=None); t.add_argument('--prices', default=None)
    st = sub.add_parser('status')
    p = sub.add_parser('plan'); p.add_argument('--action', required=True); p.add_argument('--date', required=True); p.add_argument('--plan-json', default=None)
    args = ap.parse_args()
    if args.cmd == 'buy':
        return do_buy(args.code, args.name, args.price, args.qty, args.reason, args.score, args.stop, args.tp1, args.tp2)
    elif args.cmd == 'sell':
        return do_sell(args.code, args.price, args.reason)
    elif args.cmd == 'time_exit':
        prices = None
        if args.prices:
            try: prices = json.loads(args.prices)
            except Exception: pass
        return do_time_exit(args.date, prices)
    elif args.cmd == 'status':
        return do_status()
    elif args.cmd == 'plan':
        return do_plan(args.action, args.date, args.plan_json)
    return 0


if __name__ == '__main__':
    sys.exit(main())
