#!/usr/bin/env python3
"""
Debug script — runs each CTE in fact_daily_performance independently
to pinpoint exactly which step produces zero rows.
"""

from google.cloud import bigquery

PROJECT = "ad-analytics-pipeline-2024"
STAGING = f"`{PROJECT}.ad_analytics_staging`"

client = bigquery.Client(project=PROJECT)


def run(label, sql):
    try:
        rows = list(client.query(sql).result())
        if rows:
            print(f"\n  ✅  {label}")
            for row in rows[:3]:
                print("       " + " | ".join(f"{k}: {v}" for k, v in row.items()))
            if len(rows) > 3:
                print(f"       ... ({len(rows)} total rows)")
        else:
            print(f"\n  ⚠️   {label} — 0 rows returned")
    except Exception as exc:
        print(f"\n  ❌  {label}")
        print(f"       {exc}")


print("\n  Debugging fact_daily_performance — CTE by CTE")
print("  " + "=" * 60)

# ── CTE 1: performance_data ───────────────────────────────────────────────
run(
    "CTE 1: performance_data (stg_performance, quality OK)",
    f"""
SELECT COUNT(*) AS n,
       MIN(performance_date) AS min_date,
       MAX(performance_date) AS max_date,
       ROUND(SUM(spend_usd), 2) AS spend
FROM {STAGING}.stg_performance
WHERE data_quality_issue IS NULL
""",
)

# ── CTE 2: ad_hierarchy ───────────────────────────────────────────────────
run(
    "CTE 2: ad_hierarchy (int_ad_hierarchy)",
    f"""
SELECT COUNT(*) AS n,
       COUNT(DISTINCT ad_id) AS unique_ads,
       COUNT(DISTINCT platform) AS platforms
FROM {STAGING}.int_ad_hierarchy
""",
)

# ── CTE 3: fatigue_data ───────────────────────────────────────────────────
run(
    "CTE 3: fatigue_data (int_ad_fatigue)",
    f"""
SELECT COUNT(*) AS n,
       COUNT(DISTINCT ad_id) AS unique_ads,
       MIN(performance_date) AS min_date,
       MAX(performance_date) AS max_date
FROM {STAGING}.int_ad_fatigue
""",
)

# ── CTE 4: daily_summary (the core join) ──────────────────────────────────
run(
    "CTE 4: daily_summary — perf INNER JOIN hierarchy LEFT JOIN fatigue",
    f"""
SELECT COUNT(*) AS n,
       ROUND(SUM(p.spend_usd), 2) AS spend,
       ROUND(AVG(p.roas), 4) AS avg_roas
FROM {STAGING}.stg_performance p
INNER JOIN {STAGING}.int_ad_hierarchy h ON p.ad_id = h.ad_id
LEFT JOIN (
    SELECT ad_id, performance_date, fatigue_score, fatigue_category,
           ad_lifecycle_stage, days_since_creation
    FROM {STAGING}.int_ad_fatigue
) f ON p.ad_id = f.ad_id AND p.performance_date = f.performance_date
WHERE p.data_quality_issue IS NULL
""",
)

# ── CTE 5: daily_summary with ad_quality_score ────────────────────────────
run(
    "CTE 5: daily_summary — with ad_quality_score computed",
    f"""
SELECT COUNT(*) AS n,
       AVG(
         LEAST(100, GREATEST(0, ROUND(
           (CASE WHEN p.ctr >= 2.0 THEN 25 WHEN p.ctr >= 1.0 THEN 15 ELSE 5 END) +
           (CASE WHEN p.cvr >= 3.0 THEN 25 WHEN p.cvr >= 1.5 THEN 15 ELSE 5 END) +
           (CASE WHEN p.roas >= 3.0 THEN 30 WHEN p.roas >= 1.5 THEN 20 ELSE 10 END) +
           (CASE WHEN COALESCE(f.fatigue_score, 0) <= 3 THEN 20
                 WHEN COALESCE(f.fatigue_score, 0) <= 6 THEN 10
                 ELSE 0 END), 0
         )))
       ) AS avg_quality_score
FROM {STAGING}.stg_performance p
INNER JOIN {STAGING}.int_ad_hierarchy h ON p.ad_id = h.ad_id
LEFT JOIN (
    SELECT ad_id, performance_date, fatigue_score
    FROM {STAGING}.int_ad_fatigue
) f ON p.ad_id = f.ad_id AND p.performance_date = f.performance_date
WHERE p.data_quality_issue IS NULL
""",
)

# ── CTE 6: enriched_summary — window functions ────────────────────────────
run(
    "CTE 6: enriched_summary — window functions (7d avg, MTD, ranks)",
    f"""
WITH base AS (
    SELECT
        p.performance_date,
        p.ad_id,
        p.device,
        p.year, p.month, p.week_of_year,
        h.campaign_id,
        h.platform,
        p.spend_usd,
        p.roas,
        p.ctr,
        p.impressions,
        p.conversions,
        LEAST(100, GREATEST(0, ROUND(
            (CASE WHEN p.ctr >= 2.0 THEN 25 WHEN p.ctr >= 1.0 THEN 15 ELSE 5 END) +
            (CASE WHEN p.roas >= 3.0 THEN 30 WHEN p.roas >= 1.5 THEN 20 ELSE 10 END) +
            (CASE WHEN COALESCE(f.fatigue_score,0) <= 3 THEN 20 ELSE 0 END), 0
        ))) AS ad_quality_score
    FROM {STAGING}.stg_performance p
    INNER JOIN {STAGING}.int_ad_hierarchy h ON p.ad_id = h.ad_id
    LEFT JOIN (SELECT ad_id, performance_date, fatigue_score FROM {STAGING}.int_ad_fatigue) f
           ON p.ad_id = f.ad_id AND p.performance_date = f.performance_date
    WHERE p.data_quality_issue IS NULL
      AND p.performance_date BETWEEN '2024-01-01' AND '2024-03-15'
      AND (p.spend_usd > 0 OR p.impressions >= 1000)
),
enriched AS (
    SELECT *,
        AVG(spend_usd) OVER (
            PARTITION BY ad_id ORDER BY performance_date
            ROWS BETWEEN 6 PRECEDING AND CURRENT ROW
        ) AS spend_7d_avg,
        AVG(roas) OVER (
            PARTITION BY ad_id ORDER BY performance_date
            ROWS BETWEEN 6 PRECEDING AND CURRENT ROW
        ) AS roas_7d_avg,
        SUM(spend_usd) OVER (
            PARTITION BY ad_id, year, month ORDER BY performance_date
            ROWS UNBOUNDED PRECEDING
        ) AS spend_mtd,
        ROW_NUMBER() OVER (
            PARTITION BY campaign_id, performance_date ORDER BY roas DESC
        ) AS ad_rank_by_roas,
        -- This is the suspect — ordering by ad_quality_score from base
        ROW_NUMBER() OVER (
            PARTITION BY platform, performance_date ORDER BY ad_quality_score DESC
        ) AS quality_rank
    FROM base
)
SELECT COUNT(*) AS n,
       ROUND(SUM(spend_usd), 2) AS spend,
       ROUND(AVG(roas_7d_avg), 4) AS avg_roas_7d,
       COUNTIF(quality_rank <= 10) AS top_10_quality_rows
FROM enriched
""",
)

# ── CTE 7: final WHERE clause ─────────────────────────────────────────────
run(
    "CTE 7: final WHERE — date range + spend/impression filter",
    f"""
SELECT COUNT(*) AS n,
       MIN(performance_date) AS min_date,
       MAX(performance_date) AS max_date,
       ROUND(SUM(spend_usd), 2) AS spend
FROM {STAGING}.stg_performance
WHERE data_quality_issue IS NULL
  AND performance_date >= '2024-01-01'
  AND performance_date <= '2024-03-15'
  AND (spend_usd > 0 OR impressions >= 1000)
""",
)

# ── CTE 8: check mart config — is it writing to wrong dataset? ────────────
run(
    "CTE 8: check mart tables exist in staging dataset",
    f"""
SELECT table_name, row_count, size_bytes
FROM `{PROJECT}.ad_analytics_staging.INFORMATION_SCHEMA.TABLES`
WHERE table_name IN ('fact_daily_performance', 'rpt_creative_performance')
""",
)

run(
    "CTE 9: check if mart tables exist in MARTS dataset (wrong target?)",
    f"""
SELECT table_name
FROM `{PROJECT}.ad_analytics_marts.INFORMATION_SCHEMA.TABLES`
""",
)

print("\n  " + "=" * 60 + "\n")
