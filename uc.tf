locals {
  agency_workspace_list = join(", ", [for a in var.agencies : "'${a.workspace_id}'"])
}

resource "databricks_schema" "dam" {
  catalog_name = var.catalog
  name         = var.schemas.dam
  comment      = "DAM detection rules"
  lifecycle {
    ignore_changes = [properties] # server-set owner property
  }
}

resource "databricks_schema" "rules" {
  catalog_name = var.catalog
  name         = var.schemas.content
  comment      = "Lakewatch rules installed from the Content Library"
  lifecycle {
    ignore_changes = [properties] # server-set owner property
  }
}

resource "databricks_schema" "datasources" {
  catalog_name = var.catalog
  name         = var.schemas.datasources
  comment      = "Lakewatch datasource sources and parsed tables"
  lifecycle {
    ignore_changes = [properties] # server-set owner property
  }
}

resource "databricks_schema" "enrichments" {
  catalog_name = var.catalog
  name         = var.schemas.enrichments
  comment      = "Lakewatch enrichment (lookup) tables"
  lifecycle {
    ignore_changes = [properties] # server-set owner property
  }
}

# Datasource sources. A source view may resolve to only one table, so the agency filter is literal.
# Parsers cannot type MAP columns, so request parameters travel as a JSON string.
resource "databricks_sql_table" "audit_src" {
  catalog_name    = var.catalog
  schema_name     = databricks_schema.datasources.name
  name            = "audit_src"
  table_type      = "VIEW"
  warehouse_id    = var.warehouse_id
  comment         = "system.access.audit for the monitored agency workspaces"
  view_definition = <<-SQL
    SELECT event_id, workspace_id, event_time, event_date, audit_level, service_name, action_name,
           user_identity.email AS user_email, identity_metadata.run_by AS run_by,
           identity_metadata.run_as AS run_as, source_ip_address, user_agent, session_id, request_id,
           to_json(request_params) AS request_params,
           response.status_code AS response_status_code, response.error_message AS response_error_message
    FROM system.access.audit
    WHERE workspace_id IN (${local.agency_workspace_list})
  SQL
}

resource "databricks_sql_table" "query_history_src" {
  catalog_name    = var.catalog
  schema_name     = databricks_schema.datasources.name
  name            = "query_history_src"
  table_type      = "VIEW"
  warehouse_id    = var.warehouse_id
  comment         = "system.query.history for the monitored agency workspaces"
  view_definition = <<-SQL
    SELECT statement_id, workspace_id, start_time, end_time, executed_by, executed_as, execution_status,
           statement_type, client_application, error_message, statement_text, total_duration_ms,
           read_rows, produced_rows
    FROM system.query.history
    WHERE workspace_id IN (${local.agency_workspace_list})
  SQL
}

resource "databricks_sql_table" "table_lineage_src" {
  catalog_name    = var.catalog
  schema_name     = databricks_schema.datasources.name
  name            = "table_lineage_src"
  table_type      = "VIEW"
  warehouse_id    = var.warehouse_id
  comment         = "system.access.table_lineage for the monitored agency workspaces"
  view_definition = <<-SQL
    SELECT record_id, workspace_id, event_time, event_date, created_by, entity_type, statement_id,
           source_table_full_name, source_type, target_table_full_name, target_type
    FROM system.access.table_lineage
    WHERE workspace_id IN (${local.agency_workspace_list})
  SQL
}

resource "databricks_sql_table" "agencies" {
  catalog_name = var.catalog
  schema_name  = databricks_schema.enrichments.name
  name         = "agencies"
  table_type   = "MANAGED"
  warehouse_id = var.warehouse_id
  comment      = "Agency registry, registered as a Lakewatch enrichment keyed on workspace_id. Rows come from var.agencies."
  column {
    name = "workspace_id"
    type = "string"
  }
  column {
    name = "agency"
    type = "string"
  }
  column {
    name = "timezone"
    type = "string"
  }
  column {
    name = "admin_emails"
    type = "array<string>"
  }
}

# Datasources and rules run as this service principal.
resource "databricks_grant" "sp_datasources" {
  schema     = "${var.catalog}.${databricks_schema.datasources.name}"
  principal  = var.run_as_sp
  privileges = ["USE_SCHEMA", "SELECT"]
}

resource "databricks_grant" "sp_enrichments" {
  schema     = "${var.catalog}.${databricks_schema.enrichments.name}"
  principal  = var.run_as_sp
  privileges = ["USE_SCHEMA", "SELECT"]
}

# Content Library rules (rules/content/*.yaml) read system.access.audit directly, so the run-as principal needs
# SELECT on system.access. Only created when such rules exist: granting on system schemas needs an account admin.
# The DAM rules don't need it; their source views run with the view owner's rights.
resource "databricks_grant" "sp_system_access" {
  count      = length(fileset("${path.module}/rules/content", "*.yaml")) > 0 ? 1 : 0
  schema     = "system.access"
  principal  = var.run_as_sp
  privileges = ["USE_SCHEMA", "SELECT"]
}

# Lakewatch folders: the schemas Lakewatch lists in its UI. Datasources, rules and enrichments must be in one.
# Registering a schema that is already a folder is a no-op.
data "external" "folder" {
  for_each = toset([databricks_schema.dam.name, databricks_schema.rules.name, databricks_schema.datasources.name, databricks_schema.enrichments.name])
  program  = ["python3", "${path.module}/lakewatch_ensure.py"]
  query = {
    kind    = "folder"
    profile = var.profile
    catalog = var.catalog
    schema  = each.key
  }
  # Read during apply, after the schemas exist (a fresh deploy has none at plan time).
  depends_on = [databricks_schema.dam, databricks_schema.rules, databricks_schema.datasources, databricks_schema.enrichments]
}
