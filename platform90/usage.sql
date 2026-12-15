-- Supply the Lakeflow job and parent run IDs in the SQL editor after billing data lands.
-- Report native units without assuming a contract rate or equating duration to DBUs.
SELECT sku_name, usage_unit, sum(usage_quantity) AS net_usage
FROM system.billing.usage
WHERE workspace_id=current_workspace_id()
 AND usage_metadata.job_id=CAST(:job_id AS STRING)
 AND usage_metadata.job_run_id=CAST(:run_id AS STRING)
GROUP BY sku_name,usage_unit
