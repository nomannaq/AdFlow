{{ config(
    materialized='table',
    tags=['marts', 'reporting']
) }}

with daily_performance as (
    select * from {{ ref('fact_daily_performance') }}
    where meets_impression_threshold = true
      and performance_date >= '{{ var("start_date") }}'
      and performance_date <= '{{ var("end_date") }}'
),

creative_aggregates as (
    select
        -- Creative identifiers
        platform,
        creative_format,
        creative_type,
        creative_category,
        creative_strategy,
        call_to_action,

        -- Time period
        min(performance_date) as first_performance_date,
        max(performance_date) as last_performance_date,
        count(distinct performance_date) as active_days,
        count(distinct ad_id) as total_ads,

        -- Volume metrics
        sum(impressions) as total_impressions,
        sum(clicks) as total_clicks,
        sum(conversions) as total_conversions,
        sum(spend_usd) as total_spend,
        sum(revenue_usd) as total_revenue,

        -- Calculated performance metrics
        case
            when sum(impressions) > 0 then round(sum(clicks) * 100.0 / sum(impressions), 4)
            else 0
        end as avg_ctr,

        case
            when sum(clicks) > 0 then round(sum(conversions) * 100.0 / sum(clicks), 4)
            else 0
        end as avg_cvr,

        case
            when sum(impressions) > 0 then round(sum(spend_usd) * 1000.0 / sum(impressions), 2)
            else 0
        end as avg_cpm,

        case
            when sum(conversions) > 0 then round(sum(spend_usd) / sum(conversions), 2)
            else 0
        end as avg_cpa,

        case
            when sum(spend_usd) > 0 then round(sum(revenue_usd) / sum(spend_usd), 2)
            else 0
        end as avg_roas,

        -- Performance distribution
        avg(ad_quality_score) as avg_quality_score,
        stddev(roas) as roas_volatility,

        -- Fatigue analysis
        avg(fatigue_score) as avg_fatigue_score,
        round(safe_divide(countif(fatigue_category = 'HIGH_FATIGUE') * 100.0, count(*)), 2) as high_fatigue_rate,

        -- Device breakdown
        round(safe_divide(sum(case when device = 'MOBILE'  then spend_usd else 0 end) * 100.0, nullif(sum(spend_usd), 0)), 2) as mobile_spend_share,
        round(safe_divide(sum(case when device = 'DESKTOP' then spend_usd else 0 end) * 100.0, nullif(sum(spend_usd), 0)), 2) as desktop_spend_share,
        round(safe_divide(sum(case when device = 'TABLET'  then spend_usd else 0 end) * 100.0, nullif(sum(spend_usd), 0)), 2) as tablet_spend_share,

        -- Mobile CTR lift vs non-mobile
        round(
            safe_divide(
                safe_divide(sum(case when device = 'MOBILE'  then clicks else 0 end) * 100.0,
                            nullif(sum(case when device = 'MOBILE'  then impressions else 0 end), 0)),
                nullif(safe_divide(sum(case when device != 'MOBILE' then clicks else 0 end) * 100.0,
                                   nullif(sum(case when device != 'MOBILE' then impressions else 0 end), 0)), 0)
            ) - 1,
        4) as mobile_ctr_lift,

        -- Weekend performance
        round(safe_divide(sum(case when day_type = 'WEEKEND' then spend_usd else 0 end) * 100.0, nullif(sum(spend_usd), 0)), 2) as weekend_spend_share,
        round(
            safe_divide(
                safe_divide(sum(case when day_type = 'WEEKEND' then clicks else 0 end) * 100.0,
                            nullif(sum(case when day_type = 'WEEKEND' then impressions else 0 end), 0)),
                nullif(safe_divide(sum(case when day_type = 'WEEKDAY' then clicks else 0 end) * 100.0,
                                   nullif(sum(case when day_type = 'WEEKDAY' then impressions else 0 end), 0)), 0)
            ) - 1,
        4) as weekend_ctr_lift

    from daily_performance
    group by 1, 2, 3, 4, 5, 6
),

performance_rankings as (
    select
        *,

        -- Rank creatives by performance metrics
        row_number() over (partition by platform order by avg_roas desc) as roas_rank_by_platform,
        row_number() over (partition by platform order by avg_ctr desc) as ctr_rank_by_platform,
        row_number() over (partition by platform order by total_conversions desc) as conversion_rank_by_platform,
        row_number() over (partition by platform order by avg_quality_score desc) as quality_rank_by_platform,

        -- Overall rankings
        row_number() over (order by avg_roas desc) as overall_roas_rank,
        row_number() over (order by total_spend desc) as spend_volume_rank,

        -- Performance tiers
        case
            when avg_roas >= 4.0 then 'TIER_1_EXCELLENT'
            when avg_roas >= 3.0 then 'TIER_2_GOOD'
            when avg_roas >= 2.0 then 'TIER_3_ACCEPTABLE'
            when avg_roas >= 1.0 then 'TIER_4_BREAK_EVEN'
            else 'TIER_5_UNDERPERFORMING'
        end as performance_tier,

        -- Volume tiers
        case
            when total_spend >= 10000 then 'HIGH_VOLUME'
            when total_spend >= 1000 then 'MEDIUM_VOLUME'
            when total_spend >= 100 then 'LOW_VOLUME'
            else 'MINIMAL_VOLUME'
        end as volume_tier,

        -- Statistical significance flags
        case
            when total_impressions >= 10000 and total_clicks >= 100 then 'STATISTICALLY_SIGNIFICANT'
            when total_impressions >= 1000 and total_clicks >= 50 then 'MODERATELY_SIGNIFICANT'
            else 'INSUFFICIENT_DATA'
        end as data_confidence_level

    from creative_aggregates
),

benchmark_comparisons as (
    select
        *,

        -- Performance vs platform averages
        round(avg_roas - coalesce(avg(avg_roas) over (partition by platform), 0), 4)                  as roas_vs_platform_avg,
        round(avg_ctr  - coalesce(avg(avg_ctr)  over (partition by platform), 0), 4)                  as ctr_vs_platform_avg,
        round(avg_cvr  - coalesce(avg(avg_cvr)  over (partition by platform), 0), 4)                  as cvr_vs_platform_avg,
        round(avg_cpm  - coalesce(avg(avg_cpm)  over (partition by platform), 0), 4)                  as cpm_vs_platform_avg,

        -- Performance vs format averages within platform
        round(avg_roas - coalesce(avg(avg_roas) over (partition by platform, creative_format), 0), 4)  as roas_vs_format_avg,
        round(avg_ctr  - coalesce(avg(avg_ctr)  over (partition by platform, creative_format), 0), 4)  as ctr_vs_format_avg,

        -- Efficiency scores (normalized 0-100)
        round(least(100, greatest(0,
            safe_divide(avg_roas, nullif(avg(avg_roas) over (partition by platform), 0)) * 50
        )), 2) as roas_efficiency_score,

        round(least(100, greatest(0,
            safe_divide(avg_ctr, nullif(avg(avg_ctr) over (partition by platform), 0)) * 50
        )), 2) as ctr_efficiency_score

    from performance_rankings
),

final_analysis as (
    select
        -- Creative attributes
        platform,
        creative_format,
        creative_type,
        creative_category,
        creative_strategy,
        call_to_action,

        -- Performance summary
        total_ads,
        active_days,
        first_performance_date,
        last_performance_date,

        -- Volume metrics
        total_impressions,
        total_clicks,
        total_conversions,
        total_spend,
        total_revenue,

        -- Performance rates
        avg_ctr,
        avg_cvr,
        avg_cpm,
        avg_cpa,
        avg_roas,

        -- Quality and consistency
        avg_quality_score,
        roas_volatility,
        avg_fatigue_score,
        high_fatigue_rate,

        -- Device performance
        mobile_spend_share,
        desktop_spend_share,
        tablet_spend_share,
        mobile_ctr_lift,

        -- Timing performance
        weekend_spend_share,
        weekend_ctr_lift,

        -- Rankings and tiers
        performance_tier,
        volume_tier,
        data_confidence_level,
        roas_rank_by_platform,
        ctr_rank_by_platform,
        conversion_rank_by_platform,
        quality_rank_by_platform,
        overall_roas_rank,
        spend_volume_rank,

        -- Benchmark comparisons
        ctr_vs_platform_avg,
        cvr_vs_platform_avg,
        roas_vs_platform_avg,
        cpm_vs_platform_avg,
        roas_vs_format_avg,
        ctr_vs_format_avg,

        -- Efficiency scores
        roas_efficiency_score,
        ctr_efficiency_score,

        -- Recommendations
        case
            when data_confidence_level = 'INSUFFICIENT_DATA' then 'INCREASE_SPEND_FOR_SIGNIFICANCE'
            when performance_tier = 'TIER_5_UNDERPERFORMING' and volume_tier in ('HIGH_VOLUME', 'MEDIUM_VOLUME') then 'PAUSE_AND_OPTIMIZE'
            when performance_tier in ('TIER_1_EXCELLENT', 'TIER_2_GOOD') and avg_fatigue_score <= 5 then 'SCALE_UP'
            when performance_tier = 'TIER_3_ACCEPTABLE' and roas_vs_platform_avg > 0 then 'CONTINUE_WITH_MONITORING'
            when high_fatigue_rate > 50 then 'REFRESH_CREATIVES'
            when mobile_ctr_lift > 0.2 and mobile_spend_share < 60 then 'INCREASE_MOBILE_ALLOCATION'
            when weekend_ctr_lift > 0.3 and weekend_spend_share < 30 then 'INCREASE_WEEKEND_SPEND'
            else 'MAINTAIN_CURRENT_STRATEGY'
        end as optimization_recommendation,

        -- Key insights
        case
            when creative_category = 'VIDEO_BASED' and avg_ctr > 3.0 then 'HIGH_ENGAGEMENT_VIDEO'
            when creative_format = 'CAROUSEL' and avg_roas > 4.0 then 'HIGH_CONVERTING_CAROUSEL'
            when mobile_ctr_lift > 0.5 then 'MOBILE_OPTIMIZED'
            when weekend_ctr_lift > 0.5 then 'WEEKEND_PERFORMER'
            when roas_volatility < 0.5 and avg_roas > 3.0 then 'CONSISTENT_PERFORMER'
            when avg_fatigue_score > 7 then 'FATIGUE_RISK'
            else null
        end as performance_insight,

        -- Metadata
        current_timestamp() as _analysis_timestamp

    from benchmark_comparisons
)

select * from final_analysis
order by avg_roas desc, total_spend desc
