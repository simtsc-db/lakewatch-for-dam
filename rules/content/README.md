# Content Library rules

Drop pinned copies of Lakewatch Content Library rules here to manage them with Terraform alongside the DAM rules.
They are not committed, because they are Databricks-published content you import in your own workspace.

1. In Lakewatch, open **Content library**, filter for Databricks, and import the rules you want
   (this PoC used `configuration_changes_account_level`, `configuration_changes_workspace_level` and
   `configuration_changes_high_priority`).
2. Export each rule's definition (Lakewatch API `GET /api/2.0/lakewatch/rules/...`) into `<rule_name>.yaml`
   in the same format as `../dam_*.yaml`, keeping its `content_resource_id`.
3. Use `catalog_name: '${catalog}'`, `schema_name: '${content_schema}'` and `warehouse_id: '${warehouse_id}'`
   so the file follows your configuration, then `./tf plan`.

Content Library rules that read `system.access.audit` directly need the run-as service principal's
`SELECT` on `system.access`, which `uc.tf` grants.
