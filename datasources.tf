locals {
  # Parser name => source view. Each datasource streams its view through the parser of the same name
  # into <catalog>.<datasources schema>.<parser name>, the table the rules read.
  datasources = {
    dbx_audit         = databricks_sql_table.audit_src
    dbx_query_history = databricks_sql_table.query_history_src
    dbx_table_lineage = databricks_sql_table.table_lineage_src
  }
}

locals {
  parser_specs = { for k in keys(local.datasources) : k => templatefile("${path.module}/parsers/${k}.yaml", local.template_vars) }
}

# The provider has no parser resource yet; lakewatch_ensure.py creates the parser or a new version.
data "external" "parser" {
  for_each = local.datasources
  program  = ["python3", "${path.module}/lakewatch_ensure.py"]
  query = {
    kind        = "parser"
    profile     = var.profile
    catalog     = var.catalog
    schema      = databricks_schema.datasources.name
    name        = each.key
    spec        = local.parser_specs[each.key] # rendered YAML; a changed spec becomes a new parser version
    description = yamldecode(local.parser_specs[each.key]).description
  }
  depends_on = [data.external.folder]
}

resource "databricks_lakewatch_datasource" "this" {
  for_each         = local.datasources
  catalog_name     = var.catalog
  schema_name      = databricks_schema.datasources.name
  datasource_name  = each.key
  description      = each.value.comment
  warehouse_id     = var.warehouse_id
  run_as_principal = var.run_as_sp

  existing_table = {
    catalog = each.value.catalog_name
    schema  = each.value.schema_name
    name    = each.value.name
    # System tables are Delta Sharing tables, which only support ingesting from the beginning.
    include_existing_rows = true
  }

  parsers = [{
    id      = data.external.parser[each.key].result.id
    version = data.external.parser[each.key].result.version
    target_table = {
      catalog_name = var.catalog
      schema_name  = databricks_schema.datasources.name
      table_name   = each.key
    }
  }]

  schedule = {
    cron_expression = var.datasource_cron
  }

  depends_on = [databricks_grant.sp_datasources]
}

# The provider has no enrichment resource yet; lakewatch_ensure.py loads var.agencies into the table and
# registers it as a Lakewatch enrichment keyed on workspace_id.
data "external" "agencies_enrichment" {
  program = ["python3", "${path.module}/lakewatch_ensure.py"]
  query = {
    kind         = "enrichment"
    profile      = var.profile
    catalog      = var.catalog
    schema       = databricks_schema.enrichments.name
    name         = "agencies"
    description  = "Agency, timezone and admin contacts per monitored workspace"
    table        = "${var.catalog}.${databricks_schema.enrichments.name}.${databricks_sql_table.agencies.name}"
    key_column   = "workspace_id"
    warehouse_id = var.warehouse_id
    rows         = jsonencode(var.agencies)
  }
  depends_on = [databricks_sql_table.agencies, data.external.folder]
}

output "parsers" {
  value = { for k, v in data.external.parser : k => v.result }
}

output "agencies_enrichment_id" {
  value = data.external.agencies_enrichment.result.id
}
