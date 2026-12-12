# Lakewatch for Database Activity Monitoring (DAM)

Eight Database Activity Monitoring detections built as [Databricks Lakewatch](https://docs.databricks.com/aws/en/lakewatch)
detection rules on Unity Catalog system tables, deployed with Terraform. Monitoring, triage and alert export happen
in the Lakewatch UI; there is no separate DAM product, agent or dashboard.

> Lakewatch is in Beta. This is a proof of concept, not a supported Databricks product.

## Data flow

```
system.access.audit, system.query.history, system.access.table_lineage
  → <catalog>.<datasources>.*_src views (monitored workspaces only; MAP columns flattened to JSON strings)
  → Lakewatch datasources dbx_audit / dbx_query_history / dbx_table_lineage (custom parsers, every 15 min)
  → parsed tables <catalog>.<datasources>.dbx_*                ┐
<catalog>.<enrichments>.agencies (Lakewatch enrichment)        ├→ 8 DAM rules (<catalog>.<dam>) → Lakewatch alerts
system.information_schema.table_tags / column_tags             ┘
```

Sensitivity tags are the one direct system-table read: Lakewatch does not accept `information_schema` as a
datasource source.

| # | Rule | Alert type | Datasource | Fires when |
|---|---|---|---|---|
| 1 | `dam_after_hours` | AFTER_HOURS | `dbx_table_lineage` | a sensitive table is read between 20:00 and 07:00 local time (one signal per user, table, local hour) |
| 2 | `dam_high_volume` | HIGH_VOLUME | `dbx_query_history` | a user's queries in a clock hour reach max(50, 5 × their average per active hour over the previous 30 days) |
| 3 | `dam_profiling` | PROFILING | `dbx_query_history` | the same NRIC/FIN is looked up 5 or more times in a sensitive table on one local day (ID masked) |
| 4 | `dam_failed_access` | FAILED_ACCESS | `dbx_query_history` + `dbx_audit` | 2 or more permission-denied queries or UC credential requests in a clock hour |
| 5 | `dam_first_time_access` | FIRST_TIME_ACCESS | `dbx_table_lineage` | 2 or more sensitive tables not read in the previous 90 days are first read on one local day |
| 6 | `dam_dormant_account` | DORMANT_ACCOUNT | `dbx_audit` | a user is active again after 30 days without activity |
| 7 | `dam_unusual_location` | UNUSUAL_IP | `dbx_audit` (sign-ins) | a sign-in comes from a public /24 (IPv6 /48) not used in 30 days, for users with 7+ active days |
| 8 | `dam_data_export` | DATA_EXPORT | `dbx_audit` + `dbx_table_lineage` | a download/export follows a sensitive read within 24 hours; external locations and Delta Sharing changes always fire |

Rules 1, 3, 5 and 8 only cover data carrying the sensitivity tag (`dam_classification = sensitive_high` by
default, on the table or any column). Data owners label their sensitive tables; unlabelled data is not scanned.

Every rule runs hourly (`0 5 * * * ?`) with `IN_TIMERANGE` plus a 3h `extend_lookback`, which covers system-table
latency and the 15-minute ingestion. Counting rules group activity into a bucket (clock hour or local day) and fire
with `count >= threshold` while the bucket has activity in the run's window. Their output is the same on every run
(first event time, the threshold rather than the live count), so Lakewatch's signal deduplication
(`deduplication_time_window: 24h`) turns overlapping runs into one alert. All rules output
`time, alert_type, user_name, agency, workspace_id, object_name, evidence` into `output.context`.

Rules from the Lakewatch Content Library can be managed alongside; see [`rules/content/`](rules/content/README.md).

## Configuration

Everything environment-specific lives in `terraform.tfvars` (gitignored); start from
[`terraform.tfvars.example`](terraform.tfvars.example).

| Variable | Default | What |
|---|---|---|
| `profile` | (required) | Databricks CLI profile of the Lakewatch workspace |
| `workspace_id` | (required) | Lakewatch workspace ID |
| `warehouse_id` | (required) | SQL warehouse for rules, views and the enrichment |
| `run_as_sp` | (required) | Application ID of the service principal datasources and rules run as |
| `agencies` | (required) | Monitored workspaces: `workspace_id`, `agency`, `timezone`, `admin_emails` |
| `catalog` | `lakewatch` | Lakewatch catalog (an existing Lakewatch environment) |
| `schemas` | `dam`, `rules`, `datasources`, `enrichments` | Schema names inside the catalog |
| `sensitive_tag` | `dam_classification` = `sensitive_high` | Tag that marks sensitive tables/columns |
| `datasource_cron` | `0 */15 * * * ?` | Ingestion schedule |
| `rule_cron` | `null` (per-rule YAML) | Force one schedule on every rule |

Rule and parser YAML files are Terraform templates (`${catalog}`, `${datasources_schema}`, `${sensitive_tag_key}`,
...), rendered with `templatefile()`. The notebooks fill the same placeholders from their widgets, whose
defaults match `variables.tf`; set them to your `terraform.tfvars` values.

Thresholds (50 queries, 5 lookups, 30 days, ...) are literals in the rule SQL. Move them to Lakewatch rule
parameters (`{{parameter}}`) where your workspace has that feature.

## Files

| Path | What |
|---|---|
| `rules/*.yaml` | The 8 DAM rule definitions (Lakewatch v2 rule format, Terraform templates) |
| `rules/content/` | Optional pinned Content Library rules (not committed) |
| `parsers/*.yaml` | Parser specs for the 3 datasources |
| `uc.tf` | Schemas, source views, enrichment table, service-principal grants, Lakewatch folders |
| `datasources.tf` | Parsers, datasources, agency enrichment |
| `rules.tf`, `config.tf`, `templating.tf` | Rules; catalog alert config (alert export goes here); template variables |
| `lakewatch_ensure.py` | Creates what the Terraform provider has no resource for yet: parsers, enrichments, folders |
| `notebooks/01_setup_demo_data` | Creates the synthetic sensitive tables from `sql/02_poc_data.sql` |
| `notebooks/02_demo_activity` | Generates activity for one rule at a time; see [`RUNBOOK.md`](RUNBOOK.md) |
| `notebooks/03_test_rule` | Dry-runs rules' SQL for one window (`IN_TIMERANGE` replaced by literals) |
| `notebooks/config` | Shared widgets and helpers, included with `%run ./config` |

## Deploy

Prerequisites:
- Terraform ≥ 1.7 and the [Databricks CLI](https://docs.databricks.com/aws/en/dev-tools/cli/), logged in:
  `databricks auth login --host https://<workspace> --profile <profile>`.
- Lakewatch enabled in the workspace, with its catalog (default `lakewatch`).
- System schemas `system.access` and `system.query` enabled. System tables only cover workspaces in the
  metastore's region.
- A service principal in the workspace. The deployer needs the **Service principal: User** role on it
  (Manager alone is not accepted as a run-as permission). Give the service principal:
  - **Can use** on the SQL warehouse in `warehouse_id`,
  - `USE CATALOG` on the Lakewatch catalog,
  - `BROWSE` on the monitored catalogs, so rules can see the tags.
- Python 3.6+ (Terraform runs `lakewatch_ensure.py` during `plan` and `apply`).
- If you keep Content Library rules in `rules/content/`, Terraform also grants the service principal `SELECT` on
  `system.access`, which needs an account admin. Without such rules the grant is skipped.

```bash
cp terraform.tfvars.example terraform.tfvars   # and edit
./tf init
./tf plan
./tf apply
```

Terraform is the only part that runs locally. For the demo data, activity and rule dry runs, add this repository
to the workspace as a **Git folder** and use the notebooks in `notebooks/` on serverless compute. They send their
SQL to the SQL warehouse as you, so the activity lands in `system.query.history` like any SQL editor query.

`lakewatch_ensure.py` runs as Terraform `external` data sources, which are read during `plan`, so a plan can
already create a missing parser, a new parser version or the enrichment. Parsers, the enrichment and folders are not
in Terraform state; `./tf destroy` leaves them, so delete them in the Lakewatch UI or API.

State is local (`state/`, gitignored). For a team, use a remote backend.

## Onboard a monitored workspace

1. Add it to `agencies` in `terraform.tfvars` (the timezone drives after-hours) and run `./tf apply`.
   This widens the 3 source views and reloads the enrichment table.
2. Label sensitive data: `ALTER TABLE t SET TAGS ('dam_classification' = 'sensitive_high')`, or the same on a column.

## Known limits

- **Rule parameters, datasource health checks and `system.lakewatch.lookup`** may not be enabled in every
  workspace; the rules use literal thresholds and join the enrichment table with SQL so they work without them.
- **Tag visibility.** Rules read `information_schema` tags as the run-as service principal, so they only see tables
  it can access. Grant it `BROWSE` on every monitored catalog.
- **Tag key.** Prefer a governed tag for production; set its key and value in `sensitive_tag`.
- **History.** Datasources copy all source history on first load (Delta Sharing sources only allow that). Until 90
  days of lineage exists, every first read counts as new (rule 5).
- **Failed access** counts `TABLE_OR_VIEW_NOT_FOUND`, which Unity Catalog returns for objects the user cannot
  see, so typos also count; the threshold of 2 per hour controls the noise.
- **Unusual location.** Private and carrier-grade NAT addresses are dropped; sign-ins from cloud hosts (CLI on a VM)
  are real new networks.
- **Profiling** only recognises NRIC/FIN literals in the SQL text; parameterised queries hide the value.
- **Run-as.** Datasources and rules must run as a service principal. Rules skip non-human principals with
  `LIKE '%@%'`; run them as a user and Lakewatch's own reads of rule files trigger data export on every run.
- **Alert export** supports Slack, webhook, Jira, ServiceNow and Tines (configure in `config.tf`), not email.
