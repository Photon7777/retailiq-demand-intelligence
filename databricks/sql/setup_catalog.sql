-- RetailIQ on Databricks: catalog, schemas, landing volume. Safe to re-run.
CREATE CATALOG IF NOT EXISTS retailiq;

CREATE SCHEMA IF NOT EXISTS retailiq.landing COMMENT 'Raw file drops (volume)';
CREATE SCHEMA IF NOT EXISTS retailiq.bronze  COMMENT 'Auto Loader tables, as received';
CREATE SCHEMA IF NOT EXISTS retailiq.silver  COMMENT 'dbt staging + intermediate (was Snowflake STAGING)';
CREATE SCHEMA IF NOT EXISTS retailiq.gold    COMMENT 'dbt marts (was Snowflake MARTS)';
CREATE SCHEMA IF NOT EXISTS retailiq.ops     COMMENT 'Reconciliation results and load audit';

CREATE VOLUME IF NOT EXISTS retailiq.landing.files COMMENT 'CSV and JSON drops, one folder per source';
