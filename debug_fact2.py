#!/usr/bin/env python3
"""
Direct SQL test — runs the compiled fact_daily_performance query
step by step to find the exact point where rows disappear.
"""

from google.cloud import bigquery

PROJECT = "ad-analytics-pipeline-2024"
STAGING = f"`{PROJECT}.ad_analytics_staging`"
MARTS = f"`{PROJECT}.ad_analytics_marts`"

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


print("\n  Direct SQL test — tracing fact_daily_performance CTEs")
print("  " + "=" * 60)

# ── Test 1: daily_summary joins ───────────────────────────────────────────
run(
    "1: daily_summary join (perf x hierarchy x fatigue)",
    f"""
WITH performance_data AS (
    SELECT * FROM {STAGING}.stg_performance
    WHERE data_quality_issue IS NULL
),
ad_hierarchy AS (
    SELECT * FROM {STAGING}.int_ad_hierarchy
),
fatigue_data AS (
    SELECT ad_id, performance_date, fatigue_score, fatigue_category,
           ad_lifecycle_stage, days_since_creation
    FROM {STAGING}.int_ad_fatigue
)
SELECT
    COUNT(*) AS n,
    ROUND(SUM(p.spend_usd), 2) AS spend,
    COUNT(DISTINCT p.ad_id) AS unique_ads,
    COUNT(DISTINCT h.platform) AS platforms
FROM performance_data p
INNER JOIN ad_hierarchy h ON p.ad_id = h.ad_id
LEFT JOIN fatigue_data f ON p.ad_id = f.ad_id AND p.performance_date = f.performance_date
""",
)

# ── Test 2: daily_summary with all computed cols ──────────────────────────
run(
    "2: daily_summary — all computed columns (roas_grade, quality_score, etc.)",
    f"""
WITH performance_data AS (
    SELECT * FROM {STAGING}.stg_performance
    WHERE data_quality_issue IS NULL
),
ad_hierarchy AS (
    SELECT * FROM {STAGING}.int_ad_hierarchy
),
fatigue_data AS (
    SELECT ad_id, performance_date, fatigue_score, fatigue_category,
           ad_lifecycle_stage, days_since_creation
    FROM {STAGING}.int_ad_fatigue
),
daily_summary AS (
    SELECT
        p.performance_date, p.year, p.month, p.day, p.day_of_week,
        p.week_of_year, p.day_type, p.season,
        h.campaign_id, h.campaign_name, h.platform, h.platform_tier,
        h.industry, h.industry_category, h.objective, h.budget_tier,
        h.target_region, h.adgroup_id, h.audience_type,
        h.audience_size_segment, h.targeting_strategy, h.bid_strategy,
        h.ad_id, h.creative_format, h.creative_type, h.creative_category,
        h.creative_strategy, h.call_to_action,
        p.device,
        p.impressions, p.clicks, p.conversions, p.spend_usd, p.revenue_usd,
        p.ctr, p.cvr, p.cpm, p.cpa, p.roas,
        p.performance_tier, p.meets_impression_threshold, p.meets_spend_threshold,
        f.fatigue_score, f.fatigue_category, f.ad_lifecycle_stage,
        f.days_since_creation AS ad_age_days,
        CASE WHEN p.roas >= 4.0 THEN 'EXCELLENT'
             WHEN p.roas >= 3.0 THEN 'GOOD'
             WHEN p.roas >= 2.0 THEN 'FAIR'
             WHEN p.roas >= 1.0 THEN 'BREAK_EVEN'
             ELSE 'POOR' END AS roas_grade,
        CASE WHEN p.ctr >= 3.0 THEN 'HIGH'
             WHEN p.ctr >= 1.5 THEN 'MEDIUM'
             WHEN p.ctr >= 0.5 THEN 'LOW'
             ELSE 'VERY_LOW' END AS ctr_performance,
        CASE WHEN p.cvr >= 5.0 THEN 'HIGH'
             WHEN p.cvr >= 2.0 THEN 'MEDIUM'
             WHEN p.cvr >= 0.5 THEN 'LOW'
             ELSE 'VERY_LOW' END AS cvr_performance,
        CASE WHEN p.conversions > 0 THEN ROUND(p.spend_usd / p.conversions, 2) ELSE NULL END AS actual_cpa,
        CASE WHEN p.impressions > 0 THEN ROUND((p.spend_usd / p.impressions) * 1000, 2) ELSE NULL END AS actual_cpm,
        CASE WHEN h.campaign_age_days <= 7 THEN 'NEW'
             WHEN h.campaign_age_days <= 30 THEN 'ACTIVE'
             WHEN h.campaign_age_days <= 90 THEN 'MATURE'
             ELSE 'OLD' END AS campaign_maturity,
        CASE WHEN h.platform = 'META' AND p.ctr >= 2.0 THEN 'ABOVE_BENCHMARK'
             WHEN h.platform = 'META' AND p.ctr >= 1.0 THEN 'AT_BENCHMARK'
             WHEN h.platform = 'GOOGLE ADS' AND p.ctr >= 1.5 THEN 'ABOVE_BENCHMARK'
             WHEN h.platform = 'GOOGLE ADS' AND p.ctr >= 0.8 THEN 'AT_BENCHMARK'
             WHEN h.platform = 'TIKTOK' AND p.ctr >= 3.0 THEN 'ABOVE_BENCHMARK'
             WHEN h.platform = 'TIKTOK' AND p.ctr >= 1.8 THEN 'AT_BENCHMARK'
             ELSE 'BELOW_BENCHMARK' END AS ctr_vs_benchmark,
        LEAST(100, GREATEST(0, ROUND(
            (CASE WHEN p.ctr >= 2.0 THEN 25 WHEN p.ctr >= 1.0 THEN 15 ELSE 5 END) +
            (CASE WHEN p.cvr >= 3.0 THEN 25 WHEN p.cvr >= 1.5 THEN 15 ELSE 5 END) +
            (CASE WHEN p.roas >= 3.0 THEN 30 WHEN p.roas >= 1.5 THEN 20 ELSE 10 END) +
            (CASE WHEN COALESCE(f.fatigue_score,0) <= 3 THEN 20
                  WHEN COALESCE(f.fatigue_score,0) <= 6 THEN 10
                  ELSE 0 END), 0
        ))) AS ad_quality_score,
        h.ad_created_date, h.campaign_created_date,
        CURRENT_TIMESTAMP() AS _updated_at
    FROM performance_data p
    INNER JOIN ad_hierarchy h ON p.ad_id = h.ad_id
    LEFT JOIN fatigue_data f ON p.ad_id = f.ad_id AND p.performance_date = f.performance_date
)
SELECT COUNT(*) AS n,
       ROUND(SUM(spend_usd),2) AS spend,
       ROUND(AVG(roas),4) AS avg_roas,
       ROUND(AVG(ad_quality_score),2) AS avg_quality
FROM daily_summary
""",
)

# ── Test 3: windowed CTE with all window functions ────────────────────────
run(
    "3: windowed CTE — 7d rolling, MTD, rank window functions",
    f"""
WITH performance_data AS (
    SELECT * FROM {STAGING}.stg_performance
    WHERE data_quality_issue IS NULL
),
ad_hierarchy AS (SELECT * FROM {STAGING}.int_ad_hierarchy),
fatigue_data AS (
    SELECT ad_id, performance_date, fatigue_score, fatigue_category,
           ad_lifecycle_stage, days_since_creation
    FROM {STAGING}.int_ad_fatigue
),
daily_summary AS (
    SELECT
        p.performance_date, p.ad_id, p.device,
        p.year, p.month, p.week_of_year,
        h.campaign_id, h.platform,
        p.spend_usd, p.revenue_usd, p.impressions, p.clicks, p.conversions,
        p.roas, p.ctr, p.cvr, p.cpm, p.cpa,
        p.meets_impression_threshold, p.meets_spend_threshold,
        COALESCE(f.fatigue_score, 0) AS fatigue_score,
        LEAST(100, GREATEST(0, ROUND(
            (CASE WHEN p.ctr >= 2.0 THEN 25 ELSE 5 END) +
            (CASE WHEN p.roas >= 3.0 THEN 30 ELSE 10 END) +
            (CASE WHEN COALESCE(f.fatigue_score,0) <= 3 THEN 20 ELSE 0 END), 0
        ))) AS ad_quality_score
    FROM performance_data p
    INNER JOIN ad_hierarchy h ON p.ad_id = h.ad_id
    LEFT JOIN fatigue_data f ON p.ad_id = f.ad_id AND p.performance_date = f.performance_date
),
windowed AS (
    SELECT *,
        AVG(spend_usd) OVER (
            PARTITION BY ad_id ORDER BY performance_date
            ROWS BETWEEN 6 PRECEDING AND CURRENT ROW
        ) AS spend_7d_avg,
        AVG(roas) OVER (
            PARTITION BY ad_id ORDER BY performance_date
            ROWS BETWEEN 6 PRECEDING AND CURRENT ROW
        ) AS roas_7d_avg,
        AVG(ctr) OVER (
            PARTITION BY ad_id ORDER BY performance_date
            ROWS BETWEEN 6 PRECEDING AND CURRENT ROW
        ) AS ctr_7d_avg,
        SUM(spend_usd) OVER (
            PARTITION BY ad_id, year, month ORDER BY performance_date
            ROWS UNBOUNDED PRECEDING
        ) AS spend_mtd,
        SUM(revenue_usd) OVER (
            PARTITION BY ad_id, year, month ORDER BY performance_date
            ROWS UNBOUNDED PRECEDING
        ) AS revenue_mtd,
        SUM(conversions) OVER (
            PARTITION BY ad_id, year, month ORDER BY performance_date
            ROWS UNBOUNDED PRECEDING
        ) AS conversions_mtd,
        SUM(spend_usd) OVER (
            PARTITION BY ad_id, year, week_of_year ORDER BY performance_date
            ROWS UNBOUNDED PRECEDING
        ) AS spend_wtd,
        ROW_NUMBER() OVER (
            PARTITION BY campaign_id, performance_date ORDER BY roas DESC, conversions DESC
        ) AS ad_rank_by_roas_in_campaign,
        ROW_NUMBER() OVER (
            PARTITION BY campaign_id, performance_date ORDER BY spend_usd DESC
        ) AS ad_rank_by_spend_in_campaign,
        ROW_NUMBER() OVER (
            PARTITION BY platform, performance_date ORDER BY ad_quality_score DESC
        ) AS quality_rank_within_platform
    FROM daily_summary
),
enriched_summary AS (
    SELECT *,
        CASE WHEN ad_rank_by_roas_in_campaign = 1 THEN true ELSE false END AS is_top_roas_in_campaign,
        CASE WHEN quality_rank_within_platform <= 10 THEN true ELSE false END AS is_top_10_quality_by_platform
    FROM windowed
)
SELECT COUNT(*) AS n,
       ROUND(SUM(spend_usd), 2) AS spend,
       ROUND(AVG(roas_7d_avg), 4) AS avg_roas_7d,
       COUNTIF(is_top_roas_in_campaign) AS top_roas_count,
       COUNTIF(is_top_10_quality_by_platform) AS top_quality_count
FROM enriched_summary
""",
)

# ── Test 4: add final WHERE clause ────────────────────────────────────────
run(
    "4: final WHERE clause — date range + spend/impression filter",
    f"""
WITH performance_data AS (
    SELECT * FROM {STAGING}.stg_performance
    WHERE data_quality_issue IS NULL
),
ad_hierarchy AS (SELECT * FROM {STAGING}.int_ad_hierarchy),
fatigue_data AS (
    SELECT ad_id, performance_date, fatigue_score, fatigue_category,
           ad_lifecycle_stage, days_since_creation
    FROM {STAGING}.int_ad_fatigue
),
daily_summary AS (
    SELECT
        p.performance_date, p.ad_id, p.device,
        p.year, p.month, p.week_of_year,
        h.campaign_id, h.platform,
        p.spend_usd, p.revenue_usd, p.impressions, p.clicks, p.conversions,
        p.roas, p.ctr, p.meets_impression_threshold
    FROM performance_data p
    INNER JOIN ad_hierarchy h ON p.ad_id = h.ad_id
    LEFT JOIN fatigue_data f ON p.ad_id = f.ad_id AND p.performance_date = f.performance_date
),
windowed AS (
    SELECT *,
        AVG(spend_usd) OVER (
            PARTITION BY ad_id ORDER BY performance_date
            ROWS BETWEEN 6 PRECEDING AND CURRENT ROW
        ) AS spend_7d_avg
    FROM daily_summary
),
enriched_summary AS (
    SELECT *,
        ROW_NUMBER() OVER (
            PARTITION BY campaign_id, performance_date ORDER BY roas DESC
        ) AS ad_rank_by_roas_in_campaign
    FROM windowed
)
SELECT COUNT(*) AS n,
       ROUND(SUM(spend_usd), 2) AS spend,
       MIN(performance_date) AS min_date,
       MAX(performance_date) AS max_date
FROM enriched_summary
WHERE performance_date >= '2024-01-01'
  AND performance_date <= '2024-03-15'
  AND (spend_usd > 0 OR impressions >= 1000)
""",
)

# ── Test 5: check the actual compiled SQL row count directly ──────────────
run(
    "5: compiled fact query — SELECT COUNT from compiled SQL (short version)",
    f"""
SELECT COUNT(*) AS n,
       ROUND(SUM(spend_usd), 2) AS spend,
       MIN(performance_date) AS min_date,
       MAX(performance_date) AS max_date
FROM {MARTS}.fact_daily_performance
""",
)

# ── Test 6: peek at what schema the marts table actually has ──────────────
run(
    "6: fact_daily_performance INFORMATION_SCHEMA — column list sample",
    f"""
SELECT column_name, data_type
FROM `{PROJECT}.ad_analytics_marts.INFORMATION_SCHEMA.COLUMNS`
WHERE table_name = 'fact_daily_performance'
ORDER BY ordinal_position
LIMIT 10
""",
)

print("\n  " + "=" * 60 + "\n")
