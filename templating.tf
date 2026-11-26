# Rule and parser YAML files are Terraform templates: ${catalog}, ${dam_schema}, ... are filled in here.
# test_rule.py and the other scripts render them the same way (dam_config.py).
locals {
  template_vars = {
    catalog             = var.catalog
    dam_schema          = var.schemas.dam
    content_schema      = var.schemas.content
    datasources_schema  = var.schemas.datasources
    enrichments_schema  = var.schemas.enrichments
    sensitive_tag_key   = var.sensitive_tag.key
    sensitive_tag_value = var.sensitive_tag.value
    warehouse_id        = var.warehouse_id
  }
}
