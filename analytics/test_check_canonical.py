import unittest
from check_canonical import compare
class CanonicalTests(unittest.TestCase):
    def inputs(self):
        oracle={"asOf":"2026-12-11","suppliers":[{"supplierId":"S","onTime":1,"eligible":3,"onTimePct":33.333333}]}
        native={"source":"native SCO Business KPI","asOf":None,"suppliers":[{"supplierId":"S","supplierName":"One","onTime":1,"eligible":3,"onTimePct":34,"preciseOnTimePct":33.333333}]}
        return native,oracle
    def test_counts(self):
        native,oracle=self.inputs()
        self.assertEqual(compare(native,oracle)["eligible"],3)
    def test_mismatch(self):
        native,oracle=self.inputs()
        oracle["suppliers"][0]["eligible"]=4
        with self.assertRaises(ValueError):compare(native,oracle)
    def test_partial(self):
        native,oracle=self.inputs()
        oracle["suppliers"].append({"supplierId":"T","onTime":0,"eligible":1,"onTimePct":0})
        with self.assertRaises(ValueError):compare(native,oracle)
