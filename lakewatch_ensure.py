#!/usr/bin/env python3
"""Ensures Lakewatch resources the Terraform provider (v1.142) has no resource for: parsers and enrichments.

Terraform's `external` data source runs this with a JSON query on stdin and reads a flat JSON object of
strings from stdout. Each call is idempotent: it creates the resource when missing, adds a parser version
when the spec changed, and returns the identifiers the datasource and rule resources reference.
Because data sources are read during `plan`, a plan can create a parser or a new parser version.
"""
import json
import subprocess
import sys
import time
from typing import List, Optional
from urllib.parse import quote

BASE = "/api/2.0/lakewatch"


TRANSIENT = ("temporarily unavailable", "503", "Please retry")


def api(profile: str, method: str, path: str, body: Optional[dict] = None) -> dict:
    cmd = ["databricks", "-p", profile, "api", method, path]
    if body is not None:
        cmd += ["--json", json.dumps(body)]
    for attempt in range(5):
        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
        if res.returncode == 0:
            return json.loads(res.stdout or "{}")
        err = (res.stderr or res.stdout).strip()
        if not any(t in err for t in TRANSIENT) or attempt == 4:
            raise RuntimeError(f"{method.upper()} {path}: {err}")
        time.sleep(5 * (attempt + 1))


def list_all(profile: str, path: str, key: str) -> List[dict]:
    items, token = [], ""
    while True:
        sep = "&" if "?" in path else "?"
        page = api(profile, "get", path + (f"{sep}page_token={quote(token)}" if token else ""))
        items += page.get(key, [])
        token = page.get("next_page_token", "")
        if not token:
            return items


def sql(profile: str, warehouse_id: str, statement: str, parameters: List[dict]) -> None:
    res = api(profile, "post", "/api/2.0/sql/statements",
              {"warehouse_id": warehouse_id, "statement": statement, "parameters": parameters,
               "wait_timeout": "50s"})
    state = res.get("status", {}).get("state")
    if state != "SUCCEEDED":
        raise RuntimeError(f"SQL {state}: {res.get('status', {}).get('error', {}).get('message')}")


def ensure_parser(q: dict) -> dict:
    profile, catalog, schema, name = q["profile"], q["catalog"], q["schema"], q["name"]
    spec = q["spec"]  # rendered by Terraform (templatefile)
    flt = quote(f'parser_name = "{name}"')
    found = [p for p in list_all(profile, f"{BASE}/parsers?catalog_name={catalog}&filter={flt}", "parsers")
             if p.get("schema_name") == schema and p.get("parser_name") == name]
    if not found:
        p = api(profile, "post", f"{BASE}/parsers",
                {"catalog_name": catalog, "schema_name": schema, "parser_name": name,
                 "description": q.get("description", ""), "spec": spec})
        p = api(profile, "get", f"{BASE}/{p['name']}")
    else:
        p = found[0]
        latest = api(profile, "get", f"{BASE}/{p['name']}/versions/{p['latest_version']}")
        if latest.get("spec", "").strip() != spec.strip():
            api(profile, "post", f"{BASE}/{p['name']}/versions", {"parser_version": {"spec": spec}})
            p = api(profile, "get", f"{BASE}/{p['name']}")
    return {"id": p["name"].split("/", 1)[1], "version": str(p["latest_version"])}


def ensure_enrichment(q: dict) -> dict:
    profile, catalog, schema, name = q["profile"], q["catalog"], q["schema"], q["name"]
    table = q["table"]  # catalog.schema.table
    rows = json.loads(q["rows"])
    # Replace the rows with the declared set so the table matches var.agencies exactly.
    values = ", ".join(
        f"(:w{i}, :a{i}, :t{i}, from_json(:e{i}, 'array<string>'))" for i in range(len(rows)))
    params = []
    for i, r in enumerate(rows):
        params += [{"name": f"w{i}", "value": r["workspace_id"]}, {"name": f"a{i}", "value": r["agency"]},
                   {"name": f"t{i}", "value": r["timezone"]},
                   {"name": f"e{i}", "value": json.dumps(r["admin_emails"])}]
    sql(profile, q["warehouse_id"],
        f"INSERT OVERWRITE IDENTIFIER(:tbl) SELECT * FROM VALUES {values} AS v(workspace_id, agency, timezone, admin_emails)",
        params + [{"name": "tbl", "value": table}])
    found = [e for e in list_all(profile, f"{BASE}/enrichments?catalog_name={catalog}&schema_name={schema}",
                                 "enrichments")
             if e.get("enrichment_name") == name]
    if found:
        e = found[0]
    else:
        tc, ts, tt = table.split(".")
        e = api(profile, "post", f"{BASE}/enrichments",
                {"catalog_name": catalog, "schema_name": schema, "enrichment_name": name,
                 "description": q.get("description", ""), "warehouse_id": q["warehouse_id"],
                 "existing_table": {"catalog_name": tc, "schema_name": ts, "table_name": tt},
                 "key_columns": [q["key_column"]], "match_type": "EXACT"})
    return {"id": e.get("enrichment_id", e["name"].split("/", 1)[1]), "rows": str(len(rows))}


def ensure_folder(q: dict) -> dict:
    """Registers a UC schema as a Lakewatch folder; enrichments must live in one."""
    profile, catalog, schema = q["profile"], q["catalog"], q["schema"]
    folders = list_all(profile, f"{BASE}/folders?catalog_name={catalog}", "folders")
    if not any(f.get("schema_name") == schema for f in folders):
        api(profile, "post", f"{BASE}/folders", {"catalog_name": catalog, "schema_name": schema})
    return {"schema": schema}


def main() -> None:
    q = json.load(sys.stdin)
    kind = q.pop("kind")
    try:
        out = {"parser": ensure_parser, "enrichment": ensure_enrichment, "folder": ensure_folder}[kind](q)
    except (RuntimeError, KeyError, OSError, json.JSONDecodeError) as exc:  # a Terraform diagnostic, not a traceback
        sys.stderr.write(f"lakewatch_ensure {kind} {q.get('name')}: {exc}\n")
        sys.exit(1)
    json.dump(out, sys.stdout)


if __name__ == "__main__":
    main()
