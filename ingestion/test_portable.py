import json
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

from portable import canonical_json, map_row, reconcile_batch


class MockAdapter:
    identity = "isolated-test-target"

    def __init__(self):
        self.records = {}
        self.posts = 0
        self.timeout_after_post = False
        self.read_error = False

    def get(self, entity, uid):
        if self.read_error:
            raise TimeoutError("read timed out")
        return self.records.get((entity, uid))

    def post(self, entity, body):
        self.posts += 1
        self.records[(entity, body["uid"])] = body.copy()
        if self.timeout_after_post:
            raise TimeoutError("uncertain response")

    def sql_read(self, entity, uid):
        return self.records.get((entity, uid))


class PortableTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.receipt = Path(self.temp.name) / "receipt.json"
        self.adapter = MockAdapter()
        self.record = map_row("carriers", {"ID": "C1", "Name": "UPS", "Type": "Common", "Status": "Active"})

    def tearDown(self):
        self.temp.cleanup()

    def run_batch(self, **kwargs):
        return reconcile_batch([self.record], self.adapter, self.receipt, source_id="sha256:fixture",
                               target_id=self.adapter.identity, **kwargs)

    def test_quote_coordinates_and_preserved_unmapped(self):
        loc = map_row("locations", {"ID":"L", "Name":"N", "Type":"W", "Status":"Active", "Street":"S", "City":"C", "State":"PA", "Country":"USA", "Zip":"1", "Coordinates":"40.264070, -76.795410"})
        self.assertEqual(loc["body"]["longitude"], "-76.795410")
        product = map_row("products", {"ID":"P", "Name":"N", "Type":"Product", "Brand":"B", "Category":"C", "Family":"F", "ImageUrl":"example"})
        self.assertEqual(product["provenance"]["source_fields"]["ImageUrl"], "example")
        self.assertNotIn("ImageUrl", product["body"])

    def test_threshold_mapping_and_provenance(self):
        row = {"id":"L_P","LocationId":"L","ProductId":"P","UpperThreshold":"2430","LowerThreshold":"700"}
        record = map_row("inventoryThresholds", row)
        self.assertEqual(record["body"]["quantityUom"], "Each")
        self.assertEqual(record["body"]["quantityLowerThreshold"], Decimal("700"))
        self.assertIn("inferred", record["provenance"]["assumption"])
        row["LowerThreshold"]="2500"
        with self.assertRaisesRegex(ValueError,"threshold range"):
            map_row("inventoryThresholds",row)

    def test_shipment_arrival_alias_preserves_unknown(self):
        from portable import CONTRACT
        spec=CONTRACT["entities"]["supplyShipments"]
        row={k:"" for k in spec["map"]}
        row.update(ID="S1",DeliveryDate="2026-12-11 09:00:00")
        body=map_row("supplyShipments",row)["body"]
        self.assertEqual(body["actualTimeOfArrival"],body["deliveredDateTime"])
        row["DeliveryDate"]=""
        self.assertNotIn("actualTimeOfArrival",map_row("supplyShipments",row)["body"])

    def test_decimal_is_json_number_without_binary_rounding(self):
        encoded = canonical_json({"amount": Decimal("123456789.019")})
        self.assertEqual(encoded, '{"amount":123456789.019}')
        self.assertEqual(json.loads(encoded, parse_float=Decimal)["amount"], Decimal("123456789.019"))

    def test_order_value_rounded_to_model_scale(self):
        from portable import CONTRACT
        spec = CONTRACT["entities"]["salesOrders"]
        row = {k: "" for k in [*spec["map"], *spec.get("preserve", [])]}
        row.update(ID="SO1", OrderValue="124.97999999999999")
        self.assertEqual(map_row("salesOrders", row)["body"]["orderValue"], Decimal("124.98"))
        row["OrderValue"] = "5"
        five = map_row("salesOrders", row)["body"]["orderValue"]
        self.assertEqual(five, Decimal("5.00"))
        self.assertEqual(str(five), "5.00")
        po_row = {k: "" for k in CONTRACT["entities"]["purchaseOrders"]["map"]}
        po_row.update(ID="PO1", OrderValue="124.97999999999999")
        self.assertEqual(map_row("purchaseOrders", po_row)["body"]["orderValue"], Decimal("124.98"))

    def test_no_write_by_default_and_resume_after_success(self):
        self.run_batch()
        self.assertEqual(self.adapter.posts, 0)
        self.run_batch(allow_write=True)
        self.run_batch(allow_write=True)
        self.assertEqual(self.adapter.posts, 1)

    def test_ambiguous_write_stops_resume_even_if_server_committed(self):
        self.adapter.timeout_after_post = True
        with self.assertRaises(TimeoutError):
            self.run_batch(allow_write=True)
        with self.assertRaisesRegex(RuntimeError, "unresolved"):
            self.run_batch(allow_write=True)
        self.assertEqual(self.adapter.posts, 1)

    def test_mismatch_or_missing_prior_success_stops(self):
        self.run_batch(allow_write=True)
        self.adapter.records.clear()
        with self.assertRaisesRegex(RuntimeError, "now absent"):
            self.run_batch(allow_write=True)
        self.assertEqual(self.adapter.posts, 1)

    def test_rest_absence_with_sql_presence_never_posts(self):
        self.adapter.sql_read=lambda entity,uid:self.record["body"]
        with self.assertRaisesRegex(RuntimeError,"REST absence disagrees"):
            self.run_batch(allow_write=True)
        self.assertEqual(self.adapter.posts,0)
    def test_existing_conflict_and_read_timeout_never_post(self):
        self.adapter.records[("carriers", "C1")] = {"uid":"C1", "name":"different"}
        with self.assertRaisesRegex(RuntimeError, "differs"):
            self.run_batch(allow_write=True)
        self.assertEqual(self.adapter.posts, 0)
        self.receipt.unlink()
        self.adapter.read_error = True
        with self.assertRaises(TimeoutError):
            self.run_batch(allow_write=True)
        self.assertEqual(self.adapter.posts, 0)


if __name__ == "__main__":
    unittest.main()
