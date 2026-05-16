# === 飞书股票机器人 - 消息解析 + 回复格式化 ===
import re
from datetime import datetime
from data_fetcher import (
    tencent_quote,
    get_kline,
    full_valuation,
    baidu_concept_blocks,
    baidu_fund_flow_history,
    get_northbound_summary,
    ths_hot_reason,
    dragon_tiger_board,
    industry_comparison,
    eastmoney_reports,
    stock_news,
    normalize_code,
)

# ===== 指令解析 =====
def parse_command(text: str) -> dict:
    """
    解析飞书消息文本，返回 {cmd, args}。
    支持格式:
      688017         → cmd=quote_valuation（行情+估值摘要）
      行情 688017    → cmd=quote
      估值 688017    → cmd=valuation
      K线 688017     → cmd=kline
      资金 688017    → cmd=fund_flow
      概念 688017    → cmd=concept
      北向           → cmd=northbound
      热点           → cmd=hot
      龙虎 688017    → cmd=dragon_tiger
      行业           → cmd=industry
      研报 688017    → cmd=reports
      新闻 688017    → cmd=news
      帮助           → cmd=help
    """
    text = text.strip()
    # 纯数字 → 行情+估值
    if re.fullmatch(r"\d{6}", text):
        return {"cmd": "quote_valuation", "args": {"code": text}}
    # 6位数字带sh/sz/bj前缀
    m = re.fullmatch(r"(sh|sz|bj)?(\d{6})", text.strip(), re.I)
    if m:
        return {"cmd": "quote_valuation", "args": {"code": m.group(2)}}
    parts = text.split(maxsplit=1)
    cmd = parts[0].lower()
    arg = parts[1].strip() if len(parts) > 1 else ""
    mapping = {
        "行情": "quote",
        "估值": "valuation",
        "k线": "kline", "k": "kline",
        "资金": "fund_flow",
        "概念": "concept",
        "北向": "northbound",
        "热点": "hot", "热门": "hot",
        "龙虎": "dragon_tiger", "龙虎榜": "dragon_tiger",
        "行业": "industry",
        "研报": "reports",
        "新闻": "news", "消息": "news",
        "帮助": "help", "help": "help", "h": "help",
    }
    # 模糊匹配：如果cmd是某命令的前缀
    matched_cmd = None
    for key, val in mapping.items():
        if cmd.startswith(key):
            matched_cmd = val
            break
    if matched_cmd:
        args = {"code": normalize_code(arg)} if arg and re.search(r"\d", arg) else {}
        if arg and not args.get("code"):
            args["arg"] = arg
        return {"cmd": matched_cmd, "args": args}
    # 默认：当行情+估值处理
    code = normalize_code(text)
    if re.fullmatch(r"\d{6}", code):
        return {"cmd": "quote_valuation", "args": {"code": code}}
    return {"cmd": "unknown", "args": {"raw": text}}


# ===== 回复格式化 =====
SEP = "━━━━━━━━━━━━━━━━━━"

def fmt_quote_valuation(code: str) -> str:
    """行情 + 估值 合并摘要"""
    tq = tencent_quote([code]).get(code, {})
    if not tq or not tq.get("price"):
        return f"❌ 无法获取 {code} 的行情数据，请检查代码是否正确。"
    v = full_valuation(code)
    lines = [
        f"📊 {tq.get('name','')} ({code})",
        SEP,
        f"现价: {fmt_num(tq['price'],2)}  涨跌: {fmt_pct(tq.get('change_pct',0))}",
        f"成交额: {fmt_wan(tq.get('amount_wan',0))}  换手: {tq.get('turn_over_pct',0):.2f}%",
        SEP,
        f"PE(TTM): {fmt_val(tq.get('pe_ttm'))}  PB: {fmt_val(tq.get('pb'))}",
        f"市值: {fmt_yi(tq.get('mcap_yi',0))}亿  流通: {fmt_yi(tq.get('float_mcap_yi',0))}亿",
    ]
    if v.get("pe_fwd"):
        lines.append(SEP)
        lines.append(f"PE(前向): {v['pe_fwd']}  PEG: {fmt_val(v.get('peg'))}  CAGR: {v.get('cagr','-')}%")
        eps_line = "  一致预期EPS:"
        if v.get("eps_2025"): eps_line += f" 25E={v['eps_2025']}"
        if v.get("eps_2026"): eps_line += f" 26E={v['eps_2026']}"
        if v.get("eps_2027"): eps_line += f" 27E={v['eps_2027']}"
        lines.append(eps_line)
        if v.get("institutions"):
            lines.append(f"  机构覆盖: {v['institutions']}家")
        if v.get("pe_digest_years"):
            lines.append(f"  PE消化至30倍约需: {v['pe_digest_years']}年")
    return "\n".join(lines)


def fmt_quote(code: str) -> str:
    tq = tencent_quote([code]).get(code, {})
    if not tq or not tq.get("price"):
        return f"❌ 无法获取 {code} 的行情数据。"
    return "\n".join([
        f"📊 {tq.get('name','')}({code})",
        SEP,
        f"现价: {fmt_num(tq['price'],2)}  涨跌: {fmt_pct(tq.get('change_pct',0))}  ↑" if tq.get('change_pct',0)>=0 else f"现价: {fmt_num(tq['price'],2)}  涨跌: {fmt_pct(tq.get('change_pct',0))}  ↓",
        f"今开: {fmt_num(tq.get('open',0),2)}  昨收: {fmt_num(tq.get('last_close',0),2)}",
        f"最高: {fmt_num(tq.get('high',0),2)}  最低: {fmt_num(tq.get('low',0),2)}",
        f"成交额: {fmt_wan(tq.get('amount_wan',0))}  换手: {tq.get('turn_over_pct',0):.2f}%",
        SEP,
        f"PE(TTM): {fmt_val(tq.get('pe_ttm'))}  PB: {fmt_val(tq.get('pb'))}  PE(静): {fmt_val(tq.get('pe_static'))}",
        f"市值: {fmt_yi(tq.get('mcap_yi',0))}亿  流通: {fmt_yi(tq.get('float_mcap_yi',0))}亿",
        SEP,
        f"涨停: {fmt_num(tq.get('limit_up',0),2)}  跌停: {fmt_num(tq.get('limit_down',0),2)}",
    ])


def fmt_valuation(code: str) -> str:
    v = full_valuation(code)
    if not v.get("price"):
        return f"❌ 无法获取 {code} 的估值数据。"
    lines = [
        f"📈 {v.get('name','')}({code}) 估值分析",
        SEP,
        f"现价: {fmt_num(v['price'],2)}  PE(TTM): {fmt_val(v.get('pe_ttm'))}  PB: {fmt_val(v.get('pb'))}",
    ]
    if v.get("pe_fwd"):
        lines += [
            SEP,
            f"PE(前向): {v['pe_fwd']}  (基于2026E EPS {v.get('eps_fwd','-')})",
            f"PEG: {fmt_val(v.get('peg'))}  (CAGR {v.get('cagr','-')}%)",
        ]
        if v.get("pe_digest_years"):
            lines.append(f"PE消化至30倍约需: {v['pe_digest_years']}年")
        lines.append(SEP)
        eps_parts = ["一致预期EPS:"]
        if v.get("eps_2025"): eps_parts.append(f"25E={v['eps_2025']}")
        if v.get("eps_2026"): eps_parts.append(f"26E={v['eps_2026']}")
        if v.get("eps_2027"): eps_parts.append(f"27E={v['eps_2027']}")
        lines.append("  ".join(eps_parts))
        lines.append(f"  机构覆盖: {v.get('institutions',0)}家")
    else:
        lines.append("  (无一致预期数据，机构覆盖不足)")
    return "\n".join(lines)


def fmt_kline(code: str, count: int = 20) -> str:
    result = get_kline(code, count)
    if result.get("error"):
        return f"❌ K线获取失败: {result['error']}"
    data = result["data"]
    if not data:
        return f"❌ {code} 无K线数据。"
    last = data[-1]
    lines = [
        f"📉 {code} 近{min(count, len(data))}日K线摘要",
        SEP,
        f"最新: O={fmt_num(data[-1]['open'],2)} H={fmt_num(data[-1]['high'],2)} L={fmt_num(data[-1]['low'],2)} C={fmt_num(data[-1]['close'],2)}",
    ]
    if len(data) >= 5:
        lines.append(f"MA5={fmt_num(last.get('ma5',0),2)}  MA10={fmt_num(last.get('ma10',0),2)}  MA20={fmt_num(last.get('ma20',0),2)}")
    if last.get("macd_bar") is not None:
        macd_sign = "↑" if last["macd_bar"] >= 0 else "↓"
        lines.append(f"MACD: DIF={fmt_num(last.get('macd_dif',0),3)}  DEA={fmt_num(last.get('macd_dea',0),3)} 柱={fmt_num(last.get('macd_bar',0),3)}  {macd_sign}")
    # 最近5日
    lines.append(SEP)
    lines.append("最近交易日:")
    for d in data[-5:]:
        chg = "↑" if d["close"] >= d["open"] else "↓"
        lines.append(f"  {d['date']}: {fmt_num(d['close'],2)} {chg} 量{format_vol(d['volume'])}")
    return "\n".join(lines)


def fmt_fund_flow(code: str) -> str:
    rows = baidu_fund_flow_history(code, 20)
    if not rows:
        return f"❌ {code} 无资金流向数据。"
    today = rows[0]
    lines = [
        f"💰 {code} 资金流向(近20日)",
        SEP,
        f"最新: {today.get('date','')}  收盘={fmt_num(today.get('close',0),2)}  涨跌={fmt_pct(today.get('change_pct',0))}",
        SEP,
    ]
    # 最近5日
    lines.append("最近5日资金:")
    for r in rows[:5]:
        main = r.get("mainIn", 0)
        sign = "+" if main >= 0 else ""
        lines.append(f"  {r.get('date','')}: 主力={sign}{fmt_num(main,0)}万 超大单={fmt_num(r.get('superNetIn',0),0)}万")
    # 累计
    total_main = sum(r.get("mainIn", 0) for r in rows)
    total_super = sum(r.get("superNetIn", 0) for r in rows)
    lines.append(SEP)
    lines.append(f"20日累计: 主力={fmt_num(total_main,0)}万  超大单={fmt_num(total_super,0)}万")
    return "\n".join(lines)


def fmt_concept(code: str) -> str:
    data = baidu_concept_blocks(code)
    lines = [f"🏷 {data.get('name',code)} ({code}) 板块归属", SEP]
    if data.get("industry"):
        lines.append("行业: " + " | ".join([f"{b['name']}({b.get('change_pct','')})" for b in data["industry"][:3]]))
    if data.get("concept"):
        tags = [b["name"] for b in data["concept"][:8]]
        lines.append(f"概念: {' | '.join(tags)}")
    if data.get("region"):
        lines.append("地域: " + " | ".join([b["name"] for b in data["region"][:3]]))
    if not any([data.get("industry"), data.get("concept"), data.get("region")]):
        return f"❌ {code} 无概念板块数据。"
    return "\n".join(lines)


def fmt_northbound() -> str:
    data = get_northbound_summary()
    if data.get("error"):
        return f"❌ 北向资金数据获取失败: {data['error']}"
    hgt = data.get("hgt_yi", 0)
    sgt = data.get("sgt_yi", 0)
    total = data.get("total_yi", 0)
    hgt_sign = "+" if hgt >= 0 else ""
    sgt_sign = "+" if sgt >= 0 else ""
    total_sign = "+" if total >= 0 else ""
    lines = [
        "🌐 北向资金(沪深股通)实时",
        SEP,
        f"沪股通: {hgt_sign}{fmt_num(hgt,2)}亿",
        f"深股通: {sgt_sign}{fmt_num(sgt,2)}亿",
        SEP,
        f"合计: {total_sign}{fmt_num(total,2)}亿",
        f"更新时间: {data.get('time','')}",
    ]
    # 历史
    hist = _load_northbound_history(5)
    if hist and len(hist) > 1:
        lines.append(SEP)
        lines.append("近期历史(本地缓存):")
        for h in hist[-5:]:
            t = h.get("hgt_yi", 0) + h.get("sgt_yi", 0)
            sign = "+" if t >= 0 else ""
            lines.append(f"  {h.get('date','')}: {sign}{fmt_num(t,2)}亿")
    return "\n".join(lines)


def fmt_hot(date: str = None) -> str:
    rows = ths_hot_reason(date)
    if not rows:
        return "❌ 暂无热点数据（非交易日或数据未更新）。"
    lines = [f"🔥 {rows[0].get('date','')} 强势股+题材归因(TOP15)", SEP]
    for i, r in enumerate(rows[:15]):
        chg = r.get("change_pct", "")
        chg = chg if chg else "0"
        sign = "+" if not str(chg).startswith("-") else ""
        lines.append(f"{i+1}. {r.get('name','')}({r.get('code','')}) {sign}{chg}%")
        reason = r.get("reason", "")[:40]
        if reason:
            lines.append(f"   题材: {reason}")
    return "\n".join(lines)


def fmt_dragon_tiger(code: str) -> str:
    data = dragon_tiger_board(code)
    records = data.get("records", [])
    if not records:
        return f"❌ {code} 近30日无龙虎榜记录。"
    lines = [f"🐯 {code} 龙虎榜记录(近30日 {len(records)}次)", SEP]
    for r in records[:5]:
        lines.append(f"{r['date']}: {r['reason']}")
        lines.append(f"  净买={fmt_num(r.get('net_buy',0),0)}万  换手={r.get('turn_over',0):.2f}%")
    seats = data.get("seats", {})
    if seats.get("buy"):
        lines.append(SEP)
        lines.append("最近上榜买入席位TOP5:")
        for s in seats["buy"][:5]:
            lines.append(f"  {s['name']}: 净={fmt_num(s.get('net_wan',0),0)}万")
    inst = data.get("institution", {})
    if inst.get("buy_count") or inst.get("sell_count"):
        lines.append(SEP)
        lines.append(f"机构: 买{inst.get('buy_count',0)}家 卖{inst.get('sell_count',0)}家  净={fmt_num(inst.get('net_wan',0),0)}万")
    return "\n".join(lines)


def fmt_industry(top_n: int = 10) -> str:
    data = industry_comparison(top_n)
    if data.get("error"):
        return f"❌ 行业数据获取失败: {data['error']}"
    lines = [f"🏭 行业涨跌排名(TOP{top_n})", SEP]
    for r in data.get("top", []):
        sign = "+" if r.get("change_pct", 0) >= 0 else ""
        lines.append(f"{r['rank']}. {r['name']}  {sign}{r.get('change_pct',0):.2f}%  领涨:{r.get('leader','-')}")
    lines.append(SEP)
    lines.append("跌幅TOP5:")
    for r in data.get("bottom", [])[-5:]:
        lines.append(f"  {r['rank']}. {r['name']}  {r.get('change_pct',0):.2f}%")
    return "\n".join(lines)


def fmt_reports(code: str) -> str:
    rows = eastmoney_reports(code)
    if not rows:
        return f"❌ {code} 无研报数据。"
    # 从 data_fetcher 获取名称
    tq = tencent_quote([code]).get(code, {})
    name = tq.get("name", code)
    lines = [f"📄 {name}({code}) 研报(TOP{len(rows)})", SEP]
    for i, r in enumerate(rows):
        rating = r.get("rating", "")
        date = r.get("publish_date", "")
        org = r.get("org", "")
        title = r.get("title", "")[:40]
        lines.append(f"{i+1}. {date} | {org} | {title}")
        if rating:
            lines.append(f"   评级: {rating}  EPS预测: {r.get('eps_forecast','-')}")
    return "\n".join(lines)


def fmt_news(code: str) -> str:
    rows = stock_news(code)
    if not rows or rows[0].get("error"):
        return f"❌ {code} 无新闻数据。"
    tq = tencent_quote([code]).get(code, {})
    name = tq.get("name", code)
    lines = [f"📰 {name}({code}) 最新新闻", SEP]
    for i, r in enumerate(rows):
        t = r.get("time", "")
        src = r.get("source", "")
        title = r.get("title", "")[:50]
        lines.append(f"{i+1}. {t}  {src}")
        lines.append(f"   {title}")
    return "\n".join(lines)


def fmt_help() -> str:
    return "\n".join([
        "🤖 大A数据终端 - 指令帮助",
        SEP,
        "直接发6位代码 → 行情+估值摘要",
        "行情 代码     → 实时行情(PE/PB/涨跌停)",
        "估值 代码     → 完整估值(PE_fwd/PEG/消化时间)",
        "K线 代码     → K线+均线+MACD摘要",
        "资金 代码     → 20日主力资金流向",
        "概念 代码     → 概念板块归属",
        "北向         → 沪深股通资金流向",
        "热点         → 当日强势股+题材归因",
        "龙虎 代码     → 龙虎榜席位记录",
        "行业         → 行业涨跌排名",
        "研报 代码     → 最近研报列表",
        "新闻 代码     → 个股新闻",
        "帮助         → 显示本帮助",
        SEP,
        "示例: 688017 / 估值 688017 / 热点 / 北向",
    ])


# ===== 工具函数 =====
def fmt_num(v, decimals: int = 2) -> str:
    if v is None or v == "":
        return "-"
    try:
        return f"{float(v):.{decimals}f}"
    except Exception:
        return str(v)

def fmt_pct(v) -> str:
    if v is None or v == "":
        return "-"
    try:
        sign = "+" if float(v) >= 0 else ""
        return f"{sign}{float(v):.2f}%"
    except Exception:
        return str(v)

def fmt_val(v) -> str:
    if not v:
        return "-"
    try:
        return f"{float(v):.2f}"
    except Exception:
        return str(v)

def fmt_yi(v) -> str:
    if not v:
        return "0"
    try:
        return f"{float(v):.1f}"
    except Exception:
        return str(v)

def fmt_wan(v) -> str:
    if not v:
        return "0万"
    try:
        val = float(v)
        if val >= 10000:
            return f"{val/10000:.2f}亿"
        return f"{val:.0f}万"
    except Exception:
        return str(v)

def format_vol(v) -> str:
    if not v:
        return "0"
    try:
        val = int(v)
        if val >= 10000000:
            return f"{val/10000000:.2f}千万"
        if val >= 10000:
            return f"{val/10000:.2f}万"
        return str(val)
    except Exception:
        return str(v)


# ===== 主入口 =====
def handle_command(text: str) -> str:
    """解析指令并返回格式化文本回复"""
    parsed = parse_command(text)
    cmd = parsed["cmd"]
    args = parsed["args"]
    if cmd == "help":
        return fmt_help()
    elif cmd == "quote_valuation":
        code = args.get("code", "")
        if not code:
            return "❓ 请发送6位股票代码，如：688017"
        return fmt_quote_valuation(code)
    elif cmd == "quote":
        code = args.get("code", "")
        if not code:
            return "❓ 格式：行情 688017"
        return fmt_quote(code)
    elif cmd == "valuation":
        code = args.get("code", "")
        if not code:
            return "❓ 格式：估值 688017"
        return fmt_valuation(code)
    elif cmd == "kline":
        code = args.get("code", "")
        if not code:
            return "❓ 格式：K线 688017"
        return fmt_kline(code)
    elif cmd == "fund_flow":
        code = args.get("code", "")
        if not code:
            return "❓ 格式：资金 688017"
        return fmt_fund_flow(code)
    elif cmd == "concept":
        code = args.get("code", "")
        if not code:
            return "❓ 格式：概念 688017"
        return fmt_concept(code)
    elif cmd == "northbound":
        return fmt_northbound()
    elif cmd == "hot":
        return fmt_hot()
    elif cmd == "dragon_tiger":
        code = args.get("code", "")
        if not code:
            return "❓ 格式：龙虎 688017"
        return fmt_dragon_tiger(code)
    elif cmd == "industry":
        return fmt_industry(10)
    elif cmd == "reports":
        code = args.get("code", "")
        if not code:
            return "❓ 格式：研报 688017"
        return fmt_reports(code)
    elif cmd == "news":
        code = args.get("code", "")
        if not code:
            return "❓ 格式：新闻 688017"
        return fmt_news(code)
    else:
        return "\n".join([
            f"❓ 无法识别指令：{text}",
            "发送「帮助」查看可用指令。",
            "直接发送6位代码（如 688017）可查看行情+估值摘要。",
        ])
