"""Normalize research dataset files without modifying or redistributing source archives."""
import argparse,csv
from pathlib import Path
from datetime import datetime
NAMES=["S_Mobarakeh.Steel.csv","S_Mellat.Bank.csv","S_Saipa.csv","S_I..N..C..Ind..csv","Zamyad.csv"]
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("source");p.add_argument("output");args=p.parse_args()
    output=Path(args.output);output.mkdir(parents=True,exist_ok=True)
    for i,name in enumerate(NAMES):
        with (Path(args.source)/name).open(encoding="utf-8-sig",newline="") as f, (output/f"series{i}.csv").open("w",encoding="utf-8",newline="") as o:
            w=csv.writer(o);w.writerow(["date","open","high","low","close","volume","prev_close"])
            for r in csv.DictReader(f):
                d=r["<DTYYYYMMDD>"]
                if "20170101"<=d<="20210630":
                    w.writerow([datetime.strptime(d,"%Y%m%d").date().isoformat(),r["<FIRST>"],r["<HIGH>"],r["<LOW>"],r["<CLOSE>"],r["<VOL>"],r["<OPEN>"]])
if __name__=="__main__":main()
