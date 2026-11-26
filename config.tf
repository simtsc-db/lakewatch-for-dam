# Catalog-level alert settings. Alert export (Slack, webhook, Jira, ServiceNow, Tines) goes in
# security_alert_export_config once a destination exists; Lakewatch has no email export.
resource "databricks_lakewatch_alert_config" "this" {
  parent = "catalogs/${var.catalog}"
}
