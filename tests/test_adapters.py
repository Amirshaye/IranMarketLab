import json,sys,unittest
from datetime import date
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import live_data as l
class AdapterTests(unittest.TestCase):
    def test_jalali(self):
        self.assertEqual(l.publication("1403/01/01"),"2024-03-20")
        self.assertEqual(l.publication("1400/01/01"),"2021-03-21")
        self.assertEqual(l.normalize("ي ك ۱۲۳"),"ی ک 123")
    def test_symbol(self):
        def fake(url):return {"instrumentSearch":[{"lVal18AFC":"ABC","insCode":"123"},{"lVal18AFC":"ABCD","insCode":"999"}]}
        self.assertEqual(l.resolve("ABC",fake),"123")
    def test_ambiguity(self):
        with self.assertRaises(ValueError):l.resolve("A",lambda u:{"instrumentSearch":[{"lVal18AFC":"A","insCode":"1"},{"lVal18AFC":"A","insCode":"2"}]})
    def test_history(self):
        def fake(url):return {"closingPriceDaily":[{"dEven":20210104,"priceFirst":100,"priceMax":115,"priceMin":90,"pClosing":110,"qTotTran5J":1000,"priceYesterday":95}]}
        rows,rejected=l.fetch_history("123",fake)
        self.assertEqual(rows[0]["date"],"2021-01-04")
        self.assertEqual(rows[0]["prev_close"],95)
        self.assertFalse(rejected)
    def test_orderflow(self):
        r=l.fetch_orderflow("123","2021-01-04",lambda u:{"clientType":{"buy_I_Value":100,"sell_I_Value":90,"buy_I_Count":2,"sell_I_Count":3}})
        self.assertEqual(r["real_buy_value"],100)
    def test_codal_json(self):
        row={"Symbol":"ABC","Title":"report","PublishDateTime":"1403/01/01","TracingNo":"1","Url":"/Reports/a"}
        future=dict(row,PublishDateTime="1404/01/01")
        result=l.parse_codal(json.dumps({"Letters":[row,future]}),"ABC","2024-03-25")
        self.assertEqual(len(result),1)
        self.assertEqual(result[0]["url"],"https://codal.ir/Reports/a")
    def test_codal_xml(self):
        raw="<Result><Letters><Letter><Symbol>ABC</Symbol><Title>report</Title><PublishDateTime>1403/01/01</PublishDateTime><Url>https://evil.example/</Url></Letter></Letters></Result>"
        rows=l.parse_codal(raw,"ABC","2024-03-25")
        self.assertEqual(len(rows),1);self.assertIsNone(rows[0]["url"])
    def test_bad_report_url(self):
        with self.assertRaises(ValueError):l.report_excerpt("https://example.org")
    def test_report_text(self):
        self.assertEqual(l.report_excerpt("https://codal.ir/a",lambda u:("<html><script>hidden</script><p>visible</p></html>",u)),"visible")
if __name__=="__main__":unittest.main()
