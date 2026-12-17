import unittest
from decimal import Decimal
from live import NativeAdapter, ROUTES, plan_batches

class NativeAdapterTests(unittest.TestCase):
    def setUp(self):
        self.record={"entity":"supplyShipments","uid":"S1","body":{"uid":"S1","actualTimeOfArrival":"2026-12-11T09:00:00","deliveredDateTime":"2026-12-11T09:00:00"}}
        self.adapter=NativeAdapter("http://127.0.0.1:52774","SC","fixture","fixture",[self.record])
    def test_paths_and_target_guard(self):
        self.assertEqual(ROUTES["BOM"],"billofmaterials")
        self.assertEqual(ROUTES["demandPlan"],"demandplans")
        self.assertEqual(ROUTES["productInventory"],"productinventories")
        self.assertEqual(self.adapter.data_path("supplyShipments","a/b"),"/api/SC/scdata/v1/supplyshipments/a%2Fb")
        with self.assertRaises(ValueError):
            NativeAdapter("http://example.org","SC","fixture","fixture",[])
    def test_budget_preserves_receipt_batch_identity(self):
        rows={"A":list(range(3)),"B":list(range(8))}
        prefix=list(plan_batches(rows,["A","B"],3,5))
        expanded=list(plan_batches(rows,["A","B"],3,11))
        self.assertEqual(prefix,expanded[:1])
        self.assertEqual(sum(len(x[2]) for x in expanded),11)
        self.assertEqual([x[1] for x in expanded if x[0]=="B"],[0,3,6])
    def test_time_equivalence(self):
        row={"UID":"S1","ACTUALTIMEOFARRIVAL":"2026-12-11 09:00:00.000","deliveredDateTime":"2026-12-11T04:00:00-05:00"}
        self.assertEqual(self.adapter.normalize("supplyShipments","S1",row),self.record["body"])
    def test_missing_fields_not_fabricated(self):
        self.assertEqual(self.adapter.normalize("supplyShipments","S1",{"uid":"S1"}),{"uid":"S1"})
    def test_sql_is_parameterized_and_independent(self):
        seen=[]
        self.adapter.sql=lambda query,params: seen.append((query,params)) or [self.record["body"]]
        self.assertEqual(self.adapter.sql_read("supplyShipments","S1"),self.record["body"])
        self.assertIn("WHERE uid=?",seen[0][0])
        self.assertEqual(seen[0][1],["S1"])

if __name__=="__main__":
    unittest.main()
