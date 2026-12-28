"""Read-only public Iranian exchange and Codal connectors. Python standard library."""
from __future__ import annotations
import argparse, csv, json, math, re, time, urllib.error, urllib.parse, urllib.request
from datetime import date, datetime, timezone
from pathlib import Path
from xml.etree import ElementTree as ET
from html.parser import HTMLParser
import iran_market as m

TSE="https://cdn.tsetmc.com/api"
CODAL="https://search.codal.ir/api/search/v2/q"
DIGITS=str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩يك","01234567890123456789یک")
def normalize(x): return str(x or "").translate(DIGITS).replace("\u200c","").strip()
def request(url, timeout=20):
    headers={"User-Agent":"IranMarketLab/0.3 (read-only research)","Accept":"application/json, application/xml, text/html"}
    req=urllib.request.Request(url,headers=headers)
    for i in range(2):
        try:
            with urllib.request.urlopen(req,timeout=timeout) as response:
                raw=response.read(12_000_001)
                if len(raw)>12_000_000: raise ValueError("Response exceeds size limit")
                return raw.decode("utf-8-sig"),response.geturl()
        except (urllib.error.URLError, TimeoutError) as e:
            if i or isinstance(e, urllib.error.HTTPError) and e.code in (400,401,403,404,429): raise RuntimeError(f"Network/API unavailable: {e}") from e
            time.sleep(.5)
def json_get(url):
    raw,_=request(url)
    try: return json.loads(raw)
    except ValueError as e: raise ValueError(f"Unexpected JSON schema or blocked response: {url}") from e

def rows(payload,key):
    result=payload.get(key) if isinstance(payload,dict) else None
    if not isinstance(result,list): raise ValueError(f"Missing array '{key}'")
    return result

def resolve(symbol,get=json_get):
    symbol=normalize(symbol)
    if not symbol: raise ValueError('Empty symbol')
    if symbol.isdecimal(): return symbol
    found=rows(get(f"{TSE}/Instrument/GetInstrumentSearch/{urllib.parse.quote(symbol,safe='')}"),"instrumentSearch")
    codes={str(r["insCode"]) for r in found if normalize(r.get("lVal18AFC"))==symbol and str(r.get("insCode","")).isdecimal()}
    if len(codes)!=1: raise ValueError(f"Symbol not unique: {symbol}, matching codes={sorted(codes)}; specify insCode")
    return codes.pop()

def daily_date(value): return datetime.strptime(str(value),"%Y%m%d").date()
def fetch_history(code,get=json_get,end=None,official_close=False):
    raw=rows(get(f"{TSE}/ClosingPrice/GetClosingPriceDailyList/{code}/0"),"closingPriceDaily")
    out=[]; rejected=[]
    for r in raw:
        try:
            d=daily_date(r["dEven"])
            if end and d>end: continue
            o,h,l,c,v=[m.number(r[k],k) for k in ("priceFirst","priceMax","priceMin","pClosing","qTotTran5J")]
            # Closing auction/final price can differ from last traded price. Do not invent bars.
            if min(o,h,l,c)<=0 or not l<=o<=h or (not official_close and not l<=c<=h) or v<=0: raise ValueError("Nontraded or inconsistent OHLC")
            out.append({"date":d.isoformat(),"open":o,"high":h,"low":l,"close":c,"volume":v,
                        "prev_close":m.number(r["priceYesterday"],"priceYesterday") if r.get("priceYesterday") is not None else ""})
            if official_close: out[-1]["last"]=m.number(r["pDrCotVal"],"pDrCotVal") if r.get("pDrCotVal") is not None else ""
        except (ValueError,TypeError,KeyError) as e: rejected.append({"date":str(r.get("dEven")),"reason":str(e)})
    if len({r["date"] for r in out})!=len(out): raise ValueError("Duplicate daily dates")
    if not out: raise ValueError("No valid traded daily bars")
    return sorted(out,key=lambda r:r["date"]),rejected
def fetch_orderflow(code,day,get=json_get):
    raw=get(f"{TSE}/ClientType/GetClientTypeHistory/{code}/{day.replace('-','')}")
    r=raw.get("clientType")
    if not isinstance(r,dict): raise ValueError("Missing daily clientType")
    return {out:m.number(r[key],key) for out,key in
       (("real_buy_value","buy_I_Value"),("real_sell_value","sell_I_Value"),("real_buy_count","buy_I_Count"),("real_sell_count","sell_I_Count"))}
def jalali_to_gregorian(jy,jm,jd):
    if not 1200<=jy<=1600 or not 1<=jm<=12 or not 1<=jd<=(31 if jm<=6 else 30): raise ValueError("Invalid Jalali date")
    jy+=1595
    days=-355668+365*jy+(jy//33)*8+((jy%33+3)//4)+jd+((jm-1)*31 if jm<7 else (jm-7)*30+186)
    gy=400*(days//146097);days%=146097
    if days>36524:
        days-=1;gy+=100*(days//36524);days%=36524
        if days>=365: days+=1
    gy+=4*(days//1461);days%=1461
    if days>365:
        gy+=(days-1)//365;days=(days-1)%365
    day=days+1
    month_lengths=[0,31,29 if gy%4==0 and (gy%100!=0 or gy%400==0) else 28,31,30,31,30,31,31,30,31,30,31]
    gm=1
    while day>month_lengths[gm]: day-=month_lengths[gm];gm+=1
    return date(gy,gm,day)
def publication(value):
    v=normalize(value)
    match=re.match(r"^(\d{4})[/-](\d{1,2})[/-](\d{1,2})",v)
    if not match: raise ValueError(f"Unrecognized publication date: {v}")
    y,mo,d=map(int,match.groups())
    return (jalali_to_gregorian(y,mo,d) if y<1700 else date(y,mo,d)).isoformat()

def parse_codal(raw,symbol,as_of):
    try:
        payload=json.loads(raw); records=rows(payload,"Letters")
    except json.JSONDecodeError:
        root=ET.fromstring(raw)
        records=[]
        for el in root.iter():
            item={child.tag.split("}")[-1]:child.text or "" for child in el}
            if "Title" in item and "PublishDateTime" in item: records.append(item)
        if not records and not any(el.tag.split("}")[-1]=="Letters" for el in root.iter()):
            raise ValueError("Unrecognized Codal XML")
    result=[]
    for r in records:
        if normalize(r.get("Symbol"))!=normalize(symbol): continue
        published=publication(r["PublishDateTime"])
        if published>as_of: continue
        href=urllib.parse.urljoin("https://codal.ir/",str(r.get("Url") or ""))
        u=urllib.parse.urlparse(href)
        if u.scheme=="https" and u.hostname in ("codal.ir","www.codal.ir") and not u.username: safe_url=href
        else: safe_url=None
        result.append({"title":str(r.get("Title","")),"published_date":published,"publication_time_original":normalize(r.get("PublishDateTime")),
                       "tracing_no":str(r.get("TracingNo","")),"url":safe_url,"letter_code":str(r.get("LetterCode",""))})
    return result

def codal_disclosures(symbol,as_of,pages=3,get=request):
    result={}
    for page in range(1,pages+1):
        params={"Symbol":symbol,"PageNumber":page,"Audited":"true","NotAudited":"true","IsNotAudited":"false","Mains":"true","Childs":"true","Consolidatable":"true","NotConsolidatable":"true","Category":-1,"LetterType":-1,"CompanyState":-1,"CompanyType":-1,"AuditorRef":-1,"Length":-1,"Publisher":"false","TracingNo":-1,"search":"true"}
        url=CODAL+"?"+urllib.parse.urlencode(params)
        raw,_=get(url)
        found=parse_codal(raw,symbol,as_of)
        for rec in found: result[(rec["tracing_no"],rec["title"],rec["published_date"])]=rec
        # A page may contain only future publications; continue bounded history search.
    return sorted(result.values(),key=lambda x:x["published_date"],reverse=True)
class ReportText(HTMLParser):
    def __init__(self): super().__init__(convert_charrefs=True); self.parts=[];self.skip=0
    def handle_starttag(self,tag,attrs):
        if tag in ("script","style"): self.skip+=1
        if tag in ("tr","p","br","div") and not self.skip: self.parts.append("\n")
    def handle_endtag(self,tag):
        if tag in ("script","style"): self.skip=max(0,self.skip-1)
        if tag in ("td","th") and not self.skip: self.parts.append(" | ")
    def handle_data(self,data):
        if not self.skip and data.strip(): self.parts.append(data.strip()+" ")
def report_excerpt(url,get=request):
    u=urllib.parse.urlparse(url)
    if u.scheme!="https" or u.hostname not in ("codal.ir","www.codal.ir") or u.username: raise ValueError("Untrusted Codal URL")
    raw,final=get(url)
    if urllib.parse.urlparse(final).hostname not in ("codal.ir","www.codal.ir"): raise ValueError("Unexpected report redirect")
    parser=ReportText();parser.feed(raw)
    return "".join(parser.parts)[:20000].strip()

def live(symbol,directory,as_of,code=None,pages=3):
    dst=Path(directory);dst.mkdir(parents=True,exist_ok=True)
    code=code or resolve(symbol)
    if not str(code).isdecimal(): raise ValueError('Numeric insCode required')
    history,rejected=fetch_history(code,end=date.fromisoformat(as_of))
    statuses={}
    try: history[-1].update(fetch_orderflow(code,history[-1]["date"]));statuses["orderflow"]="available"
    except (ValueError,RuntimeError,KeyError) as e: statuses["orderflow"]=str(e)
    fields=["date","open","high","low","close","volume","prev_close","real_buy_value","real_sell_value","real_buy_count","real_sell_count"]
    with (dst/"history.csv").open("w",encoding="utf-8",newline="") as f:
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(history)
    report=m.analyze(m.read_bars(dst/"history.csv"),symbol,data_kind="TSETMC_API",price_basis="raw_or_provider_basis_unverified")
    report["source"]={"insCode":code,"url":f"{TSE}/ClosingPrice/GetClosingPriceDailyList/{code}/0","retrieved_utc":datetime.now(timezone.utc).isoformat(),"rejected_rows":rejected}
    try:
        disclosures=codal_disclosures(symbol,as_of,pages)
        report["fundamental_agent"]={"status":"disclosure_metadata_only","as_of":as_of,"disclosures":disclosures,"source":CODAL,"pages_max":pages,"warning":"No financial statement values inferred. Historical page coverage incomplete."}
    except (RuntimeError,ValueError,KeyError,ET.ParseError) as e: report["fundamental_agent"]={"status":"unavailable","error":str(e)}
    report["adapter_status"]=statuses
    report["warning"]="Live integration requires independent network and schema validation; last daily bar may be incomplete on trading day."
    (dst/"research.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    return report

def main():
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest="cmd",required=True)
    a=sub.add_parser("collect");a.add_argument("symbol");a.add_argument("directory");a.add_argument("--as-of",required=True);a.add_argument("--inscode");a.add_argument("--pages",type=int,default=3)
    c=sub.add_parser("codal");c.add_argument("symbol");c.add_argument("--as-of",required=True);c.add_argument("--pages",type=int,default=3)
    t=sub.add_parser("report");t.add_argument("url")
    args=p.parse_args()
    if args.cmd!="report":
        date.fromisoformat(args.as_of)
        if not 1<=args.pages<=10: p.error("pages must be 1..10")
    if args.cmd=="collect": result=live(args.symbol,args.directory,args.as_of,args.inscode,args.pages)
    elif args.cmd=="codal": result=codal_disclosures(args.symbol,args.as_of,args.pages)
    else: result={"url":args.url,"text":report_excerpt(args.url),"warning":"HTML excerpt only, verify units and values against original"}
    print(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False))
if __name__=="__main__":
    try:main()
    except Exception as e:
        import sys
        print(f"Error: {e}",file=sys.stderr);sys.exit(2)

