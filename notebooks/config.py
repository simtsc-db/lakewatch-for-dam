# Databricks notebook source
# MAGIC %md
# MAGIC # Shared settings
# MAGIC
# MAGIC Included by the other notebooks with `%run ./config`. It creates the widgets at the top of the notebook
# MAGIC (defaults match `variables.tf`) and defines:
# MAGIC
# MAGIC - `render(text)`: fills `${catalog}`, `${datasources_schema}`, ... in rule, parser and SQL files, like Terraform's `templatefile()`
# MAGIC - `sql(statement)` / `rows(statement)`: run one statement **on the SQL warehouse**, as you
# MAGIC
# MAGIC Statements go to the warehouse (not this notebook's compute) so they land in `system.query.history` with their
# MAGIC full text, which the DAM rules read.

# COMMAND ----------

import re
import time
from pathlib import Path

from databricks.sdk import WorkspaceClient
from databricks.sdk.service.sql import StatementState

w = WorkspaceClient()


def _default_warehouse() -> str:
    warehouses = list(w.warehouses.list())
    running = [x for x in warehouses if x.state and x.state.value == "RUNNING"]
    return (running or warehouses)[0].id if warehouses else ""


dbutils.widgets.text("warehouse_id", _default_warehouse(), "SQL warehouse ID")
dbutils.widgets.text("catalog", "lakewatch", "Lakewatch catalog")
dbutils.widgets.text("demo_schema", "dam_poc", "Demo data schema")
dbutils.widgets.text("datasources_schema", "datasources", "Datasources schema")
dbutils.widgets.text("enrichments_schema", "enrichments", "Enrichments schema")
dbutils.widgets.text("dam_schema", "dam", "DAM rules schema")
dbutils.widgets.text("content_schema", "rules", "Content Library rules schema")
dbutils.widgets.text("sensitive_tag_key", "dam_classification", "Sensitivity tag key")
dbutils.widgets.text("sensitive_tag_value", "sensitive_high", "Sensitivity tag value")

WAREHOUSE = dbutils.widgets.get("warehouse_id").strip()
CATALOG = dbutils.widgets.get("catalog").strip()
DEMO_SCHEMA = f"{CATALOG}.{dbutils.widgets.get('demo_schema').strip()}"
if not WAREHOUSE:
    raise ValueError("Set the warehouse_id widget to the SQL warehouse used in terraform.tfvars.")

TEMPLATE_VARS = {
    name: dbutils.widgets.get(name).strip()
    for name in ("catalog", "dam_schema", "content_schema", "datasources_schema", "enrichments_schema",
                 "sensitive_tag_key", "sensitive_tag_value")
}
TEMPLATE_VARS.update(warehouse_id=WAREHOUSE, demo_schema=DEMO_SCHEMA)

# The repository root: notebooks/ sits directly under it.
REPO = Path.cwd().parent
if not (REPO / "rules").is_dir():
    raise FileNotFoundError(f"Expected the repository root at {REPO}; open these notebooks from the repo's Git folder.")


def render(text: str) -> str:
    """Fills ${name} placeholders the way Terraform's templatefile() does for these files."""
    def sub(m: re.Match) -> str:
        if m.group(1) not in TEMPLATE_VARS:
            raise KeyError(f"unknown template variable ${{{m.group(1)}}}")
        return TEMPLATE_VARS[m.group(1)]
    return re.sub(r"\$\{(\w+)\}", sub, text)


def sql(statement: str, check: bool = False):
    """Runs one statement on the SQL warehouse and waits for it. Returns the statement response."""
    r = w.statement_execution.execute_statement(warehouse_id=WAREHOUSE, statement=statement, wait_timeout="50s")
    while r.status.state in (StatementState.PENDING, StatementState.RUNNING):
        time.sleep(2)
        r = w.statement_execution.get_statement(r.statement_id)
    if r.status.state != StatementState.SUCCEEDED:
        message = (r.status.error.message if r.status.error else "")[:300]
        if check:
            raise RuntimeError(f"{r.status.state.value}: {statement[:80]} -> {message}")
        print(f"  {r.status.state.value}: {statement[:70]} -> {message[:150]}")
    return r


def rows(statement: str) -> list:
    r = sql(statement, check=True)
    return (r.result.data_array if r.result else None) or []


def columns(response) -> list:
    return [c.name for c in response.manifest.schema.columns]


print(f"warehouse {WAREHOUSE}, catalog {CATALOG}, demo schema {DEMO_SCHEMA}, repo {REPO}")
