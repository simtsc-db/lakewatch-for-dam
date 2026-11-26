"""Shared settings for the helper scripts, read from terraform.tfvars so Terraform and the scripts agree.

Environment variables override the file:
  DATABRICKS_CONFIG_PROFILE  CLI profile          (tfvars: profile)
  DAM_WAREHOUSE_ID           SQL warehouse        (tfvars: warehouse_id)
  DAM_CATALOG                Lakewatch catalog    (tfvars: catalog, default "lakewatch")
  DAM_DEMO_SCHEMA            schema for demo data (default "dam_poc")
  DAM_TFVARS                 path of the tfvars file (default ./terraform.tfvars)
"""
import json
import os
import re
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent

# Defaults mirror variables.tf.
DEFAULTS = {
    "catalog": "lakewatch",
    "schemas.dam": "dam",
    "schemas.content": "rules",
    "schemas.datasources": "datasources",
    "schemas.enrichments": "enrichments",
    "sensitive_tag.key": "dam_classification",
    "sensitive_tag.value": "sensitive_high",
}


def _read_tfvars(path: Path) -> dict:
    """Minimal HCL reader: top-level `key = "value"` and one level of `block = { key = "value" }`."""
    out, block = {}, None
    if not path.exists():
        return out
    for raw in path.read_text().splitlines():
        line = raw.split("#", 1)[0].strip()
        m = re.match(r'^(\w+)\s*=\s*\{\s*$', line)
        if m:
            block = m.group(1)
            continue
        if line.startswith("}"):
            block = None
            continue
        m = re.match(r'^(\w+)\s*=\s*"([^"]*)"', line)
        if m:
            out[f"{block}.{m.group(1)}" if block else m.group(1)] = m.group(2)
    return out


_vars = {**DEFAULTS, **_read_tfvars(Path(os.environ.get("DAM_TFVARS", HERE / "terraform.tfvars")))}

PROFILE = os.environ.get("DATABRICKS_CONFIG_PROFILE") or _vars.get("profile", "DEFAULT")
WAREHOUSE = os.environ.get("DAM_WAREHOUSE_ID") or _vars.get("warehouse_id")
CATALOG = os.environ.get("DAM_CATALOG") or _vars["catalog"]
DEMO_SCHEMA = f"{CATALOG}.{os.environ.get('DAM_DEMO_SCHEMA', 'dam_poc')}"

if not WAREHOUSE:
    raise SystemExit("No SQL warehouse: set warehouse_id in terraform.tfvars or DAM_WAREHOUSE_ID.")

TEMPLATE_VARS = {
    "catalog": CATALOG,
    "dam_schema": _vars["schemas.dam"],
    "content_schema": _vars["schemas.content"],
    "datasources_schema": _vars["schemas.datasources"],
    "enrichments_schema": _vars["schemas.enrichments"],
    "sensitive_tag_key": _vars["sensitive_tag.key"],
    "sensitive_tag_value": _vars["sensitive_tag.value"],
    "warehouse_id": WAREHOUSE,
    "demo_schema": DEMO_SCHEMA,
}


def render(text: str) -> str:
    """Fills ${name} placeholders the way Terraform's templatefile() does for these files."""
    def sub(m: re.Match) -> str:
        if m.group(1) not in TEMPLATE_VARS:
            raise KeyError(f"unknown template variable ${{{m.group(1)}}}")
        return TEMPLATE_VARS[m.group(1)]
    return re.sub(r"\$\{(\w+)\}", sub, text)


def sql(statement: str, wait: str = "50s") -> dict:
    """Runs one statement on the warehouse through the Databricks CLI."""
    body = {"statement": statement, "warehouse_id": WAREHOUSE, "wait_timeout": wait, "format": "JSON_ARRAY"}
    out = subprocess.run(["databricks", "-p", PROFILE, "api", "post", "/api/2.0/sql/statements",
                          "--json", json.dumps(body)], capture_output=True, text=True, check=True).stdout
    return json.loads(out)
