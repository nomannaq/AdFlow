{{ config(
    materialized='table',
    tags=['marts', 'core'],
    cluster_by=["platform", "industry", "device"]
) }}

with performance_data as (
    select * from {{ ref('stg_performance') }}
    where data_quality_issue is null
),

ad_hierarchy as (
    select * from {{ ref('int_ad_hierarchy') }}
),

fatigue_data as (
    select
        ad_id,
        performance_date,
        fatigue_score,
        fatigue_category,
        ad_lifecycle_stage,
        days_since_creation
    from {{ ref('int_ad_fatigue') }}
),

daily_summary as (
    select
        -- Date dimension
        p.performance_date,
        p.year,
        p.month,
        p.day,
        p.day_of_week,
        p.week_of_year,
        p.day_type,
        p.season,

        -- Hierarchy dimensions
        h.campaign_id,
        h.campaign_name,
        h.platform,
        h.platform_tier,
        h.industry,
        h.industry_category,
        h.objective,
        h.budget_tier,
        h.target_region,

        h.adgroup_id,
        h.audience_type,
        h.audience_size_segment,
        h.targeting_strategy,
        h.bid_strategy,

        h.ad_id,
        h.creative_format,
        h.creative_type,
        h.creative_category,
        h.creative_strategy,
        h.call_to_action,

        -- Device dimension
        p.device,

        -- Performance metrics
        p.impressions,
        p.clicks,
        p.conversions,
        p.spend_usd,
        p.revenue_usd,

        -- Calculated rates
        p.ctr,
        p.cvr,
        p.cpm,
        p.cpa,
        p.roas,

        -- Performance indicators
        p.performance_tier,
        p.meets_impression_threshold,
        p.meets_spend_threshold,

        -- Ad fatigue metrics
        f.fatigue_score,
        f.fatigue_category,
        f.ad_lifecycle_stage,
        f.days_since_creation as ad_age_days,

        -- Derived business metrics
        case
            when p.roas >= 4.0 then 'EXCELLENT'
            when p.roas >= 3.0 then 'GOOD'
            when p.roas >= 2.0 then 'FAIR'
            when p.roas >= 1.0 then 'BREAK_EVEN'
            else 'POOR'
        end as roas_grade,

        case
            when p.ctr >= 3.0 then 'HIGH'
            when p.ctr >= 1.5 then 'MEDIUM'
            when p.ctr >= 0.5 then 'LOW'
            else 'VERY_LOW'
        end as ctr_performance,

        case
            when p.cvr >= 5.0 then 'HIGH'
            when p.cvr >= 2.0 then 'MEDIUM'
            when p.cvr >= 0.5 then 'LOW'
            else 'VERY_LOW'
        end as cvr_performance,

        -- Efficiency metrics
        case
            when p.conversions > 0 then round(p.spend_usd / p.conversions, 2)
            else null
        end as actual_cpa,

        case
            when p.impressions > 0 then round((p.spend_usd / p.impressions) * 1000, 2)
            else null
        end as actual_cpm,

        -- Campaign health indicators
        case
            when h.campaign_age_days <= 7 then 'NEW'
            when h.campaign_age_days <= 30 then 'ACTIVE'
            when h.campaign_age_days <= 90 then 'MATURE'
            else 'OLD'
        end as campaign_maturity,

        -- Platform-specific benchmarks
        case
            when h.platform = 'META' and p.ctr >= 2.0 then 'ABOVE_BENCHMARK'
            when h.platform = 'META' and p.ctr >= 1.0 then 'AT_BENCHMARK'
            when h.platform = 'GOOGLE ADS' and p.ctr >= 1.5 then 'ABOVE_BENCHMARK'
            when h.platform = 'GOOGLE ADS' and p.ctr >= 0.8 then 'AT_BENCHMARK'
            when h.platform = 'TIKTOK' and p.ctr >= 3.0 then 'ABOVE_BENCHMARK'
            when h.platform = 'TIKTOK' and p.ctr >= 1.8 then 'AT_BENCHMARK'
            else 'BELOW_BENCHMARK'
        end as ctr_vs_benchmark,

        -- Quality score (composite metric 0-100)
        least(100, greatest(0, round(
            (case when p.ctr >= 2.0 then 25 when p.ctr >= 1.0 then 15 else 5 end) +
            (case when p.cvr >= 3.0 then 25 when p.cvr >= 1.5 then 15 else 5 end) +
            (case when p.roas >= 3.0 then 30 when p.roas >= 1.5 then 20 else 10 end) +
            (case when f.fatigue_score <= 3 then 20 when f.fatigue_score <= 6 then 10 else 0 end), 0
        ))) as ad_quality_score,

        -- Metadata
        h.ad_created_date,
        h.campaign_created_date,
        current_timestamp() as _updated_at

    from performance_data p
    inner join ad_hierarchy h on p.ad_id = h.ad_id
    left join fatigue_data f on p.ad_id = f.ad_id and p.performance_date = f.performance_date
),

windowed as (
    select
        *,

        -- 7-day moving averages (for trend analysis)
        avg(spend_usd) over (
            partition by ad_id
            order by performance_date
            rows between 6 preceding and current row
        ) as spend_7d_avg,

        avg(roas) over (
            partition by ad_id
            order by performance_date
            rows between 6 preceding and current row
        ) as roas_7d_avg,

        avg(ctr) over (
            partition by ad_id
            order by performance_date
            rows between 6 preceding and current row
        ) as ctr_7d_avg,

        -- Month-to-date aggregations
        sum(spend_usd) over (
            partition by ad_id, year, month
            order by performance_date
            rows unbounded preceding
        ) as spend_mtd,

        sum(revenue_usd) over (
            partition by ad_id, year, month
            order by performance_date
            rows unbounded preceding
        ) as revenue_mtd,

        sum(conversions) over (
            partition by ad_id, year, month
            order by performance_date
            rows unbounded preceding
        ) as conversions_mtd,

        -- Week-to-date aggregations
        sum(spend_usd) over (
            partition by ad_id, year, week_of_year
            order by performance_date
            rows unbounded preceding
        ) as spend_wtd,

        -- Rank ads by performance within campaign-date
        row_number() over (
            partition by campaign_id, performance_date
            order by roas desc, conversions desc
        ) as ad_rank_by_roas_in_campaign,

        row_number() over (
            partition by campaign_id, performance_date
            order by spend_usd desc
        ) as ad_rank_by_spend_in_campaign,

        -- Quality rank within platform (used in next CTE for flag)
        row_number() over (
            partition by platform, performance_date
            order by ad_quality_score desc
        ) as quality_rank_within_platform

    from daily_summary
),

enriched_summary as (
    select
        *,

        -- Derive boolean flags from pre-computed ranks (BigQuery requires
        -- window functions to be standalone columns, not inside CASE WHEN)
        case
            when ad_rank_by_roas_in_campaign = 1 then true
            else false
        end as is_top_roas_in_campaign,

        case
            when quality_rank_within_platform <= 10 then true
            else false
        end as is_top_10_quality_by_platform

    from windowed
)

select
    -- Primary keys and dimensions
    performance_date,
    campaign_id,
    adgroup_id,
    ad_id,
    device,

    -- Time dimensions
    year,
    month,
    day,
    day_of_week,
    week_of_year,
    day_type,
    season,

    -- Campaign dimensions
    campaign_name,
    platform,
    platform_tier,
    industry,
    industry_category,
    objective,
    budget_tier,
    target_region,
    campaign_maturity,

    -- Ad group dimensions
    audience_type,
    audience_size_segment,
    targeting_strategy,
    bid_strategy,

    -- Creative dimensions
    creative_format,
    creative_type,
    creative_category,
    creative_strategy,
    call_to_action,

    -- Core metrics
    impressions,
    clicks,
    conversions,
    spend_usd,
    revenue_usd,

    -- Performance rates
    ctr,
    cvr,
    cpm,
    cpa,
    roas,

    -- Derived metrics
    actual_cpa,
    actual_cpm,

    -- Performance grades and flags
    performance_tier,
    roas_grade,
    ctr_performance,
    cvr_performance,
    ctr_vs_benchmark,
    ad_quality_score,

    -- Fatigue metrics
    ad_age_days,
    fatigue_score,
    fatigue_category,
    ad_lifecycle_stage,

    -- Trend metrics
    spend_7d_avg,
    roas_7d_avg,
    ctr_7d_avg,

    -- Cumulative metrics
    spend_mtd,
    revenue_mtd,
    conversions_mtd,
    spend_wtd,

    -- Ranking and flags
    ad_rank_by_roas_in_campaign,
    ad_rank_by_spend_in_campaign,
    is_top_roas_in_campaign,
    is_top_10_quality_by_platform,

    -- Quality flags
    meets_impression_threshold,
    meets_spend_threshold,

    -- Metadata
    ad_created_date,
    campaign_created_date,
    _updated_at

from enriched_summary

-- Add filters for data quality and business rules
where performance_date >= '{{ var("start_date") }}'
  and performance_date <= '{{ var("end_date") }}'
  and (spend_usd > 0 or impressions >= {{ var('min_impressions_threshold') }})
