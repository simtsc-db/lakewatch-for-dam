# Runbook: showcasing the 8 DAM detections

Your Lakewatch workspace (from `terraform.tfvars`), app **Lakewatch**. Names below assume the defaults
(catalog `lakewatch`, demo schema `dam_poc`, tag `dam_classification = sensitive_high`).
Sensitive demo data from `sql/02_poc_data.sql`: `lakewatch.dam_poc.citizen_profiles`, `medical_records`,
`taxpayer_records` (synthetic NRIC-shaped IDs with invalid check letters; `taxpayer_records` tagged only on a column).

## How timing works (read this first)

Alerts are **not instant**. An action becomes an alert in three hops:

| Hop | Delay |
|---|---|
| System table (`query.history` minutes; `access.audit` ~15–60 min; `table_lineage` can be > 1 h) | minutes to 1 h+ |
| Lakewatch datasource ingestion | every 15 min |
| Rule run | hourly at **:05** (looks back 4 h) |

In the PoC, alerts landed **20–70 minutes** after the activity. So plan the demo in two parts:

1. **Generate activity 2–3 hours before the meeting** (Part A), so the alerts are waiting in the queue.
2. **In the meeting**, do one or two actions live (profiling and failed access are fastest), show the raw events
   arriving in Lakewatch **Query**, and prove the logic immediately with a dry run of the rule SQL
   (notebook `03_test_rule`). Check the queue again at the end of the meeting.

Deduplication (24 h) means repeating an identical action does not create a second alert. Each step below says
what to vary.

## Prerequisites (once)

Everything below runs in the Databricks workspace; nothing is needed on your laptop.

1. Add this repository as a **Git folder**: Workspace → **Create** → **Git folder**, paste the repo URL.
2. Open `notebooks/01_setup_demo_data`, attach **serverless** compute, check the widgets (SQL warehouse,
   catalog, schemas and tag must match `terraform.tfvars`), and **Run all**. This creates the synthetic
   sensitive tables.

The notebooks send their SQL to the SQL warehouse as you, so the activity lands in `system.query.history`
exactly like queries typed in the SQL editor.

Pre-flight, the day before:
- **Detection rules** page: all 8 `dam_*` rules **Active**, latest run succeeded.
- **Datasources** page: `dbx_audit`, `dbx_query_history`, `dbx_table_lineage` ingesting, no errors.
- The SQL warehouse from `terraform.tfvars` starts.
- Open a SQL editor tab on that warehouse for the live steps.

## Part A: before the meeting (T-3 h)

Run each block in the **SQL editor** as yourself, or use notebook `notebooks/02_demo_activity`: pick the
**scenario** and **argument** widgets shown, then **Run all**.

### Rule 3 · Profiling (fires reliably)
Look up the **same NRIC 5+ times in one day**. Use an NRIC you have not used today:
```sql
SELECT nric FROM lakewatch.dam_poc.citizen_profiles ORDER BY nric LIMIT 1 OFFSET 2;   -- pick this NRIC
SELECT full_name, address, 1 AS attempt FROM lakewatch.dam_poc.citizen_profiles WHERE nric = '<NRIC>';
-- run 5 more times, changing the attempt number each time (avoids the result cache)
```
Notebook: scenario `profiling`, argument `3` (use 4, 5, … for later demos).
Expect: **"Repeated lookups of one record in lakewatch.dam_poc.citizen_profiles"**, NRIC masked as `S****123A`.

### Rule 4 · Failed access (fires reliably)
Two or more **denied or not-visible** reads in one clock hour:
```sql
SELECT * FROM lakewatch.restricted_demo.payroll;          -- does not exist
SELECT * FROM lakewatch.restricted_demo.citizen_master;   -- does not exist
```
Notebook: scenario `failed`. A new clock hour gives a new alert.
Expect: **"Repeated denied data access"**, evidence quotes the first error.
Talking point: Unity Catalog reports objects you can't see as `TABLE_OR_VIEW_NOT_FOUND`, so probing is caught too.

### Rule 5 · First-time access
Two sensitive tables read **for the first time in 90 days** on one day. If you have already read the three demo
tables, create two new tagged ones (use a new suffix each demo, e.g. the date):
notebook scenario `first-time`, argument `1125`
(creates and reads `lakewatch.dam_poc.demo_1125_a` / `_b`, tagged `sensitive_high`). Lineage is the slowest
source: allow 2 h. Expect: **"First-time access to sensitive tables"**.
Talking point: the agency only tagged the table; no rule change was needed to cover it.

### Rule 8 · Data export
Read a sensitive table, then **download** the result:
1. SQL editor: `SELECT * FROM lakewatch.dam_poc.medical_records LIMIT 100;`
2. Results pane → **Download** → CSV.

Each download is a separate alert. Expect: **"Data export by … (Agency A)"**, evidence
`download… after reading lakewatch.dam_poc.medical_records`.
Don't demo the "always fire" path (creating a Delta Share or external location) in a shared workspace.

### Rule 1 · After hours
Fires only for reads between **20:00 and 07:00 in the agency's timezone** (from `agencies` in `terraform.tfvars`).
- **Recommended:** the evening before (after 20:00 local), run notebook scenario `sensitive-reads` or
  `SELECT count(*)` on the three tables. One alert per table and local hour.
- **Live in daytime (optional):** temporarily set the agency's `timezone` in `terraform.tfvars` to one where it
  is currently night (e.g. `America/New_York` during Singapore office hours), `./tf apply`, read the tables, and
  revert after. This also shows that timezones are per agency. It re-labels the last 4 h of reads, so expect
  extra after-hours alerts.

### Rule 2 · High volume
Queries in one clock hour must reach **max(50, 5 × your own average per active hour over 30 days)**. If you
built the setup with this user, your baseline is likely high, so check first:
- Notebook scenario `baseline`: prints the number of queries you need this hour.
- Notebook scenario `burst`, argument `600`: the number printed plus a margin, all in one clock hour.
Each query takes about a second, so a burst of several hundred takes about 10 minutes; start it in the first half
of a clock hour. This is also the talking point: the baseline is per user,
which is why a heavy user isn't flagged for normal work, while for a typical agency analyst 50 queries in an
hour is enough.

### Rule 6 · Dormant account and Rule 7 · Unusual location (need history)
These can't be produced on demand:
- **Dormant:** needs an account that has been idle **30+ days** and then comes back. To demo it in a pilot,
  sign in once now with a test user and again after 30 days.
- **Unusual location:** needs **7+ active days** of sign-ins, then a sign-in from a **new public /24**. You may
  already qualify: sign in to the workspace in an incognito window **from a different network** (phone
  hotspot) ahead of the meeting. Office/home VPNs that share an egress range won't count.

For both, show the rule page and the SQL logic, and the dry run below.

## Part B: in the meeting (about 15 minutes)

1. **Story (1 min).** The 8 DAM detections, running natively on Databricks audit data: no agents, no separate DAM.
2. **Datasources (2 min).** Lakewatch → **Datasources**: three feeds every 15 min. Open `dbx_query_history` →
   recent events.
3. **Live action (2 min).** In the SQL editor, run the **profiling** lookups (new NRIC) and the two **failed** reads.
4. **Events arrive (2 min).** Lakewatch → **Query**:
   ```sql
   SELECT start_time, executed_by, execution_status, left(statement_text, 80) AS stmt
   FROM lakewatch.datasources.dbx_query_history
   WHERE executed_by = current_user() ORDER BY start_time DESC LIMIT 20
   ```
   Query history usually shows up within 15–30 min; if it isn't there yet, use the rows from Part A.
5. **Prove the logic instantly (2 min).** Open notebook `notebooks/03_test_rule`, select `dam_profiling` and
   `dam_failed_access` in the **rules** widget, **Run all**; then `dam_data_export` and `dam_first_time_access`
   with **window** `24h`. This runs the deployed rule SQL now and shows the signals the next hourly run will raise. It runs as you, not
   the service principal.
6. **Alert queue (4 min).** Lakewatch → **Alerts**, filter **Detection rule**:
   - Open the profiling alert → **Signals** tab → evidence (masked NRIC, table, agency).
   - Show severity, state, assignee and **Classification**; **Triage with Genie**.
   - Open the rule link: SQL, hourly schedule, run-as service principal, MITRE mapping.
7. **Content Library (1 min).** Lakewatch → **Content library**, filter **Databricks**: the published Databricks audit rules, and which are imported.
   Show any configuration-change alert. These rules run every 12 h, so don't trigger them live, and don't
   toggle security settings in a shared workspace.
8. **Zscaler ZPA (1 min).** Lakewatch → **Parsers**, search **Zscaler**: 4 ZPA and 3 ZIA built-in parsers.
   Open ZPA User Activity: `Username` and `ClientPublicIP` are tagged as observables, which is what joins ZPA sessions
   to DAM alerts.
9. **Close.** Revisit **Alerts** for anything that landed during the meeting.

## Cheat sheet

| # | Rule | Do this | Vary to get a new alert | Lead time |
|---|---|---|---|---|
| 1 | After hours | read a tagged table 20:00–07:00 SGT | another local hour or table | ~1–2 h |
| 2 | High volume | queries in one hour ≥ `baseline` output | another hour | ~30 min |
| 3 | Profiling | same NRIC 5× in a day | another NRIC | ~30 min |
| 4 | Failed access | 2 denied/not-found reads in an hour | another hour | ~30 min |
| 5 | First-time access | read 2 newly tagged tables | new table suffix | ~1–2 h |
| 6 | Dormant account | sign in after 30+ days idle | (not live) | n/a |
| 7 | Unusual location | sign in from a new public /24 | another network | ~1 h |
| 8 | Data export | read a tagged table, then download results | each download | ~1–2 h |

## Afterwards

- Drop demo tables: notebook scenario `cleanup`, argument `1125`.
- Revert any timezone change in `terraform.tfvars` and `./tf apply`.
- Optionally set demo alerts' **Classification** to a test/benign value and close them, so the queue stays meaningful.
