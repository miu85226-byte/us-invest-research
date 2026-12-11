#!/usr/bin/env python3
"""Point-in-time news-aware paper *experiment*, separate from baseline M/S/B/G.

An observed high-relevance Fed monetary release triggers a temporary 10 percentage
point reduction in VOO exposure versus the baseline S weights, for up to five
calendar days. This is a hypothesis about event risk, NOT news sentiment analysis
or a claim that the market will fall. Only observations timestamped before the
signal session's midnight in New York may influence a later session's proxy fill.
"""
import datetime as dt
import math
from zoneinfo import ZoneInfo

import research

VERSION = "N-event-caution-v1"
MODEL = "N"
NY = ZoneInfo("America/New_York")
REBALANCE_COST = research.COST
INITIAL = research.INITIAL

CATEGORIES = {
    "monetary_policy": (
        "fomc statement", "economic projections from the", "federal open market committee",
        "fomc meeting", "interest rate decision", "monetary policy implementation"
    ),
    "inflation": ("consumer price index", "producer price index", "inflation report"),
    "employment": ("employment situation", "nonfarm payroll", "unemployment rate"),
    "financial_regulation": ("capital framework", "banking system", "appraisal requirement"),
}

def category_of(title):
    title = (title or "").lower()
    for key, patterns in CATEGORIES.items():
        if any(p in title for p in patterns):
            return key
    return "other"

def read_utc(value):
    if not value:
        return None
    try:
        stamp = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
        return stamp.astimezone(dt.timezone.utc) if stamp.tzinfo else None
    except (TypeError, ValueError, OverflowError):
        return None

def classified_events(items):
    return [
        {**item, "category": category_of(item.get("title"))}
        for item in items if isinstance(item, dict) and item.get("url")
    ]

def eligible_events(items, signal_day):
    """Only *observed* events strictly before the next NY calendar date."""
    signal_date = dt.date.fromisoformat(signal_day)
    cutoff = dt.datetime.combine(signal_date + dt.timedelta(days=1),
                                 dt.time.min, tzinfo=NY).astimezone(dt.timezone.utc)
    matched = []
    for event in classified_events(items):
        if event["category"] != "monetary_policy":
            continue
        obs = read_utc(event.get("observed_utc"))
        if obs is None or obs >= cutoff:
            continue
        lag = (signal_date - obs.astimezone(NY).date()).days
        if 0 <= lag <= 5:
            matched.append(event)
    return sorted(matched, key=lambda x: x["url"])

def news_target(base, observed):
    """No signal => exact S baseline; signal => VOO -10pp, SGOV +10pp."""
    result = dict(base)
    if observed and result.get("VOO", 0) > 0:
        shift = min(0.10, result["VOO"])
        result["VOO"] -= shift
        result["SGOV"] = result.get("SGOV", 0) + shift
        if result["VOO"] < 1e-12:
            del result["VOO"]
    if any(v < 0 for v in result.values()) or abs(sum(result.values()) - 1) > 1e-8:
        raise ValueError("Invalid news model weights")
    return result

def classify_and_reactions(market, events, max_horizon=20):
    """Only compute post-publication reactions, never use them to trade."""
    days = sorted(market)
    rows = []
    for event in classified_events(events):
        stamp = read_utc(event.get("observed_utc"))
        if not stamp:
            rows.append({"url": event["url"], "category":event["category"],
                         "status":"unverifiable_observation_time"})
            continue
        observed_ny = stamp.astimezone(NY).date().isoformat()
        # First market session strictly after recorded NY observation date.
        candidates = [i for i, d in enumerate(days) if d > observed_ny]
        if not candidates:
            rows.append({"url":event["url"],"category":event["category"],
                         "status":"awaiting_future_session"})
            continue
        i = candidates[0]
        basis = market[days[i]]["assets"]["VOO"]["adjusted"]
        response = {"url":event["url"],"category":event["category"],
                    "first_session":days[i],"source_observed_utc":event["observed_utc"],
                    "status":"observation_only","voo_return_pct":{}}
        for horizon in (1, 5, 20):
            if horizon > max_horizon or i + horizon >= len(days):
                response["voo_return_pct"][str(horizon)] = None
            else:
                ending = market[days[i+horizon]]["assets"]["VOO"]["adjusted"]
                response["voo_return_pct"][str(horizon)] = round((ending / basis - 1)*100, 4)
        rows.append(response)
    return rows

def evaluate_news(market, events, anchor, prior):
    days = sorted(market)
    observations = [market[d] for d in days]
    ledger = list(prior)
    last = ledger[-1] if ledger else None
    for i, day in enumerate(days):
        if day <= anchor or i < 201 or (last and day <= last["date"]):
            continue
        if last and last["date"] != days[i-1]:
            raise RuntimeError("Gap in N forward ledger; refusing to skip session")
        holdings = dict(last["units"]) if last else {}
        cash = float(last["cash"]) if last else float(INITIAL)
        prices = {t:observations[i]["assets"][t]["adjusted"]*observations[i]["fx"]
                  for t in research.ASSETS}
        nav = cash + sum(q * prices[t] for t,q in holdings.items())
        # Daily monitoring of a 5-day signal; trade only on a changed target.
        signals = eligible_events(events, days[i-1])
        base = research.target(observations, i-1, "S")
        desired = news_target(base, signals)
        old_target = last.get("target") if last else None
        due = (not last or last["date"][:7]!=day[:7]
               or (old_target is not None and desired != old_target))
        fee = 0.0
        if due:
            before = {t:q*prices[t] for t,q in holdings.items()}
            for _ in range(50):
                investable = nav-fee
                turn = sum(abs(investable*desired.get(t,0)-before.get(t,0))
                           for t in set(before)|set(desired))
                updated = REBALANCE_COST*turn
                if abs(updated-fee)<1e-6:
                    fee=updated
                    break
                fee=updated
            if nav<=fee:
                raise RuntimeError("Invalid N model NAV after fees")
            investable=nav-fee
            holdings={t:investable*w/prices[t] for t,w in desired.items() if w>0}
            cash=max(0.0,investable-sum(q*prices[t] for t,q in holdings.items()))
            nav=cash+sum(q*prices[t] for t,q in holdings.items())
        last = {
            "date":day,"nav_krw":round(nav,2),"units":holdings,"cash":cash,
            "rebalance":due,"fee_krw":round(fee,2),"target":desired,
            "signal_date":days[i-1],"signal_observed_urls":[e["url"] for e in signals],
            "fx_date":observations[i]["fx_date"],"version":VERSION,
        }
        ledger.append(last)
    return ledger

def main():
    market = research.read("market.json",{}).get("observations",{})
    previous = research.read("news_forward.json",{"version":VERSION,"rows":[]})
    if previous.get("version")!=VERSION:
        raise RuntimeError("News model version mismatch: old ledger not overwritten")
    events = research.read("events.json",{}).get("items",[])
    # Anchor must not predate the first actual news model deployment. Existing
    # M/S/B/G experiment anchor is left untouched.
    saved = research.read("news_anchor.json",None)
    if saved is None:
        if not market:
            raise RuntimeError("No verified market observations to anchor")
        saved={"version":VERSION,"first_signal_session":max(market),
               "created_utc":dt.datetime.now(dt.timezone.utc).isoformat()}
    if saved.get("version")!=VERSION:
        raise RuntimeError("News anchor version mismatch")
    ledger=evaluate_news(market,events,saved["first_signal_session"],previous["rows"])
    metrics=research.stats(ledger)
    classified=classified_events(events)
    category_counts={}
    for item in classified:
        category_counts[item["category"]]=category_counts.get(item["category"],0)+1
    report={"generated_utc":dt.datetime.now(dt.timezone.utc).isoformat(),
            "version":VERSION,"model":"N","initial_krw":INITIAL,
            "signal_rule":"10 percentage points VOO to SGOV for a recently observed Fed monetary event; S model otherwise",
            "news_observations":len(classified),"category_counts":category_counts,
            "risk_signal_events":sum(bool(x.get("signal_observed_urls")) for x in ledger),
            "metrics":metrics,"market_asof":max(market) if market else None,
            "warning":"Experimental hypothesis, not predictive news AI. Adjusted-close proxy fills; no live orders."}
    reactions=classify_and_reactions(market,events)
    research.write("news_anchor.json",saved)
    research.write("news_forward.json",{"version":VERSION,"rows":ledger})
    research.write("news_report.json",report)
    research.write("news_reactions.json",{"updated_utc":report["generated_utc"],"reactions":reactions})
    print("N experimental report:", report["metrics"]["status"])

if __name__=="__main__":
    main()
