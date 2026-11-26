"""Run a rule's SQL directly for one window: IN_TIMERANGE/TIMERANGE_NOW replaced by literals.

usage: test_rule.py [--now 2026-01-01T17:00:00] [--window 4h] rules/dam_x.yaml ...
"""
import argparse, re
from datetime import datetime, timedelta, timezone
import yaml
from dam_config import render, sql as run

def duration(text: str) -> timedelta:
    parts = dict((u, int(n)) for n, u in re.findall(r"(\d+)([dhms])", text))
    return timedelta(days=parts.get("d", 0), hours=parts.get("h", 0), minutes=parts.get("m", 0), seconds=parts.get("s", 0))

def localize(sql: str, now: datetime, window: timedelta) -> str:
    fmt = lambda t: f"TIMESTAMP'{t.strftime('%Y-%m-%d %H:%M:%S')}'"
    sql = re.sub(r"IN_TIMERANGE\(([^()]+)\)", lambda m: f"({m.group(1)} >= {fmt(now - window)} AND {m.group(1)} < {fmt(now)})", sql)
    return sql.replace("TIMERANGE_NOW()", fmt(now))

ap = argparse.ArgumentParser()
ap.add_argument("--now", default=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S"))
ap.add_argument("--window", help="default: 1h cadence + the rule's extend_lookback")
ap.add_argument("files", nargs="+")
args = ap.parse_args()
now = datetime.fromisoformat(args.now)
for path in args.files:
    rule = yaml.safe_load(render(open(path).read()))
    window = duration(args.window) if args.window else timedelta(hours=1) + duration(rule["timerange"]["extend_lookback"])
    r = run(localize(rule["batch"]["sql"]["query"], now, window))
    state = r["status"]["state"]
    print(f"== {rule['rule_name']}: {state} [{now - window} .. {now})")
    if state != "SUCCEEDED":
        print("  ", r["status"].get("error", {}).get("message", "")[:700]); continue
    cols = [c["name"] for c in r["manifest"]["schema"]["columns"]]
    for row in r.get("result", {}).get("data_array", []) or []:
        print("  ", dict(zip(cols, row)))
