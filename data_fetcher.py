# === 飞书股票机器人 - 数据获取层 ===
# 从 a-stock-data SKILL.md 移植的所有数据函数
# 依赖: mootdx, akshare, requests, pandas, stockstats

import os
import re
import time
import json
import secrets
import urllib.request
import requests
import pandas as pd
import akshare as ak
from pathlib import Path
from datetime import datetime, timedelta

# ===== 环境变量 =====
IWENCAI_BASE = os.environ.get("IWENCAI_BASE_URL", "https://openapi.iwencai.com")
IWENCAI_KEY = os.environ.get("IWENCAI_API_KEY", "")

# ===== 工具函数 =====
def get_prefix(code: str) -> str:
    c = code.strip()
    if c.startswith(("6", "9")):
        return "sh"
    elif c.startswith("8"):
        return "bj"
    else:
        return "sz"

def normalize_code(code: str) -> str:
    c = code.strip().upper()
    for p in ["SH", "SZ", "BJ", "sh", "sz", "bj"]:
        c = c.replace(p, "")
    c = c.replace(".SH", "").replace(".SZ", "").replace(".BJ", "")
    c = c.replace(".sh", "").replace(".sz", "").replace(".bj", "")
    return c.zfill(6)

# ===== 1. 腾讯财经 - 实时行情 =====
def tencent_quote(codes: list) -> dict:
    norm = [normalize_code(c) for c in codes]
    prefixed = []
    for c in norm:
        if c.startswith(("6", "9")):
            prefixed.append(f"sh{c}")
        elif c.startswith("8"):
            prefixed.append(f"bj{c}")
        else:
            prefixed.append(f"sz{c}")
    url = "https://qt.gtimg.cn/q=" + ",".join(prefixed)
    req = urllib.request.Request(url)
    req.add_header("User-Agent", "Mozilla/5.0")
    resp = urllib.request.urlopen(req, timeout=10)
    data = resp.read().decode("gbk")
    result = {}
    for line in data.strip().split(";"):
        if not line.strip() or "=" not in line or '"' not in line:
            continue
        key = line.split("=")[0].split("_")[-1]
        vals = line.split('"')[1].split("~")
        if len(vals) < 53:
            continue
        code = key[2:] if key.startswith(("sh", "sz", "bj")) else key
        result[code] = {
            "name": vals[1],
            "price": float(vals[3]) if vals[3] else 0,
            "last_close": float(vals[4]) if vals[4] else 0,
            "open": float(vals[5]) if vals[5] else 0,
            "change_amt": float(vals[31]) if vals[31] else 0,
            "change_pct": float(vals[32]) if vals[32] else 0,
            "high": float(vals[33]) if vals[33] else 0,
            "low": float(vals[34]) if vals[34] else 0,
            "amount_wan": float(vals[37]) if vals[37] else 0,
            "turn_over_pct": float(vals[38]) if vals[38] else 0,
            "pe_ttm": float(vals[39]) if vals[39] and vals[39] != "N/A" else 0,
            "amplitude_pct": float(vals[43]) if vals[43] else 0,
            "mcap_yi": float(vals[44]) if vals[44] else 0,
            "float_mcap_yi": float(vals[45]) if vals[45] else 0,
            "pb": float(vals[46]) if vals[46] and vals[46] != "N/A" else 0,
            "limit_up": float(vals[47]) if vals[47] else 0,
            "limit_down": float(vals[48]) if vals[48] else 0,
            "vol_ratio": float(vals[49]) if vals[49] else 0,
            "pe_static": float(vals[52]) if vals[52] and vals[52] != "N/A" else 0,
        }
    return result

# ===== 2. mootdx - K线 + 技术指标 =====
def get_kline(code: str, count: int = 60) -> dict:
    from mootdx.quotes import Quotes
    from stockstats import StockDataFrame
    norm = normalize_code(code)
    prefix = get_prefix(norm)
    market = 1 if prefix == "sh" else 0
    try:
        client = Quotes.factory(market='std')
        bars = client.bars(symbol=norm, category=4, offset=count)
        if bars is None or len(bars) == 0:
            return {"error": "无K线数据"}
        df = pd.DataFrame(bars)
        df.columns = ["date", "open", "close", "high", "low", "volume", "amount"]
        df["date"] = pd.to_datetime(df["date"])
        sdf = StockDataFrame.retype(df.copy())
        result = []
        for i, row in df.iterrows():
            result.append({
                "date": str(row["date"])[:10],
                "open": float(row["open"]),
                "close": float(row["close"]),
                "high": float(row["high"]),
                "low": float(row["low"]),
                "volume": int(row["volume"]),
                "amount": float(row["amount"]) if "amount" in row else 0,
                "ma5": round(float(sdf["close_5_sma"].iloc[i]), 2) if i < len(sdf) else 0,
                "ma10": round(float(sdf["close_10_sma"].iloc[i]), 2) if i < len(sdf) else 0,
                "ma20": round(float(sdf["close_20_sma"].iloc[i]), 2) if i < len(sdf) else 0,
                "macd_dif": round(float(sdf["macd"].iloc[i]), 3) if i < len(sdf) else 0,
                "macd_dea": round(float(sdf["macdsignal"].iloc[i]), 3) if i < len(sdf) else 0,
                "macd_bar": round(float(sdf["macdhist"].iloc[i]), 3) if i < len(sdf) else 0,
            })
        return {"data": result, "count": len(result)}
    except Exception as e:
        return {"error": str(e)}

# ===== 3. 完整估值 =====
def full_valuation(code: str) -> dict:
    norm = normalize_code(code)
    # 腾讯行情
    tq = tencent_quote([norm]).get(norm, {})
    # 一致预期EPS
    eps_data = {"eps_2025": None, "eps_2026": None, "eps_2027": None, "cagr": 0, "institutions": 0}
    try:
        df_eps = ak.stock_profit_forecast_ths(symbol=norm, indicator="预测年报每股收益")
        if not df_eps.empty:
            eps_data["institutions"] = int(df_eps.get("预测机构数", [0]*len(df_eps)).iloc[0]) if "预测机构数" in df_eps.columns else 0
            for i, row in df_eps.iterrows():
                yr = str(row.get("年度", ""))
                val = float(row.get("均值", 0))
                if "2025" in yr: eps_data["eps_2025"] = val
                if "2026" in yr: eps_data["eps_2026"] = val
                if "2027" in yr: eps_data["eps_2027"] = val
            # 计算CAGR
            if eps_data["eps_2025"] and eps_data["eps_2027"]:
                eps_data["cagr"] = round((eps_data["eps_2027"] / eps_data["eps_2025"]) ** (1/2) - 1, 4)
    except Exception:
        pass
    price = tq.get("price", 0)
    eps_fwd = eps_data["eps_2026"] or eps_data["eps_2025"]
    pe_fwd = round(price / eps_fwd, 1) if eps_fwd and price else 0
    peg = round(pe_fwd / (eps_data["cagr"] * 100), 2) if eps_data["cagr"] > 0 and pe_fwd else 0
    pe_digest_years = 0
    if pe_fwd and pe_fwd > 30 and eps_data["cagr"] > 0:
        import math
        pe_digest_years = round(math.log(pe_fwd / 30) / math.log(1 + eps_data["cagr"]), 1)
    return {
        "code": norm,
        "name": tq.get("name", norm),
        "price": price,
        "pe_ttm": tq.get("pe_ttm", 0),
        "pb": tq.get("pb", 0),
        "pe_fwd": pe_fwd,
        "eps_fwd": eps_fwd,
        "eps_2025": eps_data["eps_2025"],
        "eps_2026": eps_data["eps_2026"],
        "eps_2027": eps_data["eps_2027"],
        "cagr": round(eps_data["cagr"] * 100, 1),
        "peg": peg,
        "pe_digest_years": pe_digest_years,
        "institutions": eps_data["institutions"],
        "mcap_yi": tq.get("mcap_yi", 0),
        "float_mcap_yi": tq.get("float_mcap_yi", 0),
        "limit_up": tq.get("limit_up", 0),
        "limit_down": tq.get("limit_down", 0),
    }

# ===== 4. 百度股市通 - 概念板块 =====
def baidu_concept_blocks(code: str) -> dict:
    norm = normalize_code(code)
    url = f"https://finance.pae.baidu.com/api/getrelatedblock?code={norm}&market=ab&typeCode=all&finClientType=pc"
    headers = {
        "Host": "finance.pae.baidu.com",
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/117.0.0.0",
        "Accept": "application/vnd.finance-web.v1+json",
        "Origin": "https://gushitong.baidu.com",
        "Referer": "https://gushitong.baidu.com/",
    }
    r = requests.get(url, headers=headers, timeout=10)
    d = r.json()
    if str(d.get("ResultCode", -1)) != "0":
        return {"industry": [], "concept": [], "region": [], "concept_tags": []}
    result = {"industry": [], "concept": [], "region": [], "concept_tags": []}
    for block in d.get("Result", []):
        block_type = block.get("type", "")
        for item in block.get("list", []):
            entry = {
                "name": item.get("name", ""),
                "change_pct": item.get("increase", ""),
                "desc": item.get("desc", ""),
            }
            if "行业" in block_type:
                result["industry"].append(entry)
            elif "概念" in block_type:
                result["concept"].append(entry)
                result["concept_tags"].append(entry["name"])
            elif "地域" in block_type:
                result["region"].append(entry)
    return result

# ===== 5. 百度股市通 - 资金流向(历史) =====
def baidu_fund_flow_history(code: str, days: int = 20) -> list:
    norm = normalize_code(code)
    url = f"https://finance.pae.baidu.com/vapi/v1/fundsortlist?code={norm}&market=ab&pn=0&rn={days}&finClientType=pc"
    headers = {
        "Host": "finance.pae.baidu.com",
        "User-Agent": "Mozilla/5.0",
        "Accept": "application/vnd.finance-web.v1+json",
        "Referer": "https://gushitong.baidu.com/",
    }
    r = requests.get(url, headers=headers, timeout=10)
    d = r.json()
    if str(d.get("ResultCode", -1)) != "0":
        return []
    rows = []
    for item in d.get("Result", {}).get("list", []):
        rows.append({
            "date": item.get("showtime", ""),
            "close": item.get("closepx", ""),
            "change_pct": item.get("ratio", ""),
            "superNetIn": item.get("superNetIn", ""),
            "largeNetIn": item.get("largeNetIn", ""),
            "mediumNetIn": item.get("mediumNetIn", ""),
            "littleNetIn": item.get("littleNetIn", ""),
            "mainIn": item.get("extMainIn", ""),
        })
    return rows

# ===== 6. 同花顺 - 北向资金 =====
def hsgt_realtime() -> list:
    url = "https://data.hexun.com/market/hsgtApi/method/dayChart/"
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/117.0.0.0",
        "Host": "data.hexun.com",
        "Referer": "https://data.hexun.com/",
    }
    r = requests.get(url, headers=headers, timeout=10)
    d = r.json()
    times = d.get("time", [])
    hgt = d.get("hgt", [])
    sgt = d.get("sgt", [])
    n = len(times)
    result = []
    for i in range(n):
        result.append({
            "time": times[i],
            "hgt_yi": hgt[i] if i < len(hgt) else None,
            "sgt_yi": sgt[i] if i < len(sgt) else None,
        })
    return result

def _northbound_cache_path() -> Path:
    p = Path.home() / ".tradingagents" / "cache" / "northbound_daily.csv"
    p.parent.mkdir(parents=True, exist_ok=True)
    return p

def _load_northbound_history(n: int = 20) -> list:
    path = _northbound_cache_path()
    if not path.exists():
        return []
    rows = []
    for line in path.read_text().strip().split("\n")[1:]:
        parts = line.split(",")
        if len(parts) == 3:
            rows.append({"date": parts[0], "hgt_yi": float(parts[1]) if parts[1] else 0, "sgt_yi": float(parts[2]) if parts[2] else 0})
    return rows[-n:]

def get_northbound_summary() -> dict:
    """获取北向资金当日汇总"""
    rt = hsgt_realtime()
    if not rt:
        return {"error": "无北向资金数据"}
    last = [r for r in rt if r["hgt_yi"] is not None or r["sgt_yi"] is not None]
    if not last:
        return {"error": "暂无数据"}
    l = last[-1]
    hgt = l["hgt_yi"] or 0
    sgt = l["sgt_yi"] or 0
    return {
        "hgt_yi": round(hgt, 2),
        "sgt_yi": round(sgt, 2),
        "total_yi": round(hgt + sgt, 2),
        "time": l["time"],
    }

# ===== 7. 同花顺热点 - 题材归因 =====
def ths_hot_reason(date: str = None) -> list:
    if date is None:
        date = datetime.now().strftime("%Y-%m-%d")
    url = f"http://t.10jqka.com.cn/event/api/getharden/date/{date}/orderby/date/orderway/desc/charset/GBK/"
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/117.0.0.0"}
    r = requests.get(url, headers=headers, timeout=10)
    d = r.json()
    if d.get("errorcode", 0) != 0:
        return []
    rows = d.get("data") or []
    result = []
    for row in rows[:30]:
        result.append({
            "code": row.get("code", ""),
            "name": row.get("name", ""),
            "reason": row.get("reason", ""),
            "change_pct": row.get("zhangfu", ""),
            "turn_over_pct": row.get("huanshou", ""),
            "amount": row.get("chengjiaoe", ""),
        })
    return result

# ===== 8. 龙虎榜(个股) =====
def dragon_tiger_board(code: str, trade_date: str = None, look_back: int = 30) -> dict:
    norm = normalize_code(code)
    if trade_date is None:
        trade_date = datetime.now().strftime("%Y-%m-%d")
    start = datetime.strptime(trade_date, "%Y-%m-%d") - timedelta(days=look_back)
    start_str = start.strftime("%Y%m%d")
    end_str = trade_date.replace("-", "")
    records = []
    try:
        df = ak.stock_lhb_detail_em(start_date=start_str, end_date=end_str)
        if not df.empty:
            df_stock = df[df["代码"] == norm]
            for _, row in df_stock.iterrows():
                records.append({
                    "date": str(row.get("日期", "")),
                    "reason": row.get("解读", ""),
                    "net_buy": row.get("龙虎榜净买额", 0),
                    "turn_over": row.get("换手率", 0),
                })
    except Exception:
        pass
    seats = {"buy": [], "sell": []}
    if records:
        latest_date = records[0]["date"].replace("-", "")[:8]
        try:
            df_buy = ak.stock_lhb_stock_detail_em(symbol=norm, date=latest_date, flag="买入")
            if not df_buy.empty:
                for _, row in df_buy.head(5).iterrows():
                    seats["buy"].append({
                        "name": row.get("营业部名称", ""),
                        "buy_wan": row.get("买入额", 0),
                        "sell_wan": row.get("卖出额", 0),
                        "net_wan": row.get("净额", 0),
                    })
        except Exception:
            pass
        try:
            df_sell = ak.stock_lhb_stock_detail_em(symbol=norm, date=latest_date, flag="卖出")
            if not df_sell.empty:
                for _, row in df_sell.head(5).iterrows():
                    seats["sell"].append({
                        "name": row.get("营业部名称", ""),
                        "buy_wan": row.get("买入额", 0),
                        "sell_wan": row.get("卖出额", 0),
                        "net_wan": row.get("净额", 0),
                    })
        except Exception:
            pass
    institution = {}
    try:
        df_inst = ak.stock_lhb_jgmmtj_em(symbol=norm)
        if not df_inst.empty:
            row = df_inst.iloc[0]
            institution = {
                "buy_count": row.get("买入机构数", 0),
                "sell_count": row.get("卖出机构数", 0),
                "net_wan": row.get("机构净买入额", 0),
            }
    except Exception:
        pass
    return {"records": records, "seats": seats, "institution": institution}

# ===== 9. 行业横向对比 =====
def industry_comparison(top_n: int = 10) -> dict:
    try:
        df = ak.stock_board_industry_summary_ths()
        if df.empty:
            return {"top": [], "bottom": [], "total": 0}
        rows = []
        for i, row in df.iterrows():
            rows.append({
                "rank": i + 1,
                "name": row.get("板块", ""),
                "change_pct": row.get("涨跌幅", 0),
                "turn_over_yi": row.get("总成交额", 0),
                "up_count": row.get("上涨家数", 0),
                "down_count": row.get("下跌家数", 0),
                "leader": row.get("领涨股", ""),
            })
        return {"top": rows[:top_n], "bottom": rows[-top_n:], "total": len(rows)}
    except Exception as e:
        return {"error": str(e)}

# ===== 10. 东财研报 =====
def eastmoney_reports(code: str, max_pages: int = 2) -> list:
    norm = normalize_code(code)
    session = requests.Session()
    session.headers.update({"User-Agent": "Mozilla/5.0", "Referer": "https://data.eastmoney.com/"})
    all_records = []
    for page in range(1, max_pages + 1):
        params = {
            "industryCode": "*", "pageSize": "20",
            "beginTime": "2000-01-01", "endTime": "2030-01-01",
            "pageNo": str(page), "fields": "", "qType": "0",
            "orgCode": "", "code": norm, "rcode": "",
            "p": str(page), "pageNum": str(page), "pageNumber": str(page),
        }
        r = session.get("https://reportapi.eastmoney.com/report/list", params=params, timeout=15)
        d = r.json()
        rows = d.get("data") or []
        if not rows:
            break
        for row in rows:
            all_records.append({
                "title": row.get("title", ""),
                "publish_date": (row.get("publishDate") or "")[:10],
                "org": row.get("orgSName", ""),
                "rating": row.get("emRatingName", ""),
                "eps_forecast": row.get("predictThisYearEps", ""),
                "info_code": row.get("infoCode", ""),
            })
        if page >= (d.get("TotalPage", 1) or 1):
            break
        time.sleep(0.3)
    return all_records[:10]

# ===== 11. 个股新闻 =====
def stock_news(code: str, max_rows: int = 10) -> list:
    norm = normalize_code(code)
    try:
        df = ak.stock_news_em(symbol=norm)
        if df.empty:
            return []
        result = []
        for i, row in df.head(max_rows).iterrows():
            result.append({
                "title": row.get("新闻标题", ""),
                "time": str(row.get("发布时间", ""))[:16],
                "source": row.get("文章来源", ""),
            })
        return result
    except Exception as e:
        return [{"error": str(e)}]

# ===== 导出列表 =====
__all__ = [
    "tencent_quote", "get_kline", "full_valuation",
    "baidu_concept_blocks", "baidu_fund_flow_history",
    "get_northbound_summary", "ths_hot_reason",
    "dragon_tiger_board", "industry_comparison",
    "eastmoney_reports", "stock_news",
]
