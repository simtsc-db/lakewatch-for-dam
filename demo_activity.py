"""Generate activity for a live DAM demo, one rule at a time, as the CLI user.
Settings come from terraform.tfvars (see dam_config.py).

usage:
  demo_activity.py baseline                 # high-volume threshold you need to beat this hour
  demo_activity.py sensitive-reads          # rule 1 (after 20:00 local) and the 'read' half of rule 8
  demo_activity.py first-time SUFFIX        # rule 5: creates + reads 2 new tagged tables demo_<SUFFIX>_a/_b
  demo_activity.py profiling [N]            # rule 3: 6 lookups of the Nth citizen's NRIC (default N=3)
  demo_activity.py failed                   # rule 4: 3 reads of tables that do not exist / are not visible
  demo_activity.py burst COUNT              # rule 2: COUNT trivial queries in this clock hour
  demo_activity.py cleanup SUFFIX           # drops the demo_<SUFFIX>_* tables
"""
import sys
from dam_config import CATALOG, DEMO_SCHEMA as SCHEMA, TEMPLATE_VARS, sql as _run

TAG_KEY, TAG_VALUE = TEMPLATE_VARS["sensitive_tag_key"], TEMPLATE_VARS["sensitive_tag_value"]

def sql(stmt: str) -> dict:
    r = _run(stmt, wait="30s")
    state = r["status"]["state"]
    if state != "SUCCEEDED":
        print(f"  {state}: {stmt[:70]} -> {r['status'].get('error', {}).get('message', '')[:120]}")
    return r

def rows(stmt: str) -> list:
    return sql(stmt).get("result", {}).get("data_array", []) or []

if len(sys.argv) < 2: sys.exit(__doc__)
cmd, args = sys.argv[1], sys.argv[2:]
if cmd == "baseline":
    me = rows("SELECT current_user()")[0][0]
    r = rows(f"""
      WITH h AS (SELECT date_trunc('HOUR', start_time) hr, count(*) n FROM {CATALOG}.{TEMPLATE_VARS["datasources_schema"]}.dbx_query_history
                 WHERE executed_by = '{me}' AND start_time >= current_date() - INTERVAL 30 DAYS
                   AND start_time < current_date() GROUP BY 1)
      SELECT round(avg(n), 1), count(*), greatest(50, CAST(floor(coalesce(avg(n), 0) * 5) AS INT) + 1) FROM h""")[0]
    print(f"{me}: baseline {r[0]} queries per active hour over {r[1]} active hours -> need {r[2]} queries in one clock hour")
elif cmd == "sensitive-reads":
    for t in ("citizen_profiles", "medical_records", "taxpayer_records"):
        sql(f"SELECT count(*) FROM {SCHEMA}.{t}")
    print("read 3 sensitive tables")
elif cmd == "first-time":
    s = args[0]
    for x in ("a", "b"):
        sql(f"CREATE OR REPLACE TABLE {SCHEMA}.demo_{s}_{x} AS SELECT nric, full_name FROM {SCHEMA}.citizen_profiles LIMIT 50")
        sql(f"ALTER TABLE {SCHEMA}.demo_{s}_{x} SET TAGS ('{TAG_KEY}' = '{TAG_VALUE}')")
    for x in ("a", "b"):
        sql(f"SELECT * FROM {SCHEMA}.demo_{s}_{x} LIMIT 10")
    print(f"created and read {SCHEMA}.demo_{s}_a and _b")
elif cmd == "profiling":
    n = int(args[0]) if args else 3
    nric = rows(f"SELECT nric FROM {SCHEMA}.citizen_profiles ORDER BY nric LIMIT 1 OFFSET {n - 1}")[0][0]
    for i in range(6):  # vary the text so no lookup is served from the result cache
        sql(f"SELECT full_name, address, {i} AS attempt FROM {SCHEMA}.citizen_profiles WHERE nric = '{nric}'")
    print(f"6 lookups of {nric[0]}****{nric[-4:]}")
elif cmd == "failed":
    for t in (f"{CATALOG}.restricted_demo.payroll", f"{CATALOG}.restricted_demo.citizen_master", f"{SCHEMA}.secret_ledger"):
        sql(f"SELECT * FROM {t}")
elif cmd == "burst":
    for i in range(int(args[0])):
        sql(f"SELECT {i} AS n")
    print(f"ran {args[0]} queries")
elif cmd == "cleanup":
    for x in ("a", "b"):
        sql(f"DROP TABLE IF EXISTS {SCHEMA}.demo_{args[0]}_{x}")
    print("dropped")
else:
    sys.exit(__doc__)
