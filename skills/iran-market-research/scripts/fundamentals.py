"""Point-in-time fundamental facts from verified Codal HTML table exports; explicit units and periods."""
from __future__ import annotations
import argparse,json,re,math
from datetime import date
from pathlib import Path
from html.parser import HTMLParser
from urllib.parse import urlparse
import live_data

def norm(x):return ' '.join(live_data.normalize(x).replace('\u200e','').replace('\u200f','').split())

def amount(x):
    s=norm(x).replace(',','').replace('\u066c','').replace('\u066b','.').replace(' ','').replace('\u2212','-')
    if s.startswith('(') and s.endswith(')'):s='-'+s[1:-1]
    if not re.fullmatch(r'-?\d+(?:\.\d+)?',s):raise ValueError('Non-numeric or ambiguous cell')
    v=float(s)
    if not math.isfinite(v):raise ValueError('Nonfinite value')
    return v
class Tables(HTMLParser):
    def __init__(self):super().__init__(convert_charrefs=True);self.tables=[];self.table=None;self.row=None;self.cell=None;self.depth=0;self.ambiguous=False;self.skip=0
    def handle_starttag(self,tag,attrs):
        if tag in ('script','style'):self.skip+=1
        if self.skip:return
        if tag=='table':
            self.depth+=1
            if self.depth==1:self.table=[];self.ambiguous=False
            else:self.ambiguous=True
        if self.depth==1 and tag=='tr':self.row=[]
        if self.depth==1 and tag in ('td','th') and self.row is not None:
            self.cell=[];a=dict(attrs)
            if a.get('colspan','1')!='1' or a.get('rowspan','1')!='1':self.ambiguous=True
    def handle_endtag(self,tag):
        if tag in ('script','style'):self.skip=max(0,self.skip-1)
        if self.skip:return
        if self.depth==1 and tag in ('td','th') and self.cell is not None:
            self.row.append(norm(' '.join(self.cell)));self.cell=None
        if self.depth==1 and tag=='tr' and self.row is not None:self.table.append(self.row);self.row=None
        if tag=='table' and self.depth:
            if self.depth==1:self.tables.append({'rows':self.table,'ambiguous':self.ambiguous})
            self.depth-=1
    def handle_data(self,data):
        if self.cell is not None and not self.skip and self.depth==1:self.cell.append(data)

def extract(html,meta,as_of):
    # Metadata from original verified statement; don't guess dates, scope, units, column header.
    for k in ('symbol','published_date','period_end','period_months','unit_multiplier_irr','scope','audited','source','table_index','label_column','value_column','labels'):
        if k not in meta:raise ValueError('Missing metadata '+k)
    pd=date.fromisoformat(meta['published_date']); pe=date.fromisoformat(meta['period_end']); cutoff=date.fromisoformat(as_of)
    if pd>cutoff or pe>pd:raise ValueError('Future or inconsistent filing date')
    if meta['scope'] not in ('standalone','consolidated') or type(meta['audited']) is not bool:raise ValueError('Ambiguous scope/audit')
    if meta['period_months'] not in (1,3,6,9,12):raise ValueError('Invalid period months')
    unit=meta['unit_multiplier_irr'];
    if unit not in (1,10,1000,1000000,1000000000):raise ValueError('Unverified monetary units')
    src=urlparse(meta['source']);
    if src.scheme!='https' or src.hostname not in ('codal.ir','www.codal.ir') or src.username:raise ValueError('Require original Codal source URL')
    parser=Tables();parser.feed(html)
    t=parser.tables[meta['table_index']];
    if t['ambiguous']:raise ValueError('Complex table layout: use verified structured export')
    lc,vc=meta['label_column'],meta['value_column'];facts={};missing=[]
    if type(lc) is not int or type(vc) is not int or min(lc,vc)<0 or lc==vc:raise ValueError('Columns must be distinct nonnegative indices')
    for name,label in meta['labels'].items():
        matched=[r for r in t['rows'] if len(r)>max(lc,vc) and norm(r[lc])==norm(label)]
        if len(matched)!=1:missing.append(name);continue
        try:facts[name]=amount(matched[0][vc])*unit
        except ValueError:missing.append(name)
    return {**{k:meta[k] for k in ('symbol','published_date','period_end','period_months','scope','audited','source')},'facts_irr':facts,'missing_or_ambiguous':missing,'warning':'Metadata/column mapping require verification against the original statement; no values inferred from missing cells.'}

def ratios(filings,as_of):
    if len({f['symbol'] for f in filings})>1:raise ValueError('Do not mix distinct companies')
    valid=[f for f in filings if date.fromisoformat(f['published_date'])<=date.fromisoformat(as_of) and date.fromisoformat(f['period_end'])<=date.fromisoformat(f['published_date'])]
    if not valid:return {'status':'unavailable'}
    latest=max(valid,key=lambda f:(f['period_end'],f['published_date'])); same=[f for f in valid if all(f[k]==latest[k] for k in ('symbol','period_end','period_months','scope'))]
    # Choose latest available revision independently per metric (balance/income tables may be separate).
    facts={}; sources={}
    for f in sorted(same,key=lambda f:f['published_date']):
        for k,v in f['facts_irr'].items():
            if isinstance(v,(int,float)) and math.isfinite(v):facts[k]=v;sources[k]={'url':f['source'],'published_date':f['published_date']}
    def div(a,b):return facts[a]/facts[b] if a in facts and b in facts and facts[b]>0 else None
    metrics={'gross_margin':div('gross_profit','revenue'),'net_margin':div('net_income','revenue'),'current_ratio':div('current_assets','current_liabilities'),'debt_to_assets':div('total_liabilities','total_assets'),'cashflow_to_net_income':div('operating_cash_flow','net_income')}
    return {'status':'structured_filing_analysis','as_of':as_of,'period_end':latest['period_end'],'scope':latest['scope'],'facts_irr':facts,'sources':sources,'metrics':metrics,'warning':'Ratios omitted if unavailable/invalid. No automatic fair value or unsupported annualization.'}

def main():
    p=argparse.ArgumentParser(description=__doc__);s=p.add_subparsers(dest='cmd',required=True)
    e=s.add_parser('extract');e.add_argument('html');e.add_argument('metadata');e.add_argument('--as-of',required=True)
    r=s.add_parser('ratios');r.add_argument('filings');r.add_argument('--as-of',required=True)
    a=p.parse_args();result=extract(Path(a.html).read_text(encoding='utf-8-sig'),json.loads(Path(a.metadata).read_text(encoding='utf-8-sig')),a.as_of) if a.cmd=='extract' else ratios(json.loads(Path(a.filings).read_text(encoding='utf-8-sig')),a.as_of)
    print(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False))
if __name__=='__main__':main()
