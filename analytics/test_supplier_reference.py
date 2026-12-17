import unittest
from supplier_reference import project_native

class ProjectionTests(unittest.TestCase):
    def test_projection_and_missing(self):
        suppliers=[{"supplierId":"S1","supplierName":"One"},{"supplierId":"S2","supplierName":"Two"}]
        native={"kpiName":"HRSupplierOnTime","expandDimension":"supplier","values":[{"label":"One","value":50,"details":{"rawValue":1,"baseValue":2}}]}
        rows=project_native(native,suppliers)
        self.assertEqual(rows[0]["supplierId"],"S1")
        self.assertEqual(rows[0]["onTimePct"],50)
        self.assertIsNone(rows[1]["onTimePct"])
    def test_observed_native_ceiling_contract(self):
        native={"kpiName":"HRSupplierOnTime","expandDimension":"supplier","values":[{"label":"One","value":68,"details":{"rawValue":185,"baseValue":276}}]}
        row=project_native(native,[{"supplierId":"S1","supplierName":"One"}])[0]
        self.assertEqual(row["onTimePct"],68)
        self.assertAlmostEqual(row["preciseOnTimePct"],67.028986,6)
        native["values"][0]["value"]=69
        with self.assertRaises(ValueError): project_native(native,[{"supplierId":"S1","supplierName":"One"}])
    def test_inconsistent_data_fails_closed(self):
        suppliers=[{"supplierId":"S1","supplierName":"One"}]
        native={"kpiName":"HRSupplierOnTime","expandDimension":"supplier","values":[{"label":"One","value":90,"details":{"rawValue":1,"baseValue":2}}]}
        with self.assertRaises(ValueError): project_native(native,suppliers)
    def test_name_collision(self):
        with self.assertRaises(ValueError):
            project_native({},[{"supplierId":"S1","supplierName":"One"},{"supplierId":"S2","supplierName":"One"}])
if __name__=="__main__": unittest.main()
