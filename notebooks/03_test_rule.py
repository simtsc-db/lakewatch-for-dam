# Databricks notebook source
# MAGIC %md
# MAGIC # Dry-run detection rules
# MAGIC
# MAGIC Runs the deployed rules' SQL **now**, for one window, and shows the signals the next scheduled run would raise.
# MAGIC `IN_TIMERANGE(...)` and `TIMERANGE_NOW()` are replaced by literal timestamps.
# MAGIC
# MAGIC - **rules**: one or more rule files from `rules/` (and `rules/content/` if you keep Content Library copies there)
# MAGIC - **now** (UTC, optional): end of the window, e.g. `2026-01-01T17:00:00`; default is the current time
# MAGIC - **window** (optional): e.g. `4h`, `24h`; default is the rule's 1h cadence plus its `extend_lookback`
# MAGIC
# MAGIC Runs as you, not the rules' service principal, so you see tables you can access.

# COMMAND ----------

# MAGIC %pip install --quiet pyyaml

# COMMAND ----------

# MAGIC %run ./config

# COMMAND ----------

import re
from datetime import datetime, timedelta, timezone

import pandas as pd
import yaml

rule_files = sorted(str(p.relative_to(REPO)) for p in (REPO / "rules").rglob("*.yaml"))
dbutils.widgets.multiselect("rules", "rules/dam_profiling.yaml", rule_files, "Rules")
dbutils.widgets.text("now", "", "Now (UTC, optional)")
dbutils.widgets.text("window", "", "Window (optional)")


def duration(text: str) -> timedelta:
    parts = dict((u, int(n)) for n, u in re.findall(r"(\d+)([dhms])", text))
    return timedelta(days=parts.get("d", 0), hours=parts.get("h", 0), minutes=parts.get("m", 0),
                     seconds=parts.get("s", 0))


def localize(query: str, now: datetime, window: timedelta) -> str:
    fmt = lambda t: f"TIMESTAMP'{t.strftime('%Y-%m-%d %H:%M:%S')}'"
    query = re.sub(r"IN_TIMERANGE\(([^()]+)\)",
                   lambda m: f"({m.group(1)} >= {fmt(now - window)} AND {m.group(1)} < {fmt(now)})", query)
    return query.replace("TIMERANGE_NOW()", fmt(now))


now_text = dbutils.widgets.get("now").strip()
now = datetime.fromisoformat(now_text) if now_text else datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0)

# COMMAND ----------

for path in [p for p in dbutils.widgets.get("rules").split(",") if p]:
    rule = yaml.safe_load(render((REPO / path).read_text()))
    window_text = dbutils.widgets.get("window").strip()
    window = duration(window_text) if window_text else timedelta(hours=1) + duration(rule["timerange"]["extend_lookback"])
    response = sql(localize(rule["batch"]["sql"]["query"], now, window))
    print(f"== {rule['rule_name']}: {response.status.state.value} [{now - window} .. {now}) UTC")
    if response.status.state.value != "SUCCEEDED":
        continue
    data = (response.result.data_array if response.result else None) or []
    if data:
        display(pd.DataFrame(data, columns=columns(response)))
    else:
        print("   no signals")
