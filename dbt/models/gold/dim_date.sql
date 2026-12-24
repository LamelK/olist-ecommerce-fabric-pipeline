{{ config(materialized='table') }}

-- Calendar dimension: one row per day, 2016-09-01 to 2018-10-31.
-- Built with a numbers cross join because Fabric Warehouse has no
-- OPTION (MAXRECURSION) hint for a recursive CTE.

WITH numbers AS (
    SELECT a.n * 100 + b.n * 10 + c.n AS n
    FROM (VALUES (0),(1),(2),(3),(4),(5),(6),(7),(8),(9)) AS a(n)
    CROSS JOIN (VALUES (0),(1),(2),(3),(4),(5),(6),(7),(8),(9)) AS b(n)
    CROSS JOIN (VALUES (0),(1),(2),(3),(4),(5),(6),(7),(8),(9)) AS c(n)
)

SELECT
    CAST(CONVERT(VARCHAR(8), d.full_date, 112) AS INT) AS date_key,
    d.full_date,
    YEAR(d.full_date) AS year,
    DATEPART(QUARTER, d.full_date) AS quarter,
    MONTH(d.full_date) AS month,
    CAST(DATENAME(MONTH, d.full_date) AS VARCHAR(20)) AS month_name,
    DAY(d.full_date) AS day,
    DATEPART(WEEKDAY, d.full_date) AS day_of_week,
    CAST(DATENAME(WEEKDAY, d.full_date) AS VARCHAR(20)) AS day_name,
    CASE WHEN DATENAME(WEEKDAY, d.full_date) IN ('Saturday', 'Sunday') THEN 1 ELSE 0 END AS is_weekend
FROM (
    SELECT DATEADD(DAY, n, CAST('2016-09-01' AS DATE)) AS full_date
    FROM numbers
) AS d
WHERE d.full_date <= '2018-10-31'
