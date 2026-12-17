"""Compare HR.ExpiryAPI with an independent FEFO calc over the CrunchCo CSV.
Usage: python3 expiry/check.py <path to CrunchCo/productInventory.csv>
Env: SCO_BASE_URL or SCO_URL (default http://localhost:52773), SCO_AUTH user:pass or SCO_USER/SCO_PASS (default superuser/SYS), SCO_TIMEOUT (default 10 s)."""
import base64, csv, json, os, sys, urllib.error, urllib.parse, urllib.request
from datetime import datetime, timedelta

URL = (os.environ.get("SCO_BASE_URL") or os.environ.get("SCO_URL", "http://localhost:52773")).rstrip("/") + "/api/hr/expiry/next-lot/"
AUTH = "Basic " + base64.b64encode((os.environ.get("SCO_AUTH") or f"{os.environ.get('SCO_USER','superuser')}:{os.environ.get('SCO_PASS','SYS')}").encode()).decode()
TIMEOUT = float(os.environ.get("SCO_TIMEOUT", "10"))  # seconds per request
if len(sys.argv) != 2:
    sys.exit(__doc__)
rows = list(csv.DictReader(open(sys.argv[1])))

def expected(pid, as_of):
    cutoff = (datetime.fromisoformat(as_of) + timedelta(days=21)).isoformat(" ")
    ok = [r for r in rows if r["ProductId"] == pid and float(r["Quantity"]) > 0 and r["ExpirationDate"] >= cutoff]
    return min(ok, key=lambda r: (r["ExpirationDate"], r["id"]))["id"] if ok else None

def call(pid, as_of=None):
    q = "?" + urllib.parse.urlencode({"asOf": as_of}) if as_of else ""
    req = urllib.request.Request(URL + pid + q, headers={"Authorization": AUTH})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r: st, raw = r.status, r.read()
    except urllib.error.HTTPError as e: st, raw = e.code, e.read()
    except OSError as e: return None, {"transport": repr(e)}  # refused/timeout/DNS -> matches nothing, FAIL
    try: return st, json.loads(raw)
    except ValueError: return st, None

def matches_expected(st, body, want):
    """200 with lot `want`, or 404 with the API's own "no eligible lot" body when want is None."""
    if st != (200 if want is not None else 404) or not isinstance(body, dict): return False
    if want is not None: return isinstance(body.get("lot"), dict) and body["lot"].get("lotId") == want
    return body.get("error") == "no eligible lot" and "lot" not in body

# offline guards: a server error or a missing route must never pass
assert matches_expected(200, {"lot": {"lotId": "L1"}}, "L1")
assert matches_expected(404, {"error": "no eligible lot"}, None)
assert not matches_expected(500, {"error": "db down"}, None)
assert not matches_expected(404, None, None)
assert not matches_expected(500, {"lot": {"lotId": "L1"}}, "L1")
assert not matches_expected(200, {"lot": {"lotId": "L2"}}, "L1")
assert not matches_expected(None, {"transport": "timeout"}, None)

fails = 0
def check(name, ok, got):
    global fails
    fails += not ok
    print("PASS" if ok else "FAIL", name, got)

def check_lot(name, pid, as_of, want):
    st, body = call(pid, as_of)
    check(name, matches_expected(st, body, want), (st, body))

default = "2026-12-11 00:00:00"
for pid in sorted({r["ProductId"] for r in rows}):
    check_lot(pid, pid, None, expected(pid, default))
# boundary: PART004 lot expires 2027-01-01 11:05:00 -> eligible at cutoff, excluded 1 s later
for as_of in ["2026-12-11 11:05:00", "2026-12-11 11:05:01", "2026-12-20"]:
    check_lot(f"PART004 asOf={as_of}", "PART004", as_of, expected("PART004", as_of))
# zero-quantity lot (PART001, 2028-08-23) is next by date for this asOf and must be skipped
st, body = call("PART001", "2028-07-15")
check("PART001 skips qty 0", st == 200 and isinstance(body, dict) and body.get("lot", {}).get("expirationDate") == "2028-10-07 11:52:00", (st, body))
check_lot("unknown product -> 404", "NOPE", None, None)
check_lot("far future -> 404", "PART004", "2030-01-01", None)
st, body = call("PART004", "bad")
check("bad asOf -> 400", st == 400 and isinstance(body, dict) and body.get("error", "").startswith("asOf"), (st, body))
print("FAILED", fails) if fails else print("ALL PASS")
sys.exit(1 if fails else 0)
