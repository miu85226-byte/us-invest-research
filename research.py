#!/usr/bin/env python3
"""US ETF paper research: historical exploration and non-backfilled forward ledger."""
import json, math, os, statistics, datetime as dt, urllib.request, xml.etree.ElementTree as ET
from pathlib import Path
from zoneinfo import ZoneInfo

import yfinance as yf

ROOT=Path(__file__).parent
DATA=ROOT/"data"
DATA.mkdir(exist_ok=True)
ASSETS=["VOO","VXUS","BND","SGOV","IAU","QQQ","XLK","SMH","IWM","XLF","XLE","XLI","XLY","XLV"]
SECTORS=["QQQ","XLK","SMH","IWM","XLF","XLE","XLI","XLY","XLV"]
ALL=ASSETS+["KRW=X"]
INITIAL=10000000
COST=0.001
VERSION="v6-momentum-20261211"
MODELS={"M":"S&P500 기준","S":"안정 추구","B":"균형 추구","G":"공격 추구"}
def read(name,default):
    f=DATA/name
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else default
def write(name,data):
    f=DATA/name; tmp=f.with_suffix(".tmp")
    tmp.write_text(json.dumps(data,ensure_ascii=False,indent=2,allow_nan=False),encoding="utf-8")
    os.replace(tmp,f)
def prices():
    # Exclude ongoing New York calendar day to prevent incomplete bar usage.
    now_ny=dt.datetime.now(ZoneInfo("America/New_York"))
    ny_today=now_ny.date()
    # NY 18:30 or later: regular 16:00 session has closed and vendor bars
    # may be finalized. Earlier: exclude the still-open NY date.
    cutoff_date=ny_today if (now_ny.hour, now_ny.minute)<(18,30) else ny_today+dt.timedelta(days=1)
    end=cutoff_date.isoformat()
    raw={}
    for symbol in ALL:
        h=yf.Ticker(symbol).history(period="3y",auto_adjust=False,actions=True)
        if h is None or h.empty:raise RuntimeError("Missing history: "+symbol)
        x={}
        for ix,r in h.iterrows():
            day=ix.date().isoformat()
            if day>=end:continue
            a=float(r.get("Adj Close",float("nan")))
            c=float(r.get("Close",float("nan")))
            if math.isfinite(a) and a>0 and math.isfinite(c) and c>0:
                x[day]={"adjusted":round(a,8),"close":round(c,8),
                        "dividend":round(float(r.get("Dividends",0) or 0),8),
                        "split":float(r.get("Stock Splits",0) or 0)}
        if len(x)<220:raise RuntimeError("Insufficient history: "+symbol)
        raw[symbol]=x
    fx_days=sorted(raw["KRW=X"])
    if not fx_days:raise RuntimeError("Missing FX history")
    out={}; stale=[]
    for day in sorted(raw["VOO"]):
        if any(day not in raw[t] for t in ASSETS):
            stale.append(day+": missing ETF");continue
        valid_fx=[f for f in fx_days if f<=day]
        if not valid_fx:stale.append(day+": missing FX");continue
        fx_date=valid_fx[-1]
        if (dt.date.fromisoformat(day)-dt.date.fromisoformat(fx_date)).days>4:
            stale.append(day+": FX too old");continue
        out[day]={"assets":{t:raw[t][day] for t in ASSETS},
                  "fx":raw["KRW=X"][fx_date]["close"],"fx_date":fx_date}
    if stale:raise RuntimeError("Incomplete sessions: "+str(stale[:7])+"; total="+str(len(stale)))
    if not out or (ny_today-dt.date.fromisoformat(max(out))).days>7:
        raise RuntimeError("No recent finalized session")
    return out
def target(rows,i,kind):
    if i<200:raise ValueError("Not enough signal history")
    today=rows[i]["assets"]
    risk=today["VOO"]["adjusted"] >= sum(r["assets"]["VOO"]["adjusted"] for r in rows[i-199:i+1])/200
    if kind=="M":return {"VOO":1}
    if kind=="S":
        return {"VOO":.25,"SGOV":.35,"BND":.25,"IAU":.15} if risk else {"SGOV":.60,"BND":.25,"IAU":.15}
    ranks=sorted(SECTORS,key=lambda t:today[t]["adjusted"]/rows[i-126]["assets"][t]["adjusted"],reverse=True)
    if kind=="B":
        return {"VOO":.45,"VXUS":.15,"BND":.20,"SGOV":.10,ranks[0]:.10} if risk else {"VOO":.25,"VXUS":.10,"BND":.25,"SGOV":.40}
    if kind=="G":
        return {**{t:(.30 if risk else .10) for t in ranks[:3]},"SGOV":(.10 if risk else .70)}
    raise ValueError(kind)
def evaluate(history,anchor,old):
    days=sorted(history)
    rows=[history[d] for d in days]
    out={}
    for model in MODELS:
        prior=list(old.get(model,[]))
        if prior and any(r.get("version")!=VERSION for r in prior):raise RuntimeError("Version mismatch")
        ledger=prior[:]
        last=ledger[-1] if ledger else None
        for i,d in enumerate(days):
            if d<=anchor or i<201 or (last and d<=last["date"]):continue
            # Do not skip an unseen session after the original portfolio has started.
            if last and last["date"]!=days[i-1]:raise RuntimeError("Missing prior trading session")
            holdings=dict(last["units"]) if last else {}
            cash=float(last["cash"]) if last else float(INITIAL)
            fx=rows[i]["fx"]
            nav=cash+sum(q*rows[i]["assets"][t]["adjusted"]*fx for t,q in holdings.items())
            due=not last or last["date"][:7]!=d[:7]
            chosen=None; fee=0.0
            if due:
                chosen=target(rows,i-1,model)
                if abs(sum(chosen.values())-1)>1e-8:raise RuntimeError("Weights invalid")
                # Fixed point: fees include BOTH sales and purchases.
                pre={t:q*rows[i]["assets"][t]["adjusted"]*fx for t,q in holdings.items()}
                for _ in range(30):
                    invest=nav-fee
                    turnover=sum(abs(invest*chosen.get(t,0)-pre.get(t,0)) for t in set(pre)|set(chosen))
                    newfee=COST*turnover
                    if abs(newfee-fee)<1e-7:fee=newfee;break
                    fee=newfee
                if nav<=fee:raise RuntimeError("Fee exceeds portfolio NAV")
                invest=nav-fee
                holdings={t:invest*w/(rows[i]["assets"][t]["adjusted"]*fx) for t,w in chosen.items()}
                cash=max(0.0,invest-sum(q*rows[i]["assets"][t]["adjusted"]*fx for t,q in holdings.items()))
                nav=cash+sum(q*rows[i]["assets"][t]["adjusted"]*fx for t,q in holdings.items())
            last={"date":d,"nav_krw":round(nav,2),"cash":cash,"units":holdings,
                  "rebalance":due,"target":chosen,"fee_krw":round(fee,2),
                  "signal_date":days[i-1] if due else None,"fx_date":rows[i]["fx_date"],
                  "version":VERSION}
            ledger.append(last)
        out[model]=ledger
    return out
def stats(rows):
    if not rows:return {"status":"awaiting_new_market_session"}
    values=[INITIAL]+[r["nav_krw"] for r in rows]
    peak=INITIAL; mdd=0
    for v in values[1:]:
        peak=max(peak,v);mdd=min(mdd,v/peak-1)
    rets=[values[i]/values[i-1]-1 for i in range(1,len(values))]
    volatility=statistics.stdev(rets)*math.sqrt(252)*100 if len(rets)>1 else None
    monthly={}
    for r in rows:monthly[r["date"][:7]]=r["nav_krw"]
    return {"status":"active","asof":rows[-1]["date"],"nav_krw":values[-1],
            "return_pct":round((values[-1]/INITIAL-1)*100,3),
            "max_drawdown_pct":round(mdd*100,3),
            "annual_volatility_pct":round(volatility,3) if volatility is not None else None,
            "monthly_nav":monthly,"rebalance_count":sum(bool(r["rebalance"]) for r in rows)}
def rss_events(before):
    result={x["url"]:x for x in before}
    urls=["https://www.federalreserve.gov/feeds/press_all.xml",
          "https://www.bls.gov/feed/bls_latest.rss"]
    status=[]
    for url in urls:
        try:
            req=urllib.request.Request(url,headers={"User-Agent":"research-study/1.0"})
            with urllib.request.urlopen(req,timeout=15) as resp:root=ET.fromstring(resp.read(500000))
            added=0
            for item in root.findall(".//item")[:30]:
                link=(item.findtext("link") or "").strip()
                if not link or link in result:continue
                result[link]={"url":link,"title":(item.findtext("title") or "").strip()[:300],
                              "published":(item.findtext("pubDate") or "").strip(),
                              "source":url,"observed_utc":dt.datetime.now(dt.timezone.utc).isoformat()}
                added+=1
            status.append({"source":url,"status":"ok","new":added})
        except Exception as exc:
            status.append({"source":url,"status":"error","reason":str(exc)[:120]})
    return sorted(result.values(),key=lambda x:x["url"]),status
def main():
    now=dt.datetime.now(dt.timezone.utc).isoformat()
    old=read("market.json",{"observations":{},"revisions":[]})
    old_forward=read("forward.json",{"version":VERSION,"models":{}})
    if old_forward["version"]!=VERSION:raise RuntimeError("Refusing mixed versions")
    market_status="ok"
    try:
        fresh=prices()
        hist=dict(old["observations"])
        changes=list(old["revisions"])
        for day,v in fresh.items():
            if day in hist:
                if hist[day]!=v and not any(x["day"]==day for x in changes):
                    changes.append({"day":day,"detected_utc":now,"note":"Vendor revision detected; original observation retained"})
            elif not hist or day>max(hist):
                hist[day]=v
        if not hist:raise RuntimeError("Empty canonical data")
        anchor=read("anchor.json",None)
        if anchor is None:anchor={"first_download_utc":now,"initial_signal_session":max(hist),"version":VERSION}
        if anchor["version"]!=VERSION:raise RuntimeError("Anchor version mismatch")
        result=evaluate(hist,anchor["initial_signal_session"],old_forward["models"])
        report={"generated_utc":now,"market_asof":max(hist),"first_signal_session":anchor["initial_signal_session"],
                "models":{m:stats(result[m]) for m in MODELS},"model_names":MODELS,
                "value_model_V":"Research only, not traded: point-in-time financial fundamentals missing",
                "warning":"Adjusted closes are retrospective total-return proxies, not attainable market fills. 0.1% turnover cost, taxes excluded. No live orders."}
        write("market.json",{"observations":hist,"revisions":changes})
        write("anchor.json",anchor)
        write("forward.json",{"version":VERSION,"models":result})
        write("report.json",report)
    except Exception as exc:
        market_status="failed: "+str(exc)[:300]
        print(market_status)
    old_events=read("events.json",{"items":[]})
    items,feed_status=rss_events(old_events["items"])
    write("events.json",{"items":items,"sources":feed_status,"updated_utc":now})
    write("status.json",{"run_utc":now,"market":market_status,"feeds":feed_status,
                         "market_asof":read("report.json",{}).get("market_asof"),
                         "note":"A failed market run preserves the last verified paper ledger."})
    print(json.dumps(read("status.json",{}),ensure_ascii=False))
if __name__=="__main__":main()
