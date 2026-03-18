/*
=============================================================================
Creative Performance & ROAS Analysis
=============================================================================
Business Question:
  Which creative formats, types, and strategies drive the best ROAS,
  and how should budget be reallocated to maximise return?

Analytical approach:
  - Compare ROAS across creative dimensions (format, type, category, strategy)
  - Apply statistical confidence thresholds so we only surface findings backed
    by meaningful data volume
  - Identify the "sweet spot" of audience targeting + creative combination
  - Quantify the revenue opportunity from shifting spend toward top performers
  - Surface actionable budget reallocation recommendations

Tables used:
  ad_analytics_marts.fact_daily_performance
  ad_analytics_marts.rpt_creative_performance
=============================================================================
*/


-- =============================================================================
-- 1. ROAS by Creative Format  (the "headline" cut)
--    Which format — Video, Carousel, Single Image, Text — consistently
--    delivers the highest return across all platforms?
-- =============================================================================

WITH format_performance AS (
    SELECT
        creative_format,
        creative_category,
        platform,

        COUNT(DISTINCT ad_id)                               AS unique_ads,
        COUNT(DISTINCT performance_date)                    AS active_days,

        SUM(impressions)                                    AS total_impressions,
        SUM(clicks)                                         AS total_clicks,
        SUM(conversions)                                    AS total_conversions,
        ROUND(SUM(spend_usd), 2)                            AS total_spend,
        ROUND(SUM(revenue_usd), 2)                          AS total_revenue,

        -- Aggregate rates (recalculated from raw counts for accuracy)
        ROUND(SAFE_DIVIDE(SUM(clicks)       * 100.0, SUM(impressions)),  4) AS agg_ctr,
        ROUND(SAFE_DIVIDE(SUM(conversions)  * 100.0, SUM(clicks)),       4) AS agg_cvr,
        ROUND(SAFE_DIVIDE(SUM(spend_usd)    * 1000.0, SUM(impressions)), 2) AS agg_cpm,
        ROUND(SAFE_DIVIDE(SUM(spend_usd),    SUM(conversions)),          2) AS agg_cpa,
        ROUND(SAFE_DIVIDE(SUM(revenue_usd),  SUM(spend_usd)),            4) AS agg_roas,

        -- Median and p75 ROAS (window function approach)
        ROUND(AVG(roas), 4)                                 AS avg_daily_roas,
        ROUND(STDDEV(roas), 4)                              AS roas_stddev,

        -- Spend share within platform
        ROUND(
            SAFE_DIVIDE(SUM(spend_usd),
                SUM(SUM(spend_usd)) OVER (PARTITION BY platform)
            ) * 100, 2
        )                                                   AS platform_spend_share_pct

    FROM `ad_analytics_marts.fact_daily_performance`
    WHERE meets_impression_threshold = TRUE
    GROUP BY 1, 2, 3
),

format_with_benchmark AS (
    SELECT
        *,
        -- Compare each format's ROAS to the platform average
        ROUND(
            agg_roas - AVG(agg_roas) OVER (PARTITION BY platform),
        4)                                                  AS roas_vs_platform_avg,

        -- Rank formats within each platform
        RANK() OVER (PARTITION BY platform ORDER BY agg_roas DESC)  AS roas_rank,

        -- Statistical confidence based on volume
        CASE
            WHEN total_impressions >= 100000 AND total_conversions >= 500 THEN 'HIGH'
            WHEN total_impressions >= 10000  AND total_conversions >= 100 THEN 'MEDIUM'
            WHEN total_impressions >= 1000   AND total_conversions >= 20  THEN 'LOW'
            ELSE 'INSUFFICIENT'
        END                                                 AS confidence_level,

        -- Revenue opportunity: if all spend converted at this format's ROAS
        ROUND(
            SUM(spend_usd) OVER (PARTITION BY platform) * agg_roas
            - SUM(revenue_usd) OVER (PARTITION BY platform),
        2)                                                  AS platform_revenue_upside_usd

    FROM format_performance
)

SELECT
    platform,
    creative_format,
    creative_category,
    roas_rank,
    confidence_level,
    unique_ads,
    total_impressions,
    total_clicks,
    total_conversions,
    total_spend,
    total_revenue,
    agg_ctr                                                 AS ctr_pct,
    agg_cvr                                                 AS cvr_pct,
    agg_cpm                                                 AS cpm_usd,
    agg_cpa                                                 AS cpa_usd,
    agg_roas,
    roas_vs_platform_avg,
    avg_daily_roas,
    roas_stddev,
    platform_spend_share_pct,
    platform_revenue_upside_usd,

    CASE
        WHEN roas_rank = 1 AND confidence_level IN ('HIGH','MEDIUM')
            THEN 'SCALE_UP — Top performer, increase budget allocation'
        WHEN agg_roas > 3.5 AND confidence_level = 'HIGH'
            THEN 'SCALE_UP — Excellent ROAS with high confidence'
        WHEN agg_roas BETWEEN 2.0 AND 3.5 AND confidence_level IN ('HIGH','MEDIUM')
            THEN 'MAINTAIN — Solid ROAS, hold spend and A/B test variations'
        WHEN agg_roas BETWEEN 1.0 AND 2.0 AND total_spend > 1000
            THEN 'OPTIMISE — Marginal ROAS, test new creatives before scaling'
        WHEN agg_roas < 1.0 AND total_spend > 500
            THEN 'PAUSE — Below break-even, reallocate budget'
        ELSE 'MONITOR — Insufficient data or early stage'
    END                                                     AS budget_recommendation

FROM format_with_benchmark
WHERE confidence_level != 'INSUFFICIENT'
ORDER BY platform, roas_rank;


-- =============================================================================
-- 2. Creative Type Deep Dive
--    Within video ads (typically the top format), which creative type
--    — UGC, Product Focus, Lifestyle — performs best?
-- =============================================================================

WITH video_performance AS (
    SELECT
        platform,
        creative_format,
        creative_type,
        creative_strategy,

        COUNT(DISTINCT ad_id)                               AS unique_ads,
        SUM(impressions)                                    AS total_impressions,
        SUM(clicks)                                         AS total_clicks,
        SUM(conversions)                                    AS total_conversions,
        ROUND(SUM(spend_usd),   2)                          AS total_spend,
        ROUND(SUM(revenue_usd), 2)                          AS total_revenue,

        ROUND(SAFE_DIVIDE(SUM(clicks)      * 100.0, SUM(impressions)), 4) AS ctr,
        ROUND(SAFE_DIVIDE(SUM(conversions) * 100.0, SUM(clicks)),      4) AS cvr,
        ROUND(SAFE_DIVIDE(SUM(revenue_usd), SUM(spend_usd)),           4) AS roas,
        ROUND(SAFE_DIVIDE(SUM(spend_usd),   SUM(conversions)),         2) AS cpa,

        -- Day-of-week performance split
        ROUND(SAFE_DIVIDE(
            SUM(CASE WHEN day_type = 'WEEKEND' THEN revenue_usd ELSE 0 END),
            NULLIF(SUM(CASE WHEN day_type = 'WEEKEND' THEN spend_usd  ELSE 0 END), 0)
        ), 4)                                               AS weekend_roas,
        ROUND(SAFE_DIVIDE(
            SUM(CASE WHEN day_type = 'WEEKDAY' THEN revenue_usd ELSE 0 END),
            NULLIF(SUM(CASE WHEN day_type = 'WEEKDAY' THEN spend_usd  ELSE 0 END), 0)
        ), 4)                                               AS weekday_roas,

        -- Mobile vs Desktop ROAS split
        ROUND(SAFE_DIVIDE(
            SUM(CASE WHEN device = 'MOBILE'  THEN revenue_usd ELSE 0 END),
            NULLIF(SUM(CASE WHEN device = 'MOBILE'  THEN spend_usd ELSE 0 END), 0)
        ), 4)                                               AS mobile_roas,
        ROUND(SAFE_DIVIDE(
            SUM(CASE WHEN device = 'DESKTOP' THEN revenue_usd ELSE 0 END),
            NULLIF(SUM(CASE WHEN device = 'DESKTOP' THEN spend_usd ELSE 0 END), 0)
        ), 4)                                               AS desktop_roas

    FROM `ad_analytics_marts.fact_daily_performance`
    WHERE creative_category = 'VIDEO_BASED'
      AND meets_impression_threshold = TRUE
    GROUP BY 1, 2, 3, 4
)

SELECT
    platform,
    creative_format,
    creative_type,
    creative_strategy,
    unique_ads,
    total_impressions,
    total_conversions,
    total_spend,
    total_revenue,
    ctr,
    cvr,
    roas,
    cpa,
    weekend_roas,
    weekday_roas,
    ROUND(weekend_roas - weekday_roas, 4)                   AS weekend_roas_lift,
    mobile_roas,
    desktop_roas,
    ROUND(mobile_roas - desktop_roas, 4)                    AS mobile_roas_lift,

    RANK() OVER (PARTITION BY platform ORDER BY roas DESC)  AS roas_rank_in_video

FROM video_performance
WHERE total_spend > 100
ORDER BY platform, roas DESC;


-- =============================================================================
-- 3. Call-to-Action Impact on Conversion Rate
--    Does the CTA button choice meaningfully change CVR and ultimately ROAS?
-- =============================================================================

SELECT
    platform,
    call_to_action,
    creative_format,

    COUNT(DISTINCT ad_id)                                   AS unique_ads,
    SUM(impressions)                                        AS total_impressions,
    SUM(clicks)                                             AS total_clicks,
    SUM(conversions)                                        AS total_conversions,
    ROUND(SUM(spend_usd),   2)                              AS total_spend,
    ROUND(SUM(revenue_usd), 2)                              AS total_revenue,

    ROUND(SAFE_DIVIDE(SUM(clicks)      * 100.0, SUM(impressions)), 4) AS ctr,
    ROUND(SAFE_DIVIDE(SUM(conversions) * 100.0, SUM(clicks)),      4) AS cvr,
    ROUND(SAFE_DIVIDE(SUM(revenue_usd), SUM(spend_usd)),           4) AS roas,
    ROUND(SAFE_DIVIDE(SUM(spend_usd),   SUM(conversions)),         2) AS cpa,

    -- CVR relative to the platform average for that CTA
    ROUND(
        SAFE_DIVIDE(SUM(conversions) * 100.0, SUM(clicks))
        - AVG(SAFE_DIVIDE(SUM(conversions) * 100.0, SUM(clicks)))
            OVER (PARTITION BY platform),
    4)                                                      AS cvr_vs_platform_avg,

    RANK() OVER (PARTITION BY platform, creative_format ORDER BY
        SAFE_DIVIDE(SUM(conversions) * 100.0, SUM(clicks)) DESC
    )                                                       AS cvr_rank

FROM `ad_analytics_marts.fact_daily_performance`
WHERE meets_impression_threshold = TRUE
  AND total_clicks > 50                                     -- Minimum clicks for CVR significance
GROUP BY 1, 2, 3
HAVING SUM(clicks) > 50
ORDER BY platform, creative_format, cvr DESC;


-- =============================================================================
-- 4. ROAS Performance Over the Ad Lifecycle
--    Map ROAS from day 0 to day 30+ to understand the performance curve
--    and identify the optimal "refresh window" for each creative format.
-- =============================================================================

WITH lifecycle_buckets AS (
    SELECT
        platform,
        creative_format,
        creative_category,

        -- Bucket ad age into meaningful lifecycle phases
        CASE
            WHEN ad_age_days BETWEEN 0  AND 2  THEN '00-02 Learning Phase'
            WHEN ad_age_days BETWEEN 3  AND 6  THEN '03-06 Ramp Up'
            WHEN ad_age_days BETWEEN 7  AND 9  THEN '07-09 Peak Performance'
            WHEN ad_age_days BETWEEN 10 AND 13 THEN '10-13 Mature'
            WHEN ad_age_days BETWEEN 14 AND 20 THEN '14-20 Declining'
            WHEN ad_age_days >= 21             THEN '21+   Fatigue Zone'
        END                                                 AS lifecycle_bucket,

        ad_age_days,

        COUNT(DISTINCT ad_id)                               AS unique_ads,
        SUM(impressions)                                    AS total_impressions,
        SUM(conversions)                                    AS total_conversions,
        ROUND(SUM(spend_usd),   2)                          AS total_spend,
        ROUND(SUM(revenue_usd), 2)                          AS total_revenue,

        ROUND(SAFE_DIVIDE(SUM(clicks)      * 100.0, SUM(impressions)), 4) AS ctr,
        ROUND(SAFE_DIVIDE(SUM(conversions) * 100.0, SUM(clicks)),      4) AS cvr,
        ROUND(SAFE_DIVIDE(SUM(revenue_usd), SUM(spend_usd)),           4) AS roas,
        ROUND(SAFE_DIVIDE(SUM(spend_usd),   SUM(conversions)),         2) AS cpa,

        AVG(fatigue_score)                                  AS avg_fatigue_score

    FROM `ad_analytics_marts.fact_daily_performance`
    WHERE ad_age_days IS NOT NULL
      AND meets_impression_threshold = TRUE
    GROUP BY 1, 2, 3, 4, 5
),

indexed_to_peak AS (
    SELECT
        *,
        -- Index ROAS to the "peak" (07-09 bucket) for each platform + format
        ROUND(
            SAFE_DIVIDE(
                roas,
                MAX(CASE WHEN lifecycle_bucket = '07-09 Peak Performance' THEN roas END)
                    OVER (PARTITION BY platform, creative_format)
            ) * 100,
        2)                                                  AS roas_index   -- 100 = peak

    FROM lifecycle_buckets
)

SELECT
    platform,
    creative_format,
    creative_category,
    lifecycle_bucket,
    unique_ads,
    total_impressions,
    total_conversions,
    total_spend,
    total_revenue,
    ctr,
    cvr,
    roas,
    cpa,
    avg_fatigue_score,
    roas_index,

    -- Flag when creative should be refreshed based on ROAS drop
    CASE
        WHEN roas_index < 70  THEN 'IMMEDIATE_REFRESH_NEEDED'
        WHEN roas_index < 85  THEN 'REFRESH_RECOMMENDED'
        WHEN roas_index < 95  THEN 'MONITOR_CLOSELY'
        ELSE                       'PERFORMING_WELL'
    END                                                     AS lifecycle_action

FROM indexed_to_peak
ORDER BY platform, creative_format, lifecycle_bucket;


-- =============================================================================
-- 5. Budget Reallocation Opportunity
--    If we moved bottom-quartile creative spend to top-quartile creatives
--    at their observed ROAS, what is the incremental revenue gain?
-- =============================================================================

WITH creative_summary AS (
    SELECT
        ad_id,
        platform,
        creative_format,
        creative_strategy,
        industry,

        SUM(spend_usd)                                      AS total_spend,
        SUM(revenue_usd)                                    AS total_revenue,
        ROUND(SAFE_DIVIDE(SUM(revenue_usd), SUM(spend_usd)), 4) AS roas,

        NTILE(4) OVER (
            PARTITION BY platform
            ORDER BY SAFE_DIVIDE(SUM(revenue_usd), SUM(spend_usd))
        )                                                   AS roas_quartile

    FROM `ad_analytics_marts.fact_daily_performance`
    WHERE meets_spend_threshold = TRUE
    GROUP BY 1, 2, 3, 4, 5
),

quartile_stats AS (
    SELECT
        platform,
        roas_quartile,

        COUNT(DISTINCT ad_id)           AS num_ads,
        ROUND(SUM(total_spend),   2)    AS quartile_spend,
        ROUND(SUM(total_revenue), 2)    AS quartile_revenue,
        ROUND(AVG(roas), 4)             AS avg_roas_in_quartile

    FROM creative_summary
    GROUP BY 1, 2
),

reallocation_model AS (
    SELECT
        platform,
        roas_quartile,
        num_ads,
        quartile_spend,
        quartile_revenue,
        avg_roas_in_quartile,

        -- Top quartile's ROAS (used as target for reallocated spend)
        MAX(avg_roas_in_quartile) OVER (PARTITION BY platform)  AS top_quartile_roas,

        -- Bottom quartile's spend that could be reallocated
        FIRST_VALUE(quartile_spend) OVER (
            PARTITION BY platform
            ORDER BY roas_quartile
        )                                                   AS bottom_quartile_spend

    FROM quartile_stats
)

SELECT
    platform,
    roas_quartile,
    num_ads,
    quartile_spend,
    quartile_revenue,
    avg_roas_in_quartile,
    top_quartile_roas,

    -- Revenue generated at current ROAS
    quartile_revenue                                        AS current_revenue,

    -- Revenue if bottom-quartile spend were reallocated to top-quartile creatives
    CASE
        WHEN roas_quartile = 4   -- Top quartile receives the extra spend
        THEN ROUND(quartile_spend + bottom_quartile_spend, 2)
        WHEN roas_quartile = 1   -- Bottom quartile's spend is eliminated
        THEN 0
        ELSE quartile_spend
    END                                                     AS reallocated_spend,

    CASE
        WHEN roas_quartile = 4
        THEN ROUND((quartile_spend + bottom_quartile_spend) * top_quartile_roas, 2)
        WHEN roas_quartile = 1
        THEN 0
        ELSE quartile_revenue
    END                                                     AS projected_revenue,

    -- Incremental revenue opportunity
    CASE
        WHEN roas_quartile = 4
        THEN ROUND(
            ((quartile_spend + bottom_quartile_spend) * top_quartile_roas)
            - quartile_revenue, 2
        )
        WHEN roas_quartile = 1
        THEN ROUND(-quartile_revenue, 2)  -- Revenue lost (already low ROAS)
        ELSE 0
    END                                                     AS incremental_revenue_usd

FROM reallocation_model
ORDER BY platform, roas_quartile;
