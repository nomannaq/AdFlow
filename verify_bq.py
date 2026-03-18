#!/usr/bin/env python3
"""Quick BigQuery verification — checks row counts and sample metrics."""

from google.cloud import bigquery

PROJECT = "ad-analytics-pipeline-2024"
client = bigquery.Client(project=PROJECT)

QUERIES = {
    "fact_daily_performance": (
        "SELECT COUNT(*) AS n,"
        " ROUND(SUM(spend_usd),2) AS spend,"
        " ROUND(SUM(revenue_usd),2) AS revenue,"
        " ROUND(AVG(roas),4) AS avg_roas,"
        " COUNT(DISTINCT platform) AS platforms,"
        " COUNT(DISTINCT creative_format) AS formats"
        " FROM `ad-analytics-pipeline-2024.ad_analytics_staging.fact_daily_performance`"
    ),
    "rpt_creative_performance": (
        "SELECT COUNT(*) AS n,"
        " COUNT(DISTINCT platform) AS platforms,"
        " COUNT(DISTINCT creative_format) AS formats"
        " FROM `ad-analytics-pipeline-2024.ad_analytics_staging.rpt_creative_performance`"
    ),
    "raw.campaigns": (
        "SELECT COUNT(*) AS n,"
        " COUNT(DISTINCT platform) AS platforms,"
        " COUNT(DISTINCT industry) AS industries"
        " FROM `ad-analytics-pipeline-2024.ad_analytics_raw.campaigns`"
    ),
    "raw.performance": (
        "SELECT COUNT(*) AS n,"
        " COUNT(DISTINCT ad_id) AS unique_ads,"
        " ROUND(SUM(spend),2) AS total_spend"
        " FROM `ad-analytics-pipeline-2024.ad_analytics_raw.performance`"
    ),
}

print("\n  BigQuery Verification")
print("  " + "=" * 50)

all_ok = True
for table, sql in QUERIES.items():
    try:
        rows = list(client.query(sql).result())
        row = rows[0]
        print(f"\n  ✅  {table}")
        for k, v in row.items():
            print(f"       {k}: {v}")
    except Exception as exc:
        print(f"\n  ❌  {table}")
        print(f"       ERROR: {exc}")
        all_ok = False

print("\n  " + "=" * 50)
if all_ok:
    print("  All tables verified OK — pipeline is running.\n")
else:
    print("  Some tables had errors — check output above.\n")

# ── Debug: trace fact_daily_performance zero-row issue ────────────────────
print("  Debug — tracing fact_daily_performance empty table")
print("  " + "-" * 50)

debug_queries = {
    "1 stg_performance dates + thresholds": (
        "SELECT COUNT(*) AS n,"
        " MIN(performance_date) AS min_date,"
        " MAX(performance_date) AS max_date,"
        " COUNTIF(meets_impression_threshold AND data_quality_issue IS NULL) AS clean_rows"
        " FROM `ad-analytics-pipeline-2024.ad_analytics_staging.stg_performance`"
    ),
    "2 int_ad_hierarchy row count": (
        "SELECT COUNT(*) AS n,"
        " COUNT(DISTINCT platform) AS platforms,"
        " COUNT(DISTINCT ad_id) AS unique_ads"
        " FROM `ad-analytics-pipeline-2024.ad_analytics_staging.int_ad_hierarchy`"
    ),
    "3 inner join perf x hierarchy (no fatigue)": (
        "SELECT COUNT(*) AS n,"
        " ROUND(SUM(p.spend_usd),2) AS spend"
        " FROM `ad-analytics-pipeline-2024.ad_analytics_staging.stg_performance` p"
        " INNER JOIN `ad-analytics-pipeline-2024.ad_analytics_staging.int_ad_hierarchy` h"
        "   ON p.ad_id = h.ad_id"
        " WHERE p.data_quality_issue IS NULL"
        "   AND p.performance_date BETWEEN '2024-01-01' AND '2024-03-15'"
    ),
    "4 int_ad_fatigue row count": (
        "SELECT COUNT(*) AS n,"
        " COUNT(DISTINCT ad_id) AS unique_ads,"
        " MIN(performance_date) AS min_date,"
        " MAX(performance_date) AS max_date"
        " FROM `ad-analytics-pipeline-2024.ad_analytics_staging.int_ad_fatigue`"
    ),
    "5 fact daily performance (raw scan, no filters)": (
        "SELECT COUNT(*) AS n"
        " FROM `ad-analytics-pipeline-2024.ad_analytics_staging.fact_daily_performance`"
    ),
    "6 stg_performance ad_id match rate": (
        "SELECT"
        " COUNT(DISTINCT p.ad_id) AS perf_ads,"
        " COUNT(DISTINCT h.ad_id) AS hier_ads,"
        " COUNTIF(h.ad_id IS NOT NULL) AS matched_rows"
        " FROM `ad-analytics-pipeline-2024.ad_analytics_staging.stg_performance` p"
        " LEFT JOIN `ad-analytics-pipeline-2024.ad_analytics_staging.int_ad_hierarchy` h"
        "   ON p.ad_id = h.ad_id"
    ),
}

for label, sql in debug_queries.items():
    try:
        rows = list(client.query(sql).result())
        print(f"\n  [{label}]")
        for row in rows:
            print("    " + " | ".join(f"{k}: {v}" for k, v in row.items()))
    except Exception as exc:
        print(f"\n  [{label}] ERROR: {exc}")
