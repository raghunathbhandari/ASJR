"""Ticker enrichment worker. One JSON result per stdout line; no trading."""
import argparse
import concurrent.futures
import datetime as dt
import json
import math
import os
import sys
import threading
from pathlib import Path

UTC = dt.timezone.utc
OUTPUT_LOCK = threading.Lock()

def emit(value):
    with OUTPUT_LOCK:
        print(json.dumps(value, ensure_ascii=True, allow_nan=False), flush=True)

def event(symbol, message):
    emit({'Event': message, 'Symbol': symbol})

def utcnow():
    return dt.datetime.now(UTC)

def iso(value):
    return value.isoformat()

def parse_date(value):
    try:
        if isinstance(value, (int, float)):
            return dt.datetime.fromtimestamp(value, UTC)
        x = dt.datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return x.replace(tzinfo=UTC) if x.tzinfo is None else x.astimezone(UTC)
    except (ValueError, TypeError, OverflowError, OSError):
        return None

def number(value):
    try:
        v = float(value)
        return v if math.isfinite(v) else None
    except (ValueError, TypeError, OverflowError):
        return None

def fresh(value, minutes, now):
    stamp = parse_date(value)
    return stamp is not None and dt.timedelta(0) <= now-stamp < dt.timedelta(minutes=minutes)

def sentiment(articles, cfg, now, max_age):
    scores, headlines, seen = [], [], set()
    for a in (articles or [])[:10]:
        c = a.get("content") or a
        title = c.get("title") or ""
        summary = c.get("summary") or ""
        stamp = parse_date(c.get("pubDate") or c.get("displayTime") or a.get("providerPublishTime"))
        if not title or stamp is None or not dt.timedelta(0) <= now-stamp <= dt.timedelta(hours=max_age):
            continue
        url = (c.get("clickThroughUrl") or {}).get("url") or (c.get("canonicalUrl") or {}).get("url") or a.get("link") or ""
        key = (" ".join(title.casefold().split()))
        if key in seen:
            continue
        seen.add(key)
        text = (title + " " + summary).lower()
        # Preserve the user's exact substring matching and overlapping keyword weights.
        score = sum(weight for group in ("positive", "negative", "neutral_boost")
                    for word, weight in cfg[group].items() if word in text)
        scores.append(score)
        provider = (c.get("provider") or {}).get("displayName") or a.get("publisher") or "Yahoo Finance"
        headlines.append({"Title": title, "Url": url, "Published": iso(stamp),
                          "Source": provider, "Sentiment": round(score, 3)})
    if not scores:
        return {"Sentiment": None, "Label": None, "NewsAt": None, "Headlines": []}
    avg = sum(scores)/len(scores)
    label = "+" if avg > cfg["thresholds"]["positive"] else "-" if avg < cfg["thresholds"]["negative"] else "N"
    return {"Sentiment": round(avg, 3), "Label": label,
            "NewsAt": max(h["Published"] for h in headlines), "Headlines": headlines}

def earnings(stock):
    result = {"EarningsAvg": None, "EarningsDate": None, "EpsActual": None,
              "EpsEstimate": None, "EpsSurprise": None, "EpsQuarter": None}
    errors = []
    try:
        cal = stock.calendar
        if isinstance(cal, dict):
            result["EarningsAvg"] = number(cal.get("Earnings Average"))
            dates = cal.get("Earnings Date") or []
            if not isinstance(dates, (list, tuple)):
                dates = [dates]
            parsed = sorted(x for x in (parse_date(d) for d in dates) if x is not None)
            future = [x for x in parsed if x.date() >= utcnow().date()]
            if future:
                result["EarningsDate"] = future[0].date().isoformat()
    except Exception as ex:
        errors.append("calendar: "+str(ex))
    try:
        history = stock.earnings_history
        if history is not None and not history.empty:
            for index, row in history.sort_index(ascending=False).iterrows():
                actual, estimate = number(row.get("epsActual")), number(row.get("epsEstimate"))
                if actual is None or estimate is None:
                    continue
                result["EpsActual"], result["EpsEstimate"] = actual, estimate
                stamp = parse_date(index)
                result["EpsQuarter"] = stamp.date().isoformat() if stamp else str(index)
                if estimate != 0:
                    result["EpsSurprise"] = (actual-estimate)/abs(estimate)*100
                break
    except Exception as ex:
        errors.append("earnings history: "+str(ex))
    return result, errors

def fundamentals(stock, cfg):
    result = {"RevenueGrowth": None, "RevenuePeriod": None, "RevenueSource": None,
              "Sector": None, "SectorETF": None, "NetIncome": None, "QuoteType": None,
              "QuarterlyRevenue": None, "QuarterlyRevenuePeriod": None, "FinancialCurrency": None}
    errors = []
    try:
        frame = stock.quarterly_income_stmt
        if frame is not None and not frame.empty:
            cols = sorted(((parse_date(col), col) for col in frame.columns if parse_date(col) is not None), reverse=True)
            for stamp, col in cols:
                if "Total Revenue" not in frame.index:
                    break
                latest = number(frame.loc["Total Revenue", col])
                if latest is None:
                    continue
                result["RevenuePeriod"] = stamp.date().isoformat()
                result["QuarterlyRevenue"] = latest
                result["QuarterlyRevenuePeriod"] = stamp.date().isoformat()
                if "Net Income" in frame.index:
                    result["NetIncome"] = number(frame.loc["Net Income", col])
                prior = [(d, c) for d,c in cols if 340 <= (stamp-d).days <= 390]
                if prior:
                    _, oldcol = min(prior, key=lambda x:abs((stamp-x[0]).days-365))
                    old = number(frame.loc["Total Revenue", oldcol])
                    if old is not None and old>0:
                        result["RevenueGrowth"] = (latest-old)/old*100
                        result["RevenueSource"] = "Yahoo Finance quarterly total revenue"
                break
    except Exception as ex:
        errors.append("quarterly income: "+str(ex))
    try:
        info = stock.info or {}
        result["QuoteType"] = info.get("quoteType")
        result["FinancialCurrency"] = info.get("financialCurrency")
        result["Sector"] = info.get("sector")
        result["SectorETF"] = cfg.get("sector_to_etf", {}).get(result["Sector"])
        if result["RevenueGrowth"] is None:
            growth = number(info.get("revenueGrowth"))
            if growth is not None:
                result["RevenueGrowth"] = growth*100
                result["RevenuePeriod"] = None
                result["RevenueSource"] = "Yahoo Finance revenueGrowth (provider-reported; quarter not verified)"
    except Exception as ex:
        errors.append("info: "+str(ex))
    return result, errors

def process(symbol, old, cfg, args, yf):
    now = utcnow()
    item = dict(old or {})
    item["Symbol"] = symbol
    errors = []
    stock = yf.Ticker(symbol)
    event(symbol, "start ticker enrichment")
    def begin(key, message):
        item[key] = "Fetching"
        event(symbol, message)
        emit(dict(item, Partial=True))
    def finish(key, state, message):
        item[key] = state
        item["Error"] = " | ".join(errors)[:500]
        event(symbol, f"{message} | {state}")
        emit(dict(item, Partial=True))
    if not fresh(item.get("NewsChecked"), args.news_minutes, now):
        begin("NewsStatus", "request news")
        try:
            articles = stock.get_news(count=10)
            item.update(sentiment(articles, cfg, now, args.news_age))
            item["NewsChecked"] = iso(now)
            finish("NewsStatus", "Ready" if item["Sentiment"] is not None else "Empty",
                   f"news complete: {len(item['Headlines'])} recent headlines; sentiment={item['Sentiment']}")
        except Exception as ex:
            errors.append("news: "+str(ex))
            finish("NewsStatus", "Failed", "news request failed")
    else:
        finish("NewsStatus", "Ready" if item.get("Sentiment") is not None else "Empty", "news cache hit")
    if not fresh(item.get("EarningsChecked"), args.earnings_minutes, now):
        begin("EarningsStatus", "request earnings calendar and history")
        result, err = earnings(stock)
        errors.extend(err)
        has_data = any(result[k] is not None for k in ("EarningsAvg", "EarningsDate", "EpsActual", "EpsEstimate", "EpsSurprise"))
        if not err or has_data:
            item.update(result)
            item["EarningsChecked"] = iso(now)
        finish("EarningsStatus", "Ready" if has_data else "Failed" if err else "Empty",
               f"earnings complete: next={result['EarningsDate']}; estimate={result['EarningsAvg']}")
    else:
        has_data = any(item.get(k) is not None for k in ("EarningsAvg", "EarningsDate", "EpsActual", "EpsEstimate", "EpsSurprise"))
        finish("EarningsStatus", "Ready" if has_data else "Empty", "earnings cache hit")
    if "QuarterlyRevenue" not in item or not fresh(item.get("FinancialChecked"), args.financial_minutes, now):
        begin("FinancialStatus", "request fundamentals and sector")
        result, err = fundamentals(stock, cfg)
        errors.extend(err)
        has_data = result["RevenueGrowth"] is not None or result["QuarterlyRevenue"] is not None
        is_fund = str(result.get("QuoteType") or "").upper() in ("ETF", "MUTUALFUND")
        if not err or has_data or is_fund:
            item.update(result)
            item["FinancialChecked"] = iso(now)
        finish("FinancialStatus", "Ready" if has_data else "NotApplicable" if is_fund else "Failed" if err else "Empty",
               f"fundamentals complete: revenue YoY={result['RevenueGrowth']}; sector ETF={result['SectorETF']}")
    else:
        is_fund = str(item.get("QuoteType") or "").upper() in ("ETF", "MUTUALFUND")
        finish("FinancialStatus", "Ready" if item.get("RevenueGrowth") is not None or item.get("QuarterlyRevenue") is not None else "NotApplicable" if is_fund else "Empty", "fundamentals cache hit")
    if str(item.get("QuoteType") or "").upper() in ("ETF", "MUTUALFUND") and item.get("EarningsStatus") in ("Empty", "Failed"):
        item["EarningsStatus"] = "NotApplicable"
    item["Error"] = " | ".join(errors)[:500]
    return item

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--symbols", required=True)
    parser.add_argument("--config", required=True)
    parser.add_argument("--cache", required=True)
    parser.add_argument("--workers", type=int, default=10)
    parser.add_argument("--news-minutes", type=int, default=5)
    parser.add_argument("--earnings-minutes", type=int, default=60)
    parser.add_argument("--financial-minutes", type=int, default=1440)
    parser.add_argument("--news-age", type=int, default=24)
    args = parser.parse_args()
    import yfinance as yf
    cfg = json.loads(Path(args.config).read_text(encoding="utf-8-sig"))
    cache_path = Path(args.cache)
    try:
        cache = json.loads(cache_path.read_text(encoding="utf-8"))
        if not isinstance(cache, dict):
            cache = {}
    except (OSError, ValueError):
        cache = {}
    symbols = list(dict.fromkeys(str(t).strip().upper() for t in json.loads(args.symbols) if str(t).strip()))
    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1,min(10,args.workers))) as pool:
        futures = {pool.submit(process, s, cache.get(s), cfg, args, yf):s for s in symbols}
        for future in concurrent.futures.as_completed(futures):
            symbol = futures[future]
            try:
                item = future.result()
            except Exception as ex:
                item = dict(cache.get(symbol) or {}, Symbol=symbol, Error=str(ex)[:500])
            cache[symbol] = item
            emit(item)
    # Bound persisted cache. Current candidates take priority.
    keys = symbols + [k for k in reversed(list(cache)) if k not in symbols]
    cache = {k:cache[k] for k in keys[:1000]}
    tmp = cache_path.with_suffix(".tmp")
    tmp.write_text(json.dumps(cache, ensure_ascii=True, allow_nan=False), encoding="utf-8")
    os.replace(tmp, cache_path)

if __name__ == "__main__":
    main()
