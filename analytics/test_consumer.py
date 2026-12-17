import json
import unittest
from consumer import supplier_projection
class ConsumerTests(unittest.TestCase):
    def test_native_projection(self):
        def fetch(path):
            if "scdata" in path:return 200,json.dumps([{"uid":"S1","name":"One"}]).encode()
            return 200,json.dumps({"kpiName":"HRSupplierOnTime","expandDimension":"supplier","values":[{"label":"One","value":50,"details":{"rawValue":1,"baseValue":2}}]}).encode()
        rows=supplier_projection(fetch)["suppliers"]
        self.assertEqual(rows[0]["supplierId"],"S1")
        self.assertEqual(rows[0]["onTimePct"],50)
    def test_empty_fails_closed(self):
        with self.assertRaises(RuntimeError):supplier_projection(lambda path:(200,b"[]"))
if __name__=="__main__": unittest.main()
