import json
import tempfile
import unittest
from pathlib import Path
import drizzy
import drizzy_analysis as analysis

class RouterTests(unittest.TestCase):
    def test_pct_change_handles_up_and_down(self):
        self.assertAlmostEqual(drizzy.pct_change(103,100),3.0)
        self.assertAlmostEqual(drizzy.pct_change(97,100),-3.0)

    def test_pct_change_rejects_zero_anchor(self):
        with self.assertRaises(ValueError): drizzy.pct_change(100,0)

    def test_load_inputs_validates_market_routes(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            (root/'watch.json').write_text(json.dumps({'markets':[{'product_id':'BTC-USD','threshold_pct':3,'baskets':['retail']}]}))
            (root/'basket.json').write_text(json.dumps({'baskets':{'retail':[{'name':'Coffee','urls':['https://example.com']} ]}}))
            watch,baskets=drizzy.load_inputs(str(root/'watch.json'),str(root/'basket.json'))
            self.assertEqual(watch['markets'][0]['product_id'],'BTC-USD')
            self.assertIn('retail',baskets)

    def test_load_inputs_rejects_unknown_basket(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            (root/'watch.json').write_text(json.dumps({'markets':[{'product_id':'BTC-USD','threshold_pct':3,'baskets':['missing']}]}))
            (root/'basket.json').write_text(json.dumps({'baskets':{'retail':[]}}))
            with self.assertRaises(ValueError): drizzy.load_inputs(root/'watch.json',root/'basket.json')

class AnalysisTests(unittest.TestCase):
    def test_reads_droid_json_envelope(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'run.json'
            path.write_text(json.dumps({'type':'result','result':'[{"name":"GPU","price":1.25,"currency":"USD","unit":"per hour","status":"available"}]'}))
            rows=analysis.load_result(path)
            self.assertEqual(rows[0]['name'],'GPU')

    def test_non_finite_prices_are_rejected(self):
        rows=analysis.normalize([{'name':'Bad','price':'NaN','currency':'USD','status':'available'}],Path('fixture.json'))
        self.assertIsNone(rows[0]['price'])
        self.assertEqual(rows[0]['status'],'invalid_price')

    def test_price_key_includes_unit_and_variant(self):
        base={'name':'GPU','variant':'H100','currency':'USD','unit':'per hour'}
        other_unit={**base,'unit':'per month'}
        other_variant={**base,'variant':'A100'}
        self.assertNotEqual(analysis.key(base),analysis.key(other_unit))
        self.assertNotEqual(analysis.key(base),analysis.key(other_variant))

if __name__=='__main__': unittest.main()
