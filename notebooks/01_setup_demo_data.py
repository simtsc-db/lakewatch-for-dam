# Databricks notebook source
# MAGIC %md
# MAGIC # Set up demo data
# MAGIC
# MAGIC Creates three sensitive tables with synthetic Singapore-style records in the demo schema and tags them as
# MAGIC sensitive, from [`sql/02_poc_data.sql`](../sql/02_poc_data.sql). The NRIC-shaped IDs have deliberately invalid
# MAGIC check letters, so none can be a real person's NRIC.
# MAGIC
# MAGIC Safe to re-run: it replaces the tables. Set the widgets above to match `terraform.tfvars`, then **Run all**.

# COMMAND ----------

# MAGIC %run ./config

# COMMAND ----------

text = render((REPO / "sql" / "02_poc_data.sql").read_text())
body = "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("--"))
for statement in [s.strip().rstrip(";") for s in body.split(";\n") if s.strip()]:
    sql(statement, check=True)
    print("OK ", statement.splitlines()[0][:100])

# COMMAND ----------

counts = rows(" UNION ALL ".join(
    f"SELECT '{t}', count(*) FROM {DEMO_SCHEMA}.{t}" for t in ("citizen_profiles", "medical_records", "taxpayer_records")))
display(spark.createDataFrame(counts, "table string, rows string"))
display(spark.createDataFrame(rows(f"""
    SELECT 'table' AS level, table_name, tag_name, tag_value FROM system.information_schema.table_tags
    WHERE catalog_name = '{CATALOG}' AND schema_name = '{DEMO_SCHEMA.split('.')[1]}'
    UNION ALL
    SELECT 'column', concat(table_name, '.', column_name), tag_name, tag_value FROM system.information_schema.column_tags
    WHERE catalog_name = '{CATALOG}' AND schema_name = '{DEMO_SCHEMA.split('.')[1]}'"""),
    "level string, object string, tag string, value string"))
