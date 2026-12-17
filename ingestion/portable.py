"""Offline contest crosswalk and fail-closed adapter protocol; standard library only.

No runtime is contacted by the command-line entry point. Live execution is an
explicit owner-approved boundary: inject an adapter into reconcile_batch.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import json
import os
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path
from typing import Protocol

HERE = Path(__file__).resolve().parent
CONTRACT = json.loads((HERE / "contracts.json").read_text(encoding="utf-8"))
EVIDENCE = HERE.parent / "research" / "sco-capability-census"


def read_dataset(folder: Path) -> tuple[dict, dict]:
    """Read every declared CSV, validate shape, identities and relationships."""
    rows, manifest, errors = {}, {}, []
    pinned = json.loads((EVIDENCE / "dataset-manifest.json").read_text(encoding="utf-8-sig"))
    expected_files = {Path(x["path"]).name: x for x in pinned["files"]}
    if pinned["revision"] != CONTRACT["source_revision"]:
        raise ValueError("manifest revision differs from mapping contract")
    for filename, expected_file in expected_files.items():
        raw = (folder / filename).read_bytes()
        if hashlib.sha256(raw).hexdigest() != expected_file["sha256"]:
            raise ValueError(f"{filename}: source hash differs from pinned dataset")
        with (folder / filename).open(encoding="utf-8-sig", newline="") as stream:
            reader = csv.DictReader(stream, strict=True)
            if reader.fieldnames != expected_file["columns"]:
                raise ValueError(f"{filename}: source columns differ from pinned manifest")
            if sum(1 for _ in reader) != expected_file["rows"]:
                raise ValueError(f"{filename}: source row count differs from pinned manifest")
    model = json.loads((EVIDENCE / "E1_04_MODEL_CONTRACTS.json").read_text(encoding="utf-8-sig"))
    objects = {obj["objectName"]: obj for obj in model["objects"]}
    for name, spec in CONTRACT["entities"].items():
        path = folder / (name + ".csv")
        raw = path.read_bytes()
        with path.open(encoding="utf-8-sig", newline="") as stream:
            reader = csv.DictReader(stream, strict=True)
            headers = reader.fieldnames or []
            expected = set(spec["map"]) | set(spec.get("preserve", []))
            if "coordinates" in spec:
                expected.add(spec["coordinates"])
            if len(headers) != len(set(headers)) or set(headers) != expected:
                raise ValueError(f"{name}: unexpected or duplicate CSV headers")
            items = list(reader)
            if any(None in row or any(value is None for value in row.values()) for row in items):
                raise ValueError(f"{name}: invalid CSV row width")
        ids = [row[spec["id"]] for row in items]
        if any(not uid for uid in ids) or len(ids) != len(set(ids)):
            raise ValueError(f"{name}: blank or duplicate source UID")
        rows[name] = items
        manifest[name] = {"file": path.name, "sha256": hashlib.sha256(raw).hexdigest(), "rows": len(items)}
        if len(items) != expected_files[path.name]["rows"]:
            raise ValueError(f"{name}: row count differs from pinned dataset")
        attributes = {a["name"]: a for a in objects[spec["class"]]["attributes"]}
        mapped = set(spec["map"].values()) | set(spec.get("constants", {})) | set(spec.get("derived", {})) | ({"latitude", "longitude"} if "coordinates" in spec else set())
        if not mapped <= attributes.keys():
            raise ValueError(f"{name}: mapped properties not in installed model: {mapped - attributes.keys()}")
        if any(a.get("required") and a["name"] not in mapped for a in attributes.values()):
            raise ValueError(f"{name}: required model property not mapped")
        for dst, origin in spec.get("derived", {}).items():
            if origin not in attributes or attributes[dst]["dataType"] != attributes[origin]["dataType"]:
                raise ValueError(f"{name}: derived field {dst} disagrees with model {origin}")
        for src, dst in spec["map"].items():
            kind = ("Numeric" if src in spec.get("decimal", []) + spec.get("integer", []) else
                    "Boolean" if src in spec.get("boolean", []) else
                    "DateTime" if src in spec.get("datetime", []) else "String")
            if attributes[dst]["dataType"] != kind:
                raise ValueError(f"{name}: {src} conversion disagrees with model {dst}")
    idsets = {name: {r[CONTRACT["entities"][name]["id"]] for r in items} for name, items in rows.items()}
    for name, items in rows.items():
        spec = CONTRACT["entities"][name]
        for row in items:
            for field, parent in spec.get("references", {}).items():
                if row[field] and row[field] not in idsets[parent]:
                    errors.append(f"{name}/{row[spec['id']]}: {field} missing parent {parent}/{row[field]}")
            for field in spec.get("required", []):
                if not row[field]:
                    errors.append(f"{name}/{row[spec['id']]}: required {field} empty")
            # Validate conversions even when caller only requests a manifest.
            record = map_row(name, row)
            attributes = {a["name"]: a for a in objects[spec["class"]]["attributes"]}
            for field, value in record["body"].items():
                limit = attributes[field].get("maxLength")
                if isinstance(value, str) and limit and len(value) > int(limit):
                    errors.append(f"{name}/{record['uid']}: {field} exceeds maxLength")
            for field, attribute in attributes.items():
                if attribute.get("required") and field not in record["body"]:
                    errors.append(f"{name}/{record['uid']}: required target {field} absent")
    # A shipment line's order and product must agree with its referenced
    # order line, beyond each foreign key independently existing.
    for shipment, order_lines in (("salesShipmentLines", "salesOrderLines"),
                                  ("supplyShipmentLines", "purchaseOrderLines")):
        parents = {r["ID"]: r for r in rows[order_lines]}
        for row in rows[shipment]:
            parent = parents.get(row["OrderLineId"])
            if parent and (parent["OrderId"] != row["OrderId"] or parent["ProductId"] != row["ProductId"]):
                errors.append(f"{shipment}/{row['ID']}: order-line relationship inconsistent")
    if errors:
        raise ValueError("relationship/required validation failed: " + "; ".join(errors[:20]))
    return rows, manifest


def map_row(name: str, row: dict) -> dict:
    spec = CONTRACT["entities"][name]
    payload = dict(spec.get("constants", {}))
    for src, target in spec["map"].items():
        value = row[src]
        if value == "":
            continue  # retain absence; never convert missing to zero
        if src in spec.get("decimal", []):
            try:
                value = Decimal(value)
                if not value.is_finite():
                    raise ValueError("non-finite decimal")
                if src in spec.get("scale", {}):
                    # SCO stores Numeric(scale) rounded, so send the stored value.
                    scale = spec["scale"][src]
                    value = value.quantize(Decimal(1).scaleb(-scale), rounding=ROUND_HALF_UP)
            except InvalidOperation as exc:
                raise ValueError(f"{name}: invalid decimal in {src}") from exc
        elif src in spec.get("integer", []):
            value = int(value)
        elif src in spec.get("boolean", []):
            if value.upper() not in ("YES", "NO", "TRUE", "FALSE"):
                raise ValueError(f"{name}: invalid boolean in {src}")
            value = value.upper() in ("YES", "TRUE")
        elif src in spec.get("datetime", []):
            # SCO documents timezone-free ISO datetime as UTC. Runtime acceptance
            # remains unqualified; normalization is explicit and testable.
            try:
                parsed = dt.datetime.fromisoformat(value)
            except ValueError as exc:
                raise ValueError(f"{name}: invalid datetime in {src}") from exc
            value = parsed.isoformat(timespec="seconds")
        payload[target] = value
    for dst, origin in spec.get("derived", {}).items():
        if origin in payload:
            payload[dst] = payload[origin]
    if name == "inventoryThresholds":
        if not (0 <= payload["quantityLowerThreshold"] <= payload["quantityUpperThreshold"]):
            raise ValueError("invalid inventory threshold range")
    if "coordinates" in spec:
        parts = row[spec["coordinates"]].split(",")
        if len(parts) != 2:
            raise ValueError(f"{name}: invalid coordinate pair")
        lat, lon = [p.strip() for p in parts]
        if not (-90 <= Decimal(lat) <= 90 and -180 <= Decimal(lon) <= 180):
            raise ValueError(f"{name}: coordinates outside valid bounds")
        payload.update(latitude=lat, longitude=lon)
    return {"entity": name, "class": spec["class"], "uid": payload["uid"], "body": payload,
            "provenance": {"source_fields": {k: row[k] for k in spec.get("preserve", [])}, **({"assumption": spec["assumption"]} if "assumption" in spec else {})}}


def canonical_json(value) -> str:
    """Emit JSON numeric decimals without binary floating point conversion."""
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, dict):
        return "{" + ",".join(json.dumps(str(k), ensure_ascii=False) + ":" + canonical_json(v)
                              for k, v in sorted(value.items())) + "}"
    if isinstance(value, (list, tuple)):
        return "[" + ",".join(canonical_json(v) for v in value) + "]"
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


class Adapter(Protocol):
    """A separately supplied runtime adapter; GET/POST must time out on their own.

    get returns None only for a confirmed 404; errors/timeouts MUST raise. post
    must raise on any non-success or uncertain result. sql_read must query the
    same target independently and return its mapped properties.
    """
    identity: str
    def get(self, entity: str, uid: str) -> dict | None: ...
    def post(self, entity: str, body: dict) -> None: ...
    def sql_read(self, entity: str, uid: str) -> dict | None: ...


def equivalent(expected: dict, actual: dict | None) -> bool:
    if actual is None:
        return False
    for key, value in expected.items():
        if key not in actual:
            return False
        other = actual[key]
        if isinstance(value, Decimal):
            try:
                if Decimal(str(other)) != value:
                    return False
            except InvalidOperation:
                return False
        elif type(value) is not type(other) or value != other:
            return False
    return True


def save_receipt(path: Path, receipt: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(canonical_json(receipt) + "\n", encoding="utf-8")
    os.replace(temporary, path)


def reconcile_batch(records: list[dict], adapter: Adapter, receipt_path: Path, *,
                    source_id: str, target_id: str, limit: int = 10, allow_write: bool = False) -> dict:
    """Reconcile bounded rows with incremental durable state and SQL readback.

    A started POST is persisted before dispatch. Any interrupted or ambiguous
    POST blocks resume, including a process crash after server-side success.
    The owner must independently reconcile and deliberately resolve that state.
    """
    if not source_id or not target_id or target_id != adapter.identity:
        raise ValueError("explicit matching source/target identity required")
    if limit < 1 or limit > 100 or len(records) > limit:
        raise ValueError("batch limit must be 1..100 and cover all records")
    digest = hashlib.sha256(canonical_json(records).encode()).hexdigest()
    if receipt_path.exists():
        receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
        if (receipt["source"], receipt["target"], receipt["batch_sha256"]) != (source_id, target_id, digest):
            raise ValueError("receipt source, target or batch changed")
        if any(x["status"] in ("POST_STARTED", "AMBIGUOUS", "CONFLICT") for x in receipt["items"].values()):
            raise RuntimeError("unresolved write or conflict: reconcile manually before resuming")
    else:
        receipt = {"source": source_id, "target": target_id, "batch_sha256": digest, "items": {}}
        save_receipt(receipt_path, receipt)
    for record in records:
        key = record["entity"] + "/" + record["uid"]
        previously_verified = key in receipt["items"] and receipt["items"][key]["status"] in ("MATCHED", "CREATED")
        try:
            actual = adapter.get(record["entity"], record["uid"])
        except Exception as exc:
            receipt["items"][key] = {"status": "READ_ERROR", "reason": type(exc).__name__}
            save_receipt(receipt_path, receipt)
            raise
        if actual is not None:
            if not equivalent(record["body"], actual):
                receipt["items"][key] = {"status": "CONFLICT"}
                save_receipt(receipt_path, receipt)
                raise RuntimeError(f"{key}: existing record differs")
            if not equivalent(record["body"], adapter.sql_read(record["entity"], record["uid"])):
                receipt["items"][key] = {"status": "CONFLICT"}
                save_receipt(receipt_path, receipt)
                raise RuntimeError(f"{key}: independent SQL mismatch")
            receipt["items"][key] = {"status": "MATCHED"}
            save_receipt(receipt_path, receipt)
            continue
        if previously_verified:
            receipt["items"][key] = {"status": "CONFLICT"}
            save_receipt(receipt_path, receipt)
            raise RuntimeError(f"{key}: previously verified record is now absent")
        # A 404 alone is not sufficient proof of absence: wrong UID routes or
        # inconsistent target state must never lead to a duplicate POST.
        if adapter.sql_read(record["entity"], record["uid"]) is not None:
            receipt["items"][key] = {"status": "CONFLICT"}
            save_receipt(receipt_path, receipt)
            raise RuntimeError(f"{key}: REST absence disagrees with independent SQL")
        if not allow_write:
            receipt["items"][key] = {"status": "ABSENT"}
            save_receipt(receipt_path, receipt)
            continue
        receipt["items"][key] = {"status": "POST_STARTED"}
        save_receipt(receipt_path, receipt)
        try:
            adapter.post(record["entity"], record["body"])
            if not equivalent(record["body"], adapter.get(record["entity"], record["uid"])):
                raise RuntimeError("GET mismatch")
            if not equivalent(record["body"], adapter.sql_read(record["entity"], record["uid"])):
                raise RuntimeError("SQL mismatch")
        except Exception as exc:
            receipt["items"][key] = {"status": "AMBIGUOUS", "reason": type(exc).__name__}
            save_receipt(receipt_path, receipt)
            raise
        receipt["items"][key] = {"status": "CREATED"}
        save_receipt(receipt_path, receipt)
    return receipt


def main() -> None:
    parser = argparse.ArgumentParser(description="Validate and map the contest dataset offline")
    parser.add_argument("dataset", type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    rows, manifest = read_dataset(args.dataset)
    output = {"source_revision": CONTRACT["source_revision"], "mode": "OFFLINE_ONLY",
              "contract_version": CONTRACT["version"], "manifest": manifest,
              "deferred": CONTRACT["deferred"], "records": [map_row(name, row)
                  for name in CONTRACT["order"] for row in rows[name]]}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(canonical_json(output) + "\n", encoding="utf-8")
    print(json.dumps({"mode": "OFFLINE_ONLY", "records": len(output["records"]), "manifest": manifest,
                      "deferred": CONTRACT["deferred"]}, sort_keys=True))


if __name__ == "__main__":
    main()
