"""IranMarketLab: deterministic offline research and conservative single-asset backtests."""
from __future__ import annotations
import argparse, csv, json, math, statistics as st, sys
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

@dataclass(frozen=True)
class Bar:
    date: date
    open: float
    high: float
    low: float
    close: float
    volume: float
    buy_blocked: Optional[bool] = None
    sell_blocked: Optional[bool] = None
    real_buy_value: Optional[float] = None
    real_sell_value: Optional[float] = None
    real_buy_count: Optional[float] = None
    real_sell_count: Optional[float] = None

def number(value, name):
    v = float(value)
    if not math.isfinite(v) or v < 0:
        raise ValueError(f"Invalid {name}: {value}")
    return v

def flag(value):
    if value is None or value.strip() == "":
        return None
    v = value.strip().lower()
    if v in ("1", "true", "yes"): return True
    if v in ("0", "false", "no"): return False
    raise ValueError(f"Invalid boolean: {value}")

def read_bars(path):
    path = Path(path)
    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        required = {"date","open","high","low","close","volume"}
        if not required.issubset(reader.fieldnames or []):
            raise ValueError(f"Required CSV columns: {sorted(required)}")
        rows = []
        for r in reader:
            d = date.fromisoformat(r["date"])
            o,h,l,c,v = [number(r[k], k) for k in ("open","high","low","close","volume")]
            if min(o,h,l,c) <= 0 or h < max(o,c,l) or l > min(o,c,h):
                raise ValueError(f"Invalid OHLC on {d}")
            extra = [number(r[k], k) if r.get(k) not in (None,"") else None for k in
                     ("real_buy_value","real_sell_value","real_buy_count","real_sell_count")]
            rows.append(Bar(d,o,h,l,c,v,flag(r.get("buy_blocked")),flag(r.get("sell_blocked")),*extra))
    if not rows: raise ValueError("Empty file")
    if len({r.date for r in rows}) != len(rows): raise ValueError("Duplicate trading dates")
    return sorted(rows, key=lambda x:x.date)

def pct(a,b):
    return 100*(a/b-1) if b else None

def sma(values,n):
    return st.mean(values[-n:]) if len(values)>=n else None

def ema(values,n):
    if len(values)<n: return None
    v=st.mean(values[:n])
    for x in values[n:]: v += (x-v)*2/(n+1)
    return v

def rsi(values,n=14):
    if len(values)<n+1: return None
    ds=[b-a for a,b in zip(values, values[1:])]
    gain=st.mean(max(x,0) for x in ds[:n]); loss=st.mean(max(-x,0) for x in ds[:n])
    for x in ds[n:]:
        gain=(gain*(n-1)+max(x,0))/n; loss=(loss*(n-1)+max(-x,0))/n
    if loss==0: return 100.0 if gain else 50.0
    return 100-100/(1+gain/loss)

def drawdown(values):
    peak=values[0]; worst=0.0
    for v in values:
        peak=max(peak,v); worst=max(worst, 1-v/peak)
    return worst*100

def technical(bars):
    cs=[b.close for b in bars]
    returns=[b/a-1 for a,b in zip(cs,cs[1:])]
    last=bars[-1]
    avg=sma([b.volume for b in bars[:-1]],20)
    fast,slow=sma(cs,20),sma(cs,50)
    return {"close":last.close,"sma20":fast,"sma50":slow,"ema12":ema(cs,12),
            "ema26":ema(cs,26),"rsi14":rsi(cs),"return_20_sessions_pct":pct(cs[-1],cs[-21]) if len(cs)>20 else None,
            "volume_ratio_20_prior":last.volume/avg if avg else None,
            "daily_volatility_pct":st.stdev(returns[-20:])*100 if len(returns)>=20 else None,
            "historical_price_drawdown_pct":drawdown(cs),
            "trend":"insufficient_data" if fast is None or slow is None else ("up" if fast>slow else "down" if fast<slow else "flat")}

def orderflow(b):
    vals=[b.real_buy_value,b.real_sell_value,b.real_buy_count,b.real_sell_count]
    if any(v is None for v in vals):
        return {"status":"unavailable","reason":"Missing individual investor values/counts"}
    buy,sell,bc,sc=vals
    return {"status":"available", "net_real_money":buy-sell,
            "per_capita_buy_sell_ratio":(buy/bc)/(sell/sc) if bc and sc and sell else None,
            "buy_blocked":b.buy_blocked,"sell_blocked":b.sell_blocked}

def load_context(path, as_of):
    if not path: return {"status":"unavailable"}
    payload=json.loads(Path(path).read_text(encoding="utf-8-sig"))
    published=date.fromisoformat(payload["published_date"])
    if published>as_of: return {"status":"unavailable","reason":"Future-dated publication excluded"}
    if not payload.get("source"): raise ValueError("Context source required")
    return {"status":"provided_unverified","published_date":str(published),
            "source":payload["source"],"facts":payload.get("facts",{})}

def analyze(bars, symbol, context=None, macro=None, data_kind="user_csv", price_basis="unknown"):
    b=bars[-1]
    return {"symbol":symbol,"as_of":str(b.date),"first_date":str(bars[0].date),
      "observations":len(bars),"data_kind":data_kind,"quote_unit":"IRR (must be verified by importer)",
      "price_basis":price_basis,
      "technical_agent":technical(bars),"orderflow_agent":orderflow(b),
      "fundamental_agent":load_context(context,b.date),"macro_agent":load_context(macro,b.date),
      "risk_agent":{"insufficient_history":len(bars)<50,"queue_constraints_unknown":any(x.buy_blocked is None or x.sell_blocked is None for x in bars),
        "zero_volume_sessions":sum(x.volume==0 for x in bars),
        "age_calendar_days":(datetime.now(timezone.utc).date()-b.date).days,
        "max_drawdown_price_pct":drawdown([x.close for x in bars])},
      "decision":"Research only; no buy/sell recommendation; independent validation required."}

def backtest(bars, *, fast=20, slow=50, capital=100_000_000, buy_fee=.005, sell_fee=.005,
             slippage=.002, strict=True, max_allocation=.25, participation=.01, start=None):
    if not 1<=fast<slow or len(bars)<=slow: raise ValueError("Require 1 <= fast < slow and enough bars")
    if not math.isfinite(capital) or capital<=0 or not all(0<=v<1 for v in (buy_fee,sell_fee,slippage)) or not 0<max_allocation<=1 or not 0<participation<=1:
        raise ValueError("Invalid capital or costs/allocation/participation")
    cash=capital; shares=0; trades=[]; equity=[]; skipped=0; pending=False
    close=[]
    for i,b in enumerate(bars):
        if i and len(close)>=slow and (start is None or b.date>=start):
            trend=sma(close,fast)>sma(close,slow)
            # Signal computed from prior close only; no current close or volume used for sizing.
            # Prior session volume approximates available size; current zero volume excludes fills.
            max_qty=math.floor(bars[i-1].volume*participation)
            side="buy" if trend and not shares else "sell" if not trend and shares else None
            if side:
                blocked=b.buy_blocked if side=="buy" else b.sell_blocked
                if b.volume<=0 or blocked is True or (strict and blocked is None) or max_qty<=0:
                    skipped+=1
                else:
                    px=b.open*(1+slippage if side=="buy" else 1-slippage)
                    # Reject simulated fill outside recorded session range.
                    if not b.low<=px<=b.high: skipped+=1
                    elif side=="buy":
                        qty=min(max_qty,math.floor(min(cash,capital*max_allocation)/(px*(1+buy_fee))))
                        if qty:
                            cash-=qty*px*(1+buy_fee); shares+=qty
                            trades.append({"date":str(b.date),"signal_date":str(bars[i-1].date),"side":side,"quantity":qty,"price":px,"fee":qty*px*buy_fee})
                    else:
                        qty=min(shares,max_qty)
                        if qty:
                            cash+=qty*px*(1-sell_fee); shares-=qty
                            trades.append({"date":str(b.date),"signal_date":str(bars[i-1].date),"side":side,"quantity":qty,"price":px,"fee":qty*px*sell_fee})
        if start is None or b.date>=start: equity.append(cash+shares*b.close)
        close.append(b.close)
    if not equity: raise ValueError("No dates in evaluation period")
    return {"strategy":"SMA trend, long only, prior close/next observed session open",
            "strict_execution_flags":strict,"parameters":{"fast":fast,"slow":slow,"capital":capital,"buy_fee":buy_fee,"sell_fee":sell_fee,"slippage":slippage,"max_allocation":max_allocation,"participation":participation},
            "return_pct":pct(equity[-1],capital),"max_drawdown_pct":drawdown([capital]+equity),"final_equity":equity[-1],
            "marked_open_shares":shares,"cash":cash,"order_count":len(trades),"blocked_or_unfilled_attempts":skipped,
            "trades":trades,"equity_curve":equity,
            "warnings":["Simulation only; adjusted series can distort executable prices. Use consistent raw/adjusted basis and account for corporate actions separately.",
                        "Daily data cannot guarantee fills or model queue position. Fees and slippage are illustrative configurable assumptions.",
                        "No optimization, dividends, split accounting, taxes, or delisting simulation. No confirmed exchange rule engine."]}

def walk_forward(bars, **kwargs):
    # Fixed strategy, held-out chronology, no optimization on held-out periods.
    if len(bars)<kwargs.get("slow",50)+20: raise ValueError("Need more history for held-out test")
    cut=max(kwargs.get("slow",50)+1,int(len(bars)*.7))
    return {"split_date":str(bars[cut].date),
        "training_period":backtest(bars[:cut],**kwargs),
        "held_out_period":backtest(bars,start=bars[cut].date,**kwargs),
        "note":"One chronological holdout with fixed parameters, independent starting cash; not a rolling optimized walk-forward."}

def demo(path):
    rng=__import__("random").Random(42)
    d=date(2024,1,1); p=10000
    with Path(path).open("w",encoding="utf-8",newline="") as f:
        w=csv.writer(f);w.writerow(["date","open","high","low","close","volume","buy_blocked","sell_blocked","real_buy_value","real_sell_value","real_buy_count","real_sell_count"])
        for i in range(220):
            while d.weekday() in (3,4): d+=timedelta(days=1)
            o=p*(1+rng.uniform(-.005,.005)); p=o*(1+.012*math.sin(i/17)+rng.uniform(-.01,.01))
            h=max(o,p)*1.01;l=min(o,p)*.99;v=rng.randint(400000,1500000)
            w.writerow([d,round(o,2),round(h,2),round(l,2),round(p,2),v,int(i%43==0),int(i%37==0),v*p*.4,v*p*.35,100,95])
            d+=timedelta(days=1)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="cmd",required=True)
    d=sub.add_parser("demo");d.add_argument("output")
    a=sub.add_parser("analyze");a.add_argument("csv");a.add_argument("--symbol",required=True);a.add_argument("--fundamentals");a.add_argument("--macro");a.add_argument("--kind",default="user_csv");a.add_argument("--price-basis",choices=["raw","adjusted","unknown"],default="unknown")
    for mode in ("backtest","holdout"):
        b=sub.add_parser(mode);b.add_argument("csv");
        b.add_argument("--fast",type=int,default=20);b.add_argument("--slow",type=int,default=50)
        b.add_argument("--capital",type=float,default=100000000);b.add_argument("--buy-fee",type=float,default=.005);b.add_argument("--sell-fee",type=float,default=.005);b.add_argument("--slippage",type=float,default=.002);b.add_argument("--max-allocation",type=float,default=.25);b.add_argument("--participation",type=float,default=.01)
        b.add_argument("--allow-unknown-execution",action="store_true",help="Research only: permit fills when queue state is unknown")
    s=sub.add_parser("screen");s.add_argument("directory");s.add_argument("--as-of",required=True);s.add_argument("--kind",default="user_csv")
    args=parser.parse_args()
    if args.cmd=="demo": demo(args.output);return
    if args.cmd=="screen":
        as_of=date.fromisoformat(args.as_of); out=[];errors=[]
        for p in sorted(Path(args.directory).glob("*.csv")):
            try:
                bars=[b for b in read_bars(p) if b.date<=as_of]
                if not bars: raise ValueError("No observations as of date")
                out.append(analyze(bars,p.stem,data_kind=args.kind))
            except Exception as e: errors.append({"file":p.name,"error":str(e)})
        result={"as_of":args.as_of,"results":out,"errors":errors,"note":"No ranking or trade recommendations; verify common session and data quality."}
    elif args.cmd=="analyze": result=analyze(read_bars(args.csv),args.symbol,args.fundamentals,args.macro,args.kind,args.price_basis)
    else:
        func=backtest if args.cmd=="backtest" else walk_forward
        result=func(read_bars(args.csv),fast=args.fast,slow=args.slow,capital=args.capital,buy_fee=args.buy_fee,sell_fee=args.sell_fee,slippage=args.slippage,strict=not args.allow_unknown_execution,max_allocation=args.max_allocation,participation=args.participation)
    print(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False))

if __name__=="__main__":
    try: main()
    except (ValueError,OSError,KeyError) as e:
        print(f"Error: {e}",file=sys.stderr);sys.exit(2)


