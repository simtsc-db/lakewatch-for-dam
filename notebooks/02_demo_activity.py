# Databricks notebook source
# MAGIC %md
# MAGIC # Generate demo activity
# MAGIC
# MAGIC Pick a **scenario** (and an **argument** where needed), then **Run all**. Activity runs on the SQL warehouse as
# MAGIC **you**, so the alerts name you. Alerts appear 20–70 minutes later (see `RUNBOOK.md` for timing).
# MAGIC
# MAGIC | Scenario | Rule | Argument | New alert when you vary |
# MAGIC |---|---|---|---|
# MAGIC | `profiling` | 3 · Profiling: 6 lookups of one NRIC | Nth NRIC (default 3) | the NRIC |
# MAGIC | `failed` | 4 · Failed access: 3 reads of tables that don't exist | | the clock hour |
# MAGIC | `first-time` | 5 · First-time access: creates and reads 2 new tagged tables | table suffix, e.g. a date | the suffix |
# MAGIC | `sensitive-reads` | 1 · After hours (run 20:00–07:00 agency time), and the read half of 8 · Data export | | the hour |
# MAGIC | `baseline` | 2 · High volume: prints how many queries you need this hour | | |
# MAGIC | `burst` | 2 · High volume: runs N trivial queries | N (from `baseline`) | the clock hour |
# MAGIC | `cleanup` | drops the `first-time` tables | table suffix | |
# MAGIC
# MAGIC Rule 8 also needs a **Download** of a query result in the SQL editor after `sensitive-reads`.

# COMMAND ----------

# MAGIC %run ./config

# COMMAND ----------

dbutils.widgets.dropdown("scenario", "profiling",
                         ["profiling", "failed", "first-time", "sensitive-reads", "baseline", "burst", "cleanup"],
                         "Scenario")
dbutils.widgets.text("argument", "", "Argument")
scenario = dbutils.widgets.get("scenario")
arg = dbutils.widgets.get("argument").strip()
tag_key, tag_value = TEMPLATE_VARS["sensitive_tag_key"], TEMPLATE_VARS["sensitive_tag_value"]
query_history = f"{CATALOG}.{TEMPLATE_VARS['datasources_schema']}.dbx_query_history"

# COMMAND ----------

if scenario == "profiling":
    n = int(arg or 3)
    nric = rows(f"SELECT nric FROM {DEMO_SCHEMA}.citizen_profiles ORDER BY nric LIMIT 1 OFFSET {n - 1}")[0][0]
    for i in range(6):  # the NRIC must be a literal in the SQL text; vary the text so no lookup hits the result cache
        sql(f"SELECT full_name, address, {i} AS attempt FROM {DEMO_SCHEMA}.citizen_profiles WHERE nric = '{nric}'")
    print(f"6 lookups of {nric[0]}****{nric[-4:]} in {DEMO_SCHEMA}.citizen_profiles")

elif scenario == "failed":
    for table in (f"{CATALOG}.restricted_demo.payroll", f"{CATALOG}.restricted_demo.citizen_master",
                  f"{DEMO_SCHEMA}.secret_ledger"):
        sql(f"SELECT * FROM {table}")  # expected to fail: TABLE_OR_VIEW_NOT_FOUND
    print("3 denied reads")

elif scenario == "first-time":
    if not arg:
        raise ValueError("Set argument to a new table suffix, e.g. today's date (1125).")
    for x in ("a", "b"):
        sql(f"CREATE OR REPLACE TABLE {DEMO_SCHEMA}.demo_{arg}_{x} AS "
            f"SELECT nric, full_name FROM {DEMO_SCHEMA}.citizen_profiles LIMIT 50", check=True)
        sql(f"ALTER TABLE {DEMO_SCHEMA}.demo_{arg}_{x} SET TAGS ('{tag_key}' = '{tag_value}')", check=True)
    for x in ("a", "b"):
        sql(f"SELECT * FROM {DEMO_SCHEMA}.demo_{arg}_{x} LIMIT 10")
    print(f"created and read {DEMO_SCHEMA}.demo_{arg}_a and _b")

elif scenario == "sensitive-reads":
    for table in ("citizen_profiles", "medical_records", "taxpayer_records"):
        sql(f"SELECT count(*) FROM {DEMO_SCHEMA}.{table}")
    print("read 3 sensitive tables")

elif scenario == "baseline":
    me = rows("SELECT current_user()")[0][0]
    avg, hours, needed = rows(f"""
        WITH h AS (SELECT date_trunc('HOUR', start_time) AS hr, count(*) AS n FROM {query_history}
                   WHERE executed_by = current_user() AND start_time >= current_date() - INTERVAL 30 DAYS
                     AND start_time < current_date() GROUP BY 1)
        SELECT round(avg(n), 1), count(*), greatest(50, CAST(floor(coalesce(avg(n), 0) * 5) AS INT) + 1) FROM h""")[0]
    print(f"{me}: baseline {avg} queries per active hour over {hours} active hours "
          f"-> run burst with at least {needed} in one clock hour")

elif scenario == "burst":
    count = int(arg or 60)
    for i in range(count):
        sql(f"SELECT {i} AS n")
    print(f"ran {count} queries")

elif scenario == "cleanup":
    if not arg:
        raise ValueError("Set argument to the table suffix used for first-time.")
    for x in ("a", "b"):
        sql(f"DROP TABLE IF EXISTS {DEMO_SCHEMA}.demo_{arg}_{x}", check=True)
    print("dropped")
