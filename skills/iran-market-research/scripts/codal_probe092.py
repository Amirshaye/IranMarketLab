"""Bounded original-publication availability check. No bypass or monetary inference."""
import json,time,hashlib
from pathlib import Path
from live_data import codal_disclosures,report_excerpt
def probe(report):
    r=json.loads(Path(report).read_text(encoding='utf-8'));out=[]
    for x in [a for a in r['per_security'] if a['refresh_state']=='priced'][:3]:
        item={'symbol':x['symbol'],'monetary_verified':False}
        try:
            rows=codal_disclosures(x['symbol'],r['snapshot']['as_of'][:10],pages=1)
            item['metadata_count']=len(rows)
            # Original statements must be manually mapped to a verified issuer, period and amount.
            item['status']='metadata_only'
            if rows:
                url=rows[0].get('url') or rows[0].get('report_url')
                if url:
                    doc=report_excerpt(url);item['original_response_sha256']=hashlib.sha256(json.dumps(doc,ensure_ascii=False,sort_keys=True).encode()).hexdigest()
                    item['status']='document_accessible_not_verified'
        except Exception as e:
            item['status']='unavailable';item['error']=str(e)[:300]
        out.append(item)
        if '429' in item.get('error','') or '403' in item.get('error',''):break
        time.sleep(2)
    return {'attempts':out,'monetary_verified':0,'limit':'three issuer probes; no access circumvention'}
if __name__=='__main__':
    import sys
    Path(sys.argv[2]).write_text(json.dumps(probe(sys.argv[1]),ensure_ascii=False,indent=2),encoding='utf-8')
