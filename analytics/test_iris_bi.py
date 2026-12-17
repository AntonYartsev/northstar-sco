import io,json,unittest
from unittest.mock import patch
from iris_bi import IrisBI,mdx_cells,mdx_table

class Response:
    def __init__(self,body): self.body=body
    def __enter__(self): return self
    def __exit__(self,*a): pass
    def read(self): return json.dumps(self.body).encode()

class IrisBITests(unittest.TestCase):
    def test_mdx_posts_to_deepsee_and_preserves_values(self):
        body={"Info":{"Error":"","Cube":"SupplyShipmentCube","QueryID":"q1"},"Result":{"CellData":[{"ValueLogical":994,"ValueFormatted":"994"},{"ValueLogical":1667,"ValueFormatted":"1,667"}]}}
        seen={}
        def fake(req,timeout):
            seen["url"]=req.full_url; seen["method"]=req.method; seen["data"]=json.loads(req.data); seen["accept"]=req.headers["Accept"]
            return Response(body)
        with patch("iris_bi.urlopen",fake):
            doc=IrisBI("http://sco", "SC", "user", "secret").mdx("SELECT x FROM [SupplyShipmentCube]")
        rows,info=mdx_cells(doc)
        self.assertEqual(seen["url"],"http://sco/api/deepsee/v3/SC/Data/MDXExecute")
        self.assertEqual(seen["method"],"POST")
        self.assertEqual(seen["accept"],"application/json")
        self.assertEqual(seen["data"]["MDX"],"SELECT x FROM [SupplyShipmentCube]")
        self.assertEqual([r["value"] for r in rows],[994,1667])
        self.assertEqual(info["Cube"],"SupplyShipmentCube")

    def test_dashboard_catalogue_is_read_only_get(self):
        seen={}
        def fake(req,timeout):
            seen["method"]=req.method; seen["url"]=req.full_url
            return Response({"Info":{"Error":""},"Result":[]})
        with patch("iris_bi.urlopen",fake):
            IrisBI("http://sco","SC","u","p").dashboards()
        self.assertEqual(seen["method"],"GET")
        self.assertTrue(seen["url"].endswith("/Info/Dashboards"))

    def test_iris_error_fails_closed(self):
        with patch("iris_bi.urlopen",lambda *a,**k:Response({"Info":{"Error":{"ErrorCode":1}}})):
            with self.assertRaises(RuntimeError): IrisBI("http://sco","SC","u","p").cubes()

    def test_mdx_table_uses_axis_captions_row_major(self):
        doc={"Result":{"Axes":[
            {"Tuples":[{"Members":[{"Name":"Early"}]},{"Members":[{"Name":"Late"}]}]},
            {"Tuples":[{"Members":[{"Name":"SUP-A"}]},{"Members":[{"Name":"SUP-B"}]}]}],
            "CellData":[{"ValueLogical":1},{"ValueLogical":2},{"ValueLogical":3},{"ValueLogical":4}]}}
        self.assertEqual(mdx_table(doc),[{"":"SUP-A","Early":1,"Late":2},{"":"SUP-B","Early":3,"Late":4}])

    def test_mdx_table_without_axes_is_one_value(self):
        self.assertEqual(mdx_table({"Result":{"CellData":[{"ValueLogical":1777}]}}),[{"":"","Value":1777}])

    def test_mdx_table_prefers_iris_formatting(self):
        doc={"Result":{"CellData":[{"ValueLogical":0.25,"ValueFormatted":"25%"}]}}
        self.assertEqual(mdx_table(doc),[{"":"","Value":"25%"}])

if __name__=="__main__": unittest.main()
