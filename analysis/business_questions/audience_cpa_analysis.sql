/*
=============================================================================
Audience Size vs. CPA Optimization Analysis
=============================================================================
Business Question:
  What is the relationship between audience size and Cost Per Acquisition (CPA)?
  Which audience targeting strategies deliver the most efficient conversions,
  and how should we think about the precision vs. scale trade-off?

Analytical approach:
  - Segment audiences by size bucket and targeting type
  - Map CPA and conversion volume across the audience size spectrum
  - Identify the "efficiency sweet spot" — where CPA is lowest relative to
    conversion volume (the classic precision vs. reach trade-off in ad-tech)
  - Compare retargeting vs. prospecting performance by platform
  - Model the CPA curve to find optimal audience size ranges per industry
  - Surface lookalike audience performance tiers (1% vs 2-3% vs broader)

Tables used:
  ad_analytics_marts.fact_daily_performance
  ad_analytics_marts.rpt_creative_performance
=============================================================================
*/


-- =============================================================================
-- 1. CPA by Audience Size Segment
--    The core question: does a smaller, more targeted audience always win
--    on CPA, or is there a point of diminishing returns from over-targeting?
-- =============================================================================

WITH audience_cpa AS (
    SELECT
        platform,
        audience_size_segment,
        audience_type,
        targeting_strategy,
        industry,

        COUNT(DISTINCT ad_id)                                           AS unique_ads,
        COUNT(DISTINCT adgroup_id)                                      AS unique_adgroups,
        COUNT(DISTINCT performance_date)                                AS active_days,

        SUM(impressions)                                                AS total_impressions,
        SUM(clicks)                                                     AS total_clicks,
        SUM(conversions)                                                AS total_conversions,
        ROUND(SUM(spend_usd),   2)                                      AS total_spend,
        ROUND(SUM(revenue_usd), 2)                                      AS total_revenue,

        -- Core efficiency metrics
        ROUND(SAFE_DIVIDE(SUM(spend_usd),   SUM(conversions)), 2)      AS agg_cpa,
        ROUND(SAFE_DIVIDE(SUM(revenue_usd), SUM(spend_usd)),   4)      AS agg_roas,
        ROUND(SAFE_DIVIDE(SUM(clicks) * 100.0, SUM(impressions)), 4)   AS agg_ctr,
        ROUND(SAFE_DIVIDE(SUM(conversions) * 100.0, SUM(clicks)), 4)   AS agg_cvr,
        ROUND(SAFE_DIVIDE(SUM(spend_usd) * 1000.0, SUM(impressions)), 2) AS agg_cpm,

        -- Spread / consistency of CPA across individual days
        ROUND(AVG(cpa),    2)                                           AS avg_daily_cpa,
        ROUND(STDDEV(cpa), 2)                                           AS cpa_stddev,
        ROUND(MIN(CASE WHEN cpa > 0 THEN cpa END), 2)                  AS min_cpa,
        ROUND(MAX(cpa), 2)                                              AS max_cpa,

        -- Conversion volume reliability
        ROUND(
            SAFE_DIVIDE(
                COUNTIF(conversions > 0),
                COUNT(*)
            ) * 100, 2
        )                                                               AS days_with_conversions_pct

    FROM `ad_analytics_marts.fact_daily_performance`
    WHERE meets_impression_threshold = TRUE
      AND meets_spend_threshold      = TRUE
    GROUP BY 1, 2, 3, 4, 5
),

segment_benchmarks AS (
    SELECT
        *,
        -- CPA relative to platform average
        ROUND(
            agg_cpa - AVG(agg_cpa) OVER (PARTITION BY platform),
        2)                                                              AS cpa_vs_platform_avg,

        -- CPA relative to the same industry across all audience sizes
        ROUND(
            agg_cpa - AVG(agg_cpa) OVER (PARTITION BY platform, industry),
        2)                                                              AS cpa_vs_industry_avg,

        -- Rank audience segments by CPA efficiency (lower CPA = better rank)
        RANK() OVER (
            PARTITION BY platform, industry
            ORDER BY agg_cpa ASC
        )                                                               AS cpa_efficiency_rank,

        -- Rank by total conversion volume (higher = more scale)
        RANK() OVER (
            PARTITION BY platform, industry
            ORDER BY total_conversions DESC
        )                                                               AS conversion_volume_rank,

        -- Composite efficiency score: balances low CPA with high volume
        -- Score = 0-100; higher is better
        ROUND(
            (
                -- Invert CPA rank (best CPA = highest score contribution)
                (1.0 - SAFE_DIVIDE(
                    RANK() OVER (PARTITION BY platform, industry ORDER BY agg_cpa ASC) - 1,
                    NULLIF(COUNT(*) OVER (PARTITION BY platform, industry) - 1, 0)
                )) * 50
                +
                -- Conversion volume rank contribution
                (1.0 - SAFE_DIVIDE(
                    RANK() OVER (PARTITION BY platform, industry ORDER BY total_conversions DESC) - 1,
                    NULLIF(COUNT(*) OVER (PARTITION BY platform, industry) - 1, 0)
                )) * 50
            ), 1
        )                                                               AS efficiency_volume_score

    FROM audience_cpa
)

SELECT
    platform,
    industry,
    audience_size_segment,
    audience_type,
    targeting_strategy,
    unique_ads,
    unique_adgroups,
    active_days,
    total_impressions,
    total_clicks,
    total_conversions,
    total_spend,
    total_revenue,

    -- CPA metrics
    agg_cpa,
    avg_daily_cpa,
    cpa_stddev,
    min_cpa,
    max_cpa,
    cpa_vs_platform_avg,
    cpa_vs_industry_avg,

    -- Other KPIs
    agg_roas,
    agg_ctr,
    agg_cvr,
    agg_cpm,
    days_with_conversions_pct,

    -- Rankings and composite score
    cpa_efficiency_rank,
    conversion_volume_rank,
    efficiency_volume_score,

    -- Strategic interpretation
    CASE
        WHEN cpa_efficiency_rank = 1 AND conversion_volume_rank <= 3
            THEN 'GOLDEN_SEGMENT — Best CPA with strong volume: prioritise and scale'
        WHEN cpa_efficiency_rank <= 2 AND conversion_volume_rank > 3
            THEN 'PRECISION_SEGMENT — Great CPA but limited scale: test broadening'
        WHEN cpa_efficiency_rank > 3 AND conversion_volume_rank = 1
            THEN 'SCALE_SEGMENT — High volume but expensive: optimise bids or creative'
        WHEN agg_cpa > AVG(agg_cpa) OVER (PARTITION BY platform) * 1.5
            THEN 'INEFFICIENT — CPA well above average: pause or restructure'
        WHEN days_with_conversions_pct < 50
            THEN 'INCONSISTENT — Low conversion reliability: needs more data or bid adjustment'
        ELSE 'BALANCED — Acceptable CPA and volume: monitor and iterate'
    END                                                                 AS strategic_recommendation

FROM segment_benchmarks
ORDER BY platform, industry, cpa_efficiency_rank;


-- =============================================================================
-- 2. Lookalike Audience Tier Analysis
--    The "1% vs 2-3% vs broader" question: how does lookalike precision
--    affect CPA and whether volume goals can still be met?
-- =============================================================================

WITH lookalike_performance AS (
    SELECT
        platform,
        industry,
        audience_type,

        -- Extract the LAL percentage tier from the audience_type label
        CASE
            WHEN audience_type = 'LOOKALIKE 1%'   THEN '1% (Tightest)'
            WHEN audience_type = 'LOOKALIKE 2-3%' THEN '2-3% (Broader)'
            ELSE audience_type
        END                                                             AS lal_tier,

        SUM(impressions)                                                AS total_impressions,
        SUM(clicks)                                                     AS total_clicks,
        SUM(conversions)                                                AS total_conversions,
        ROUND(SUM(spend_usd),   2)                                      AS total_spend,
        ROUND(SUM(revenue_usd), 2)                                      AS total_revenue,

        ROUND(SAFE_DIVIDE(SUM(spend_usd),   SUM(conversions)), 2)      AS cpa,
        ROUND(SAFE_DIVIDE(SUM(revenue_usd), SUM(spend_usd)),   4)      AS roas,
        ROUND(SAFE_DIVIDE(SUM(clicks) * 100.0, SUM(impressions)), 4)   AS ctr,
        ROUND(SAFE_DIVIDE(SUM(conversions) * 100.0, SUM(clicks)), 4)   AS cvr,

        ROUND(AVG(fatigue_score), 2)                                    AS avg_fatigue_score

    FROM `ad_analytics_marts.fact_daily_performance`
    WHERE audience_type IN ('LOOKALIKE 1%', 'LOOKALIKE 2-3%')
      AND meets_spend_threshold = TRUE
    GROUP BY 1, 2, 3, 4
),

lal_comparison AS (
    SELECT
        *,
        -- CPA lift of 1% LAL vs 2-3% LAL within the same platform + industry
        ROUND(
            cpa - FIRST_VALUE(cpa) OVER (
                PARTITION BY platform, industry
                ORDER BY audience_type  -- alphabetical: "LOOKALIKE 1%" comes first
                ROWS BETWEEN UNBOUNDED PRECEDING AND UNBOUNDED FOLLOWING
            ), 2
        )                                                               AS cpa_vs_1pct_lal,

        -- Conversion volume: how much do we lose by going tighter?
        ROUND(
            SAFE_DIVIDE(
                total_conversions,
                SUM(total_conversions) OVER (PARTITION BY platform, industry)
            ) * 100, 2
        )                                                               AS conversion_volume_share_pct,

        ROUND(
            SAFE_DIVIDE(
                total_spend,
                SUM(total_spend) OVER (PARTITION BY platform, industry)
            ) * 100, 2
        )                                                               AS spend_share_pct

    FROM lookalike_performance
)

SELECT
    platform,
    industry,
    lal_tier,
    total_impressions,
    total_clicks,
    total_conversions,
    total_spend,
    total_revenue,
    cpa,
    roas,
    ctr,
    cvr,
    avg_fatigue_score,
    cpa_vs_1pct_lal,
    conversion_volume_share_pct,
    spend_share_pct,

    CASE
        WHEN cpa_vs_1pct_lal < 0
            THEN CONCAT('CPA is $', ABS(cpa_vs_1pct_lal), ' CHEAPER than 1% LAL')
        WHEN cpa_vs_1pct_lal > 0
            THEN CONCAT('CPA is $', cpa_vs_1pct_lal, ' MORE EXPENSIVE than 1% LAL')
        ELSE 'Baseline (1% LAL)'
    END                                                                 AS cpa_interpretation

FROM lal_comparison
ORDER BY platform, industry, audience_type;


-- =============================================================================
-- 3. Targeting Strategy Performance Matrix
--    Retargeting vs. Prospecting (Similar) vs. Prospecting (Interest) vs. Broad
--    Full funnel view: CPM → CTR → CVR → CPA → ROAS
-- =============================================================================

WITH strategy_funnel AS (
    SELECT
        platform,
        targeting_strategy,
        industry,

        COUNT(DISTINCT ad_id)                                           AS unique_ads,
        SUM(impressions)                                                AS total_impressions,
        SUM(clicks)                                                     AS total_clicks,
        SUM(conversions)                                                AS total_conversions,
        ROUND(SUM(spend_usd),   2)                                      AS total_spend,
        ROUND(SUM(revenue_usd), 2)                                      AS total_revenue,

        -- Full funnel rates
        ROUND(SAFE_DIVIDE(SUM(spend_usd) * 1000.0, SUM(impressions)), 2)  AS cpm,
        ROUND(SAFE_DIVIDE(SUM(clicks) * 100.0, SUM(impressions)), 4)      AS ctr,
        ROUND(SAFE_DIVIDE(SUM(conversions) * 100.0, SUM(clicks)), 4)      AS cvr,
        ROUND(SAFE_DIVIDE(SUM(spend_usd),   SUM(conversions)), 2)         AS cpa,
        ROUND(SAFE_DIVIDE(SUM(revenue_usd), SUM(spend_usd)),   4)         AS roas,

        -- Device split for each strategy
        ROUND(SAFE_DIVIDE(
            SUM(CASE WHEN device = 'MOBILE' THEN conversions ELSE 0 END),
            NULLIF(SUM(conversions), 0)
        ) * 100, 2)                                                     AS mobile_conversion_share_pct,

        -- Fatigue profile
        ROUND(AVG(fatigue_score), 2)                                    AS avg_fatigue_score,
        ROUND(AVG(ad_age_days),   1)                                    AS avg_ad_age_days

    FROM `ad_analytics_marts.fact_daily_performance`
    WHERE meets_spend_threshold      = TRUE
      AND meets_impression_threshold = TRUE
    GROUP BY 1, 2, 3
),

strategy_indexed AS (
    SELECT
        *,
        -- Index each metric to retargeting baseline (retargeting = 100)
        ROUND(
            SAFE_DIVIDE(
                cpa,
                NULLIF(
                    FIRST_VALUE(cpa) OVER (
                        PARTITION BY platform, industry
                        ORDER BY CASE targeting_strategy
                            WHEN 'RETARGETING' THEN 1
                            ELSE 2
                        END
                        ROWS BETWEEN UNBOUNDED PRECEDING AND UNBOUNDED FOLLOWING
                    ), 0
                )
            ) * 100, 1
        )                                                               AS cpa_index,   -- 100 = retargeting baseline

        ROUND(
            SAFE_DIVIDE(
                roas,
                NULLIF(
                    FIRST_VALUE(roas) OVER (
                        PARTITION BY platform, industry
                        ORDER BY CASE targeting_strategy
                            WHEN 'RETARGETING' THEN 1
                            ELSE 2
                        END
                        ROWS BETWEEN UNBOUNDED PRECEDING AND UNBOUNDED FOLLOWING
                    ), 0
                )
            ) * 100, 1
        )                                                               AS roas_index,  -- 100 = retargeting baseline

        -- Scale potential: how many more conversions could we drive vs retargeting?
        ROUND(
            SAFE_DIVIDE(
                total_conversions,
                NULLIF(
                    FIRST_VALUE(total_conversions) OVER (
                        PARTITION BY platform, industry
                        ORDER BY CASE targeting_strategy
                            WHEN 'RETARGETING' THEN 1
                            ELSE 2
                        END
                        ROWS BETWEEN UNBOUNDED PRECEDING AND UNBOUNDED FOLLOWING
                    ), 0
                )
            ), 2
        )                                                               AS conversion_volume_vs_retargeting

    FROM strategy_funnel
)

SELECT
    platform,
    industry,
    targeting_strategy,
    unique_ads,
    total_impressions,
    total_clicks,
    total_conversions,
    total_spend,
    total_revenue,
    cpm,
    ctr,
    cvr,
    cpa,
    roas,
    cpa_index,
    roas_index,
    conversion_volume_vs_retargeting,
    mobile_conversion_share_pct,
    avg_fatigue_score,
    avg_ad_age_days,

    -- Funnel efficiency label
    CASE
        WHEN ctr >= 2.0 AND cvr >= 3.0 THEN 'HIGH_CTR_HIGH_CVR — Full-funnel efficient'
        WHEN ctr >= 2.0 AND cvr < 1.5  THEN 'HIGH_CTR_LOW_CVR  — Landing page or offer issue'
        WHEN ctr < 1.0  AND cvr >= 3.0 THEN 'LOW_CTR_HIGH_CVR  — Ad creative needs work'
        ELSE                                 'LOW_CTR_LOW_CVR   — Rethink targeting and creative'
    END                                                                 AS funnel_efficiency_label

FROM strategy_indexed
ORDER BY platform, industry,
    CASE targeting_strategy
        WHEN 'RETARGETING'          THEN 1
        WHEN 'PROSPECTING_SIMILAR'  THEN 2
        WHEN 'PROSPECTING_INTEREST' THEN 3
        WHEN 'PROSPECTING_BROAD'    THEN 4
        ELSE 5
    END;


-- =============================================================================
-- 4. Optimal Audience Size Curve by Industry
--    Find the audience size "sweet spot" — the range where CPA is minimised
--    without sacrificing too much conversion volume.
--    This directly informs audience construction recommendations.
-- =============================================================================

WITH industry_audience_curve AS (
    SELECT
        industry,
        platform,
        audience_size_segment,

        -- Use a consistent size ordering for the curve
        CASE audience_size_segment
            WHEN 'VERY_SMALL' THEN 1
            WHEN 'SMALL'      THEN 2
            WHEN 'MEDIUM'     THEN 3
            WHEN 'LARGE'      THEN 4
            WHEN 'VERY_LARGE' THEN 5
            WHEN 'MASSIVE'    THEN 6
            ELSE 7
        END                                                             AS size_order,

        SUM(conversions)                                                AS total_conversions,
        ROUND(SUM(spend_usd),   2)                                      AS total_spend,
        ROUND(SUM(revenue_usd), 2)                                      AS total_revenue,
        ROUND(SAFE_DIVIDE(SUM(spend_usd), SUM(conversions)), 2)        AS cpa,
        ROUND(SAFE_DIVIDE(SUM(revenue_usd), SUM(spend_usd)), 4)        AS roas,
        ROUND(SAFE_DIVIDE(SUM(conversions) * 100.0, SUM(clicks)), 4)   AS cvr,

        ROUND(
            SAFE_DIVIDE(
                total_conversions,
                SUM(total_conversions) OVER (PARTITION BY industry, platform)
            ) * 100, 2
        )                                                               AS conversion_share_pct

    FROM `ad_analytics_marts.fact_daily_performance`
    WHERE meets_spend_threshold      = TRUE
      AND meets_impression_threshold = TRUE
    GROUP BY 1, 2, 3, 4
),

curve_with_slope AS (
    SELECT
        *,
        -- CPA change vs previous (smaller) audience segment — the marginal cost of scale
        ROUND(
            cpa - LAG(cpa) OVER (
                PARTITION BY industry, platform
                ORDER BY size_order
            ), 2
        )                                                               AS cpa_delta_vs_smaller,

        -- Running cumulative conversion share to understand reach build
        SUM(conversion_share_pct) OVER (
            PARTITION BY industry, platform
            ORDER BY size_order
            ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
        )                                                               AS cumulative_conversion_share_pct,

        -- Flag the inflection point: where does CPA start rising significantly?
        CASE
            WHEN cpa > AVG(cpa) OVER (PARTITION BY industry, platform) * 1.20
            THEN TRUE ELSE FALSE
        END                                                             AS is_above_avg_cpa

    FROM industry_audience_curve
)

SELECT
    industry,
    platform,
    audience_size_segment,
    size_order,
    total_conversions,
    total_spend,
    total_revenue,
    cpa,
    roas,
    cvr,
    conversion_share_pct,
    cumulative_conversion_share_pct,
    cpa_delta_vs_smaller,
    is_above_avg_cpa,

    CASE
        WHEN NOT is_above_avg_cpa AND cpa_delta_vs_smaller <= 0
            THEN 'OPTIMAL — CPA improving as audience grows: scale further'
        WHEN NOT is_above_avg_cpa AND cpa_delta_vs_smaller IS NULL
            THEN 'BASELINE — Smallest tested audience size'
        WHEN NOT is_above_avg_cpa AND cpa_delta_vs_smaller > 0
            THEN 'ACCEPTABLE — CPA rising slightly but still below average: watch closely'
        WHEN is_above_avg_cpa AND cumulative_conversion_share_pct < 60
            THEN 'INEFFICIENT — CPA above average and still low volume: not recommended'
        WHEN is_above_avg_cpa AND cumulative_conversion_share_pct >= 60
            THEN 'SCALE_TAX — CPA premium paid for volume; only justifiable at top of funnel'
        ELSE 'REVIEW'
    END                                                                 AS size_recommendation

FROM curve_with_slope
ORDER BY industry, platform, size_order;


-- =============================================================================
-- 5. Cross-Platform Audience Efficiency Scorecard
--    A single exec-ready table ranking platform + targeting combinations
--    by a composite efficiency score. Useful as a Tableau KPI card.
-- =============================================================================

WITH platform_audience_summary AS (
    SELECT
        platform,
        targeting_strategy,
        audience_size_segment,

        ROUND(SUM(spend_usd),                                    2)    AS total_spend,
        SUM(conversions)                                               AS total_conversions,
        ROUND(SAFE_DIVIDE(SUM(spend_usd), SUM(conversions)),     2)    AS cpa,
        ROUND(SAFE_DIVIDE(SUM(revenue_usd), SUM(spend_usd)),     4)    AS roas,
        ROUND(SAFE_DIVIDE(SUM(conversions) * 100.0, SUM(clicks)), 4)   AS cvr,
        ROUND(AVG(ad_quality_score),                             1)    AS avg_quality_score

    FROM `ad_analytics_marts.fact_daily_performance`
    WHERE meets_spend_threshold = TRUE
    GROUP BY 1, 2, 3
),

scored AS (
    SELECT
        *,
        -- Normalise each metric to a 0-100 score, then blend
        ROUND(
            -- ROAS component (40% weight): higher is better
            LEAST(100, SAFE_DIVIDE(roas, MAX(roas) OVER ()) * 100) * 0.40
            -- CPA component (30% weight): lower is better → invert
            + (100 - LEAST(100, SAFE_DIVIDE(cpa, MAX(cpa) OVER ()) * 100)) * 0.30
            -- CVR component (20% weight)
            + LEAST(100, SAFE_DIVIDE(cvr, MAX(cvr) OVER ()) * 100) * 0.20
            -- Quality score component (10% weight)
            + avg_quality_score * 0.10,
        1)                                                             AS composite_efficiency_score

    FROM platform_audience_summary
)

SELECT
    platform,
    targeting_strategy,
    audience_size_segment,
    total_spend,
    total_conversions,
    cpa,
    roas,
    cvr,
    avg_quality_score,
    composite_efficiency_score,

    RANK() OVER (ORDER BY composite_efficiency_score DESC)             AS overall_rank,
    RANK() OVER (PARTITION BY platform ORDER BY composite_efficiency_score DESC) AS rank_within_platform,

    CASE
        WHEN composite_efficiency_score >= 75 THEN 'A — Scale aggressively'
        WHEN composite_efficiency_score >= 55 THEN 'B — Maintain and optimise'
        WHEN composite_efficiency_score >= 35 THEN 'C — Test improvements before scaling'
        ELSE                                       'D — Deprioritise or restructure'
    END                                                                AS efficiency_grade

FROM scored
ORDER BY composite_efficiency_score DESC;
