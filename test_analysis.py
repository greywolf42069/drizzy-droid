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
        with self.assertRaises(ValueError):
            drizzy.pct_change(100,0)

    def test_load_inputs_validates_market_routes(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            (root/'watch.json').write_text(json.dumps({'markets':[{'product_id':'BTC-USD','threshold_pct':3,'baskets':['retail']}]}))
            (root/'basket.json').write_text(json.dumps({'baskets':{'retail':[{'name':'Coffee','urls':['https://example.com']} ]}}))
            watch,baskets=drizzy.load_inputs(str(root/'watch.json'),str(root/'basket.json'))
            self.assertEqual(watch['markets'][0]['product_id'],'BTC-USD')
            self.assertIn('retail',baskets)

    def test_load_inputs_rejects_http_and_private_urls(self):
        for url in ('http://example.com', 'https://localhost/admin', 'https://127.0.0.1/'):
            with self.subTest(url=url), tempfile.TemporaryDirectory() as directory:
                root=Path(directory)
                (root/'watch.json').write_text(json.dumps({'markets':[{'product_id':'BTC-USD','threshold_pct':3,'baskets':['retail']}]}))
                (root/'basket.json').write_text(json.dumps({'baskets':{'retail':[{'name':'Bad URL','urls':[url]}]}}))
                with self.assertRaises(ValueError):
                    drizzy.load_inputs(root/'watch.json',root/'basket.json')

    def test_synthetic_demo_routes_without_external_calls(self):
        watch={'markets':[
            {'product_id':'BTC-USD','threshold_pct':3,'baskets':['retail']},
            {'product_id':'ETH-USD','threshold_pct':3,'baskets':['ai_apis']},
            {'product_id':'SOL-USD','threshold_pct':5,'baskets':['cloud_compute']}
        ]}
        events=drizzy.build_demo_events(watch)
        self.assertEqual([event['product_id'] for event in events],['BTC-USD','ETH-USD','SOL-USD'])
        self.assertTrue(all(event['synthetic'] for event in events))
        self.assertGreaterEqual(abs(events[0]['change_pct']),3)
        self.assertLess(events[1]['change_pct'],0)
        self.assertGreaterEqual(abs(events[2]['change_pct']),5)

    def test_load_inputs_rejects_boolean_threshold(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            (root/'watch.json').write_text(json.dumps({'markets':[{'product_id':'BTC-USD','threshold_pct':True,'baskets':['retail']}]}))
            (root/'basket.json').write_text(json.dumps({'baskets':{'retail':[]}}))
            with self.assertRaises(ValueError):
                drizzy.load_inputs(root/'watch.json',root/'basket.json')

    def test_load_inputs_rejects_unknown_basket(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            (root/'watch.json').write_text(json.dumps({'markets':[{'product_id':'BTC-USD','threshold_pct':3,'baskets':['missing']}]}))
            (root/'basket.json').write_text(json.dumps({'baskets':{'retail':[]}}))
            with self.assertRaises(ValueError):
                drizzy.load_inputs(str(root/'watch.json'),str(root/'basket.json'))

class AnalysisTests(unittest.TestCase):
    def test_reads_legacy_droid_json_array(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'run.json'
            path.write_text(json.dumps([{'name':'GPU','price':1.25,'currency':'USD','unit':'per hour','status':'available'}]))
            self.assertEqual(analysis.load_result(path)[0]['name'],'GPU')

    def test_reads_observations_and_source_proposals(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'run.json'
            result={'observations':[{'name':'GPU','price':1.25,'status':'available'}],
                    'source_proposals':[{'name':'New source','url':'https://example.org/pricing','reason':'Published GPU pricing'}]}
            path.write_text(json.dumps({'type':'result','result':json.dumps(result)}))
            observations,proposals=analysis.parse_payload(path)
            self.assertEqual(observations[0]['name'],'GPU')
            self.assertEqual(proposals[0]['name'],'New source')

    def test_rejects_non_public_source_urls(self):
        self.assertEqual(analysis.safe_source_url('https://Example.com/pricing'),'https://example.com/pricing')
        for url in ('http://example.com','https://localhost/admin','https://127.0.0.1/','https://user:pass@example.com'):
            self.assertIsNone(analysis.safe_source_url(url))

    def test_source_queue_requires_review_and_deduplicates(self):
        with tempfile.TemporaryDirectory() as directory:
            old_runs,old_queue=analysis.RUNS,analysis.SOURCE_QUEUE
            analysis.RUNS=Path(directory)
            analysis.SOURCE_QUEUE=Path(directory)/'source_candidates.json'
            try:
                proposals=[{'name':'New source','url':'https://example.org/pricing','reason':'Published prices'}]
                added,queue=analysis.update_source_queue(proposals,'fixture.json')
                self.assertEqual(len(added),1)
                self.assertEqual(queue[0]['status'],'pending_review')
                added_again,queue_again=analysis.update_source_queue(proposals,'fixture2.json')
                self.assertEqual(added_again,[])
                self.assertEqual(len(queue_again),1)
            finally:
                analysis.RUNS,analysis.SOURCE_QUEUE=old_runs,old_queue

    def test_non_finite_prices_are_rejected(self):
        rows=analysis.normalize([{'name':'Bad','price':'NaN','currency':'USD','status':'available'}],Path('fixture.json'))
        self.assertIsNone(rows[0]['price'])
        self.assertEqual(rows[0]['status'],'invalid_price')

    def test_boolean_prices_are_rejected(self):
        rows=analysis.normalize([{'name':'Bad','price':True,'currency':'USD','status':'available'}],Path('fixture.json'))
        self.assertIsNone(rows[0]['price'])
        self.assertEqual(rows[0]['status'],'invalid_price')

    def test_price_key_includes_unit_and_variant(self):
        base={'name':'GPU','variant':'H100','currency':'USD','unit':'per hour'}
        self.assertNotEqual(analysis.key(base),analysis.key({**base,'unit':'per month'}))
        self.assertNotEqual(analysis.key(base),analysis.key({**base,'variant':'A100'}))

if __name__=='__main__':
    unittest.main()
