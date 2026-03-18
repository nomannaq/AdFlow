{{ config(
    materialized='view',
    tags=['intermediate']
) }}

with performance_data as (
    select * from {{ ref('stg_performance') }}
    where data_quality_issue is null
      and meets_impression_threshold = true
),

ad_hierarchy as (
    select * from {{ ref('int_ad_hierarchy') }}
),

daily_performance_with_hierarchy as (
    select
        p.*,
        h.campaign_name,
        h.platform,
        h.industry,
        h.creative_format,
        h.creative_type,
        h.creative_category,
        h.creative_strategy,
        h.ad_created_date,
        h.campaign_created_date
    from performance_data p
    inner join ad_hierarchy h on p.ad_id = h.ad_id
),

ad_performance_metrics as (
    select
        ad_id,
        platform,
        creative_format,
        creative_category,
        creative_strategy,
        ad_created_date,
        performance_date,

        -- Calculate days since ad creation
        date_diff(performance_date, ad_created_date, day) as days_since_creation,

        -- Performance metrics
        impressions,
        clicks,
        conversions,
        spend_usd,
        revenue_usd,
        ctr,
        cvr,
        roas,

        -- Calculate 7-day moving averages for trend analysis
        avg(ctr) over (
            partition by ad_id
            order by performance_date
            rows between 6 preceding and current row
        ) as ctr_7d_avg,

        avg(cvr) over (
            partition by ad_id
            order by performance_date
            rows between 6 preceding and current row
        ) as cvr_7d_avg,

        avg(roas) over (
            partition by ad_id
            order by performance_date
            rows between 6 preceding and current row
        ) as roas_7d_avg,

        -- Calculate performance vs initial period (first 3 days)
        first_value(ctr) over (
            partition by ad_id
            order by performance_date
            rows between unbounded preceding and unbounded following
        ) as first_day_ctr,

        avg(ctr) over (
            partition by ad_id
            order by performance_date
            rows between unbounded preceding and 2 following
        ) as initial_3day_ctr,

        avg(cvr) over (
            partition by ad_id
            order by performance_date
            rows between unbounded preceding and 2 following
        ) as initial_3day_cvr,

        avg(roas) over (
            partition by ad_id
            order by performance_date
            rows between unbounded preceding and 2 following
        ) as initial_3day_roas,

        -- Count active days for this ad
        count(*) over (partition by ad_id) as total_active_days,

        -- Row number for sequencing
        row_number() over (partition by ad_id order by performance_date) as day_sequence

    from daily_performance_with_hierarchy
    where impressions > 0  -- Only include days with activity
),

fatigue_calculations as (
    select
        *,

        -- Calculate performance decline metrics
        case
            when initial_3day_ctr > 0 then
                round(((ctr - initial_3day_ctr) / initial_3day_ctr) * 100, 2)
            else null
        end as ctr_decline_pct,

        case
            when initial_3day_cvr > 0 then
                round(((cvr - initial_3day_cvr) / initial_3day_cvr) * 100, 2)
            else null
        end as cvr_decline_pct,

        case
            when initial_3day_roas > 0 then
                round(((roas - initial_3day_roas) / initial_3day_roas) * 100, 2)
            else null
        end as roas_decline_pct,

        -- 7-day trend vs initial performance
        case
            when initial_3day_ctr > 0 then
                round(((ctr_7d_avg - initial_3day_ctr) / initial_3day_ctr) * 100, 2)
            else null
        end as ctr_7d_trend_pct,

        case
            when initial_3day_roas > 0 then
                round(((roas_7d_avg - initial_3day_roas) / initial_3day_roas) * 100, 2)
            else null
        end as roas_7d_trend_pct,

        -- Fatigue indicators
        case
            when days_since_creation <= 3 then 'LEARNING_PHASE'
            when days_since_creation <= 7 then 'OPTIMAL_PHASE'
            when days_since_creation <= 14 then 'MATURE_PHASE'
            when days_since_creation <= 21 then 'DECLINING_PHASE'
            else 'FATIGUE_PHASE'
        end as ad_lifecycle_stage,

        -- Consecutive days of declining performance
        case
            when lag(ctr, 1) over (partition by ad_id order by performance_date) > ctr
                and lag(ctr, 2) over (partition by ad_id order by performance_date) > lag(ctr, 1) over (partition by ad_id order by performance_date)
                and lag(ctr, 3) over (partition by ad_id order by performance_date) > lag(ctr, 2) over (partition by ad_id order by performance_date)
            then 3
            when lag(ctr, 1) over (partition by ad_id order by performance_date) > ctr
                and lag(ctr, 2) over (partition by ad_id order by performance_date) > lag(ctr, 1) over (partition by ad_id order by performance_date)
            then 2
            when lag(ctr, 1) over (partition by ad_id order by performance_date) > ctr
            then 1
            else 0
        end as consecutive_declining_days

    from ad_performance_metrics
),

fatigue_flags as (
    select
        *,

        -- Overall fatigue score (0-10 scale)
        least(10, greatest(0, round(
            case
                when days_since_creation <= 3 then 0  -- Learning phase
                when ctr_decline_pct <= -30 then 8    -- Severe CTR decline
                when ctr_decline_pct <= -20 then 6    -- Moderate CTR decline
                when ctr_decline_pct <= -10 then 4    -- Minor CTR decline
                when roas_decline_pct <= -25 then 7   -- Severe ROAS decline
                when roas_decline_pct <= -15 then 5   -- Moderate ROAS decline
                when consecutive_declining_days >= 3 then 6  -- Consistent decline
                when days_since_creation >= 21 then 5 -- Age factor
                when days_since_creation >= 14 then 3 -- Age factor
                else 1
            end +
            case
                when consecutive_declining_days >= 3 then 2
                when consecutive_declining_days >= 2 then 1
                else 0
            end, 0
        ))) as fatigue_score,

        -- Fatigue category
        case
            when days_since_creation <= 3 then 'LEARNING'
            when ctr_decline_pct <= -30 or roas_decline_pct <= -25 or consecutive_declining_days >= 3 then 'HIGH_FATIGUE'
            when ctr_decline_pct <= -20 or roas_decline_pct <= -15 or consecutive_declining_days >= 2 then 'MODERATE_FATIGUE'
            when ctr_decline_pct <= -10 or roas_decline_pct <= -10 or days_since_creation >= 14 then 'LOW_FATIGUE'
            else 'FRESH'
        end as fatigue_category,

        -- Recommendations
        case
            when days_since_creation <= 3 then 'MONITOR_LEARNING'
            when ctr_decline_pct <= -30 or consecutive_declining_days >= 3 then 'PAUSE_IMMEDIATELY'
            when ctr_decline_pct <= -20 or roas_decline_pct <= -25 then 'REFRESH_CREATIVE'
            when ctr_decline_pct <= -10 or days_since_creation >= 14 then 'CONSIDER_REFRESH'
            when days_since_creation >= 21 then 'SCHEDULE_REFRESH'
            else 'CONTINUE_RUNNING'
        end as fatigue_recommendation,

        -- Performance vs benchmark flags
        case
            when ctr < (initial_3day_ctr * 0.7) then true
            else false
        end as is_ctr_significantly_declined,

        case
            when roas < (initial_3day_roas * 0.75) then true
            else false
        end as is_roas_significantly_declined,

        -- Seasonality adjustment flag (simplified)
        case
            when extract(dayofweek from performance_date) in (1, 7)
                and platform in ('META', 'GOOGLE ADS')
                and creative_category = 'VIDEO_BASED' then true
            else false
        end as weekend_boost_expected

    from fatigue_calculations
)

select
    -- Identifiers
    ad_id,
    performance_date,
    days_since_creation,
    day_sequence,

    -- Context
    platform,
    creative_format,
    creative_strategy,
    ad_lifecycle_stage,

    -- Performance metrics
    impressions,
    clicks,
    conversions,
    spend_usd,
    revenue_usd,
    ctr,
    cvr,
    roas,

    -- Trend metrics
    ctr_7d_avg,
    cvr_7d_avg,
    roas_7d_avg,

    -- Baseline comparisons
    initial_3day_ctr,
    initial_3day_cvr,
    initial_3day_roas,

    -- Decline metrics
    ctr_decline_pct,
    cvr_decline_pct,
    roas_decline_pct,
    ctr_7d_trend_pct,
    roas_7d_trend_pct,

    -- Fatigue analysis
    consecutive_declining_days,
    fatigue_score,
    fatigue_category,
    fatigue_recommendation,

    -- Flags
    is_ctr_significantly_declined,
    is_roas_significantly_declined,
    weekend_boost_expected,

    -- Metadata
    total_active_days,
    ad_created_date,
    current_timestamp() as _calculated_at

from fatigue_flags
