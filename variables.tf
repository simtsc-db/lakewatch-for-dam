variable "profile" {
  description = "Databricks CLI profile of the Lakewatch workspace."
  type        = string
}

variable "workspace_id" {
  description = "ID of the Lakewatch workspace (x-databricks-org-id of the host)."
  type        = string
}

variable "catalog" {
  description = "Lakewatch catalog."
  type        = string
  default     = "lakewatch"
}

variable "warehouse_id" {
  description = "SQL warehouse for rules, views and admission checks."
  type        = string
}

variable "run_as_sp" {
  description = "Application ID of the service principal that datasources and rules run as. The deployer needs the servicePrincipal.user role on it."
  type        = string
}

variable "agencies" {
  description = "Monitored agency workspaces. Only these workspaces are ingested; timezone drives the after-hours rule."
  type = list(object({
    workspace_id = string
    agency       = string
    timezone     = string
    admin_emails = list(string)
  }))
}

variable "schemas" {
  description = "Schema names inside var.catalog."
  type = object({
    dam         = optional(string, "dam")         # the 8 DAM rules
    content     = optional(string, "rules")       # rules installed from the Content Library
    datasources = optional(string, "datasources") # source views and parsed datasource tables
    enrichments = optional(string, "enrichments") # the agency enrichment table
  })
  default = {}
}

variable "sensitive_tag" {
  description = "Unity Catalog tag (table or column) that marks data as sensitive for rules 1, 3, 5 and 8."
  type = object({
    key   = optional(string, "dam_classification")
    value = optional(string, "sensitive_high")
  })
  default = {}
}

variable "datasource_cron" {
  description = "Quartz cron for datasource ingestion."
  type        = string
  default     = "0 */15 * * * ?"
}

variable "rule_cron" {
  description = "Quartz cron override for every rule. null keeps the schedule in each rule's YAML (DAM rules hourly at :05, Content Library rules every 12h)."
  type        = string
  default     = null
}
