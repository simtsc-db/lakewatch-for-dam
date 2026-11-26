locals {
  # rules/*.yaml are the DAM rules; rules/content/*.yaml are pinned copies of Content Library rules.
  rule_files = merge(
    { for f in fileset("${path.module}/rules", "*.yaml") : trimsuffix(f, ".yaml") => "rules/${f}" },
    { for f in fileset("${path.module}/rules/content", "*.yaml") : trimsuffix(f, ".yaml") => "rules/content/${f}" },
  )
  rules = {
    for k, f in local.rule_files : k => yamldecode(templatefile("${path.module}/${f}", local.template_vars))
  }
}

resource "databricks_lakewatch_rule" "this" {
  for_each = local.rules

  catalog_name              = each.value.catalog_name
  schema_name               = each.value.schema_name
  rule_name                 = each.value.rule_name
  description               = try(each.value.description, null)
  objective                 = try(each.value.objective, null)
  runbook                   = try(each.value.runbook, null)
  severity                  = each.value.severity
  category                  = try(each.value.category, null)
  fidelity                  = each.value.fidelity
  mitre                     = try(each.value.mitre, null)
  annotations               = try(each.value.annotations, null)
  deduplication             = try(each.value.deduplication, null)
  deduplication_time_window = try(each.value.deduplication_time_window, null)
  content_resource_id       = try(each.value.content_resource_id, null)
  run_as_principal          = var.run_as_sp
  schedule                  = var.rule_cron == null ? each.value.schedule : merge(each.value.schedule, { cron_expression = var.rule_cron })
  timerange                 = try(each.value.timerange, null)
  output                    = each.value.output
  batch = {
    warehouse_id = each.value.batch.warehouse_id
    sql          = { query = each.value.batch.sql.query }
  }

  depends_on = [databricks_lakewatch_datasource.this, databricks_grant.sp_system_access, databricks_grant.sp_enrichments]
}
