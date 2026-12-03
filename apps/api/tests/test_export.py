"""Canonical JSON export (ARCH-88): schema, determinism, units, check results, tenant isolation."""

import json
import re
from typing import Any

import pytest
from fastapi.testclient import TestClient

from archmind.exports.project_json import SCHEMA_PATH, canonical, sha256
from tests.test_api import BRIEF, org_admin

PY_TYPES = {
    "object": dict,
    "array": list,
    "string": str,
    "number": (int, float),
    "integer": int,
    "boolean": bool,
    "null": type(None),
}


def validate(value: Any, schema: dict[str, Any], root: dict[str, Any], path: str = "$") -> None:
    """The small part of JSON Schema the export schema uses (the jsonschema package is not in the
    lockfile): $ref, type, const, enum, pattern, required, properties, additionalProperties, items,
    minItems."""
    if "$ref" in schema:
        node: Any = root
        for part in schema["$ref"].removeprefix("#/").split("/"):
            node = node[part]
        return validate(value, node, root, path)
    if "const" in schema:
        assert value == schema["const"], f"{path}: expected {schema['const']!r}, got {value!r}"
    if "enum" in schema:
        assert value in schema["enum"], f"{path}: {value!r} not in {schema['enum']}"
    if "type" in schema:
        kinds = schema["type"] if isinstance(schema["type"], list) else [schema["type"]]
        ok = any(
            isinstance(value, PY_TYPES[k]) and not (k in ("number", "integer") and isinstance(value, bool))
            for k in kinds
        )
        assert ok, f"{path}: {value!r} is not {kinds}"
    if isinstance(value, str) and "pattern" in schema:
        assert re.search(schema["pattern"], value), f"{path}: {value!r} does not match {schema['pattern']}"
    if isinstance(value, dict):
        for k in schema.get("required", []):
            assert k in value, f"{path}: missing {k}"
        props = schema.get("properties", {})
        if schema.get("additionalProperties") is False:
            extra = set(value) - set(props)
            assert not extra, f"{path}: unexpected {sorted(extra)}"
        for k, sub in props.items():
            if k in value:
                validate(value[k], sub, root, f"{path}.{k}")
    if isinstance(value, list):
        assert len(value) >= schema.get("minItems", 0), f"{path}: too few items"
        if "items" in schema:
            for i, v in enumerate(value):
                validate(v, schema["items"], root, f"{path}[{i}]")


def project_with_brief(a: TestClient) -> str:
    pr = a.post("/api/v1/projects", json={"name": "Export me", "location": "Bengaluru"}).json()
    assert a.post(f"/api/v1/projects/{pr['id']}/briefs", json=BRIEF).status_code == 201
    return str(pr["id"])


def test_export_validates_against_schema_and_is_deterministic(client: TestClient) -> None:
    a, _ = org_admin(client)
    pid = project_with_brief(a)
    r1 = a.get(f"/api/v1/projects/{pid}/export.json")
    assert r1.status_code == 200 and r1.headers["content-type"] == "application/json"
    assert "attachment" in r1.headers["content-disposition"]
    assert a.get(f"/api/v1/projects/{pid}/export.json").content == r1.content  # same bytes every time
    doc = r1.json()
    schema = json.loads(SCHEMA_PATH.read_text())
    validate(doc, schema, schema)
    assert doc["schema_version"] == "1.0"
    assert doc["content_sha256"] == sha256(canonical(doc["content"]))
    assert "generated_at" not in r1.text and "created_at" not in r1.text  # no timestamps
    assert list(doc) == sorted(doc)  # stable key order


def test_export_content_states_pack_units_checks_and_estimate(client: TestClient) -> None:
    a, _ = org_admin(client)
    pid = project_with_brief(a)
    c = a.get(f"/api/v1/projects/{pid}/export.json").json()["content"]
    assert c["rule_pack"]["id"] == "generic-metric-v0" and c["rule_pack"]["version"]
    assert c["units"] == {"area": "m2", "length": "m", "volume": "m3"}
    opts = c["briefs"][0]["options"]
    assert len(opts) == 3
    o = opts[0]
    detail = a.get(f"/api/v1/options/{o['id']}").json()
    assert o["checks"] == detail["checks"]  # pass / fail / unknown exactly as the app shows them
    assert o["estimate"]["total"] == detail["estimate"]["total"]
    assert o["score"] == detail["layout"]["score"]["total"]
    assert all(line["unit"] for line in o["quantities"]["lines"])


def test_schema_keeps_unknown_as_its_own_result() -> None:
    schema = json.loads(SCHEMA_PATH.read_text())
    check_schema = schema["$defs"]["check"]
    check = {
        "rule_id": "x",
        "subject": "s",
        "result": "unknown",
        "measured": 1.0,
        "limit": None,
        "unit": "m",
        "rule_status": "",
    }
    validate(check, check_schema, schema)
    with pytest.raises(AssertionError):
        validate({**check, "result": "maybe"}, check_schema, schema)


def test_export_of_other_tenant_project_is_404(client: TestClient) -> None:
    a, _ = org_admin(client)
    b, _ = org_admin(client)
    pid = project_with_brief(a)
    r = b.get(f"/api/v1/projects/{pid}/export.json")
    assert r.status_code == 404 and r.json() == {"detail": "project not found"}
    assert client.get(f"/api/v1/projects/{pid}/export.json").status_code == 401
