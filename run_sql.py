"""Run a .sql file statement by statement on the warehouse (split on ';' at line end).

${placeholders} are filled from terraform.tfvars (see dam_config.py).
usage: run_sql.py sql/02_poc_data.sql
"""
import sys
from dam_config import render, sql

for path in sys.argv[1:]:
    text = "\n".join(l for l in render(open(path).read()).splitlines() if not l.lstrip().startswith("--"))
    for stmt in [s.strip() for s in text.split(";\n") if s.strip()]:
        r = sql(stmt.rstrip(";"))
        state = r["status"]["state"]
        print(f"{state:9} {stmt.splitlines()[0][:90]}")
        if state != "SUCCEEDED":
            print("   ", r["status"].get("error", {}).get("message", "")[:500]); sys.exit(1)
