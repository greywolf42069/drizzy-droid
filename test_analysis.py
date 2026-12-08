import json
import tempfile
import unittest
from pathlib import Path
import drizzy_analysis as analysis

class AnalysisTests(unittest.TestCase):
    def test_reads_factory_json_envelope(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'run.json'
            path.write_text(json.dumps({'type':'result','result':'[{"name":"Coffee","price":12.5,"currency":"USD","status":"available"}]'}))
            rows = analysis.load_result(path)
            self.assertEqual(rows[0]['name'], 'Coffee')

    def test_rejects_non_array_agent_result(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'run.json'
            path.write_text(json.dumps({'result':'not structured data'}))
            with self.assertRaises(json.JSONDecodeError): analysis.load_result(path)

    def test_normalizes_prices_and_marks_missing_success_price(self):
        rows = analysis.normalize([
            {'name':'Coffee','price':'12.99','currency':'usd','status':'available'},
            {'name':'GPU','price':None,'status':'available'},
            {'name':'Blocked page','status':'blocked'}
        ], Path('fixture.json'))
        self.assertEqual(rows[0]['price'], 12.99)
        self.assertEqual(rows[0]['currency'], 'USD')
        self.assertEqual(rows[1]['status'], 'invalid_price')
        self.assertEqual(rows[2]['status'], 'blocked')

    def test_comparison_key_includes_variant_and_currency(self):
        a = {'name':'Shoe','variant':'size 10','currency':'USD'}
        b = {'name':'Shoe','variant':'size 11','currency':'USD'}
        c = {'name':'Shoe','variant':'size 10','currency':'EUR'}
        self.assertNotEqual(analysis.key(a), analysis.key(b))
        self.assertNotEqual(analysis.key(a), analysis.key(c))

if __name__ == '__main__': unittest.main()
