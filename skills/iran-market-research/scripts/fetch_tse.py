"""Optional TSETMC historical importer using finpy-tse; requires network and package."""
import argparse, csv, math
from pathlib import Path

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("symbol");p.add_argument("start",help="Jalali YYYY-MM-DD");p.add_argument("end",help="Jalali YYYY-MM-DD");p.add_argument("output");p.add_argument("--adjusted",action="store_true")
    a=p.parse_args()
    import finpy_tse as fpy
    df=fpy.Get_Price_History(stock=a.symbol,start_date=a.start,end_date=a.end,adjust_price=a.adjusted,double_date=True,show_weekday=False)
    if df is None or df.empty: raise SystemExit("No rows returned; verify symbol/date/network")
    prefix="Adj " if a.adjusted else ""
    fields=[prefix+x for x in ("Open","High","Low","Close")]+["Volume"]
    if not all(x in df.columns for x in fields) or "Date" not in df.columns:
        raise SystemExit(f"Unsupported response schema: {list(df.columns)}; no file written")
    rows=[]
    for _,r in df.iterrows():
        day=str(r["Date"])[:10]
        from datetime import date
        date.fromisoformat(day)
        if int(day[:4])<1900: raise ValueError("Expected Gregorian ISO date")
        values=[float(r[x]) for x in fields]
        if not all(math.isfinite(x) for x in values): raise ValueError("Non-finite market data")
        rows.append([day]+values)
    with Path(a.output).open("w",encoding="utf-8",newline="") as f:
        w=csv.writer(f);w.writerow(["date","open","high","low","close","volume"]);w.writerows(rows)
    print(f"Imported {len(rows)} rows; fund/order-flow and queue flags absent. Price basis: {'adjusted' if a.adjusted else 'raw'}.")
if __name__=="__main__": main()
