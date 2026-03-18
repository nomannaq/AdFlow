{{ config(
    materialized='view',
    tags=['staging']
) }}

with source_data as (
    select
        date,
        ad_id,
        device,
        impressions,
        clicks,
        conversions,
        spend,
        revenue,
        ctr,
        cvr,
        cpm,
        cpa,
        roas
    from {{ source('ad_data', 'performance') }}
),

cleaned as (
    select
        -- Date dimension
        cast(date as date) as performance_date,

        -- Foreign key
        ad_id,

        -- Dimensions
        upper(trim(device)) as device,

        -- Core metrics
        cast(impressions as int64) as impressions,
        cast(clicks as int64) as clicks,
        cast(conversions as int64) as conversions,
        cast(spend as float64) as spend_usd,
        cast(revenue as float64) as revenue_usd,

        -- Calculated rates (we'll recalculate for consistency)
        cast(ctr as float64) as source_ctr,
        cast(cvr as float64) as source_cvr,
        cast(cpm as float64) as source_cpm,
        cast(cpa as float64) as source_cpa,
        cast(roas as float64) as source_roas,

        -- Device standardization
        case
            when upper(trim(device)) in ('MOBILE', 'PHONE', 'SMARTPHONE') then 'MOBILE'
            when upper(trim(device)) in ('DESKTOP', 'COMPUTER', 'PC') then 'DESKTOP'
            when upper(trim(device)) in ('TABLET', 'IPAD') then 'TABLET'
            else upper(trim(device))
        end as device_standardized,

        -- Date components for analysis
        extract(year from cast(date as date)) as year,
        extract(month from cast(date as date)) as month,
        extract(day from cast(date as date)) as day,
        extract(dayofweek from cast(date as date)) as day_of_week,
        extract(week from cast(date as date)) as week_of_year,

        -- Date categorization
        case
            when extract(dayofweek from cast(date as date)) in (1, 7) then 'WEEKEND'
            else 'WEEKDAY'
        end as day_type,

        case
            when extract(month from cast(date as date)) in (12, 1, 2) then 'Q4_Q1'
            when extract(month from cast(date as date)) in (3, 4, 5) then 'Q1_Q2'
            when extract(month from cast(date as date)) in (6, 7, 8) then 'Q2_Q3'
            when extract(month from cast(date as date)) in (9, 10, 11) then 'Q3_Q4'
        end as season,

        -- Metadata
        current_timestamp() as _loaded_at

    from source_data
),

calculated_metrics as (
    select
        *,
        -- Recalculate metrics for consistency
        case
            when impressions > 0 then round(safe_divide(clicks * 100.0, impressions), 4)
            else 0
        end as calculated_ctr,

        case
            when clicks > 0 then round(safe_divide(conversions * 100.0, clicks), 4)
            else 0
        end as calculated_cvr,

        case
            when impressions > 0 then round(safe_divide(spend_usd * 1000.0, impressions), 4)
            else 0
        end as calculated_cpm,

        case
            when conversions > 0 then round(safe_divide(spend_usd, conversions), 4)
            else 0
        end as calculated_cpa,

        case
            when spend_usd > 0 then round(safe_divide(revenue_usd, spend_usd), 4)
            else 0
        end as calculated_roas,

        -- Performance flags
        case
            when impressions >= {{ var('min_impressions_threshold') }} then true
            else false
        end as meets_impression_threshold,

        case
            when spend_usd >= {{ var('min_spend_threshold') }} then true
            else false
        end as meets_spend_threshold

    from cleaned
),

performance_tiered as (
    select
        *,
        -- Performance categorization (separate CTE to avoid forward reference)
        case
            when conversions = 0 then 'NO_CONVERSIONS'
            when calculated_roas >= 4.0 then 'HIGH_PERFORMER'
            when calculated_roas >= 2.0 then 'GOOD_PERFORMER'
            when calculated_roas >= 1.0 then 'BREAK_EVEN'
            else 'UNDERPERFORMER'
        end as performance_tier

    from calculated_metrics
),

final as (
    select
        -- Primary dimensions
        performance_date,
        ad_id,
        device_standardized as device,

        -- Time dimensions
        year,
        month,
        day,
        day_of_week,
        week_of_year,
        day_type,
        season,

        -- Core metrics
        impressions,
        clicks,
        conversions,
        spend_usd,
        revenue_usd,

        -- Calculated rates (using our calculations for consistency)
        calculated_ctr as ctr,
        calculated_cvr as cvr,
        calculated_cpm as cpm,
        calculated_cpa as cpa,
        calculated_roas as roas,

        -- Performance indicators
        meets_impression_threshold,
        meets_spend_threshold,
        performance_tier,

        -- Source metrics for comparison
        source_ctr,
        source_cvr,
        source_cpm,
        source_cpa,
        source_roas,

        -- Metadata
        _loaded_at,

        -- Data quality flags
        case
            when performance_date is null then 'Missing performance_date'
            when ad_id is null then 'Missing ad_id'
            when device is null or device = '' then 'Missing device'
            when impressions < 0 then 'Negative impressions'
            when clicks < 0 then 'Negative clicks'
            when conversions < 0 then 'Negative conversions'
            when spend_usd < 0 then 'Negative spend'
            when revenue_usd < 0 then 'Negative revenue'
            when clicks > impressions then 'Clicks exceed impressions'
            when conversions > clicks then 'Conversions exceed clicks'
            when performance_date > current_date() then 'Future date'
            else null
        end as data_quality_issue,

        -- Additional validation flags
        case
            when abs(calculated_ctr - source_ctr) > 0.1 then 'CTR_CALCULATION_MISMATCH'
            when abs(calculated_cvr - source_cvr) > 0.1 then 'CVR_CALCULATION_MISMATCH'
            when abs(calculated_cpm - source_cpm) > 0.1 then 'CPM_CALCULATION_MISMATCH'
            when abs(calculated_roas - source_roas) > 0.1 then 'ROAS_CALCULATION_MISMATCH'
            else null
        end as calculation_validation_flag

    from performance_tiered
)

select * from final
