# Task 2: next-expiring eligible lot API

`GET /api/hr/expiry/next-lot/{productId}?asOf=YYYY-MM-DD[ HH:MM:SS]&locationId=...`

- Source: `SC_Data.ProductInventory` (SCO data model), namespace `SC`.
- Eligible lot: `quantity > 0` and `expirationDate >= asOf + 21 days`. Earliest eligible lot wins (ties by `uid`).
- `asOf` default: `2026-12-11 00:00:00` (contest "today"). `locationId` is optional.
- Lot id = `uid`. CrunchCo data has no `lotNumber`.
- Responses: 200 with `lot`, 404 if no eligible lot, 400 for a bad `asOf`. Password auth.

```sh
expiry/install.sh                                   # load class into SC, create web app /api/hr/expiry
curl -u superuser:SYS http://localhost:52773/api/hr/expiry/next-lot/PART004
python3 expiry/check.py /path/to/sc-developer-contest-setup/dataset/productInventory.csv   # compare with CSV-based FEFO calc
```

Decisions: issue #8.
