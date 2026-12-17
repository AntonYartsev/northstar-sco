"""Minimal read-only InterSystems IRIS BI REST client for the Streamlit companion."""
from base64 import b64encode
import json
from urllib.parse import quote
from urllib.request import Request, urlopen

class IrisBI:
    def __init__(self, origin, namespace, user, password, timeout=30):
        self.base = origin.rstrip("/") + "/api/deepsee/v3/" + quote(namespace, safe="")
        self.auth = "Basic " + b64encode(f"{user}:{password}".encode()).decode()
        self.timeout = timeout

    def _request(self, path, payload=None):
        data = None if payload is None else json.dumps(payload).encode()
        req = Request(
            self.base + "/" + path.lstrip("/"),
            data=data,
            method="GET" if payload is None else "POST",
            headers={
                "Authorization": self.auth,
                "Accept": "application/json",
                **({"Content-Type": "application/json"} if data is not None else {}),
            },
        )
        with urlopen(req, timeout=self.timeout) as response:
            body = json.loads(response.read().decode("utf-8"))
        info = body.get("Info", {})
        if info.get("Error"):
            raise RuntimeError("IRIS BI request failed")
        return body

    def cubes(self):
        return self._request("Info/Cubes")

    def dashboards(self):
        return self._request("Info/Dashboards")

    def dashboard(self, name):
        return self._request("Data/GetDashboard/" + quote(name, safe="/"))

    def mdx(self, query):
        if not query or not query.strip():
            raise ValueError("MDX query required")
        return self._request("Data/MDXExecute", {"MDX": query, "WAIT": 1, "TIMEOUT": self.timeout})

def mdx_cells(document):
    """Expose IRIS BI result cells without re-computing BI values."""
    info = document.get("Info", {})
    cells = document.get("Result", {}).get("CellData", [])
    return [
        {"cell": i + 1, "value": c.get("ValueLogical"), "formatted": c.get("ValueFormatted")}
        for i, c in enumerate(cells)
    ], info

def _captions(axis):
    return [" / ".join(m.get("Name", "") for m in t.get("Members", [])) for t in axis.get("Tuples", [])]

def mdx_table(document):
    """Lay out IRIS BI cells as rows x columns with the axis captions IRIS BI returned."""
    result = document.get("Result", {})
    axes = result.get("Axes", [])
    cells = result.get("CellData", [])
    columns = _captions(axes[0]) if axes else ["Value"]
    rows = _captions(axes[1]) if len(axes) > 1 else [""]
    table = []
    for r, caption in enumerate(rows):
        row = {"": caption}
        for c, column in enumerate(columns):
            i = r * len(columns) + c
            cell = cells[i] if i < len(cells) else {}
            row[column] = cell.get("ValueFormatted") or cell.get("ValueLogical")
        table.append(row)
    return table
