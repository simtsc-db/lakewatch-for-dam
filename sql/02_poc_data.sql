-- Demo data: three sensitive tables with synthetic Singapore-style records, tagged as sensitive.
-- Run with notebook notebooks/01_setup_demo_data, which fills the ${...} placeholders from its widgets.
--
-- Identifiers have the NRIC/FIN shape the profiling rule looks for ([ST] + 7 digits + letter), but the check
-- letter is deliberately wrong (the valid one shifted by one), so no value can be a real person's NRIC.
CREATE SCHEMA IF NOT EXISTS ${demo_schema} COMMENT 'DAM demo: synthetic sensitive data for testing the rules';

CREATE OR REPLACE TABLE ${demo_schema}.citizen_profiles AS
WITH ids AS (
  SELECT id, element_at(array('S', 'T'), cast(id % 2 AS INT) + 1) AS prefix,
         lpad(cast(1000000 + id * 7919 % 8999999 AS STRING), 7, '0') AS digits
  FROM range(1, 1001) AS t(id)
),
checked AS (
  SELECT *, (CASE prefix WHEN 'T' THEN 4 ELSE 0 END
             + 2 * int(substr(digits, 1, 1)) + 7 * int(substr(digits, 2, 1)) + 6 * int(substr(digits, 3, 1))
             + 5 * int(substr(digits, 4, 1)) + 4 * int(substr(digits, 5, 1)) + 3 * int(substr(digits, 6, 1))
             + 2 * int(substr(digits, 7, 1))) % 11 AS remainder
  FROM ids
)
SELECT concat(prefix, digits, substr('JZIHGFEDCBA', (remainder + 1) % 11 + 1, 1)) AS nric,
       concat('Citizen ', id) AS full_name, date_add('1960-01-01', cast(id * 37 % 20000 AS INT)) AS date_of_birth,
       concat('Blk ', id % 900, ' Street ', id % 40) AS address
FROM checked;

CREATE OR REPLACE TABLE ${demo_schema}.medical_records AS
SELECT nric, element_at(array('Diabetes','Hypertension','Asthma','None'), cast(abs(hash(nric)) % 4 AS INT) + 1) AS diagnosis,
       date_add('2024-01-01', cast(abs(hash(nric)) % 600 AS INT)) AS visit_date
FROM ${demo_schema}.citizen_profiles;

CREATE OR REPLACE TABLE ${demo_schema}.taxpayer_records AS
SELECT nric, cast(abs(hash(nric)) % 250000 AS DECIMAL(12,2)) AS assessable_income, 2025 AS year_of_assessment
FROM ${demo_schema}.citizen_profiles;

ALTER TABLE ${demo_schema}.citizen_profiles SET TAGS ('${sensitive_tag_key}' = '${sensitive_tag_value}');
ALTER TABLE ${demo_schema}.medical_records  SET TAGS ('${sensitive_tag_key}' = '${sensitive_tag_value}');
-- Column-level label only: the rules must still treat the table as sensitive.
ALTER TABLE ${demo_schema}.taxpayer_records ALTER COLUMN assessable_income SET TAGS ('${sensitive_tag_key}' = '${sensitive_tag_value}');
